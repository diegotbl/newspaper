"""Weight: Diego's maingaining control (same numbers as his analyze.py)."""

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
    # error 0.13: -1200 x 0.13 = -156 -> rounded to -150
    assert d["kcal_adjustment"] == -150 and d["status"] == "above target"


def test_on_target_needs_no_change():
    rows = series(0.15 / 7, noise=0)
    d = weight.analyse(rows, rows[-1][0], 8)
    assert d["status"] == "on target" and d["kcal_adjustment"] == 0


def test_losing_weight_asks_for_more_calories_capped():
    rows = series(-0.05, noise=0)          # -0.35 kg/week: error -0.5 -> +600, capped at +300
    d = weight.analyse(rows, rows[-1][0], 8)
    assert d["status"] == "below target" and d["kcal_adjustment"] == 300


def test_noisy_flat_series_is_uncertain():
    rows = series(0.0, noise=0.8, seed=4)
    d = weight.analyse(rows, rows[-1][0], 8)
    if d["slope_std_kg_week"] > abs(d["slope_kg_week"]):
        assert d["status"] == "uncertain" and d["kcal_adjustment"] == 0


def test_outlier_barely_moves_the_trend():
    rows = series(0.02, noise=0.1, seed=2)
    clean = weight.analyse(rows, rows[-1][0], 8)["slope_kg_week"]
    rows[-3] = (rows[-3][0], rows[-3][1] + 25)   # a wrong weighing (someone else on the scale)
    dirty = weight.analyse(rows, rows[-1][0], 8)["slope_kg_week"]
    plain = weight.analyse(rows, rows[-1][0], 8, {"huber_delta": 1e9})["slope_kg_week"]
    assert abs(dirty - clean) < abs(plain - clean)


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
    assert d["trend_points"] == 21 and abs(d["slope_kg_week"] - 0.21) < 0.01   # daily values are rounded to 0.1 kg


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
