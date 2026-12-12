"""The common module contract.

Every module, simple or complex, writes one ``ModuleOutput`` JSON file into
``editions/<date>/inputs/<module>.json``. The editor only reads these files; it
never queries outside sources.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Size = Literal["short", "medium", "long"]
SIZES: tuple[Size, ...] = ("short", "medium", "long")


class Body(BaseModel):
    """Text in three lengths. Paragraphs are separated by a blank line.

    `short` is mandatory. A missing `medium`/`long` falls back to the next
    shorter version, so a module may provide only what it has.
    """

    short: str
    medium: str | None = None
    long: str | None = None

    def get(self, size: Size) -> str:
        if size == "long":
            return self.long or self.medium or self.short
        if size == "medium":
            return self.medium or self.short
        return self.short


class Source(BaseModel):
    name: str
    url: str | None = None


class Candidate(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,80}$")
    module: str
    kind: Literal["story", "weather", "agenda", "quote", "email", "weight", "fx", "votes", "study"]
    title: str
    kicker: str | None = None          # small label above the headline (topic/section)
    deck: str | None = None            # optional sub-headline
    body: Body | None = None           # stories and quotes
    data: dict | None = None           # structured payload for data modules
    relevance: float = Field(ge=0, le=1)
    reason: str = ""
    topic: str | None = None
    tags: list[str] = []
    sources: list[Source] = []
    dedupe_key: str | None = None      # stable key used to avoid repeating news
    empty: bool = False                # nothing that needs the reader today (see `omit_when_empty`)

    @model_validator(mode="after")
    def _payload(self) -> "Candidate":
        if self.kind in ("story", "quote") and self.body is None:
            raise ValueError(f"{self.kind} candidate '{self.id}' needs a body")
        if self.kind in ("weather", "agenda", "email", "weight", "fx", "votes", "study") and self.data is None:
            raise ValueError(f"{self.kind} candidate '{self.id}' needs data")
        return self


class EditionMetadata(BaseModel):
    """Short facts published by modules for fixed places of the paper."""

    liturgical_day: str | None = None
    liturgical_commemoration: str | None = None   # second masthead line on privileged weekdays
    liturgical_notes: list[str] = []   # memorials, feasts of the day
    city_of_day: str | None = None
    travel_notice: str | None = None


class ModuleOutput(BaseModel):
    module: str
    generated_at: dt.datetime
    status: Literal["ok", "error", "skipped"] = "ok"
    error: str | None = None
    candidates: list[Candidate] = []
    metadata: EditionMetadata = EditionMetadata()

    @field_validator("candidates")
    @classmethod
    def _unique_ids(cls, v: list[Candidate]) -> list[Candidate]:
        ids = [c.id for c in v]
        dup = {i for i in ids if ids.count(i) > 1}
        if dup:
            raise ValueError(f"duplicate candidate ids: {sorted(dup)}")
        return v

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.model_dump_json(indent=2, exclude_none=True), encoding="utf-8")

    @classmethod
    def read(cls, path: Path) -> "ModuleOutput":
        return cls.model_validate(json.loads(path.read_text(encoding="utf-8")))


class Editorial(BaseModel):
    """Choices of the AI editor (written by the Claude session).

    All fields are optional: without them the deterministic editor picks
    the most relevant story as the lead and tries templates in config order.
    """

    lead_id: str | None = None
    story_order: list[str] = []        # preferred order of stories
    template: str | None = None        # preferred front template
    summary: str | None = None         # no longer printed (the "in brief" line was removed); kept for old files
    notes: list[str] = []              # free-form log of why things were included or left out
