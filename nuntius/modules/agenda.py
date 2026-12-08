"""Agenda module.

The Claude session reads the calendars through the Google Calendar connector
(Python has no access to it) and writes `inputs/agenda_raw.json`:

    {
      "metadata": {"liturgical_day": "Second Sunday of Advent",
                   "liturgical_notes": ["St Nicholas (optional memorial, omitted)"]},
      "events": [
        {"calendar": "Calendário Litúrgico", "role": "liturgical",
         "title": "Segundo Domingo do Advento", "all_day": true, "start": "2026-12-06"},
        {"calendar": "diegotblima@gmail.com", "role": "events", "title": "Oração + Missa",
         "start": "2026-12-06T07:15:00-03:00", "end": "2026-12-06T09:20:00-03:00",
         "note": "Oração da manhã + Santa Missa na paróquia", "prep": null}
      ]
    }

This module turns that into a standard candidate: it keeps today's events from
the delivery time on, a preview of tomorrow, and the all-day lists (prayer
intentions, birthdays, holidays). Liturgical events become edition metadata.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import yaml

from .. import ROOT
from ..context import EditionContext
from ..contract import Body, Candidate, EditionMetadata, ModuleOutput

NOTE_MAX = 90
ROUTINE_FILE = ROOT / "config" / "routine.yaml"


def load_routine(path: Path = ROUTINE_FILE) -> list[re.Pattern]:
    if not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [re.compile(p, re.IGNORECASE) for p in data.get("routine", [])]


def is_routine(ev: dict, patterns: list[re.Pattern]) -> bool:
    """The Claude session may decide explicitly with "routine": true/false."""
    if "routine" in ev and ev["routine"] is not None:
        return bool(ev["routine"])
    title = ev["title"].strip()
    return any(p.fullmatch(title) for p in patterns)

# The print fonts have no emoji. Common emoji-only titles get words instead;
# any other emoji is removed.
EMOJI_WORDS = {"☀️": "Wake up", "☀": "Wake up", "🌙": "Night routine", "☕": "Breakfast",
               "🏋️": "Gym", "🍽️": "Meal", "🙏": "Prayer"}
EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]")


def clean_title(title: str) -> str:
    t = title.strip()
    if t in EMOJI_WORDS:
        return EMOJI_WORDS[t]
    for emo, word in EMOJI_WORDS.items():
        if t.startswith(emo):
            t = t[len(emo):].strip() or word
    return EMOJI_RE.sub("", t).strip() or title.strip()


def _parse_start(ev: dict, tz) -> tuple[dt.date, dt.datetime | None]:
    raw = ev["start"]
    if ev.get("all_day") or len(raw) == 10:
        return dt.date.fromisoformat(raw[:10]), None
    when = dt.datetime.fromisoformat(raw)
    if when.tzinfo is None:
        when = when.replace(tzinfo=tz)
    when = when.astimezone(tz)
    return when.date(), when


def _short_note(note: str | None) -> str | None:
    if not note:
        return None
    lines = [ln for ln in note.strip().splitlines() if ln.strip()]
    if len(lines) > 2:  # long descriptions are checklists or recipes, not notes
        return None
    first = note.strip().splitlines()[0].strip()
    if len(first) > NOTE_MAX:
        first = first[: NOTE_MAX - 1].rsplit(" ", 1)[0] + "…"
    return first or None


def _item(ev: dict, start: dt.datetime | None, tz) -> dict:
    end = None
    if start and ev.get("end"):
        e = dt.datetime.fromisoformat(ev["end"])
        end = (e if e.tzinfo else e.replace(tzinfo=tz)).astimezone(tz).strftime("%H:%M")
    return {
        "time": start.strftime("%H:%M") if start else None,
        "end": end,
        "title": clean_title(ev["title"]),
        "note": EMOJI_RE.sub("", _short_note(ev.get("note")) or "").strip() or None,
        "prep": ev.get("prep"),
        "calendar": ev.get("calendar"),
    }


def build(raw: dict, ctx: EditionContext, routine: list[re.Pattern] | None = None,
          prep_rules: list[dict] | None = None) -> tuple[dict, EditionMetadata]:
    """Today: only what differs from the routine. Tomorrow: only what needs preparation today."""
    tz = ctx.window_start.tzinfo
    routine = load_routine() if routine is None else routine
    tomorrow = ctx.date + dt.timedelta(days=1)
    data: dict = {"today": [], "tomorrow": [], "all_day": [], "intentions": [],
                  "birthdays": [], "holidays": [], "tomorrow_all_day": [], "hidden_routine": 0}
    liturgical_raw: list[str] = []
    for ev in raw.get("events", []):
        day, start = _parse_start(ev, tz)
        if start is None and ev.get("end") and day < ctx.date:
            # multi-day all-day event (end date is exclusive), e.g. a novena
            if dt.date.fromisoformat(ev["end"][:10]) > ctx.date:
                day = ctx.date
        role = ev.get("role", "events")
        if day not in (ctx.date, tomorrow):
            continue
        if role == "liturgical":
            if day == ctx.date:
                liturgical_raw.append(ev["title"])
            continue
        item = _item(ev, start, tz)
        if role == "events" and is_routine(ev, routine):
            if day == ctx.date:
                data["hidden_routine"] += 1
            continue
        if day == ctx.date:
            if role in ("intentions", "birthdays", "holidays"):
                data[role].append(item["title"])
            elif start is None:
                data["all_day"].append(item)
            elif start >= ctx.window_start.replace(second=0) - dt.timedelta(minutes=30):
                data["today"].append(item)
        else:
            if role in ("birthdays", "holidays"):
                data["tomorrow_all_day"].append(item["title"])
            elif role == "events":
                if not item["prep"]:
                    # fixed rules from the config (e.g. a preceptoria always needs its agenda prepared)
                    for r in prep_rules or []:
                        if re.search(r["match"], ev.get("title", ""), re.IGNORECASE):
                            item["prep"] = r["prep"]
                            break
                if item["prep"]:
                    # tomorrow only shows what needs preparation today
                    data["tomorrow"].append(item)
    data["today"].sort(key=lambda i: i["time"] or "")
    data["tomorrow"].sort(key=lambda i: i["time"] or "")
    md = EditionMetadata.model_validate(raw.get("metadata") or {})
    if not md.liturgical_day and liturgical_raw:
        md.liturgical_day = liturgical_raw[0]
        if not md.liturgical_notes:
            md.liturgical_notes = liturgical_raw[1:]
    # The masthead shows only the main celebration; the other observances of today
    # (memorials, a second feast, a novena) go in today's column of the Agenda.
    # A short prose summary of today's non-routine events, written by the daily run
    # from the events and their descriptions; it replaces the event-by-event list.
    data["summary"] = None
    data["plan"] = None
    ts = raw.get("today_summary")
    if isinstance(ts, dict):
        # {"headline": "...", "steps": [{"time": "17:00", "text": "..."}]}: a headline of the day
        # and a few short time-anchored lines
        steps = [{"time": (st.get("time") or "").strip() or None, "text": st["text"].strip()}
                 for st in ts.get("steps", []) if (st.get("text") or "").strip()]
        headline = (ts.get("headline") or "").strip() or None
        if headline or steps:
            data["plan"] = {"headline": headline, "steps": steps}
    elif isinstance(ts, str) and ts.strip():
        data["summary"] = ts.strip()
    data["observances"] = [n for n in md.liturgical_notes
                           if n.strip() and not n.strip().lower().startswith("tomorrow")]
    return data, md


def summary(data: dict) -> str:
    n = len(data["today"])
    if not n:
        return "Nothing out of the routine today."
    return f"{n} out of the routine today, starting {data['today'][0]['time']} with {data['today'][0]['title']}."


def run(ctx: EditionContext, module_cfg: dict, raw_file: Path) -> ModuleOutput:
    now = dt.datetime.now(dt.timezone.utc)
    try:
        raw = json.loads(raw_file.read_text(encoding="utf-8"))
        data, md = build(raw, ctx, prep_rules=module_cfg.get("prep_rules") or [])
        if not module_cfg.get("tomorrow_preview", True):
            data["tomorrow"] = []
    except Exception as exc:
        return ModuleOutput(module="agenda", generated_at=now, status="error", error=f"{type(exc).__name__}: {exc}")
    cand = Candidate(
        id="agenda", module="agenda", kind="agenda", title="Agenda",
        body=Body(short=summary(data)), data=data, relevance=1.0, reason="required daily module",
    )
    return ModuleOutput(module="agenda", generated_at=now, candidates=[cand], metadata=md)
