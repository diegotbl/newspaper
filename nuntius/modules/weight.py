"""Weight module (script level, no AI).

The reader weighs himself most mornings. The Claude session copies the
measurements from the source (a Google Sheet through the Sheets connector;
see prompts/daily-edition.md) into `inputs/weight_raw.json`:

    {"measurements": [{"date": "2026-12-01", "kg": 70.4}, ...]}

A CSV file with `date,kg` columns works too (`modules.weight.csv`).

The module computes, over the last `window_weeks`:
- the daily series (several weighings on one day are averaged),
- a 7-day moving average,
- a least-squares trend line and its slope in kg per week,
- the weekly change (this week's average against last week's),
and compares the slope with the goal (`goal.rate_kg_per_week`, `goal.target_kg`).
It prints only numbers taken from the measurements.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
from pathlib import Path

from .. import ROOT
from ..context import EditionContext
from ..contract import Body, Candidate, ModuleOutput


def load_measurements(raw_file: Path | None, csv_file: Path | None) -> list[tuple[dt.date, float]]:
    rows: list[tuple[dt.date, float]] = []
    if raw_file and raw_file.exists():
        data = json.loads(raw_file.read_text(encoding="utf-8"))
        for m in data.get("measurements", []):
            rows.append((dt.date.fromisoformat(str(m["date"])[:10]), float(m["kg"])))
    elif csv_file and csv_file.exists():
        with csv_file.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                if r.get("date") and r.get("kg"):
                    rows.append((dt.date.fromisoformat(r["date"].strip()[:10]),
                                 float(r["kg"].replace(",", ".").strip())))
    return rows


def daily_series(rows: list[tuple[dt.date, float]]) -> list[tuple[dt.date, float]]:
    by_day: dict[dt.date, list[float]] = {}
    for d, kg in rows:
        by_day.setdefault(d, []).append(kg)
    return sorted((d, sum(v) / len(v)) for d, v in by_day.items())


def moving_average(series: list[tuple[dt.date, float]], days: int = 7) -> list[tuple[dt.date, float]]:
    out = []
    for d, _ in series:
        win = [kg for e, kg in series if d - dt.timedelta(days=days - 1) <= e <= d]
        out.append((d, sum(win) / len(win)))
    return out


def linear_trend(series: list[tuple[dt.date, float]]) -> tuple[float, float] | None:
    """Least squares kg = a + b * day. Returns (a, b) with day counted from the first point."""
    if len(series) < 2:
        return None
    x0 = series[0][0]
    xs = [(d - x0).days for d, _ in series]
    ys = [kg for _, kg in series]
    n = len(xs)
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def week_avg(series: list[tuple[dt.date, float]], end: dt.date) -> float | None:
    vals = [kg for d, kg in series if end - dt.timedelta(days=6) <= d <= end]
    return sum(vals) / len(vals) if vals else None


def analyse(rows: list[tuple[dt.date, float]], today: dt.date, window_weeks: int, goal: dict) -> dict:
    start = today - dt.timedelta(weeks=window_weeks)
    series = [(d, kg) for d, kg in daily_series(rows) if start < d <= today]
    if len(series) < 3:
        raise ValueError(f"only {len(series)} weighings in the last {window_weeks} weeks")
    trend = linear_trend(series)
    a, b = trend if trend else (series[0][1], 0.0)
    x0 = series[0][0]
    slope_week = b * 7
    this_week = week_avg(series, today)
    last_week = week_avg(series, today - dt.timedelta(days=7))
    rate = goal.get("rate_kg_per_week")
    target = goal.get("target_kg")
    verdict = None
    if rate is not None:
        tol = max(abs(rate) * 0.5, 0.1)
        verdict = ("on track" if abs(slope_week - rate) <= tol
                   else "below goal" if slope_week < rate else "above goal")
    flat = float(goal.get("flat_kg_per_week", 0.1))
    direction = "gaining" if slope_week > flat else "losing" if slope_week < -flat else "flat"
    latest = series[-1]
    weeks_to_target = None
    if target is not None and slope_week and (target - latest[1]) / slope_week > 0:
        weeks_to_target = round((target - latest[1]) / slope_week)
    r1 = lambda v: None if v is None else round(v, 1)  # noqa: E731
    return {
        "window_weeks": window_weeks,
        "start": start.isoformat(),
        "end": today.isoformat(),
        "points": [{"date": d.isoformat(), "kg": round(kg, 2)} for d, kg in series],
        "average": [{"date": d.isoformat(), "kg": round(kg, 2)} for d, kg in moving_average(series)],
        "trend": [{"date": x0.isoformat(), "kg": round(a, 2)},
                  {"date": latest[0].isoformat(), "kg": round(a + b * (latest[0] - x0).days, 2)}],
        "slope_kg_week": round(slope_week, 2),
        "latest": {"date": latest[0].isoformat(), "kg": r1(latest[1])},
        "this_week": r1(this_week),
        "last_week": r1(last_week),
        "week_change": r1(this_week - last_week) if this_week is not None and last_week is not None else None,
        "goal_rate": rate,
        "goal_target": target,
        "verdict": verdict,
        "direction": direction,      # gaining | flat | losing (|slope| <= flat_kg_per_week is flat)
        "weeks_to_target": weeks_to_target,
        "count": len(series),
    }


def summary(d: dict) -> str:
    s = f"{d['direction'].capitalize()}: trend {d['slope_kg_week']:+.2f} kg/week over {d['window_weeks']} weeks"
    if d["goal_rate"] is not None:
        s += f" (goal {d['goal_rate']:+.2f}, {d['verdict']})"
    return s + f"; latest {d['latest']['kg']} kg."


def run(ctx: EditionContext, module_cfg: dict, raw_file: Path | None = None) -> ModuleOutput:
    now = dt.datetime.now(dt.timezone.utc)
    try:
        csv_cfg = module_cfg.get("csv")
        rows = load_measurements(raw_file, ROOT / csv_cfg if csv_cfg else None)
        if not rows:
            raise ValueError("no measurements (inputs/weight_raw.json or modules.weight.csv)")
        data = analyse(rows, ctx.date, int(module_cfg.get("window_weeks", 8)), module_cfg.get("goal") or {})
    except Exception as exc:
        return ModuleOutput(module="weight", generated_at=now, status="error", error=f"{type(exc).__name__}: {exc}")
    cand = Candidate(id="weight", module="weight", kind="weight", title="Weight",
                     body=Body(short=summary(data)), data=data, relevance=0.6, reason="weekly weight review")
    return ModuleOutput(module="weight", generated_at=now, candidates=[cand])
