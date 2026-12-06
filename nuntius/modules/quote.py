"""Quote of the day (script level).

Books live in data/quotes/<book>.json:
    {"book": "Caminho", "author": "São Josemaria Escrivá", "language": "pt",
     "points": [{"number": 1, "chapter": "Caráter", "text": "..."}]}

Two orders (module config `order`):
- sequential (default): the point after the last one actually printed, starting
  at the first point. A point skipped for lack of space is offered again the
  next day, because only printed quotes are recorded (`commit`).
- random: a pick seeded by the date, skipping points used in the last
  `avoid_repeat_days` and points too long for leftover space.
"""

from __future__ import annotations

import datetime as dt
import json
import random
from pathlib import Path

from .. import ROOT
from .. import state
from ..context import EditionContext
from ..contract import Body, Candidate, ModuleOutput

QUOTES_DIR = ROOT / "data" / "quotes"
MAX_CHARS = 600  # longer points rarely fit in leftover space


def load_book(name: str, base: Path = QUOTES_DIR) -> dict | None:
    path = base / f"{name}.json"
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def next_in_sequence(ctx: EditionContext, books: list[dict]) -> tuple[dict, dict] | None:
    """The point after the last printed one, before this edition's date.
    Books are read in order; after the last point of the last book, start over."""
    flat = [(b, p) for b in books for p in sorted(b["points"], key=lambda p: p["number"])]
    if not flat:
        return None
    earlier = [u for u in state.used_quotes() if dt.date.fromisoformat(u["date"]) < ctx.date]
    if not earlier:
        return flat[0]
    last = max(earlier, key=lambda u: u["date"])
    for i, (b, p) in enumerate(flat):
        if b["id"] == last["book"] and p["number"] == last["number"]:
            return flat[(i + 1) % len(flat)]
    return flat[0]


def pick(ctx: EditionContext, books: list[dict], avoid_days: int) -> tuple[dict, dict] | None:
    since = ctx.date - dt.timedelta(days=avoid_days)
    used = {(u["book"], u["number"]) for u in state.used_quotes(since)}
    pool = [
        (b, p)
        for b in books
        for p in b["points"]
        if (b["id"], p["number"]) not in used and len(p["text"]) <= MAX_CHARS
    ]
    if not pool:
        return None
    rng = random.Random(ctx.date.toordinal())
    return rng.choice(pool)


def run(ctx: EditionContext, module_cfg: dict, base: Path = QUOTES_DIR) -> ModuleOutput:
    now = dt.datetime.now(dt.timezone.utc)
    books = []
    for name in module_cfg.get("books", []):
        book = load_book(name, base)
        if book:
            book["id"] = name
            books.append(book)
    if not books:
        return ModuleOutput(module="quote", generated_at=now, status="skipped",
                            error="no quote books found in data/quotes (run scripts/import_caminho.py)")
    if module_cfg.get("order", "sequential") == "random":
        chosen = pick(ctx, books, module_cfg.get("avoid_repeat_days", 365))
    else:
        chosen = next_in_sequence(ctx, books)
    if not chosen:
        return ModuleOutput(module="quote", generated_at=now, status="skipped", error="every point was used recently")
    book, point = chosen
    cand = Candidate(
        id=f"quote-{book['id']}-{point['number']}",
        module="quote",
        kind="quote",
        title=book["book"],
        body=Body(short=point["text"]),
        data={"book": book["id"], "number": point["number"], "author": book["author"],
              "work": book["book"], "chapter": point.get("chapter")},
        relevance=0.3,
        reason="fills leftover space on the last page",
    )
    return ModuleOutput(module="quote", generated_at=now, candidates=[cand])
