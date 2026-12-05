#!/usr/bin/env python3
"""One-off import of "Caminho" (São Josemaria Escrivá) in Portuguese from escriva.org.

Personal use only: the text stays in this private repository and is never
published. Run it once from a machine that can reach escriva.org:

    pip install requests beautifulsoup4
    python scripts/import_caminho.py            # writes data/quotes/caminho.json

The site lists the chapters at /pt-br/camino/ and each chapter page has the
points as <h2> headings with the point number followed by the text paragraphs.
The parser is defensive: it checks that it found 999 points and reports gaps.
"""

from __future__ import annotations

import json
import re
import sys
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://escriva.org"
INDEX = f"{BASE}/pt-br/camino/"
OUT = Path(__file__).resolve().parent.parent / "data" / "quotes" / "caminho.json"
HEADERS = {"User-Agent": "nuntius-aurorae-personal-import/0.1"}


def get(url: str) -> BeautifulSoup:
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return BeautifulSoup(resp.text, "html.parser")


def chapter_links(index: BeautifulSoup) -> list[str]:
    links: list[str] = []
    for a in index.select("a[href]"):
        href = a["href"]
        if not href.startswith("http"):
            href = BASE + href
        if re.fullmatch(rf"{re.escape(INDEX)}[a-z0-9-]+/", href) and href not in links:
            links.append(href)
    return links


def parse_chapter(soup: BeautifulSoup) -> tuple[str, list[dict]]:
    title_el = soup.find("h1")
    chapter = title_el.get_text(" ", strip=True) if title_el else ""
    points: list[dict] = []
    for h2 in soup.find_all("h2"):
        m = re.match(r"^\s*(\d{1,3})\s*$", h2.get_text(" ", strip=True))
        if not m:
            continue
        paras = []
        for sib in h2.find_next_siblings():
            if sib.name in ("h1", "h2"):
                break
            if sib.name == "p":
                text = sib.get_text(" ", strip=True)
                if text:
                    paras.append(text)
        if paras:
            points.append({"number": int(m.group(1)), "chapter": chapter, "text": "\n\n".join(paras)})
    return chapter, points


def main() -> int:
    links = chapter_links(get(INDEX))
    print(f"{len(links)} chapters found")
    points: dict[int, dict] = {}
    for url in links:
        chapter, pts = parse_chapter(get(url))
        print(f"  {chapter or url}: {len(pts)} points")
        for p in pts:
            points[p["number"]] = p
        time.sleep(1)  # be gentle with the site
    missing = [n for n in range(1, 1000) if n not in points]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({
        "book": "Caminho",
        "author": "São Josemaria Escrivá",
        "language": "pt",
        "source": INDEX,
        "points": [points[n] for n in sorted(points)],
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {len(points)} points to {OUT}")
    if missing:
        print(f"WARNING: {len(missing)} points missing, e.g. {missing[:10]}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
