"""Weight module (script level, no AI): Diego's maingaining control.

Same logic as Diego's own `analyze.py` (and the cleaning of `export.py`):

1. Daily series: one weighing per day (the last one of the day), values
   outside (0, 500] kg dropped, days without a weighing reported as gaps.
2. 7-point moving average of the daily series.
3. Robust trend on the moving average: the last 21 points (at least 10),
   weighted linear regression with time decay (half-life 14 days from the
   last point) and Huber re-weighting (delta 1.0 kg, 20 iterations).
4. Slope uncertainty from the weighted residuals; both slope and uncertainty
   are reported in kg per week.
5. Calorie adjustment, proportional control: no change if the uncertainty is
   larger than the slope itself or if the slope is within target ± range;
   otherwise -KP x (slope - target), limited to ±300 kcal/day and rounded to
   the nearest 50.

Input: `inputs/weight_raw.json` (`{"measurements": [{"date": ..., "kg": ...}]}`,
in time order; written by the Google Health reader) or a CSV with `date` and
`kg` (or `weight`) columns. Every number printed comes from the measurements.
The analysis uses every weighing it is given; the chart shows only the last
`window_weeks` (3).
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import math
from pathlib import Path

from .. import ROOT
from ..context import EditionContext
from ..contract import Body, Candidate, ModuleOutput

DEFAULTS = {
    "target_kg_per_week": 0.15,   # maingaining
    "target_range": 0.05,         # ± around the target counts as on target
    "kp": 1200,                   # kcal/day per kg/week of error
    "max_kcal": 300,
    "round_kcal": 50,
    "huber_delta": 1.0,
    "huber_iters": 20,
    "half_life_days": 14,
    "trend_points": 21,
    "min_points": 10,
    "ma_window": 7,
}


# --- input --------------------------------------------------------------------

def load_measurements(raw_file: Path | None, csv_file: Path | None) -> list[tuple[dt.date, float]]:
    rows: list[tuple[dt.date, float]] = []
    if raw_file and raw_file.exists():
        data = json.loads(raw_file.read_text(encoding="utf-8"))
        for m in data.get("measurements", []):
            rows.append((dt.date.fromisoformat(str(m["date"])[:10]), float(m["kg"])))
    elif csv_file and csv_file.exists():
        with csv_file.open(encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                val = r.get("kg") or r.get("weight")
                try:
                    rows.append((dt.date.fromisoformat(r["date"].strip()[:10]),
                                 float(str(val).replace(",", ".").strip())))
                except (KeyError, TypeError, ValueError):
                    continue
    return rows


def daily_series(rows: list[tuple[dt.date, float]]) -> list[tuple[dt.date, float]]:
    """One value per day, the last one given for that day, rounded to 0.1 kg; invalid values dropped."""
    by_day: dict[dt.date, float] = {}
    for d, kg in rows:
        if 0 < kg <= 500:
            by_day[d] = round(kg, 1)
    return sorted(by_day.items())


def gaps(series: list[tuple[dt.date, float]]) -> list[dict]:
    out = []
    for (a, _), (b, _) in zip(series, series[1:]):
        if (b - a).days > 1:
            out.append({"from": a.isoformat(), "to": b.isoformat(), "missing": (b - a).days - 1})
    return out


# --- analysis (as in analyze.py) --------------------------------------------------

def moving_average(values: list[float], window: int = 7) -> list[float | None]:
    return [None if i < window - 1 else sum(values[i - window + 1:i + 1]) / window for i in range(len(values))]


def weighted_linear_regression(x, y, w):
    sw = sum(w)
    swx = sum(wi * xi for wi, xi in zip(w, x))
    swy = sum(wi * yi for wi, yi in zip(w, y))
    swxy = sum(wi * xi * yi for wi, xi, yi in zip(w, x, y))
    swx2 = sum(wi * xi * xi for wi, xi in zip(w, x))
    den = sw * swx2 - swx ** 2
    if den == 0:
        return None, None
    slope = (sw * swxy - swx * swy) / den
    return slope, (swy - slope * swx) / sw


def slope_uncertainty(x, y, w, slope, intercept) -> float | None:
    n = len(x)
    if n < 3:
        return None
    res = [yi - (slope * xi + intercept) for xi, yi in zip(x, y)]
    sw = sum(w)
    xm = sum(wi * xi for wi, xi in zip(w, x)) / sw
    sigma2 = sum(wi * r * r for wi, r in zip(w, res)) / (n - 2)
    sxx = sum(wi * (xi - xm) ** 2 for wi, xi in zip(w, x))
    if sxx == 0:
        return None
    return math.sqrt(sigma2 / sxx)


def robust_trend(dates: list[dt.date], values: list[float | None], p: dict):
    """Returns (slope/day, std/day, [(date, trend kg)]) or None when there are too few points."""
    pts = [(d, v) for d, v in zip(dates, values) if v is not None]
    if len(pts) < p["min_points"]:
        return None
    pts = pts[-p["trend_points"]:]
    ds = [d for d, _ in pts]
    x = [(d - ds[0]).days for d in ds]
    y = [v for _, v in pts]
    w_time = [0.5 ** ((ds[-1] - d).days / p["half_life_days"]) for d in ds]
    w = list(w_time)
    slope = intercept = None
    for _ in range(p["huber_iters"]):
        slope, intercept = weighted_linear_regression(x, y, w)
        if slope is None:
            return None
        res = [yi - (slope * xi + intercept) for xi, yi in zip(x, y)]
        w = [wt * (1.0 if abs(r) <= p["huber_delta"] else p["huber_delta"] / abs(r)) for wt, r in zip(w_time, res)]
    std = slope_uncertainty(x, y, w, slope, intercept)
    if std is None:
        return None
    return slope, std, [(d, slope * xi + intercept) for d, xi in zip(ds, x)]


def kcal_adjustment(weekly: float | None, weekly_std: float | None, p: dict) -> int:
    if weekly is None or weekly_std is None or weekly_std > abs(weekly):
        return 0
    error = weekly - p["target_kg_per_week"]
    if abs(error) < p["target_range"]:
        error = 0
    adj = max(min(-p["kp"] * error, p["max_kcal"]), -p["max_kcal"])
    return int(round(adj / p["round_kcal"]) * p["round_kcal"])


def status(weekly: float, std: float, p: dict) -> str:
    if std > abs(weekly):
        return "uncertain"
    lo, hi = p["target_kg_per_week"] - p["target_range"], p["target_kg_per_week"] + p["target_range"]
    return "on target" if lo < weekly < hi else "below target" if weekly <= lo else "above target"


def analyse(rows: list[tuple[dt.date, float]], today: dt.date, window_weeks: int, params: dict | None = None) -> dict:
    p = {**DEFAULTS, **(params or {})}
    series = [(d, kg) for d, kg in daily_series(rows) if d <= today]
    if not series:
        raise ValueError("no weighings")
    dates = [d for d, _ in series]
    ma = moving_average([kg for _, kg in series], int(p["ma_window"]))
    fit = robust_trend(dates, ma, p)
    if fit is None:
        raise ValueError(f"too few points for a trend ({len(series)} weighings, need {p['min_points'] + p['ma_window'] - 1})")
    slope, std, trend = fit
    weekly, weekly_std = slope * 7, std * 7
    start = today - dt.timedelta(weeks=window_weeks)
    shown = [(d, kg) for d, kg in series if d > start]
    return {
        "window_weeks": window_weeks,
        "start": start.isoformat(),
        "end": today.isoformat(),
        "points": [{"date": d.isoformat(), "kg": kg} for d, kg in shown],
        "average": [{"date": d.isoformat(), "kg": round(m, 2)} for d, m in zip(dates, ma) if m is not None and d > start],
        "trend": [{"date": d.isoformat(), "kg": round(v, 2)} for d, v in trend if d > start],
        "slope_kg_week": round(weekly, 3),
        "slope_std_kg_week": round(weekly_std, 3),
        "target_kg_week": p["target_kg_per_week"],
        "target_range": p["target_range"],
        "status": status(weekly, weekly_std, p),
        "kcal_adjustment": kcal_adjustment(weekly, weekly_std, p),
        "latest": {"date": series[-1][0].isoformat(), "kg": series[-1][1]},
        "trend_points": len(trend),
        "count": len(shown),
        "gaps": [g for g in gaps(series) if g["to"] > start.isoformat()],
    }


def summary(d: dict) -> str:
    adj = d["kcal_adjustment"]
    return (f"Trend {d['slope_kg_week']:+.2f} ± {d['slope_std_kg_week']:.2f} kg/week "
            f"(target {d['target_kg_week']:+.2f} ± {d['target_range']:.2f}, {d['status']}); "
            + ("keep calories as they are." if adj == 0 else f"adjust {adj:+d} kcal/day."))


def run(ctx: EditionContext, module_cfg: dict, raw_file: Path | None = None) -> ModuleOutput:
    now = dt.datetime.now(dt.timezone.utc)
    try:
        csv_cfg = module_cfg.get("csv")
        rows = load_measurements(raw_file, ROOT / csv_cfg if csv_cfg else None)
        if not rows:
            raise ValueError("no measurements (inputs/weight_raw.json or modules.weight.csv)")
        data = analyse(rows, ctx.date, int(module_cfg.get("window_weeks", 3)), module_cfg.get("control") or {})
    except Exception as exc:
        return ModuleOutput(module="weight", generated_at=now, status="error", error=f"{type(exc).__name__}: {exc}")
    cand = Candidate(id="weight", module="weight", kind="weight", title="Weight",
                     body=Body(short=summary(data)), data=data, relevance=0.6, reason="weekly weight review")
    return ModuleOutput(module="weight", generated_at=now, candidates=[cand])
