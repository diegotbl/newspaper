"""MET Norway forecast (api.met.no Locationforecast 2.0): the second weather service.

Used when Open-Meteo refuses the request. Free, worldwide, no key; data under
CC BY 4.0, so the paper prints a credit. Its terms ask for an identifying
User-Agent and at most 4 decimals in the coordinates.

Outside the Nordic countries it gives the *amount* of rain (mm) but not the
chance of rain, so the payload carries ``precip_mm`` and leaves ``precip`` empty.
"""

from __future__ import annotations

import datetime as dt

import requests

from ..context import EditionContext

API = "https://api.met.no/weatherapi/locationforecast/2.0/complete"
NAME = "MET Norway"
CREDIT = "Weather data: MET Norway, CC BY 4.0 (creativecommons.org/licenses/by/4.0), summarized."
USER_AGENT = "personal-daily-newspaper/1.0"

# symbol_code without its _day/_night suffix -> (condition, icon, severity).
# 10 and above is wet. A wet day shows its most severe symbol, a dry day its most common one.
SYMBOLS: dict[str, tuple[str, str, int]] = {
    "clearsky": ("Clear", "sun", 0),
    "fair": ("Mostly clear", "sun", 1),
    "partlycloudy": ("Partly cloudy", "partly", 2),
    "cloudy": ("Overcast", "cloud", 3),
    "fog": ("Fog", "fog", 4),
    "lightrainshowers": ("Light showers", "rain", 10),
    "lightrain": ("Light rain", "rain", 11),
    "rainshowers": ("Showers", "rain", 12),
    "rain": ("Rain", "rain", 13),
    "heavyrainshowers": ("Heavy showers", "rain", 14),
    "heavyrain": ("Heavy rain", "rain", 15),
}


def condition(symbol: str) -> tuple[str, str, int]:
    base, _, period = symbol.partition("_")
    if "thunder" in base:
        return "Thunderstorm", "storm", 40
    if "sleet" in base:
        return "Sleet", "snow", 20
    if "snow" in base:
        return "Snow", "snow", 30
    text, icon, severity = SYMBOLS[base]
    if period == "night" and icon in ("sun", "partly"):
        text = "Clear" if icon == "sun" else text
        icon = "moon" if icon == "sun" else "partly-night"
    return text, icon, severity


WET = 10


def _day_symbol(symbols: list[tuple[str, int]]) -> str:
    """The symbol that sums up a day, from (symbol, hours) pairs."""
    wet = [s for s, _ in symbols if condition(s)[2] >= WET]
    if wet:
        return max(wet, key=lambda s: condition(s)[2])
    hours: dict[str, int] = {}
    for symbol, n in symbols:   # an hour of morning fog must not name a sunny day
        hours[symbol] = hours.get(symbol, 0) + n
    return max(hours, key=lambda s: (hours[s], condition(s)[2]))


def fetch(ctx: EditionContext, timeout: float = 20) -> dict:
    resp = requests.get(API, params={"lat": round(ctx.latitude, 4), "lon": round(ctx.longitude, 4)},
                        headers={"User-Agent": USER_AGENT}, timeout=timeout)
    resp.raise_for_status()
    return resp.json()


def parse(raw: dict, ctx: EditionContext, daily_days: int = 7) -> dict:
    """Turn a Locationforecast response (UTC) into the weather data payload (local time)."""
    tz = ctx.window_start.tzinfo
    hourly: list[dict] = []
    days: dict[dt.date, dict] = {}
    for entry in raw["properties"]["timeseries"]:
        when = dt.datetime.fromisoformat(entry["time"].replace("Z", "+00:00")).astimezone(tz)
        data = entry["data"]
        temp = data["instant"]["details"]["air_temperature"]
        day = days.setdefault(when.date(), {"temps": [], "mm": 0.0, "symbols": []})
        day["temps"].append(temp)
        # Hourly steps for the first days, then 6-hour steps. Never both, or rain counts twice.
        hour = data.get("next_1_hours")
        period = hour or data.get("next_6_hours")
        if not period:
            continue
        details = period.get("details", {})
        mm = details.get("precipitation_amount", 0.0)
        symbol = period["summary"]["symbol_code"]
        text, icon, _ = condition(symbol)
        day["mm"] += mm
        day["symbols"].append((symbol.partition("_")[0], 1 if hour else 6))
        if not hour:
            # temperatures between two 6-hour steps are only in the period's extremes
            day["temps"] += [details[k] for k in ("air_temperature_min", "air_temperature_max") if k in details]
        elif ctx.in_hourly_window(when):
            hourly.append({
                "time": when.strftime("%H:%M"),
                "date": when.date().isoformat(),
                "temp": round(temp),
                "precip": None,
                "precip_mm": round(mm, 1),
                "condition": text,
                "icon": icon,
            })
    if ctx.date not in days:
        raise ValueError(f"{NAME} forecast does not cover {ctx.date}")
    daily = []
    for date in sorted(d for d in days if d >= ctx.date and days[d]["symbols"])[:daily_days]:
        day = days[date]
        text, icon, _ = condition(_day_symbol(day["symbols"]))
        daily.append({
            "date": date.isoformat(),
            "weekday": date.strftime("%a"),
            "tmin": round(min(day["temps"])),
            "tmax": round(max(day["temps"])),
            "precip": None,
            "precip_mm": round(day["mm"], 1),
            "condition": text,
            "icon": icon,
            "sunrise": None,
            "sunset": None,
        })
    return {"city": ctx.city, "hourly": hourly, "daily": daily, "source": NAME, "credit": CREDIT}
