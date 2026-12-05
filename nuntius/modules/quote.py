"""Quote of the day (script level).

Books live in data/quotes/<book>.json:
    {"book": "Caminho", "author": "São Josemaria Escrivá", "language": "pt",
     "points": [{"number": 1, "chapter": "Caráter", "text": "..."}]}

The pick is deterministic for a given date (seeded), skips points used in the
last `avoid_repeat_days`, and prefers short points so it fits the leftover
space at the end of the paper.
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
    chosen = pick(ctx, books, module_cfg.get("avoid_repeat_days", 365))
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
