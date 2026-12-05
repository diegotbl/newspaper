"""Typst bridge: geometry, measuring and rendering.

Python never guesses how tall text is. It asks Typst to measure every piece
(each story in each size and style, the weather, the agenda...) with the exact
same fonts and widths used for printing, then plans the pages with those
numbers (see editor.py), renders, and checks the page count.
"""

from __future__ import annotations

import io
import json
from dataclasses import asdict, dataclass

import typst
from pypdf import PdfReader

from . import ROOT

TEMPLATE = ROOT / "templates" / "edition.typ"
FONTS = ROOT / "fonts"


@dataclass(frozen=True)
class Geometry:
    page_w: float = 210
    page_h: float = 297
    margin_x: float = 12
    margin_top: float = 15      # room for the running header on inside pages
    margin_bottom: float = 14   # room for the footer
    gutter: float = 5
    story_gap: float = 4.5      # separator between stories in a column
    block_gap: float = 4        # space between full-width blocks
    safety: float = 1.5         # slack kept free in every column

    @property
    def content_width(self) -> float:
        return self.page_w - 2 * self.margin_x

    @property
    def content_height(self) -> float:
        return self.page_h - self.margin_top - self.margin_bottom

    @property
    def col_width(self) -> float:
        return (self.content_width - 2 * self.gutter) / 3

    def as_dict(self) -> dict:
        d = asdict(self)
        d.update(content_width=self.content_width, content_height=self.content_height,
                 col_width=self.col_width)
        return d


def _compile_args(payload: dict) -> dict:
    return {
        "font_paths": [str(FONTS)],
        "ignore_system_fonts": True,
        "sys_inputs": {"data": json.dumps(payload, ensure_ascii=False, default=str)},
        "root": str(ROOT),
    }


def measure(geo: Geometry, style: str, meta: dict, candidates: dict, requests: list[dict]) -> dict[str, float]:
    """Return {request key: height in mm}."""
    payload = {"mode": "measure", "geo": geo.as_dict(), "style": style, "meta": meta,
               "candidates": candidates, "requests": requests}
    out = typst.query(str(TEMPLATE), "<m>", field="value", one=True, **_compile_args(payload))
    rows = json.loads(out) if isinstance(out, str) else out
    return {r["key"]: float(r["h"]) for r in rows}


def render(geo: Geometry, style: str, meta: dict, candidates: dict, plan: dict) -> bytes:
    payload = {"mode": "render", "geo": geo.as_dict(), "style": style, "meta": meta,
               "candidates": candidates, "plan": plan}
    return typst.compile(str(TEMPLATE), format="pdf", **_compile_args(payload))


def page_count(pdf: bytes) -> int:
    return len(PdfReader(io.BytesIO(pdf)).pages)
