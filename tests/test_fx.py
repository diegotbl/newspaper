"""Exchange rates: PTAX dollar (the module also takes other currencies), printed on Mondays."""

import datetime as dt
import json
import shutil

from .conftest import FIX
from nuntius.context import build_context
from nuntius.edition import build, plan_item_ids
from nuntius.editor import module_due
from nuntius.modules import fx

MON = dt.date(2026, 12, 7)


def raw():
    return json.loads((FIX / "fx_raw_sample.json").read_text())


def test_report_week_is_the_last_complete_week():
    assert fx.report_week(MON) == (dt.date(2026, 11, 30), dt.date(2026, 12, 6))
    assert fx.report_week(dt.date(2026, 12, 9)) == (dt.date(2026, 11, 30), dt.date(2026, 12, 6))


def test_parse_ptax_keeps_the_closing_bulletin():
    data = {"value": [
        {"cotacaoCompra": 5.30, "cotacaoVenda": 5.31, "dataHoraCotacao": "2026-12-04 10:09:12.1", "tipoBoletim": "Abertura"},
        {"cotacaoCompra": 5.32, "cotacaoVenda": 5.3206, "dataHoraCotacao": "2026-12-04 13:08:30.5", "tipoBoletim": "Fechamento"},
        {"cotacaoCompra": 5.28, "cotacaoVenda": 5.2806, "dataHoraCotacao": "2026-12-03 13:05:00.0", "tipoBoletim": "Fechamento"},
    ]}
    assert fx.parse_ptax(data) == [{"date": "2026-12-03", "buy": 5.28, "sell": 5.2806},
                                   {"date": "2026-12-04", "buy": 5.32, "sell": 5.3206}]


def test_weekly_change_against_previous_closing():
    r = raw()
    d = fx.analyse(r, MON, ["USD", "EUR"], 4)
    usd = d["currencies"][0]
    week = [x for x in r["USD"] if "2026-11-30" <= x["date"] <= "2026-12-06"]
    prev = [x for x in r["USD"] if x["date"] < "2026-11-30"][-1]
    assert [x["date"] for x in usd["days"]] == [x["date"] for x in week]
    assert usd["close"] == week[-1]["sell"] and usd["prev_close"] == prev["sell"]
    assert abs(usd["change_pct"] - (week[-1]["sell"] / prev["sell"] - 1) * 100) < 0.006
    assert usd["high"] == max(x["sell"] for x in week)
    assert all(x["date"] > "2026-11-08" for x in usd["history"])   # four weeks
    assert usd["history"][-1]["date"] == "2026-12-04"


def test_chart_shows_two_weeks_by_default():
    d = fx.analyse(raw(), MON, ["USD"])
    assert d["weeks"] == 2
    assert [h["date"] for h in d["currencies"][0]["history"]][0] == "2026-11-23"


def test_missing_currency_does_not_drop_the_other():
    r = raw()
    r["EUR"] = []
    d = fx.analyse(r, MON, ["USD", "EUR"])
    assert [c["code"] for c in d["currencies"]] == ["USD"] and d["missing"] == ["EUR"]


def test_run_without_network_is_an_error(ctx, monkeypatch):
    def boom(*a, **k):
        raise ConnectionError("blocked")
    monkeypatch.setattr(fx.requests, "get", boom)
    out = fx.run(ctx, {}, None)
    assert out.status == "error" and "blocked" in out.error


def test_prints_on_mondays_only(cfg, tmp_repo):
    days = [dt.date(2026, 12, 6) + dt.timedelta(days=i) for i in range(7)]
    assert [d.strftime("%a") for d in days if module_due(cfg, "fx", d, history=[])] == ["Mon"]


def test_monday_edition_has_fx(cfg, tmp_repo):
    from .test_edition import prepare
    mon = build_context(cfg, MON)
    prepare(mon, cfg)
    shutil.copy(FIX / "fx_raw_sample.json", mon.inputs / "fx_raw.json")
    fx.run(mon, cfg.module("fx"), mon.inputs / "fx_raw.json").write(mon.inputs / "fx.json")
    rec = build(cfg, mon)
    assert "fx" in rec["modules"] and "fx" in plan_item_ids(rec["plan"])
    assert rec["pages"] <= 3
    tue = build_context(cfg, MON + dt.timedelta(days=1))
    prepare(tue, cfg)
    shutil.copy(mon.inputs / "fx.json", tue.inputs / "fx.json")
    assert "fx" not in build(cfg, tue)["modules"]


def test_dollar_only_by_default(cfg, tmp_repo):
    mon = build_context(cfg, MON)
    out = fx.run(mon, cfg.module("fx"), FIX / "fx_raw_sample.json")
    c = out.candidates[0]
    assert [x["code"] for x in c.data["currencies"]] == ["USD"] and c.title == "Dollar"
