import datetime as dt
import json

import pytest
import requests

from nuntius.context import build_context
from nuntius.contract import ModuleOutput
from nuntius.modules import agenda, quote, weather
from nuntius.sources import met_norway

from .conftest import FIX


def test_context_numbers_and_window(ctx):
    assert ctx.number == 1
    assert ctx.window_start.isoformat() == "2026-12-06T05:30:00-03:00"
    assert ctx.hourly_until.isoformat() == "2026-12-07T10:00:00-03:00"
    assert ctx.date_long == "Sunday, Dec 6, 2026"   # the month is always abbreviated


def test_pause(cfg):
    from nuntius.config import Pause
    cfg.generation.pauses = [Pause.model_validate({"from": "2026-12-24", "to": "2026-12-26", "reason": "Christmas"})]
    assert cfg.pause_for(dt.date(2026, 12, 25)) == "Christmas"
    assert cfg.pause_for(dt.date(2026, 12, 27)) is None
    cfg.generation.active = False
    assert cfg.pause_for(dt.date(2026, 12, 27))


def test_weather_window(ctx, weather_raw):
    data = weather.parse(weather_raw, ctx)
    assert data["hourly"][0]["time"] == "05:00"
    assert data["hourly"][-1] == {**data["hourly"][-1], "time": "10:00", "date": "2026-12-07"}
    assert len(data["hourly"]) == 25  # 05-23 today, 05-10 tomorrow (no small hours)
    assert [h["time"] for h in data["hourly"] if h["date"] == "2026-12-07"][0] == "05:00"
    assert len(data["daily"]) == 7 and data["daily"][0]["date"] == "2026-12-06"


def test_weather_ear_two_lines():
    data = {"daily": [{"condition": "Thunderstorm", "tmin": 18, "tmax": 28}]}
    assert weather.ear_lines(data) == ["Thunderstorm", "18°–28°"]
    assert weather.ear_lines({"daily": []}) == ["—"]


