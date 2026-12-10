"""Global configuration, loaded from config/newspaper.yaml."""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml
from pydantic import BaseModel, Field

from . import ROOT

DEFAULT_CONFIG = ROOT / "config" / "newspaper.yaml"


class Pause(BaseModel):
    from_: dt.date = Field(alias="from")
    to: dt.date
    reason: str = ""

    def covers(self, day: dt.date) -> bool:
        return self.from_ <= day <= self.to


class City(BaseModel):
    name: str
    latitude: float
    longitude: float


class Paper(BaseModel):
    name: str
    motto: str = ""
    language: str = "en"
    first_edition_date: dt.date


class Schedule(BaseModel):
    delivery_time: dt.time
    timezone: str

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


class Generation(BaseModel):
    active: bool = True
    pauses: list[Pause] = []


class Delivery(BaseModel):
    email_enabled: bool = True
    email_to: str
    subject: str = "{name} — No. {number} — {date_long}"


class Printing(BaseModel):
    enabled: bool = False


class KnownPlace(City):
    aliases: list[str] = []


class Location(BaseModel):
    default_city: City
    travel_detection: bool = False
    travel_min_km: float = 50          # a city closer than this is not a trip
    known_places: list[KnownPlace] = []  # cities with fixed coordinates (no geocoding needed)


class Layout(BaseModel):
    max_pages: int = 3
    style: str = "classic"
    front_templates: list[str] = ["lead", "trio"]


class Config(BaseModel):
    newspaper: Paper
    schedule: Schedule
    generation: Generation = Generation()
    delivery: Delivery
    printing: Printing = Printing()
    location: Location
    layout: Layout = Layout()
    modules: dict[str, dict[str, Any]]

    def module(self, name: str) -> dict[str, Any]:
        return self.modules.get(name, {})

    def votes_enabled(self) -> bool:
        """The vote sheet is marked by hand on paper, so it only exists when printing is on."""
        return bool(self.module("votes").get("enabled", False)) and self.printing.enabled

    def pause_for(self, day: dt.date) -> str | None:
        """Return why generation is paused on `day`, or None if it runs."""
        if not self.generation.active:
            return "generation paused indefinitely (generation.active = false)"
        for p in self.generation.pauses:
            if p.covers(day):
                return p.reason or f"paused from {p.from_} to {p.to}"
        return None


def load_config(path: Path | str | None = None) -> Config:
    with open(path or DEFAULT_CONFIG, encoding="utf-8") as fh:
        return Config.model_validate(yaml.safe_load(fh))
