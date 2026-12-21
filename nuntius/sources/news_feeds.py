"""News feeds (RSS 2.0, RSS 1.0/RDF and Atom) and plain article text.

The daily editor used to start every search from one outlet's front page, so
most stories came from the same place. This module reads every feed listed in
``modules.news.feeds`` and writes the recent headlines, grouped by outlet, to
``inputs/feeds_raw.json``. The editor picks stories from that list and spreads
them across outlets.

A feed whose host the network does not allow is reported with ``error`` set;
the editor then reads it with its own web tool. Nothing here writes copy: the
headlines only point the editor to articles, and every printed fact still comes
from the article itself.
"""

from __future__ import annotations

import datetime as dt
import email.utils
import html
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser

import requests

USER_AGENT = "Mozilla/5.0 (compatible; NuntiusAurorae/1.0; personal newspaper)"
NS = {
    "atom": "http://www.w3.org/2005/Atom",
    "rss1": "http://purl.org/rss/1.0/",
    "dc": "http://purl.org/dc/elements/1.1/",
}


# --- feeds --------------------------------------------------------------------

def _text(el, path: str, ns=NS) -> str:
    found = el.find(path, ns)
    return (found.text or "").strip() if found is not None and found.text else ""


def _clean(s: str, limit: int = 300) -> str:
    s = re.sub(r"<[^>]+>", " ", html.unescape(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= limit else s[:limit].rsplit(" ", 1)[0] + "…"


def _date(s: str) -> dt.datetime | None:
    s = (s or "").strip()
    if not s:
        return None
    try:
        d = email.utils.parsedate_to_datetime(s)          # RFC 822 (RSS 2.0)
    except (TypeError, ValueError):
        try:
            d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))   # ISO 8601 (Atom, dc:date)
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def parse_feed(xml: bytes | str) -> list[dict]:
    """Items of an RSS 2.0, RSS 1.0 (RDF) or Atom feed: title, url, published, summary."""
    root = ET.fromstring(xml)
    items = []
    if root.tag == f"{{{NS['atom']}}}feed":
        for e in root.findall("atom:entry", NS):
            link = e.find("atom:link[@rel='alternate']", NS)
            if link is None:                      # an Element with no children is falsy: no `or` here
                link = e.find("atom:link", NS)
            items.append({"title": _text(e, "atom:title"), "url": link.get("href", "") if link is not None else "",
                          "published": _text(e, "atom:published") or _text(e, "atom:updated"),
                          "summary": _text(e, "atom:summary") or _text(e, "atom:content")})
    else:
        nodes = root.findall("./channel/item") or root.findall("rss1:item", NS)
        for e in nodes:
            items.append({"title": _text(e, "title") or _text(e, "rss1:title"),
                          "url": _text(e, "link") or _text(e, "rss1:link"),
                          "published": _text(e, "pubDate") or _text(e, "dc:date"),
                          "summary": _text(e, "description") or _text(e, "rss1:description")})
    out = []
    for it in items:
        when = _date(it["published"])
        out.append({"title": _clean(it["title"], 200), "url": it["url"].strip(),
                    "published": when.isoformat() if when else None, "summary": _clean(it["summary"])})
    return [i for i in out if i["title"] and i["url"]]


def recent(items: list[dict], since: dt.datetime, limit: int) -> list[dict]:
    """Items published after ``since`` (undated items are kept), newest first."""
    keep = [i for i in items if i["published"] is None or dt.datetime.fromisoformat(i["published"]) >= since]
    keep.sort(key=lambda i: i["published"] or "", reverse=True)
    return keep[:limit]


def read_feeds(feeds: list[dict], since: dt.datetime, per_feed: int = 15, timeout: float = 20,
               now: dt.datetime | None = None) -> list[dict]:
    """One entry per feed: name, url, topics, items (or error).

    A feed with its own ``hours`` (an outlet that publishes a few times a week)
    looks back that far instead of ``since``.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    result = []
    for f in feeds:
        entry = {"name": f["name"], "feed": f["url"], "for": f.get("for", [])}
        try:
            r = session.get(f["url"], timeout=timeout)
            r.raise_for_status()
            start = now - dt.timedelta(hours=f["hours"]) if f.get("hours") else since
            entry["items"] = recent(parse_feed(r.content), start, per_feed)
        except Exception as exc:
            entry["error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
            entry["items"] = []
        result.append(entry)
    return result


# --- articles -------------------------------------------------------------------

class _Paragraphs(HTMLParser):
    """Collects <p> text, the <title>, and author/publisher meta tags."""

    SKIP = {"script", "style", "noscript", "nav", "footer", "aside", "figcaption", "form"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paras: list[str] = []
        self.meta: dict[str, str] = {}
        self._buf: list[str] | None = None
        self._skip = 0
        self._title: list[str] | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.SKIP:
            self._skip += 1
        elif tag == "p" and not self._skip:
            self._buf = []
        elif tag == "title":
            self._title = []
        elif tag == "meta":
            key = (a.get("property") or a.get("name") or "").lower()
            if key in ("og:title", "og:site_name", "author", "article:published_time", "og:url") and a.get("content"):
                self.meta.setdefault(key, a["content"].strip())

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag == "p" and self._buf is not None:
            text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
            if len(text) > 40:                                   # drop captions, buttons, bylines
                self.paras.append(text)
            self._buf = None
        elif tag == "title" and self._title is not None:
            self.meta.setdefault("title", "".join(self._title).strip())
            self._title = None

    def handle_data(self, data):
        if self._buf is not None:
            self._buf.append(data)
        if self._title is not None:
            self._title.append(data)


def article_text(page: str) -> dict:
    p = _Paragraphs()
    p.feed(page)
    return {"title": p.meta.get("og:title") or p.meta.get("title", ""),
            "site": p.meta.get("og:site_name", ""), "author": p.meta.get("author", ""),
            "published": p.meta.get("article:published_time", ""), "paragraphs": p.paras}


def fetch_article(url: str, timeout: float = 20) -> dict:
    r = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout)
    r.raise_for_status()
    return {"url": r.url, **article_text(r.text)}
