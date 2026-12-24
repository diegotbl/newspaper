"""Edition context: date, number, time window, city, paths.

Built in a short step before the modules run, so every module sees the same
values.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

from . import ROOT
from .config import Config

EDITIONS_DIR = ROOT / "editions"


@dataclass(frozen=True)
class EditionContext:
    date: dt.date
    number: int
    window_start: dt.datetime          # delivery time, local, tz-aware
    hourly_until: dt.datetime          # next day at modules.weather.hourly_until_next_day
    city: str
    latitude: float
    longitude: float
    paused_reason: str | None
    travel_notice: str | None = None   # set when travel detection moved the paper to another city

    @property
    def dir(self) -> Path:
        return EDITIONS_DIR / self.date.isoformat()

    @property
    def inputs(self) -> Path:
        return self.dir / "inputs"

    @property
    def date_long(self) -> str:
        return self.date.strftime("%A, %b ") + str(self.date.day) + self.date.strftime(", %Y")   # month always short

    def in_hourly_window(self, when: dt.datetime) -> bool:
        """Hours the weather prints: the rest of today, then tomorrow from the same hour until `hourly_until`."""
        start = self.window_start.replace(minute=0, second=0, microsecond=0)
        if when.date() == start.date():
            return when >= start
        return start + dt.timedelta(days=1) <= when <= self.hourly_until   # no small hours of the night

    def as_dict(self) -> dict:
        return {
            "date": self.date.isoformat(),
            "date_long": self.date_long,
            "number": self.number,
            "window_start": self.window_start.isoformat(),
            "hourly_until": self.hourly_until.isoformat(),
            "tomorrow": (self.date + dt.timedelta(days=1)).isoformat(),
            "city": self.city,
            "paused_reason": self.paused_reason,
            "travel_notice": self.travel_notice,
            "inputs_dir": str(self.inputs.relative_to(ROOT)),
        }


def today_local(cfg: Config) -> dt.date:
    return dt.datetime.now(cfg.schedule.tz).date()


def build_context(cfg: Config, date: dt.date | None = None) -> EditionContext:
    date = date or today_local(cfg)
    tz = cfg.schedule.tz
    start = dt.datetime.combine(date, cfg.schedule.delivery_time, tz)
    until_t = dt.time.fromisoformat(cfg.module("weather").get("hourly_until_next_day", "10:00"))
    until = dt.datetime.combine(date + dt.timedelta(days=1), until_t, tz)
    city = cfg.location.default_city
    name, lat, lon, notice = city.name, city.latitude, city.longitude, None
    travel = EDITIONS_DIR / date.isoformat() / "inputs" / "travel.json"
    if cfg.location.travel_detection and travel.exists():
        t = json.loads(travel.read_text(encoding="utf-8"))
        name, lat, lon, notice = t["city"], t["latitude"], t["longitude"], t.get("notice")
    number = (date - cfg.newspaper.first_edition_date).days + 1  # since the first edition, never resets
    return EditionContext(
        date=date,
        number=max(number, 1),
        window_start=start,
        hourly_until=until,
        city=name,
        latitude=lat,
        longitude=lon,
        paused_reason=cfg.pause_for(date),
        travel_notice=notice,
    )


def volume_number(first_edition: dt.date, date: dt.date) -> int:
    """Edition number within the year: 1 on January 1 (or on the first edition), +1 each day."""
    start = max(dt.date(date.year, 1, 1), first_edition)
    return max((date - start).days + 1, 1)
