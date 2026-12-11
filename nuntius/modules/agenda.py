"""Agenda module.

The Claude session reads the calendars through the Google Calendar connector
(Python has no access to it) and writes `inputs/agenda_raw.json`:

    {
      "events": [
        {"calendar": "Calendário Litúrgico", "role": "liturgical",
         "title": "[m] Nossa Senhora de Loreto", "title_en": "Our Lady of Loreto",
         "all_day": true, "start": "2026-12-10"},
        {"calendar": "diegotblima@gmail.com", "role": "events", "title": "Oração + Missa",
         "start": "2026-12-06T07:15:00-03:00", "end": "2026-12-06T09:20:00-03:00",
         "note": "Oração da manhã + Santa Missa na paróquia", "prep": null}
      ]
    }

This module turns that into a standard candidate: it keeps today's events from
the delivery time on, a preview of tomorrow, and the all-day lists (prayer
intentions, birthdays, holidays). Liturgical events become the masthead line
(see `nuntius/liturgy.py` for the order of precedence).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import yaml

from .. import ROOT, liturgy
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

def clean_title(title: str) -> str:
    """Titles print as the reader wrote them, emoji included: Typst falls back to
    fonts/NotoColorEmoji.ttf for any emoji (see templates/styles.typ)."""
    return " ".join(title.split())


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
        "note": _short_note(ev.get("note")),
        "prep": ev.get("prep"),
        "calendar": ev.get("calendar"),
    }


_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def _prep_rule_applies(rule: dict, ev: dict, day: dt.date) -> bool:
    """A prep rule matches the title (regex, case-insensitive), optionally skipping some weekdays.

    `except_weekdays` tells apart events with the same title, e.g. the Monday círculo
    Diego attends from the Saturday one he gives.
    """
    if not re.search(rule["match"], ev.get("title", ""), re.IGNORECASE):
        return False
    skip = {d.lower()[:3] for d in rule.get("except_weekdays") or []}
    return _WEEKDAYS[day.weekday()] not in skip


def build(raw: dict, ctx: EditionContext, routine: list[re.Pattern] | None = None,
          prep_rules: list[dict] | None = None) -> tuple[dict, EditionMetadata]:
    """Today: only what differs from the routine. Tomorrow: only what needs preparation today."""
    tz = ctx.window_start.tzinfo
    routine = load_routine() if routine is None else routine
    tomorrow = ctx.date + dt.timedelta(days=1)
    data: dict = {"today": [], "tomorrow": [], "all_day": [], "intentions": [],
                  "birthdays": [], "holidays": [], "tomorrow_all_day": [], "hidden_routine": 0}
    liturgical_raw: list[dict] = []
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
                liturgical_raw.append(ev)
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
                        if _prep_rule_applies(r, ev, day):
                            item["prep"] = r["prep"]
                            break
                if item["prep"]:
                    # tomorrow only shows what needs preparation today
                    data["tomorrow"].append(item)
    data["today"].sort(key=lambda i: i["time"] or "")
    data["tomorrow"].sort(key=lambda i: i["time"] or "")
    md = EditionMetadata.model_validate(raw.get("metadata") or {})
    # The masthead shows only the celebration that wins by liturgical precedence; the other
    # observances of today (a memorial that gives way, a novena) go in today's column of the
    # Agenda. Both are decided here from the calendars, never by the session.
    lit = liturgy.masthead(liturgical_raw, ctx.date)
    md.liturgical_day, md.liturgical_commemoration, md.liturgical_notes = lit.day, lit.commemoration, lit.notes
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
