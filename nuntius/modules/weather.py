"""Weather module (script level, no AI).

Source: Open-Meteo forecast API (free, no key, non-commercial use).
Hourly: from the delivery time until `hourly_until_next_day` of the next day.
Daily: the next `daily_days` days (today included).
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import requests

from ..context import EditionContext
from ..contract import Body, Candidate, ModuleOutput

API = "https://api.open-meteo.com/v1/forecast"

# WMO weather interpretation codes -> (short condition, icon name)
WMO: dict[int, tuple[str, str]] = {
    0: ("Clear", "sun"),
    1: ("Mostly clear", "sun"),
    2: ("Partly cloudy", "partly"),
    3: ("Overcast", "cloud"),
    45: ("Fog", "fog"),
    48: ("Fog", "fog"),
    51: ("Light drizzle", "drizzle"),
    53: ("Drizzle", "drizzle"),
    55: ("Heavy drizzle", "drizzle"),
    56: ("Freezing drizzle", "drizzle"),
    57: ("Freezing drizzle", "drizzle"),
    61: ("Light rain", "rain"),
    63: ("Rain", "rain"),
    65: ("Heavy rain", "rain"),
    66: ("Freezing rain", "rain"),
    67: ("Freezing rain", "rain"),
    71: ("Light snow", "snow"),
    73: ("Snow", "snow"),
    75: ("Heavy snow", "snow"),
    77: ("Snow grains", "snow"),
    80: ("Showers", "rain"),
    81: ("Showers", "rain"),
    82: ("Violent showers", "rain"),
    85: ("Snow showers", "snow"),
    86: ("Snow showers", "snow"),
    95: ("Thunderstorm", "storm"),
    96: ("Thunderstorm, hail", "storm"),
    99: ("Thunderstorm, hail", "storm"),
}


def condition(code: int, is_day: bool = True) -> tuple[str, str]:
    text, icon = WMO.get(int(code), ("Unknown", "cloud"))
    if not is_day and icon in ("sun", "partly"):
        icon = "moon" if icon == "sun" else "partly-night"
        text = "Clear" if text in ("Clear", "Mostly clear") else text
    return text, icon


def fetch(ctx: EditionContext, timeout: float = 20) -> dict:
    params = {
        "latitude": ctx.latitude,
        "longitude": ctx.longitude,
        "hourly": "temperature_2m,precipitation_probability,weather_code,is_day",
        "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset",
        "timezone": ctx.window_start.tzinfo.key,  # type: ignore[union-attr]
        "start_date": ctx.date.isoformat(),
        "end_date": (ctx.date + dt.timedelta(days=7)).isoformat(),
    }
    resp = requests.get(API, params=params, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def parse(raw: dict, ctx: EditionContext, daily_days: int = 7) -> dict:
    """Turn an Open-Meteo response into the weather data payload."""
    tz = ctx.window_start.tzinfo
    start = ctx.window_start.replace(minute=0, second=0, microsecond=0)
    # tomorrow starts at the same hour as today (no small hours of the night)
    tomorrow_start = start + dt.timedelta(days=1)
    h = raw["hourly"]
    hourly = []
    for i, t in enumerate(h["time"]):
        when = dt.datetime.fromisoformat(t).replace(tzinfo=tz)
        if (start.date() == when.date() and when >= start) or (tomorrow_start <= when <= ctx.hourly_until):
            is_day = bool(h.get("is_day", [1] * len(h["time"]))[i])
            text, icon = condition(h["weather_code"][i], is_day)
            pp = h.get("precipitation_probability", [None] * len(h["time"]))[i]
            hourly.append({
                "time": when.strftime("%H:%M"),
                "date": when.date().isoformat(),
                "temp": round(h["temperature_2m"][i]),
                "precip": pp,
                "condition": text,
                "icon": icon,
            })
    d = raw["daily"]
    daily = []
    for i, day in enumerate(d["time"]):
        date = dt.date.fromisoformat(day)
        if date < ctx.date or len(daily) >= daily_days:
            continue
        text, icon = condition(d["weather_code"][i])
        daily.append({
            "date": day,
            "weekday": date.strftime("%a"),
            "tmin": round(d["temperature_2m_min"][i]),
            "tmax": round(d["temperature_2m_max"][i]),
            "precip": (d.get("precipitation_probability_max") or [None] * len(d["time"]))[i],
            "condition": text,
            "icon": icon,
            "sunrise": (d.get("sunrise") or [None] * len(d["time"]))[i],
            "sunset": (d.get("sunset") or [None] * len(d["time"]))[i],
        })
    return {"city": ctx.city, "hourly": hourly, "daily": daily}


def summary_line(data: dict) -> str:
    """One-line forecast for the masthead ear, e.g. 'Showers, 18°–27°'."""
    if not data["daily"]:
        return ""
    today = data["daily"][0]
    return f"{today['condition']}, {today['tmin']}°–{today['tmax']}°"


def ear_lines(data: dict) -> list[str]:
    """The masthead ear in two lines: the condition, then 'min°–max°' (never split)."""
    if not data["daily"]:
        return ["—"]
    today = data["daily"][0]
    return [today["condition"], f"{today['tmin']}°–{today['tmax']}°"]


def run(ctx: EditionContext, module_cfg: dict, raw_file: Path | None = None) -> ModuleOutput:
    now = dt.datetime.now(dt.timezone.utc)
    try:
        raw = json.loads(raw_file.read_text()) if raw_file else fetch(ctx)
        data = parse(raw, ctx, module_cfg.get("daily_days", 7))
        if not data["hourly"] and not data["daily"]:
            raise ValueError("forecast has no data for the edition window")
    except Exception as exc:  # a failing module never stops the edition
        return ModuleOutput(module="weather", generated_at=now, status="error", error=f"{type(exc).__name__}: {exc}")
    cand = Candidate(
        id="weather",
        module="weather",
        kind="weather",
        title=f"Weather in {ctx.city}",
        body=Body(short=summary_line(data)),
        data=data,
        relevance=1.0,
        reason="required daily module",
    )
    return ModuleOutput(module="weather", generated_at=now, candidates=[cand])
