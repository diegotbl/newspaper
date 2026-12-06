"""Travel detection: the city of the day.

Runs right after the Claude session writes `inputs/agenda_raw.json` and before
the other modules, as part of the edition context. The session copies each
event's `location` and, when the reader will be in another city during the
event, adds `"city"` (for a flight: the destination). Python only applies the
rules:

- an all-day event running today with a `city` (a trip, a hotel stay) wins;
- otherwise the timed event of today with a `city` and the most hours;
- the city counts only if it is more than `travel_min_km` from the default city.

The result goes to `inputs/travel.json`; `build_context` reads it, so Weather,
the masthead and every module see the same city. Printing is never switched off.

Coordinates come from, in order: `location.known_places` in the config, the
cache in `state/places.json`, then the Open-Meteo geocoding API (free, no key).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import unicodedata
from pathlib import Path

import requests

from . import state

GEOCODE_API = "https://geocoding-api.open-meteo.com/v1/search"


def _norm(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(s.replace(",", " ").split())


def city_part(name: str) -> str:
    """'São Paulo, SP' -> 'São Paulo' (the geocoder wants the bare city name)."""
    return name.split(",")[0].split(" - ")[0].strip()


def km_between(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


# --- geocoding --------------------------------------------------------------

def geocode(name: str, known: list[dict] | None = None, timeout: float = 15) -> dict | None:
    """Return {"name", "latitude", "longitude"} or None."""
    key = _norm(city_part(name))
    for p in known or []:
        if _norm(p["name"]) == key or key in [_norm(a) for a in p.get("aliases", [])]:
            return {"name": p["name"], "latitude": p["latitude"], "longitude": p["longitude"]}
    cached = state.places().get(key)
    if cached:
        return cached
    try:
        resp = requests.get(GEOCODE_API, params={"name": city_part(name), "count": 1, "language": "en",
                                                 "format": "json"}, timeout=timeout)
        resp.raise_for_status()
        results = resp.json().get("results") or []
    except Exception:
        return None
    if not results:
        return None
    r = results[0]
    place = {"name": r["name"], "latitude": r["latitude"], "longitude": r["longitude"]}
    state.save_place(key, place)
    return place


# --- detection --------------------------------------------------------------

def _span_today(ev: dict, date: dt.date, tz) -> float:
    """Hours of `date` covered by the event (all-day events count as 24)."""
    raw = ev["start"]
    if ev.get("all_day") or len(raw) == 10:
        start = dt.date.fromisoformat(raw[:10])
        end = dt.date.fromisoformat(ev["end"][:10]) if ev.get("end") else start + dt.timedelta(days=1)
        return 24.0 if start <= date < end else 0.0
    s = dt.datetime.fromisoformat(raw)
    s = (s if s.tzinfo else s.replace(tzinfo=tz)).astimezone(tz)
    e = dt.datetime.fromisoformat(ev["end"]) if ev.get("end") else s + dt.timedelta(hours=1)
    e = (e if e.tzinfo else e.replace(tzinfo=tz)).astimezone(tz)
    day0 = dt.datetime.combine(date, dt.time(0), tz)
    day1 = day0 + dt.timedelta(days=1)
    lo, hi = max(s, day0), min(e, day1)
    return max((hi - lo).total_seconds() / 3600, 0.0)


def detect(raw: dict, date: dt.date, tz, default_city: str) -> tuple[str, str] | None:
    """Return (city, event title) of the day's other city, or None."""
    best: tuple[float, str, str] | None = None
    for ev in raw.get("events", []):
        if ev.get("role", "events") != "events" or not ev.get("city"):
            continue
        if _norm(city_part(ev["city"])) == _norm(city_part(default_city)):
            continue
        hours = _span_today(ev, date, tz)
        if hours <= 0:
            continue
        if best is None or hours > best[0]:
            best = (hours, ev["city"], ev["title"])
    return (best[1], best[2]) if best else None


def run(cfg, date: dt.date, raw_file: Path, out_file: Path,
        lat: float | None = None, lon: float | None = None) -> dict:
    """Write inputs/travel.json and return it. Never raises."""
    loc = cfg.location
    home = loc.default_city
    result: dict = {"status": "home", "city": home.name, "latitude": home.latitude,
                    "longitude": home.longitude, "notice": None, "evidence": None}
    try:
        raw = json.loads(raw_file.read_text(encoding="utf-8")) if raw_file.exists() else {"events": []}
        found = detect(raw, date, cfg.schedule.tz, home.name)
        if found:
            city, evidence = found
            place = ({"name": city_part(city), "latitude": lat, "longitude": lon}
                     if lat is not None and lon is not None else geocode(city, [p.model_dump() for p in loc.known_places]))
            if place is None:
                result.update(status="unlocated", evidence=evidence,
                              notice=f"Away in {city_part(city)} today; weather shown for {home.name}.")
            elif km_between(home.latitude, home.longitude, place["latitude"], place["longitude"]) < loc.travel_min_km:
                result.update(status="near", evidence=evidence)
            else:
                printing = " Printing at home stays on." if cfg.printing.enabled else ""
                result.update(status="away", city=place["name"], latitude=place["latitude"],
                              longitude=place["longitude"], evidence=evidence,
                              notice=f"Travelling: today's paper is set for {place['name']}.{printing}")
    except Exception as exc:  # travel detection never stops the edition
        result.update(status="error", error=f"{type(exc).__name__}: {exc}")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    return result
