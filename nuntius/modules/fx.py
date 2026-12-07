"""Exchange-rate module (script level, no AI): the US dollar in reais, once a week
(other currencies, such as EUR, can be added in ``modules.fx.currencies``).

Source: PTAX of the Central Bank of Brazil (Banco Central do Brasil), open data
API on olinda.bcb.gov.br, free and without a key. PTAX is the official reference
rate: the Central Bank publishes four bulletins a day and the closing one
("Fechamento") is the day's PTAX. The paper prints the selling rate
(``cotacaoVenda``), the figure usually quoted as "the PTAX dollar".

The module reports the last complete week (Monday to Sunday before the edition's
week; on a Monday edition, the previous week): every closing of that week, the
change from the previous week's last closing, the week's high and low, and a
small chart of the last ``weeks`` weeks.

Input: the API, or a saved file ``inputs/fx_raw.json``
(``{"USD": [{"date": "2026-12-04", "buy": 5.31, "sell": 5.3112}], "EUR": [...]}``).
Every number printed comes from those closings.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import requests

from ..context import EditionContext
from ..contract import Body, Candidate, ModuleOutput

API = ("https://olinda.bcb.gov.br/olinda/servico/PTAX/versao/v1/odata/"
       "CotacaoMoedaPeriodo(moeda=@moeda,dataInicial=@dataInicial,dataFinalCotacao=@dataFinalCotacao)")
SOURCE = "PTAX, Central Bank of Brazil"
TITLES = {"USD": "Dollar", "EUR": "Euro"}   # section title
NAMES = {"USD": "US dollar", "EUR": "Euro", "GBP": "Pound sterling", "CHF": "Swiss franc", "JPY": "Japanese yen"}


# --- input --------------------------------------------------------------------

def fetch(currency: str, start: dt.date, end: dt.date, timeout: float = 20) -> list[dict]:
    """Closing PTAX of each business day from `start` to `end` (inclusive)."""
    url = (f"{API}?@moeda='{currency}'&@dataInicial='{start:%m-%d-%Y}'"
           f"&@dataFinalCotacao='{end:%m-%d-%Y}'&$format=json"
           "&$select=cotacaoCompra,cotacaoVenda,dataHoraCotacao,tipoBoletim")
    resp = requests.get(url, timeout=timeout)
    resp.raise_for_status()
    return parse_ptax(resp.json())


def parse_ptax(raw: dict) -> list[dict]:
    """Keep the closing bulletin of each day (the last one, should a day carry two)."""
    by_day: dict[str, dict] = {}
    for r in raw.get("value", []):
        if not str(r.get("tipoBoletim", "")).startswith("Fechamento"):
            continue
        day = str(r["dataHoraCotacao"])[:10]
        by_day[day] = {"date": day, "buy": float(r["cotacaoCompra"]), "sell": float(r["cotacaoVenda"])}
    return [by_day[d] for d in sorted(by_day)]


def fetch_all(currencies: list[str], date: dt.date, weeks: int) -> dict[str, list[dict]]:
    # one more week than the chart, for the closing before the reported week
    start = report_week(date)[0] - dt.timedelta(weeks=max(weeks, 2))
    return {c: fetch(c, start, date - dt.timedelta(days=1)) for c in currencies}


# --- analysis ------------------------------------------------------------------

def report_week(date: dt.date) -> tuple[dt.date, dt.date]:
    """Monday and Sunday of the last complete week before `date`'s week."""
    monday = date - dt.timedelta(days=date.weekday()) - dt.timedelta(weeks=1)
    return monday, monday + dt.timedelta(days=6)


def analyse_currency(code: str, closings: list[dict], date: dt.date, weeks: int) -> dict:
    rows = sorted((r for r in closings if dt.date.fromisoformat(r["date"]) < date), key=lambda r: r["date"])
    start, end = report_week(date)
    week = [r for r in rows if start <= dt.date.fromisoformat(r["date"]) <= end]
    if not week:
        raise ValueError(f"{code}: no PTAX closing between {start} and {end}")
    before = [r for r in rows if dt.date.fromisoformat(r["date"]) < start]
    prev = before[-1] if before else None
    close = week[-1]["sell"]
    chart_from = end - dt.timedelta(weeks=weeks)
    return {
        "code": code,
        "name": NAMES.get(code, code),
        "days": [{"date": r["date"], "weekday": dt.date.fromisoformat(r["date"]).strftime("%a"),
                  "sell": r["sell"]} for r in week],
        "close": close,
        "close_date": week[-1]["date"],
        "prev_close": prev["sell"] if prev else None,
        "prev_close_date": prev["date"] if prev else None,
        "change": round(close - prev["sell"], 4) if prev else None,
        "change_pct": round((close / prev["sell"] - 1) * 100, 2) if prev else None,
        "high": max(r["sell"] for r in week),
        "low": min(r["sell"] for r in week),
        "history": [{"date": r["date"], "sell": r["sell"]} for r in rows
                    if dt.date.fromisoformat(r["date"]) > chart_from and dt.date.fromisoformat(r["date"]) <= end],
    }


def analyse(raw: dict[str, list[dict]], date: dt.date, currencies: list[str], weeks: int = 2) -> dict:
    start, end = report_week(date)
    out, missing = [], []
    for code in currencies:
        try:
            out.append(analyse_currency(code, raw.get(code, []), date, weeks))
        except ValueError:
            missing.append(code)
    if not out:
        raise ValueError(f"no PTAX closing for {', '.join(currencies)} between {start} and {end}")
    return {"week_start": start.isoformat(), "week_end": end.isoformat(), "weeks": weeks,
            "source": SOURCE, "rate": "selling", "currencies": out, "missing": missing}


def summary(d: dict) -> str:
    parts = []
    for c in d["currencies"]:
        chg = f" ({c['change_pct']:+.2f}% on the week)" if c["change_pct"] is not None else ""
        parts.append(f"{c['code']} R$ {c['close']:.4f}{chg}")
    return "; ".join(parts) + "."


def run(ctx: EditionContext, module_cfg: dict, raw_file: Path | None = None) -> ModuleOutput:
    """`raw_file`: saved closings (fx_raw.json). When it does not exist yet, the API is read
    and the closings are written there, so every printed number stays on record."""
    now = dt.datetime.now(dt.timezone.utc)
    currencies = [c.upper() for c in module_cfg.get("currencies", ["USD"])]
    weeks = int(module_cfg.get("weeks", 2))
    try:
        if raw_file and raw_file.exists():
            raw = json.loads(raw_file.read_text(encoding="utf-8"))
        else:
            raw = fetch_all(currencies, ctx.date, weeks)
            if raw_file:
                raw_file.parent.mkdir(parents=True, exist_ok=True)
                raw_file.write_text(json.dumps(raw, indent=1), encoding="utf-8")
        data = analyse(raw, ctx.date, currencies, weeks)
    except Exception as exc:  # a failing module never stops the edition
        return ModuleOutput(module="fx", generated_at=now, status="error", error=f"{type(exc).__name__}: {exc}")
    cand = Candidate(id="fx", module="fx", kind="fx", title=" & ".join(TITLES.get(c["code"], c["code"]) for c in data["currencies"]), body=Body(short=summary(data)),
                     data=data, relevance=0.6, reason="weekly exchange rates")
    return ModuleOutput(module="fx", generated_at=now, candidates=[cand])
