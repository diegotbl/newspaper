"""The Study Desk: one short lesson on Tuesdays (commodities) and Thursdays (data).

Three steps, like the e-mail module (script, then the Claude session, then script):

1. ``python -m nuntius study-plan`` picks today's topic and writes ``inputs/study_plan.json``:
   the track of the weekday (``modules.study.tracks``), then the first lesson of that track
   not yet printed, taken first from the weekly focus (``state/study_focus.yaml``) and
   otherwise from the syllabus order (``config/study_syllabus.yaml``). It also carries the
   question of the last printed lesson, so today's block can give its answer.
2. The session writes ``inputs/study_raw.json`` from public sources it fetched (see
   prompts/daily-edition.md): title, concept, example, in_the_data, question, answer, sources.
3. ``python -m nuntius study`` checks the lesson (topic, word limits, sources), measures it
   through Typst (at most ``max_height_fraction`` of a page) and writes ``inputs/study.json``.

The weekly focus file is written outside this repository by a step that reads the reader's
private work notes. So it may hold nothing but syllabus ids, in exactly this shape
(``check_focus`` enforces it; an invalid file is ignored):

    week_of: 2026-12-07
    commodities: [charter-types, laycan-and-demurrage]
    data: [extraction-evaluation]
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

import yaml

from .. import ROOT
from .. import state
from ..context import EditionContext
from ..contract import Candidate, ModuleOutput

SYLLABUS = ROOT / "config" / "study_syllabus.yaml"
WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

# word limits per field (the block must stay within half a page)
LIMITS = {"title": 10, "concept": 120, "example": 90, "in_the_data": 60, "question": 30, "answer": 45}
CODE_MAX_LINES = 8
CODE_MAX_CHARS = 64          # per line, so a line fits the column without wrapping
FOCUS_MAX_IDS = 3
FOCUS_MAX_AGE_DAYS = 7


# --- syllabus and focus ---------------------------------------------------------

def load_syllabus(path: Path = SYLLABUS) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))["tracks"]


def lesson(syllabus: dict, track: str, lesson_id: str) -> dict | None:
    return next((x for x in syllabus[track]["lessons"] if x["id"] == lesson_id), None)


_FOCUS_LINES = (
    re.compile(r"^week_of: (\d{4}-\d{2}-\d{2})$"),
    re.compile(r"^(commodities|data): \[([a-z0-9-]+(?:, [a-z0-9-]+)*)?\]$"),
)


def check_focus(text: str, syllabus: dict) -> dict:
    """Parse the focus file, or raise ValueError. Line by line on purpose: comments, extra keys
    or any free text are refused, so private notes can never travel inside this file."""
    lines = [ln.rstrip() for ln in text.strip().splitlines()]
    out: dict = {}
    for ln in lines:
        m = _FOCUS_LINES[0].match(ln)
        if m and "week_of" not in out:
            out["week_of"] = dt.date.fromisoformat(m.group(1))
            continue
        m = _FOCUS_LINES[1].match(ln)
        if m and m.group(1) not in out:
            ids = m.group(2).split(", ") if m.group(2) else []
            if len(ids) > FOCUS_MAX_IDS:
                raise ValueError(f"{m.group(1)}: at most {FOCUS_MAX_IDS} ids")
            unknown = [i for i in ids if lesson(syllabus, m.group(1), i) is None]
            if unknown:
                raise ValueError(f"{m.group(1)}: not in the syllabus: {', '.join(unknown)}")
            out[m.group(1)] = ids
            continue
        raise ValueError(f"line not allowed in the focus file: {ln[:40]!r}")
    if "week_of" not in out:
        raise ValueError("week_of is missing")
    return out


def load_focus(date: dt.date, syllabus: dict, path: Path | None = None) -> tuple[dict | None, str]:
    """(focus, note). The focus counts only from its week_of for FOCUS_MAX_AGE_DAYS days."""
    path = path or state.STATE_DIR / "study_focus.yaml"
    if not path.exists():
        return None, "no weekly focus"
    try:
        focus = check_focus(path.read_text(encoding="utf-8"), syllabus)
    except ValueError as exc:
        return None, f"weekly focus ignored ({exc})"
    age = (date - focus["week_of"]).days
    if not 0 <= age < FOCUS_MAX_AGE_DAYS:
        return None, f"weekly focus of {focus['week_of']} is not for this week"
    return focus, f"weekly focus of {focus['week_of']}"


# --- choosing today's lesson ------------------------------------------------------

def track_of(date: dt.date, module_cfg: dict) -> str | None:
    tracks = module_cfg.get("tracks", {"tue": "commodities", "thu": "data"})
    return tracks.get(WEEKDAYS[date.weekday()])


def plan(date: dt.date, module_cfg: dict, syllabus: dict | None = None, focus_path: Path | None = None) -> dict:
    syllabus = syllabus or load_syllabus()
    track = track_of(date, module_cfg)
    if track is None:
        raise ValueError(f"no study track on {date:%A}")
    done = [s for s in state.published_study() if s["date"] < date.isoformat()]
    taught = {s["topic"] for s in done if s["track"] == track}
    focus, note = load_focus(date, syllabus, focus_path)
    order = [x["id"] for x in syllabus[track]["lessons"]]
    chosen, why = None, "syllabus order"
    for i in (focus or {}).get(track, []):
        if i not in taught:
            chosen, why = i, note
            break
    if chosen is None:
        chosen = next((i for i in order if i not in taught), None)
    if chosen is None:  # every lesson taught: start again from the one printed longest ago
        last = {s["topic"]: s["date"] for s in done if s["track"] == track}
        chosen = min(order, key=lambda i: last.get(i, ""))
        why = "syllabus finished, starting over"
    prev = max(done, key=lambda s: s["date"]) if done else None
    les = lesson(syllabus, track, chosen)
    return {
        "date": date.isoformat(),
        "track": track,
        "track_label": syllabus[track].get("label", track.title()),
        "lesson_no": sum(1 for s in done if s["track"] == track) + 1,
        "topic": chosen,
        "title": les["title"],
        "angle": les["angle"],
        "why": why,
        "focus_note": note,
        "previous": {"question": prev["question"], "answer": prev["answer"], "title": prev["title"]} if prev else None,
        "limits_words": LIMITS,
        "code_max_lines": CODE_MAX_LINES,
    }


# --- the lesson ---------------------------------------------------------------------

def words(s: str) -> int:
    return len(s.split())


def check_lesson(raw: dict, p: dict) -> list[str]:
    problems = []
    if raw.get("topic") != p["topic"]:
        problems.append(f"topic must be '{p['topic']}' (today's plan), got {raw.get('topic')!r}")
    for k, n in LIMITS.items():
        v = raw.get(k)
        if not isinstance(v, str) or not v.strip():
            problems.append(f"{k} is missing")
        elif words(v) > n:
            problems.append(f"{k}: {words(v)} words, at most {n}")
    code = raw.get("code")
    if code:
        lines = code.rstrip("\n").split("\n")
        if len(lines) > CODE_MAX_LINES:
            problems.append(f"code: {len(lines)} lines, at most {CODE_MAX_LINES}")
        if any(len(x) > CODE_MAX_CHARS for x in lines):
            problems.append(f"code: lines longer than {CODE_MAX_CHARS} characters")
    srcs = raw.get("sources") or []
    if not any(isinstance(s, dict) and s.get("name") and s.get("url") for s in srcs):
        problems.append("sources: at least one {name, url} that was fetched")
    return problems


def candidate(raw: dict, p: dict) -> Candidate:
    data = {
        "track": p["track"], "track_label": p["track_label"], "lesson_no": p["lesson_no"],
        "topic": p["topic"], "title": raw["title"].strip(),
        "concept": raw["concept"].strip(), "example": raw["example"].strip(),
        "code": (raw.get("code") or "").rstrip("\n") or None,
        "in_the_data": raw["in_the_data"].strip(),
        "question": raw["question"].strip(), "answer": raw["answer"].strip(),
        "previous": p.get("previous"),
        "sources": [{"name": s["name"], "url": s["url"]} for s in raw["sources"] if s.get("name") and s.get("url")],
    }
    return Candidate(id=f"study-{p['topic']}", module="study", kind="study", title="The Study Desk",
                     data=data, relevance=0.6, reason=f"study lesson ({p['why']})",
                     sources=data["sources"])


def max_height(module_cfg: dict) -> float:
    from ..layout import Geometry
    return Geometry().content_height * float(module_cfg.get("max_height_fraction", 0.5))


def measure_height(cand: Candidate, style: str) -> float:
    from ..layout import Geometry, measure
    c = cand.model_dump(exclude_none=True)
    h = measure(Geometry(), style, {}, {cand.id: c},
                [{"key": "s", "kind": "study", "id": cand.id, "size": "long", "width": "full"}])
    return h["s"]


def run(ctx: EditionContext, module_cfg: dict, style: str = "classic") -> ModuleOutput:
    now = dt.datetime.now(dt.timezone.utc)
    plan_file, raw_file = ctx.inputs / "study_plan.json", ctx.inputs / "study_raw.json"
    try:
        p = json.loads(plan_file.read_text(encoding="utf-8")) if plan_file.exists() else plan(ctx.date, module_cfg)
        if not raw_file.exists():
            raise ValueError("no study_raw.json (the lesson was not written)")
        raw = json.loads(raw_file.read_text(encoding="utf-8"))
        problems = check_lesson(raw, p)
        if problems:
            raise ValueError("; ".join(problems))
        cand = candidate(raw, p)
        h, cap = measure_height(cand, style), max_height(module_cfg)
        if h > cap:
            raise ValueError(f"the lesson is {h:.0f} mm tall, at most {cap:.0f} mm: shorten it")
        cand.data["height_mm"] = round(h, 1)
    except Exception as exc:  # a failing module never stops the edition
        return ModuleOutput(module="study", generated_at=now, status="error", error=f"{type(exc).__name__}: {exc}")
    return ModuleOutput(module="study", generated_at=now, candidates=[cand])
