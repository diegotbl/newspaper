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
5. Phase legend: the slope is placed in one of a few bands (aggressive cut ...
   aggressive bulk) defined in % of body weight per week and converted to
   kg/week with the current 7-day average. No calorie recommendation: the
   reader decides.

Bands (``BANDS``), % of body weight per week. Sources: Helms, Aragon &
Fitschen 2014 (losses of ~0.5-1 %/week keep muscle when cutting) and the
MacroFactor bulking guide (lean bulk ~0.1-0.2 %/week, moderate ~0.3-0.5,
aggressive ~0.6+ for intermediate lifters).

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
import statistics
from pathlib import Path

from .. import ROOT
from ..context import EditionContext
from ..contract import Body, Candidate, ModuleOutput

# (label, lower bound in % body weight per week); each band runs up to the next bound.
BANDS: list[tuple[str, float]] = [
    ("Aggressive cut", float("-inf")),
    ("Cut", -1.0),
    ("Slow cut", -0.5),
    ("Maintenance", -0.1),
    ("Lean gain", 0.1),
    ("Moderate bulk", 0.35),
    ("Aggressive bulk", 0.6),
]

DEFAULTS = {
    "huber_k": 1.345,          # Huber cutoff in robust standard deviations (1.4826 x MAD of the residuals)
    "min_scale_kg": 0.1,       # floor for that scale, so a near-perfect series does not flag every point
    "huber_iters": 20,
    "half_life_days": 14,      # time decay of the regression weights
    "trend_days": 21,          # the trend uses the daily weighings of the last 21 calendar days
    "min_points": 10,          # ... and needs at least this many of them
    "ma_days": 7,              # 7-day average, for the chart and the body weight only
    "ma_min_points": 4,        # an average needs at least 4 weighings in its 7 days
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


# --- analysis ------------------------------------------------------------------------
# Based on Diego's analyze.py, with one change: the robust regression runs on the daily
# weighings, not on the 7-day average. Overlapping averages are strongly correlated, which
# made the reported slope uncertainty about 3x too small and smeared outliers over 7 days
# before Huber could see them. The 7-day average is still drawn and gives the body weight.

def moving_average(series: list[tuple[dt.date, float]], days: int = 7, min_points: int = 4) -> list[float | None]:
    """Mean of the weighings in the `days` calendar days ending on each date (None while the window
    reaches before the first weighing or holds fewer than `min_points` of them)."""
    if not series:
        return []
    first = series[0][0]
    out: list[float | None] = []
    for d, _ in series:
        if (d - first).days < days - 1:
            out.append(None)
            continue
        vals = [kg for e, kg in series if d - dt.timedelta(days=days) < e <= d]
        out.append(sum(vals) / len(vals) if len(vals) >= min_points else None)
    return out


def robust_scale(res: list[float], floor: float) -> float:
    """1.4826 x median absolute deviation: a standard deviation that ignores outliers."""
    med = statistics.median(res)
    return max(1.4826 * statistics.median(abs(r - med) for r in res), floor)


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


def robust_trend(series: list[tuple[dt.date, float]], p: dict):
    """Huber regression on the daily weighings of the last `trend_days` calendar days, recent days
    weighing more. Returns (slope/day, std/day, [(date, trend kg)]) or None with too few points."""
    end = series[-1][0]
    pts = [(d, kg) for d, kg in series if (end - d).days < p["trend_days"]]
    if len(pts) < p["min_points"]:
        return None
    ds = [d for d, _ in pts]
    x = [(d - ds[0]).days for d in ds]
    y = [kg for _, kg in pts]
    w_time = [0.5 ** ((end - d).days / p["half_life_days"]) for d in ds]
    w = list(w_time)
    slope = intercept = None
    for _ in range(p["huber_iters"]):
        slope, intercept = weighted_linear_regression(x, y, w)
        if slope is None:
            return None
        res = [yi - (slope * xi + intercept) for xi, yi in zip(x, y)]
        c = p["huber_k"] * robust_scale(res, p["min_scale_kg"])
        w = [wt * (1.0 if abs(r) <= c else c / abs(r)) for wt, r in zip(w_time, res)]
    std = slope_uncertainty(x, y, w, slope, intercept)
    if std is None:
        return None
    return slope, std, [(d, slope * xi + intercept) for d, xi in zip(ds, x)]


def bands(body_kg: float, defs: list[tuple[str, float]] = BANDS) -> list[dict]:
    """The legend: each band with its range in %/week and in kg/week for this body weight."""
    out = []
    for i, (label, lo) in enumerate(defs):
        hi = defs[i + 1][1] if i + 1 < len(defs) else float("inf")
        out.append({"label": label,
                    "lo_pct": None if lo == float("-inf") else lo, "hi_pct": None if hi == float("inf") else hi,
                    "lo_kg": None if lo == float("-inf") else round(lo / 100 * body_kg, 2),
                    "hi_kg": None if hi == float("inf") else round(hi / 100 * body_kg, 2)})
    return out


def band_of(weekly: float, legend: list[dict]) -> int:
    for i, b in enumerate(legend):
        if (b["lo_kg"] is None or weekly >= b["lo_kg"]) and (b["hi_kg"] is None or weekly < b["hi_kg"]):
            return i
    return len(legend) - 1


def analyse(rows: list[tuple[dt.date, float]], today: dt.date, window_weeks: int, params: dict | None = None) -> dict:
    p = {**DEFAULTS, **(params or {})}
    series = [(d, kg) for d, kg in daily_series(rows) if d <= today]
    if not series:
        raise ValueError("no weighings")
    dates = [d for d, _ in series]
    ma = moving_average(series, int(p["ma_days"]), int(p["ma_min_points"]))
    fit = robust_trend(series, p)
    if fit is None:
        raise ValueError(f"too few points for a trend (need {p['min_points']} weighings "
                         f"in the last {p['trend_days']} days)")
    slope, std, trend = fit
    weekly, weekly_std = slope * 7, std * 7
    # body weight: the current 7-day average, or the trend's last value while there is none yet
    body = next((m for m in reversed(ma) if m is not None), trend[-1][1])
    legend = bands(body)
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
        "slope_pct_week": round(weekly / body * 100, 2),
        "body_kg": round(body, 1),
        "bands": legend,
        "band": band_of(weekly, legend),
        # the uncertainty interval reaches into a neighbouring band
        "band_low": band_of(weekly - weekly_std, legend),
        "band_high": band_of(weekly + weekly_std, legend),
        "latest": {"date": series[-1][0].isoformat(), "kg": series[-1][1]},
        "trend_days": int(p["trend_days"]),
        "trend_points": len(trend),
        "count": len(shown),
        "gaps": [g for g in gaps(series) if g["to"] > start.isoformat()],
    }


def summary(d: dict) -> str:
    return (f"Trend {d['slope_kg_week']:+.2f} ± {d['slope_std_kg_week']:.2f} kg/week "
            f"({d['slope_pct_week']:+.2f}% of body weight): {d['bands'][d['band']]['label'].lower()}.")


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
