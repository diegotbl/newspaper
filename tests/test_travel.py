import datetime as dt
import json

from nuntius import travel
from nuntius.context import build_context


def ev(title, start, end=None, city=None, all_day=False, role="events"):
    e = {"calendar": "x", "role": role, "title": title, "start": start}
    if end:
        e["end"] = end
    if city:
        e["city"] = city
    if all_day:
        e["all_day"] = True
    return e


def test_detect_prefers_all_day_trip(cfg):
    tz = cfg.schedule.tz
    raw = {"events": [
        ev("Reunião", "2026-12-06T10:00:00-03:00", "2026-12-06T12:00:00-03:00", city="Campinas, SP"),
        ev("Viagem Rio", "2026-12-05", "2026-12-08", city="Rio de Janeiro", all_day=True),
        ev("Missa", "2026-12-06T07:00:00-03:00", city="São José dos Campos"),
    ]}
    assert travel.detect(raw, dt.date(2026, 12, 6), tz, "São José dos Campos") == ("Rio de Janeiro", "Viagem Rio")


def test_detect_ignores_home_and_other_days(cfg):
    tz = cfg.schedule.tz
    raw = {"events": [
        ev("Missa", "2026-12-06T07:00:00-03:00", city="Sao Jose dos Campos, SP"),
        ev("Voo", "2026-12-07T08:00:00-03:00", city="Lisboa"),
        ev("Feriado", "2026-12-06", city="Lisboa", all_day=True, role="holidays"),
    ]}
    assert travel.detect(raw, dt.date(2026, 12, 6), tz, "São José dos Campos") is None


def test_run_moves_the_paper_to_a_known_city(cfg, ctx):
    ctx.inputs.mkdir(parents=True)
    (ctx.inputs / "agenda_raw.json").write_text(json.dumps({"events": [
        ev("Curso", "2026-12-06T09:00:00-03:00", "2026-12-06T17:00:00-03:00", city="São Paulo, SP")]}))
    res = travel.run(cfg, ctx.date, ctx.inputs / "agenda_raw.json", ctx.inputs / "travel.json")
    assert res["status"] == "away" and res["city"] == "São Paulo"
    assert "Printing" not in res["notice"]  # printing is off until phase 3
    new = build_context(cfg, ctx.date)
    assert new.city == "São Paulo" and round(new.latitude, 2) == -23.55
    assert new.travel_notice.startswith("Travelling")


def test_run_with_coordinates_from_the_session(cfg, ctx):
    ctx.inputs.mkdir(parents=True)
    (ctx.inputs / "agenda_raw.json").write_text(json.dumps({"events": [
        ev("Congresso", "2026-12-06", "2026-12-07", city="Curitiba", all_day=True)]}))
    res = travel.run(cfg, ctx.date, ctx.inputs / "agenda_raw.json", ctx.inputs / "travel.json",
                     lat=-25.43, lon=-49.27)
    assert res["status"] == "away" and res["city"] == "Curitiba"


def test_unlocated_city_keeps_home_weather(cfg, ctx, monkeypatch):
    monkeypatch.setattr(travel, "geocode", lambda *a, **k: None)
    ctx.inputs.mkdir(parents=True)
    (ctx.inputs / "agenda_raw.json").write_text(json.dumps({"events": [
        ev("Visita", "2026-12-06T09:00:00-03:00", "2026-12-06T18:00:00-03:00", city="Nowhere")]}))
    res = travel.run(cfg, ctx.date, ctx.inputs / "agenda_raw.json", ctx.inputs / "travel.json")
    assert res["status"] == "unlocated" and res["city"] == "São José dos Campos"
    assert "weather shown for São José dos Campos" in res["notice"]


def test_near_city_is_not_a_trip(cfg, ctx):
    ctx.inputs.mkdir(parents=True)
    (ctx.inputs / "agenda_raw.json").write_text(json.dumps({"events": [
        ev("Jantar", "2026-12-06T19:00:00-03:00", "2026-12-06T22:00:00-03:00", city="Jacareí")]}))
    res = travel.run(cfg, ctx.date, ctx.inputs / "agenda_raw.json", ctx.inputs / "travel.json",
                     lat=-23.305, lon=-45.966)
    assert res["status"] == "near" and res["city"] == "São José dos Campos"
