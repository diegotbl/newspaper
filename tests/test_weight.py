"""Weight: Diego's analyze.py logic, with the robust regression on the daily weighings."""

import datetime as dt
import random

from nuntius.modules import weight

D0 = dt.date(2026, 9, 1)


def series(rate_per_day, days=60, noise=0.0, seed=1, skip=0.0):
    r = random.Random(seed)
    rows = []
    for i in range(days):
        if r.random() < skip:
            continue
        rows.append((D0 + dt.timedelta(days=i), round(70 + rate_per_day * i + r.gauss(0, noise), 1)))
    return rows


def test_exact_line_gives_exact_slope():
    rows = [(D0 + dt.timedelta(days=i), 70 + 0.04 * i) for i in range(60)]   # +0.28 kg/week, no rounding
    d = weight.analyse(rows, rows[-1][0], 8)
    assert abs(d["slope_kg_week"] - 0.28) < 0.005
    assert d["slope_std_kg_week"] < 0.01
    assert "kcal_adjustment" not in d          # no recommendation, only the phase legend


def phase(rate_per_day, body=70):
    rows = [(D0 + dt.timedelta(days=i), body + rate_per_day * i) for i in range(40)]
    d = weight.analyse(rows, rows[-1][0], 3)
    return d["bands"][d["band"]]["label"], d


def test_phase_bands_in_percent_of_body_weight():
    # body ~71 kg: 1 % = 0.71 kg/week
    assert phase(-0.9 / 7)[0] == "Aggressive cut"      # -0.9 kg/wk ~ -1.3 %
    assert phase(-0.5 / 7)[0] == "Cut"                 # ~ -0.7 %
    assert phase(-0.2 / 7)[0] == "Slow cut"            # ~ -0.3 %
    assert phase(0.0)[0] == "Maintenance"
    assert phase(0.15 / 7)[0] == "Lean gain"           # ~ +0.2 %
    assert phase(0.3 / 7)[0] == "Moderate bulk"        # ~ +0.4 %
    assert phase(0.6 / 7)[0] == "Aggressive bulk"      # ~ +0.8 %


def test_legend_ranges_follow_body_weight():
    _, light = phase(0.0, body=60)
    _, heavy = phase(0.0, body=90)
    lean = [b for b in light["bands"] if b["label"] == "Lean gain"][0]
    assert lean["lo_pct"] == 0.1 and lean["hi_pct"] == 0.35
    assert lean["lo_kg"] == 0.06 and lean["hi_kg"] == 0.21
    assert [b for b in heavy["bands"] if b["label"] == "Lean gain"][0]["hi_kg"] in (0.31, 0.32)   # 0.35 % of 90 kg = 0.315
    assert light["bands"][0]["lo_kg"] is None and light["bands"][-1]["hi_kg"] is None


def test_uncertainty_marks_neighbouring_bands():
    rows = series(0.0, noise=0.8, seed=4)
    d = weight.analyse(rows, rows[-1][0], 8)
    assert d["band_low"] <= d["band"] <= d["band_high"]


def test_outlier_barely_moves_the_trend():
    rows = series(0.02, noise=0.1, seed=2)
    clean = weight.analyse(rows, rows[-1][0], 8)["slope_kg_week"]
    rows[-3] = (rows[-3][0], rows[-3][1] + 6)    # a wrong weighing (heavy clothes, someone else on the scale)
    dirty = weight.analyse(rows, rows[-1][0], 8)["slope_kg_week"]
    plain = weight.analyse(rows, rows[-1][0], 8, {"huber_k": 1e9})["slope_kg_week"]
    assert abs(dirty - clean) < 0.05 < abs(plain - clean)


def test_reported_uncertainty_matches_the_real_spread():
    """With daily noise, the ± printed must be about the real spread of the slope (the old
    regression on overlapping 7-day averages reported about a third of it)."""
    import statistics
    slopes, stds = [], []
    for seed in range(300):
        rows = series(0.25 / 7, days=40, noise=0.5, seed=seed)
        d = weight.analyse(rows, rows[-1][0], 3)
        slopes.append(d["slope_kg_week"])
        stds.append(d["slope_std_kg_week"])
    ratio = statistics.stdev(slopes) / statistics.mean(stds)
    assert 0.75 < ratio < 1.35
    assert abs(statistics.mean(slopes) - 0.25) < 0.03