def test_weather_failure_does_not_raise(ctx, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    out = weather.run(ctx, {}, bad)
    assert out.status == "error" and "KeyError" in out.error


def met_raw(ctx, hours=60):
    """A Locationforecast response: hourly for `hours`, then 6-hour steps (times in UTC)."""
    start = dt.datetime(2026, 12, 6, 6, tzinfo=dt.timezone.utc)   # 03:00 in São Paulo
    series = []
    for i in [*range(hours), *range(hours, 220, 6)]:
        when = start + dt.timedelta(hours=i)
        data = {"instant": {"details": {"air_temperature": 20 + when.hour / 4}},
                "next_6_hours": {"summary": {"symbol_code": "rain"},
                                 "details": {"precipitation_amount": 6.0, "air_temperature_max": 31.0,
                                             "air_temperature_min": 15.0}}}
        if i < hours:
            symbol = "heavyrainshowersandthunder_day" if i == 14 else "fair_night" if i < 3 else "partlycloudy_day"
            data["next_1_hours"] = {"summary": {"symbol_code": symbol},
                                    "details": {"precipitation_amount": 4.2 if i == 14 else 0.0}}
        series.append({"time": when.strftime("%Y-%m-%dT%H:%M:%SZ"), "data": data})
    return {"type": "Feature", "properties": {"timeseries": series}}


def test_met_norway_window_and_days(ctx):
    data = met_norway.parse(met_raw(ctx), ctx)
    assert [data["hourly"][0]["time"], data["hourly"][-1]["time"]] == ["05:00", "10:00"]   # local time, not UTC
    assert len(data["hourly"]) == 25
    assert (data["hourly"][0]["icon"], data["hourly"][0]["condition"]) == ("moon", "Clear")
    storm = next(h for h in data["hourly"] if h["time"] == "17:00")
    assert storm["condition"] == "Thunderstorm" and storm["precip_mm"] == 4.2 and storm["precip"] is None
    today, later = data["daily"][0], data["daily"][4]
    assert len(data["daily"]) == 7 and today["date"] == "2026-12-06"
    assert today["condition"] == "Thunderstorm" and today["precip_mm"] == 4.2   # 6-hour totals not added on top
    assert (later["tmin"], later["tmax"], later["precip_mm"]) == (15, 31, 24.0)


def test_met_norway_morning_fog_does_not_name_a_dry_day(ctx):
    raw = met_raw(ctx)
    for i, entry in enumerate(raw["properties"]["timeseries"][:20]):
        entry["data"]["next_1_hours"]["summary"]["symbol_code"] = "fog" if i < 5 else "fair_day"
    data = met_norway.parse(raw, ctx)
    assert data["hourly"][0]["condition"] == "Fog" and data["daily"][0]["condition"] == "Mostly clear"


def test_met_norway_must_cover_the_edition_day(ctx):
    raw = met_raw(ctx)
    raw["properties"]["timeseries"] = raw["properties"]["timeseries"][30:]
    with pytest.raises(ValueError):
        met_norway.parse(raw, ctx)


def test_weather_falls_back_when_open_meteo_refuses(ctx, cfg, monkeypatch):
    def refuse(ctx):
        raise requests.HTTPError("429 Client Error: Too Many Requests")
    monkeypatch.setattr(weather, "fetch", refuse)
    monkeypatch.setattr(met_norway, "fetch", met_raw)
    out = weather.run(ctx, cfg.module("weather"))
    assert out.status == "ok" and out.candidates[0].sources[0].name == "MET Norway"
    assert "429" in out.candidates[0].reason

    monkeypatch.setattr(met_norway, "fetch", refuse)
    out = weather.run(ctx, cfg.module("weather"))
    assert out.status == "error" and "open-meteo" in out.error and "met-norway" in out.error


def test_weather_does_not_ask_the_second_service_when_the_first_answers(ctx, cfg, weather_raw, monkeypatch):
    monkeypatch.setattr(weather, "fetch", lambda ctx: weather_raw)
    monkeypatch.setattr(met_norway, "fetch", lambda ctx: pytest.fail("not needed"))
    out = weather.run(ctx, cfg.module("weather"))
    assert out.candidates[0].sources[0].name == "Open-Meteo" and "credit" not in out.candidates[0].data


def test_agenda_build(ctx):
    raw = {
        "events": [
            {"calendar": "x", "role": "events", "title": "☀️", "start": "2026-12-06T06:25:00-03:00",
             "end": "2026-12-06T07:00:00-03:00"},
            {"calendar": "x", "role": "events", "title": "Too early", "start": "2026-12-06T04:00:00-03:00"},
            {"calendar": "x", "role": "events", "title": "Recipe", "start": "2026-12-06T09:00:00-03:00",
             "note": "1. a\n2. b\n3. c"},
            {"calendar": "x", "role": "events", "title": "Mass", "start": "2026-12-07T07:00:00-03:00"},
            {"calendar": "l", "role": "liturgical", "title": "Segundo Domingo do Advento", "start": "2026-12-06",
             "title_en": "Second Sunday of Advent", "all_day": True},
            {"calendar": "i", "role": "intentions", "title": "Cooperadores", "start": "2026-12-06", "all_day": True},
        ],
    }
    data, md = agenda.build(raw, ctx, routine=[])
    assert [e["title"] for e in data["today"]] == ["☀️", "Recipe"]   # titles print as written, emoji included
    assert data["today"][1]["note"] is None  # multi-line descriptions are not notes
    assert data["tomorrow"] == []  # tomorrow only lists what needs preparation
    assert data["intentions"] == ["Cooperadores"]
    assert md.liturgical_day == "Second Sunday of Advent"


def test_quote_pick_is_deterministic_and_skips_used(ctx):
    cfg = {"books": ["testbook"], "avoid_repeat_days": 365, "order": "random"}
    a = quote.run(ctx, cfg, base=FIX / "quotes")
    b = quote.run(ctx, cfg, base=FIX / "quotes")
    assert a.candidates[0].id == b.candidates[0].id
    from nuntius import state
    n = a.candidates[0].data["number"]
    state.record_quote(ctx.date - dt.timedelta(days=1), "testbook", n)
    c = quote.run(ctx, cfg, base=FIX / "quotes")
    assert c.candidates[0].data["number"] != n


def test_quote_sequential_advances_only_after_printing(ctx):
    from nuntius import state
    cfg = {"books": ["testbook"]}
    first = quote.run(ctx, cfg, base=FIX / "quotes").candidates[0].data["number"]
    numbers = sorted(p["number"] for p in quote.load_book("testbook", FIX / "quotes")["points"])
    assert first == numbers[0]
    # not printed yesterday (no record): same point again today
    assert quote.run(ctx, cfg, base=FIX / "quotes").candidates[0].data["number"] == first
    state.record_quote(ctx.date - dt.timedelta(days=1), "testbook", first)
    assert quote.run(ctx, cfg, base=FIX / "quotes").candidates[0].data["number"] == numbers[1]
    # a rebuild of today's edition ignores today's own record
    state.record_quote(ctx.date, "testbook", numbers[1])
    assert quote.run(ctx, cfg, base=FIX / "quotes").candidates[0].data["number"] == numbers[1]
    # after the last point, start over
    state.record_quote(ctx.date - dt.timedelta(days=1), "testbook", numbers[-1])
    state.record_quote(ctx.date - dt.timedelta(days=2), "testbook", first)
    assert quote.run(ctx, cfg, base=FIX / "quotes").candidates[0].data["number"] == numbers[0]


def test_quote_without_books_is_skipped(ctx, tmp_path):
    out = quote.run(ctx, {"books": ["missing"]}, base=tmp_path)
    assert out.status == "skipped"


def test_contract_roundtrip(tmp_path):
    out = ModuleOutput.model_validate(json.loads((FIX / "news_sample.json").read_text()))
    path = tmp_path / "n.json"
    out.write(path)
    assert ModuleOutput.read(path).candidates[0].id == out.candidates[0].id


def test_agenda_hides_routine_and_keeps_prep(ctx):
    raw = {"events": [
        {"calendar": "x", "role": "events", "title": "Hiro", "start": "2026-12-06T09:20:00-03:00"},
        {"calendar": "x", "role": "events", "title": "Preceptoria: Pietro ~ Diego", "start": "2026-12-06T10:00:00-03:00"},
        {"calendar": "x", "role": "events", "title": "Jantar", "start": "2026-12-06T19:00:00-03:00", "routine": False},
        {"calendar": "x", "role": "events", "title": "Casa -> centro", "start": "2026-12-07T17:40:00-03:00",
         "prep": "Leave by 17:40"},
        {"calendar": "x", "role": "events", "title": "Trabalho", "start": "2026-12-07T09:45:00-03:00"},
    ]}
    data, _ = agenda.build(raw, ctx)
    assert [e["title"] for e in data["today"]] == ["Preceptoria: Pietro ~ Diego", "Jantar"]
    assert data["hidden_routine"] == 1
    assert [e["title"] for e in data["tomorrow"]] == ["Casa -> centro"]


def test_routine_file_matches_whole_titles():
    pats = agenda.load_routine()
    assert agenda.is_routine({"title": "Oração + Missa"}, pats)
    assert agenda.is_routine({"title": "Hiro"}, pats)
    assert not agenda.is_routine({"title": "Preceptoria: Rafael ~ Diego"}, pats)
    assert not agenda.is_routine({"title": "Casa -> centro"}, pats)
    assert not agenda.is_routine({"title": "[TIF] Cocada"}, pats)


def test_multi_day_all_day_event_counts_today(ctx):
    raw = {"events": [{"calendar": "o", "role": "liturgical", "title": "Novena à Imaculada",
                       "start": "2026-11-30", "end": "2026-12-09", "all_day": True}]}
    data, md = agenda.build(raw, ctx, routine=[])
    assert md.liturgical_day == "Second Sunday of Advent"     # computed: the calendar has no Sunday entry
    assert data["observances"] == ["Novena à Imaculada"]


def test_masthead_follows_liturgical_precedence(ctx):
    def ev(title, en=None):
        return {"calendar": "l", "role": "liturgical", "title": title, "title_en": en,
                "start": ctx.date.isoformat(), "all_day": True}
    # the session's own metadata no longer decides the masthead
    raw = {"metadata": {"liturgical_day": "Something else"},
           "events": [ev("Segundo Domingo do Advento", "Second Sunday of Advent"),
                      ev("[m] S. Nicolau (omitida)", "Saint Nicholas"),
                      ev("Novena à Imaculada", "Novena to the Immaculate Conception")]}
    data, md = agenda.build(raw, ctx, routine=[])
    assert md.liturgical_day == "Second Sunday of Advent"
    assert data["observances"] == ["Novena to the Immaculate Conception"]   # the omitted memorial is gone


def test_today_summary_replaces_the_event_list(ctx):
    raw = {"today_summary": "  Presentation at the school tonight; leave at 17:00 with the cooler.  ", "events": []}
    data, _ = agenda.build(raw, ctx, routine=[])
    assert data["summary"] == "Presentation at the school tonight; leave at 17:00 with the cooler."
    assert agenda.build({"events": []}, ctx, routine=[])[0]["summary"] is None
    raw = {"today_summary": {"headline": "Presentation at the school tonight",
                             "steps": [{"time": "17:00", "text": " Pack the cooler and leave "},
                                       {"text": "Buy ice"}, {"time": "19:00", "text": ""}]}, "events": []}
    data, _ = agenda.build(raw, ctx, routine=[])
    assert data["plan"] == {"headline": "Presentation at the school tonight",
                            "steps": [{"time": "17:00", "text": "Pack the cooler and leave"},
                                      {"time": None, "text": "Buy ice"}]}


def test_prep_rules_flag_tomorrow_events(ctx, cfg):
    tomorrow = (ctx.date + dt.timedelta(days=1)).isoformat()
    raw = {"events": [{"calendar": "c", "role": "events", "title": "Preceptoria: Pietro ~ Diego",
                       "start": tomorrow + "T14:00:00-03:00"},
                      {"calendar": "c", "role": "events", "title": "cfi João", "start": tomorrow + "T16:00:00-03:00"},
                      {"calendar": "c", "role": "events", "title": "Reunião", "start": tomorrow + "T15:00:00-03:00"}]}
    data, _ = agenda.build(raw, ctx, routine=[], prep_rules=cfg.module("agenda")["prep_rules"])
    assert [(i["title"], i["prep"]) for i in data["tomorrow"]] == [
        ("Preceptoria: Pietro ~ Diego", "Prepare the preceptoria agenda"),
        ("cfi João", "Prepare the agenda for the confidência")]


def test_prep_rule_skips_the_monday_circulo(cfg, tmp_repo):
    rules = cfg.module("agenda")["prep_rules"]
    for today, tomorrow, expected in [
        (dt.date(2026, 12, 11), "2026-12-12", ["Prepare the circle for the sr boys"]),  # Saturday: he gives it
        (dt.date(2026, 12, 13), "2026-12-14", []),                                       # Monday: he attends it
    ]:
        raw = {"events": [{"calendar": "c", "role": "events", "title": "Círculo", "start": tomorrow + "T15:30:00-03:00"},
                          {"calendar": "c", "role": "events", "title": "Preparar círculo",
                           "start": tomorrow + "T09:45:00-03:00"}]}
        data, _ = agenda.build(raw, build_context(cfg, today), routine=[], prep_rules=rules)
        assert [i["prep"] for i in data["tomorrow"]] == expected


def test_glossary_reaches_the_daily_run():
    from nuntius.cli import _glossary
    g = _glossary()
    assert {"cfi", "preceptoria", "reco-sm", "Hiro"} <= set(g["terms"])


def test_frequency_rules(cfg):
    from nuntius.editor import module_due
    from nuntius.contract import Candidate, Body
    wed, thu = dt.date(2026, 12, 9), dt.date(2026, 12, 10)
    cfg.modules["weight"] = {"enabled": True, "frequency": {"weekdays": ["wed"]}, "exception_relevance": 0.9}
    assert module_due(cfg, "weight", wed, history=[])
    assert not module_due(cfg, "weight", thu, history=[])
    hot = Candidate(id="weight", module="weight", kind="weight", title="W", data={}, relevance=0.95)
    assert module_due(cfg, "weight", thu, hot, history=[])
    hist = [{"date": "2026-12-07", "modules": ["dollar"]}, {"date": "2026-12-08", "modules": ["dollar"]}]
    cfg.modules["dollar"] = {"frequency": {"times_per_week": 2}}
    assert not module_due(cfg, "dollar", wed, history=hist)
    assert module_due(cfg, "dollar", dt.date(2026, 12, 14), history=hist)  # new week
    cfg.modules["dollar"] = {"frequency": {"every_days": 3}}
    assert not module_due(cfg, "dollar", dt.date(2026, 12, 10), history=hist)
    assert module_due(cfg, "dollar", dt.date(2026, 12, 11), history=hist)
    cfg.modules["dollar"]["enabled"] = False
    assert not module_due(cfg, "dollar", dt.date(2026, 12, 11), history=hist)


def test_uploads_lists_new_images_once(tmp_repo, tmp_path):
    from nuntius import uploads
    base = tmp_path / "uploads"
    base.mkdir()
    (base / "photo1").write_bytes(b"\xff\xd8\xff\xe0" + b"0" * 32)
    (base / "notes").write_text("just text")
    found = uploads.new_images(base)
    assert [f["id"] for f in found] == ["photo1"] and found[0]["kind"] == "jpeg"
    uploads.mark_seen("photo1", "votes, edition 1")
    assert uploads.new_images(base) == []


def test_volume_number_counts_days_and_resets_each_year():
    from nuntius.context import volume_number
    first = dt.date(2026, 12, 6)
    assert volume_number(first, dt.date(2026, 12, 6)) == 1
    assert volume_number(first, dt.date(2026, 12, 7)) == 2
    assert volume_number(first, dt.date(2026, 12, 31)) == 26
    assert volume_number(first, dt.date(2027, 1, 1)) == 1
    assert volume_number(first, dt.date(2027, 12, 31)) == 365


def test_agenda_keeps_emoji_in_titles_and_notes(ctx):
    """Emoji print through the Noto Color Emoji fallback, so the Agenda no longer strips them
    ("Feira + ☕" used to come out as "Feira +")."""
    raw = {"events": [{"calendar": "x", "role": "events", "title": "Feira + ☕", "note": "Levar sacola 🛍️",
                       "start": "2026-12-06T09:00:00-03:00"}]}
    data, _ = agenda.build(raw, ctx, routine=[])
    assert data["today"][0]["title"] == "Feira + ☕"
    assert data["today"][0]["note"] == "Levar sacola 🛍️"
