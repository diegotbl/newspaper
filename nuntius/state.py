"""Persistent state kept in the repository (state/*.json).

State is written only after an edition is closed (`nuntius commit`).
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from . import ROOT

STATE_DIR = ROOT / "state"


def _load(name: str) -> list[dict]:
    path = STATE_DIR / name
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def _save(name: str, items: list[dict]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    (STATE_DIR / name).write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def normalize_key(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# --- news ---------------------------------------------------------------

def published_news(since: dt.date | None = None) -> list[dict]:
    items = _load("published_news.json")
    if since:
        items = [i for i in items if dt.date.fromisoformat(i["date"]) >= since]
    return items


def record_news(date: dt.date, stories: list[dict]) -> None:
    items = [i for i in _load("published_news.json") if i["date"] != date.isoformat()]
    items.extend({"date": date.isoformat(), **s} for s in stories)
    _save("published_news.json", items)


# --- quotes ---------------------------------------------------------------

def used_quotes(since: dt.date | None = None) -> list[dict]:
    items = _load("published_quotes.json")
    if since:
        items = [i for i in items if dt.date.fromisoformat(i["date"]) >= since]
    return items


def record_quote(date: dt.date, book: str, number: int) -> None:
    items = [i for i in _load("published_quotes.json") if i["date"] != date.isoformat()]
    items.append({"date": date.isoformat(), "book": book, "number": number})
    _save("published_quotes.json", items)


# --- study desk ------------------------------------------------------------

def published_study() -> list[dict]:
    return _load("published_study.json")


def record_study(date: dt.date, lesson: dict) -> None:
    """Keep what the next lesson needs: the topic (not repeated) and the question to answer."""
    items = [i for i in _load("published_study.json") if i["date"] != date.isoformat()]
    items.append({"date": date.isoformat(), **{k: lesson[k] for k in ("track", "topic", "title", "question", "answer")}})
    items.sort(key=lambda i: i["date"])
    _save("published_study.json", items)


# --- editions -------------------------------------------------------------

def editions() -> list[dict]:
    return _load("editions.json")


def record_edition(entry: dict) -> None:
    items = [i for i in _load("editions.json") if i["date"] != entry["date"]]
    items.append(entry)
    items.sort(key=lambda i: i["date"])
    _save("editions.json", items)


# --- places (geocoding cache for travel detection) ---------------------------

def places() -> dict[str, dict]:
    path = STATE_DIR / "places.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def save_place(key: str, place: dict) -> None:
    items = places()
    items[key] = place
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    (STATE_DIR / "places.json").write_text(json.dumps(items, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
                                           encoding="utf-8")


# --- reader feedback (vote sheets already applied) -----------------------------

def feedback_log() -> list[dict]:
    return _load("feedback.json")


def record_feedback(receipt: dict) -> None:
    items = [i for i in feedback_log() if i["edition"] != receipt["edition"]]
    items.append(receipt)
    _save("feedback.json", items)