def test_windows_count_calendar_days_not_points():
    rows = series(0.03, days=60, noise=0.0, seed=3, skip=0.4)   # ~40 % of days without weighing
    d = weight.analyse(rows, rows[-1][0], 3)
    first_trend = dt.date.fromisoformat(d["trend"][0]["date"])
    assert (rows[-1][0] - first_trend).days < 21
    assert d["trend_points"] < 21


def test_last_weighing_of_the_day_wins_and_invalid_values_drop():
    d = dt.date(2026, 12, 1)
    s = weight.daily_series([(d, 70.04), (d, 70.62), (d + dt.timedelta(days=1), 0), (d + dt.timedelta(days=3), 71)])
    assert s == [(d, 70.6), (d + dt.timedelta(days=3), 71.0)]
    assert weight.gaps(s) == [{"from": "2026-12-01", "to": "2026-12-04", "missing": 2}]


def test_too_few_points_is_an_error(ctx, tmp_path):
    raw = tmp_path / "w.json"
    raw.write_text('{"measurements": [{"date": "2026-12-01", "kg": 70}, {"date": "2026-12-02", "kg": 70.2}]}')
    out = weight.run(ctx, {}, raw)
    assert out.status == "error" and "too few" in out.error


def test_csv_with_weight_column(tmp_path):
    f = tmp_path / "peso.csv"
    f.write_text("date,weight\n2026-12-01,70.2\n2026-12-02,x\n2026-12-03,70.5\n")
    assert weight.load_measurements(None, f) == [(dt.date(2026, 12, 1), 70.2), (dt.date(2026, 12, 3), 70.5)]


def test_chart_shows_three_weeks_but_analysis_uses_all():
    rows = [(D0 + dt.timedelta(days=i), 70 + 0.03 * i) for i in range(60)]
    today = rows[-1][0]
    d = weight.analyse(rows, today, 3)
    assert d["start"] == (today - dt.timedelta(weeks=3)).isoformat()
    assert len(d["points"]) == 21 and d["points"][0]["date"] > d["start"]
    assert len(d["average"]) == 21          # the 7-day average exists from the first day shown
    assert d["trend_points"] == 21 and d["trend_days"] == 21 and abs(d["slope_kg_week"] - 0.21) < 0.01   # daily values are rounded to 0.1 kg


def test_google_health_real_response_shape(cfg):
    """Shape of a real list response (identifiers removed)."""
    from nuntius.sources import google_health as gh
    points = [
        {"name": "users/x/dataTypes/weight/dataPoints/1",
         "dataSource": {"recordingMethod": "MANUAL", "platform": "FITBIT"},
         "weight": {"sampleTime": {"physicalTime": "2026-12-07T08:39:40.077Z", "utcOffset": "-10800s",
                                   "civilTime": {"date": {"year": 2026, "month": 12, "day": 7},
                                                 "time": {"hours": 5, "minutes": 39}}},
                    "weightGrams": 66000}},
        {"name": "users/x/dataTypes/weight/dataPoints/2",
         "dataSource": {"recordingMethod": "MANUAL", "platform": "HEALTH_CONNECT",
                        "application": {"packageName": "com.google.android.apps.fitness"}},
         "weight": {"sampleTime": {"physicalTime": "2026-12-06T09:23:00Z", "utcOffset": "-10800s"},
                    "weightGrams": 65900}},
        {"name": "users/x/dataTypes/weight/dataPoints/3",   # late-night weighing, UTC is already tomorrow
         "weight": {"sampleTime": {"physicalTime": "2026-12-07T01:30:00Z"}, "weightGrams": 65500}},
    ]
    assert gh.parse_points(points, cfg.schedule.tz) == [
        {"date": "2026-12-06", "kg": 65.9}, {"date": "2026-12-06", "kg": 65.5}, {"date": "2026-12-07", "kg": 66.0}]
