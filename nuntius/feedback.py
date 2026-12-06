"""Reader feedback: the vote sheet and the interest profile.

The paper ends with a vote sheet (one row per printed story: code, MORE, LESS,
plus "more about" / "less about" lines). The reader marks it with a pen and,
later in the day, e-mails a photo of it to himself. The next morning the
Claude session finds the photo, reads the marks and writes
`inputs/votes_raw.json`:

    {"edition": 4,                       # the edition number printed on the sheet
     "votes": [{"code": "3", "vote": "more"}, {"code": "5", "vote": "less"},
               {"code": "6", "vote": "weak"}],   # weak: good subject, poor story
     "more_about": ["lithium prices"], "less_about": ["football"],
     "unclear": ["No. 6: both boxes ticked"], "source": "<gmail message id>"}

`python -m nuntius feedback` maps the codes to the stories of that edition
(editions/<date>/edition.json), updates the interest profile and records the
sheet so it is never applied twice.

The profile, `state/interests.yaml`, stays small and readable; edit it by hand
whenever you like:

    topics:   {world: 1.0, church: 1.1}      # multiplies a story's relevance (0.5..1.5)
    tags:     {ukraine: 0.3, football: -0.6} # -1..1, nudges stories carrying the tag
    more_about: [{text: "lithium prices", since: 2026-12-09}]   # extra searches
    less_about: [{text: "football", since: 2026-12-09}]         # avoid
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import yaml

from . import state

TOPIC_STEP, TOPIC_MIN, TOPIC_MAX = 0.05, 0.5, 1.5
TAG_STEP, TAG_MIN, TAG_MAX = 0.2, -1.0, 1.0
TAG_WEIGHT = 0.15      # how far the tag score can move relevance (out of 1)
REQUEST_DAYS = 30      # "more about" / "less about" requests expire after this


def profile_path() -> Path:
    return state.STATE_DIR / "interests.yaml"


def load_profile() -> dict:
    path = profile_path()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else None
    data = data or {}
    data.setdefault("topics", {})
    data.setdefault("tags", {})
    data.setdefault("more_about", [])
    data.setdefault("less_about", [])
    return data


HEADER = """# Reader's interest profile, learnt from the vote sheets (see nuntius/feedback.py).
# Edit freely. topics: relevance multiplier (0.5-1.5). tags: -1..1.
# more_about / less_about: requests written on the sheet; they expire after 30 days.
"""


def save_profile(p: dict) -> None:
    state.STATE_DIR.mkdir(parents=True, exist_ok=True)
    p = {**p, "topics": dict(sorted(p["topics"].items())), "tags": dict(sorted(p["tags"].items()))}
    profile_path().write_text(HEADER + yaml.safe_dump(p, allow_unicode=True, sort_keys=False), encoding="utf-8")


def _clamp(v: float, lo: float, hi: float) -> float:
    return round(max(lo, min(hi, v)), 3)


def active_requests(p: dict, kind: str, today: dt.date) -> list[str]:
    out = []
    for r in p.get(kind, []):
        since = r["since"] if isinstance(r["since"], dt.date) else dt.date.fromisoformat(str(r["since"]))
        if (today - since).days <= REQUEST_DAYS:
            out.append(r["text"])
    return out


# --- applying a sheet ---------------------------------------------------------

def find_edition(number: int, editions_dir: Path) -> dict | None:
    for path in sorted(editions_dir.glob("*/edition.json"), reverse=True):
        rec = json.loads(path.read_text(encoding="utf-8"))
        if rec.get("number") == number:
            return rec
    return None


def apply(raw: dict, editions_dir: Path, today: dt.date) -> dict:
    """Apply one vote sheet. Returns a receipt (also stored in state/feedback.json)."""
    number = int(raw["edition"])
    log = state.feedback_log()
    if any(e["edition"] == number for e in log):
        return {"edition": number, "status": "already applied"}
    rec = find_edition(number, editions_dir)
    if rec is None:
        return {"edition": number, "status": "unknown edition"}
    by_code = {str(s.get("code")): s for s in rec["stories"] if s.get("code")}
    p = load_profile()
    applied, unknown = [], []
    for v in raw.get("votes", []):
        story = by_code.get(str(v["code"]))
        kind = str(v.get("vote", "")).lower()
        sign = {"more": 1, "less": -1, "weak": 0}.get(kind)
        if story is None or sign is None:
            unknown.append(str(v["code"]))
            continue
        if sign == 0:   # the subject is fine, the story was not: keep the profile, note the sources
            applied.append({"code": str(v["code"]), "vote": "weak", "title": story["title"],
                            "url": story.get("url")})
            continue
        if story.get("topic"):
            t = story["topic"]
            p["topics"][t] = _clamp(p["topics"].get(t, 1.0) + sign * TOPIC_STEP, TOPIC_MIN, TOPIC_MAX)
        for tag in story.get("tags") or []:
            p["tags"][tag] = _clamp(p["tags"].get(tag, 0.0) + sign * TAG_STEP, TAG_MIN, TAG_MAX)
        applied.append({"code": str(v["code"]), "vote": kind, "title": story["title"]})
    for kind in ("more_about", "less_about"):
        known = {r["text"].lower() for r in p[kind]}
        for text in raw.get(kind, []):
            if text.strip() and text.lower() not in known:
                p[kind].append({"text": text.strip(), "since": today.isoformat()})
    # drop expired requests
    for kind in ("more_about", "less_about"):
        p[kind] = [r for r in p[kind] if (today - dt.date.fromisoformat(str(r["since"]))).days <= REQUEST_DAYS]
    save_profile(p)
    receipt = {"edition": number, "status": "applied", "applied_on": today.isoformat(),
               "votes": applied, "unknown_codes": unknown, "unclear": raw.get("unclear", []),
               "more_about": raw.get("more_about", []), "less_about": raw.get("less_about", []),
               "source": raw.get("source")}
    state.record_feedback(receipt)
    return receipt


def receipt_line(r: dict) -> str:
    """One line printed on the next vote sheet, so the reader can check what was understood."""
    n = {k: sum(1 for v in r["votes"] if v["vote"] == k) for k in ("more", "less", "weak")}
    parts = [f"Read from your sheet of No. {r['edition']}: {n['more']} more, {n['less']} less, {n['weak']} weak"]
    if r.get("more_about"):
        parts.append("more about " + ", ".join(r["more_about"]))
    if r.get("less_about"):
        parts.append("less about " + ", ".join(r["less_about"]))
    if r.get("unclear") or r.get("unknown_codes"):
        parts.append("could not read " + ", ".join(r.get("unclear", []) + [f"No. {c}" for c in r.get("unknown_codes", [])]))
    return "; ".join(parts) + "."


# --- recommendation -------------------------------------------------------------

def adjusted_relevance(relevance: float, topic: str | None, tags: list[str], p: dict) -> float:
    """Base relevance (the session's news judgment) nudged by the reader's profile."""
    w = float(p["topics"].get(topic, 1.0)) if topic else 1.0
    scores = [float(p["tags"][t]) for t in tags if t in p["tags"]]
    nudge = TAG_WEIGHT * (sum(scores) / len(scores)) if scores else 0.0
    return round(max(0.0, min(1.0, relevance * w + nudge)), 3)


def profile_summary(p: dict, today: dt.date, n: int = 8) -> dict:
    """What the news search should know (printed in `nuntius context`)."""
    tags = sorted(p["tags"].items(), key=lambda kv: kv[1])
    return {
        "topic_weights": p["topics"],
        "liked_tags": [t for t, v in reversed(tags) if v > 0][:n],
        "disliked_tags": [t for t, v in tags if v < 0][:n],
        "more_about": active_requests(p, "more_about", today),
        "less_about": active_requests(p, "less_about", today),
    }
