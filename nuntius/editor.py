"""The editor: deterministic rules, then page planning with measured heights.

Layer 1 (rules, here): eligibility by frequency, required modules, news limits,
no repeated news, hard limit of pages.
Layer 2 (judgment, the Claude session): lead story, order, front template.
It arrives as inputs/editorial.json and is optional.

Planning picks one front template from the catalog (`lead`, `trio`), fills its
blocks with whole stories and fixed sizes, then stacks the inside pages:
news continued (unless the news is front-page only) -> weather -> agenda ->
extras (e-mail, exchange rates, weight, ...) -> quote (only if there is room
left) -> vote sheet, always the last block of the paper.
If the result is longer than `max_pages`, it shrinks or drops content, never
adds a page. Only the news may be shrunk or lose stories. Every other module
is never cut: it prints whole or, if optional, not at all. Optional modules
(today only the quote) appear only when there is room; the rest (weather,
agenda, e-mail, exchange rates, weight, votes) always print, at full size.
"""

from __future__ import annotations

import copy
import datetime as dt
import json
from dataclasses import dataclass, field

from .config import Config
from .context import EditionContext
from .contract import SIZES, Candidate, Editorial, ModuleOutput
from .layout import Geometry, measure, page_count, render
from .state import normalize_key, published_news

FRONT_TEMPLATES = ("lead", "trio")


# ---------------------------------------------------------------------------
# Layer 1: rules
# ---------------------------------------------------------------------------

WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")


def module_due(cfg: Config, module: str, date: dt.date, candidate: Candidate | None = None,
               history: list[dict] | None = None) -> bool:
    """Frequency rule.

    Formats (``modules.<name>.frequency``):
      daily | if_space
      {weekdays: [wed]}         fixed days of the week
      {times_per_week: 2}       until printed N times in the current week (Mon-Sun)
      {every_days: 3}           at least X days since it was last printed
    Exception trigger: with ``exception_relevance: 0.9``, a candidate at least that
    relevant is printed on any day (e.g. the dollar moved more than 3% in a week).
    ``history`` is state/editions.json (each entry lists the modules it printed).
    """
    m = cfg.module(module)
    if not m.get("enabled", True):
        return False
    threshold = m.get("exception_relevance")
    if candidate is not None and threshold is not None and candidate.relevance >= threshold:
        return True
    freq = m.get("frequency", "daily")
    if freq in ("daily", "if_space") or not isinstance(freq, dict):
        return True
    if history is None:
        from .state import editions
        history = editions()
    printed = sorted(dt.date.fromisoformat(e["date"]) for e in history
                     if module in e.get("modules", []) and dt.date.fromisoformat(e["date"]) < date)
    if "weekdays" in freq:
        return WEEKDAYS[date.weekday()] in [d[:3].lower() for d in freq["weekdays"]]
    if "times_per_week" in freq:
        monday = date - dt.timedelta(days=date.weekday())
        return sum(1 for d in printed if d >= monday) < int(freq["times_per_week"])
    if "every_days" in freq:
        return not printed or (date - printed[-1]).days >= int(freq["every_days"])
    return True


def story_key(c: Candidate) -> str:
    return c.dedupe_key or normalize_key(c.sources[0].url if c.sources and c.sources[0].url else c.title)


def select_stories(cfg: Config, ctx: EditionContext, news: ModuleOutput | None,
                   editorial: Editorial, log: list[str]) -> list[Candidate]:
    if not news or news.status != "ok":
        return []
    ncfg = cfg.module("news")
    since = ctx.date - dt.timedelta(days=ncfg.get("avoid_repeat_days", 14))
    seen = {i["key"] for i in published_news(since) if i["date"] != ctx.date.isoformat()}
    stories = []
    for c in news.candidates:
        if c.kind != "story":
            continue
        if story_key(c) in seen:
            log.append(f"news: dropped '{c.title}' (already published)")
            continue
        stories.append(c)
    if ncfg.get("recommendation", True):
        from .feedback import adjusted_relevance, load_profile
        profile = load_profile()
        for c in stories:
            new = adjusted_relevance(c.relevance, c.topic, c.tags, profile)
            if new != c.relevance:
                log.append(f"news: '{c.title}' relevance {c.relevance:.2f} -> {new:.2f} (reader profile)")
                c.relevance = new
    order = {sid: i for i, sid in enumerate(editorial.story_order)}
    stories.sort(key=lambda c: (order.get(c.id, len(order)), -c.relevance))
    if editorial.lead_id:
        stories.sort(key=lambda c: c.id != editorial.lead_id)
    limit = ncfg.get("max_stories", 8)
    if len(stories) > limit:
        log.append(f"news: kept {limit} of {len(stories)} stories (max_stories)")
        stories = stories[:limit]
    return stories


# ---------------------------------------------------------------------------
# Layer 2 support: planning with measured heights
# ---------------------------------------------------------------------------

@dataclass
class Col:
    cap: float
    items: list[dict] = field(default_factory=list)
    used: float = 0.0
    first_style: str = "normal"

    def need(self, h: float, gap: float) -> float:
        return h + (gap if self.items else 0)

    def fits(self, h: float, gap: float) -> bool:
        return self.used + self.need(h, gap) <= self.cap

    def add(self, item: dict, h: float, gap: float) -> None:
        self.used += self.need(h, gap)
        self.items.append(item)


class Planner:
    def __init__(self, geo: Geometry, style: str, meta: dict, cands: dict[str, dict],
                 stories: list[Candidate], weather: Candidate | None, agenda: Candidate | None,
                 quote: Candidate | None, max_pages: int, extras: list[Candidate] | None = None,
                 news_front_only: bool = False):
        self.geo, self.style, self.meta, self.cands = geo, style, meta, cands
        self.news_front_only = news_front_only   # the news never leaves the front page
        self.stories, self.weather, self.agenda, self.quote = stories, weather, agenda, quote
        self.max_pages = max_pages
        self.extras = list(extras or [])   # full-width blocks after the agenda, in order
        self.h: dict[str, float] = {}
        self.log: list[str] = []

    # -- measuring ---------------------------------------------------------

    @staticmethod
    def key(kind: str, id_: str, size: str = "-", style: str = "-", extra: str = "") -> str:
        return f"{kind}|{id_}|{size}|{style}|{extra}"

    def n_paras(self, c: Candidate, size: str = "long") -> int:
        return len([p for p in c.body.get(size).split("\n\n") if p.strip()])

    def measure_all(self) -> None:
        reqs: list[dict] = [
            {"key": "masthead", "kind": "masthead", "width": "full"},
            {"key": "news-header", "kind": "news-header", "title": "More News", "width": "full"},
        ]
        if self.meta.get("summary"):
            reqs.append({"key": "brief", "kind": "brief", "width": "full"})
        for i, c in enumerate(self.stories):
            for size in SIZES:
                for style, width in (("normal", "col"), ("top", "col"), ("lead", "wide")):
                    reqs.append({"key": self.key("story", c.id, size, style), "kind": "story",
                                 "id": c.id, "size": size, "style": style, "width": width})
            if i < 3:  # possible leads: measure jump splits of the long version
                n = self.n_paras(c)
                for k in range(1, n):
                    reqs.append({"key": self.key("story", c.id, "long", "lead", f"first{k}"), "kind": "story",
                                 "id": c.id, "size": "long", "style": "lead", "width": "wide",
                                 "paras_limit": k, "jump": "Continued on page 2"})
                    reqs.append({"key": self.key("story", c.id, "long", "cont", f"from{k}"), "kind": "story",
                                 "id": c.id, "size": "long", "style": "cont", "width": "col", "paras_from": k})
        for c in (self.weather, self.agenda, *self.extras):
            if c:
                for size in SIZES:
                    reqs.append({"key": self.key(c.kind, c.id, size), "kind": c.kind, "id": c.id,
                                 "size": size, "width": "full"})
        if self.quote:
            reqs.append({"key": self.key("quote", self.quote.id), "kind": "quote", "id": self.quote.id,
                         "width": "full"})
        self.h = measure(self.geo, self.style, self.meta, self.cands, reqs)

    def mh(self, item: dict) -> float:
        """Height of an arbitrary item, measured through Typst on demand (cached)."""
        key = "item|" + json.dumps(item, sort_keys=True)
        if key not in self.h:
            self.h.update(measure(self.geo, self.style, self.meta, self.cands, [{**item, "key": key}]))
        return self.h[key]

    def sh(self, c: Candidate, size: str, style: str) -> float:
        return self.h[self.key("story", c.id, size, style)]

    # -- front page --------------------------------------------------------

    def front_height(self) -> float:
        g = self.geo
        h = self.h["masthead"] + g.block_gap
        if "brief" in self.h:
            h += self.h["brief"] + g.block_gap
        return g.content_height - h - g.safety

    @staticmethod
    def item(c: Candidate, size: str, style: str, **kw) -> dict:
        return {"kind": "story", "id": c.id, "size": size, "style": style,
                "width": "wide" if style == "lead" else "col", **kw}

    def fill_columns(self, cols: list[Col], pool: list[Candidate], sizes=("medium", "short")) -> list[Candidate]:
        """Place whole stories greedily in the emptiest column. Returns leftovers."""
        gap = self.geo.story_gap
        left: list[Candidate] = []
        for c in pool:
            placed = False
            for size in sizes:
                order = sorted(cols, key=lambda col: col.used - col.cap)  # most free space first
                for col in order:
                    style = col.first_style if not col.items else "normal"
                    h = self.sh(c, size, style)
                    if col.fits(h, gap):
                        col.add(self.item(c, size, style), h, gap)
                        placed = True
                        break
                if placed:
                    break
            if not placed:
                left.append(c)
        return left

    def upgrade(self, cols: list[Col]) -> None:
        """Use leftover space in a column to give its stories a longer version."""
        gap = self.geo.story_gap
        for col in cols:
            for it in col.items:
                if it.get("paras_limit") is not None or it["style"] == "lead":
                    continue
                c = next(s for s in self.stories if s.id == it["id"])
                for bigger in SIZES[SIZES.index(it["size"]) + 1:]:
                    delta = self.sh(c, bigger, it["style"]) - self.sh(c, it["size"], it["style"])
                    if col.used + delta <= col.cap:
                        col.used += delta
                        it["size"] = bigger

    def front_lead(self, allow_jump: bool = True) -> tuple[dict, list[Candidate], dict | None, float, float]:
        g, H = self.geo, self.front_height()
        lead, rest = self.stories[0], self.stories[1:]
        max_lead = H * 0.58
        jump_cont = None
        lead_item, lead_h = None, 0.0
        if self.sh(lead, "long", "lead") <= max_lead:
            lead_item, lead_h = self.item(lead, "long", "lead"), self.sh(lead, "long", "lead")
        else:
            for k in range(self.n_paras(lead) - 1 if allow_jump else 0, 1, -1):  # keep >= 2 paragraphs on the front
                h = self.h.get(self.key("story", lead.id, "long", "lead", f"first{k}"))
                if h is not None and h <= max_lead:
                    lead_item = self.item(lead, "long", "lead", paras_limit=k, jump="Continued on page 2")
                    lead_h = h
                    jump_cont = self.item(lead, "long", "cont", paras_from=k)
                    jump_cont["_h"] = self.h[self.key("story", lead.id, "long", "cont", f"from{k}")]
                    break
            if lead_item is None:
                for size in ("medium", "short"):
                    if self.sh(lead, size, "lead") <= max_lead or size == "short":
                        lead_item, lead_h = self.item(lead, size, "lead"), self.sh(lead, size, "lead")
                        break
        sub_cap = H - lead_h - g.story_gap
        right = Col(cap=H, first_style="top")
        subs = [Col(cap=sub_cap), Col(cap=sub_cap)] if sub_cap > 30 else []
        left = self.fill_columns([right, *subs], rest)
        self.upgrade([right, *subs])
        cols = [{"top": [lead_item], "sub": [s.items for s in subs]} if subs else {"items": [lead_item]},
                {"items": right.items}]
        if not subs:
            cols[0] = {"items": [lead_item]}
        block = {"type": "columns", "cols": cols, "widths": ["wide", "col"]}
        used = lead_h + right.used + sum(s.used for s in subs)
        cap = H * 2 + (sub_cap * 2 if subs else 0) - (H if not subs else 0)
        return block, left, jump_cont, used, max(cap, 1)

    def front_trio(self) -> tuple[dict, list[Candidate], dict | None, float, float]:
        H = self.front_height()
        cols = [Col(cap=H, first_style="top") for _ in range(3)]
        # the three most relevant stories open each column, in long/medium size
        top, rest = self.stories[:3], self.stories[3:]
        left_top = self.fill_columns(cols, top, sizes=("long", "medium", "short"))
        left = self.fill_columns(cols, rest)
        self.upgrade(cols)
        block = {"type": "columns", "cols": [{"items": c.items} for c in cols], "widths": ["col"] * 3}
        return block, left_top + left, None, sum(c.used for c in cols), H * 3

    # -- inside pages ------------------------------------------------------

    def pack_news(self, items: list[tuple[dict, float]], cap: float) -> tuple[dict | None, float, list]:
        """Put as many news items (in order) as fit in `cap` mm as balanced 3 columns."""
        g = self.geo
        header = self.h["news-header"]
        cols: list[Col] = []
        taken = 0
        for n in range(1, len(items) + 1):
            trial = [Col(cap=1e9) for _ in range(3)]
            for it, h in items[:n]:
                min(trial, key=lambda c: c.used).add(it, h, g.story_gap)
            height = header + max(c.used for c in trial)
            if height > cap - g.safety:
                break
            cols, taken = trial, n
        if not taken:
            return None, 0.0, items
        if taken < 3:
            # fewer stories than columns: widen them so no column is left empty
            # (one story spreads over the full width, two share it half and half)
            width = "full" if taken == 1 else "half"
            wide = [{**it, "width": width, **({"spread": True} if taken == 1 else {})} for it, _ in items[:taken]]
            hs = [self.mh(it) for it in wide]
            block = {"type": "columns", "cols": [{"items": [it]} for it in wide], "widths": [width] * taken,
                     "header": "More News"}
            return block, header + max(hs), items[taken:]
        block_h = header + max(c.used for c in cols)
        block = {"type": "columns", "cols": [{"items": c.items} for c in cols], "widths": ["col"] * 3,
                 "header": "More News"}
        return block, block_h, items[taken:]

    def inside(self, leftovers: list[Candidate], jump_cont: dict | None,
               news_size: str, weather_size: str, agenda_size: str,
               start: list[dict] | None = None, start_free: float = 0.0) -> list[list[dict]]:
        """Stack the inside pages. `start`: blocks already on the current page (no-news front)."""
        g = self.geo
        H = g.content_height
        news: list[tuple[dict, float]] = []
        if jump_cont:
            jc = dict(jump_cont)
            news.append((jc, jc.pop("_h")))
        for c in leftovers:
            news.append((self.item(c, news_size, "normal"), self.sh(c, news_size, "normal")))
        pages: list[list[dict]] = []
        page: list[dict] = list(start) if start else []
        free = start_free if start else H

        def new_page():
            nonlocal page, free
            if page:
                pages.append(page)
            page, free = [], H

        def put(block: dict, h: float):
            nonlocal free
            if page:
                free -= g.block_gap
            page.append(block)
            free -= h

        def gap_needed() -> float:
            return g.block_gap if page else 0

        while news:
            block, h, news = self.pack_news(news, free - gap_needed())
            if block is None:
                if not page:
                    raise ValueError("a single story is taller than a page")
                new_page()
                continue
            put(block, h)  # the "More News" header is part of this block's height
        for c, size in ((self.weather, weather_size), (self.agenda, agenda_size),
                        *[(e, agenda_size) for e in self.extras]):
            if not c:
                continue
            h = self.h[self.key(c.kind, c.id, size)]
            if h + gap_needed() > free - g.safety:
                new_page()
            put({"type": "item", "item": {"kind": c.kind, "id": c.id, "size": size, "width": "full"}}, h)
        if page:
            pages.append(page)
        self._free_last = free
        return pages

    # -- whole edition -----------------------------------------------------

    def plan(self, preferred: str | None, templates: list[str]) -> dict:
        self.measure_all()
        order = [t for t in templates if t in FRONT_TEMPLATES]
        if (preferred is None and len(self.stories) >= 2
                and round(self.stories[0].relevance - self.stories[1].relevance, 3) >= 0.1):
            preferred = "lead"  # a clear top story deserves the big headline
            self.log.append("editor: clear top story, preferring the 'lead' template")
        if preferred in FRONT_TEMPLATES:
            order = [preferred] + [t for t in order if t != preferred]
        if "lead" in order:  # the lead template also comes without a "continued on page 2" jump
            if self.news_front_only:
                order[order.index("lead")] = "lead-nojump"   # nothing continues on page 2
            else:
                order.insert(order.index("lead") + 1, "lead-nojump")
        if not self.stories:
            order = ["empty"]
        # degrade ladder: (news size, weather size, agenda size)
        # Only the news shrinks; weather, agenda and the extras always print whole (Diego's rule).
        ladder = [("medium", "long", "long"), ("short", "long", "long")]
        best = None
        for tpl in order:
            found = self._fit(tpl, ladder)
            if found is None:
                continue
            plan, kept, rung = found
            score = plan["score"] - 2 * len(plan["dropped"]) - 0.2 * rung
            if best is None or score > best[0]:
                best = (score, plan, kept)
            # the editor's preferred template wins as soon as it fits (both lead variants are compared)
            if preferred and best[1]["template"] == preferred and tpl == ("lead-nojump" if preferred == "lead" else preferred):
                break
        if best is None:
            raise RuntimeError("could not fit the edition in the page limit")
        _, plan, kept = best
        for title in plan.get("off_front", []):
            self.log.append(f"layout: dropped '{title}' (the news fits on the front page only)")
        for title in plan["dropped"]:
            self.log.append(f"layout: dropped '{title}' to respect the {self.max_pages}-page limit")
        self.log.append(f"layout: template '{plan['template']}', sizes {plan['sizes']}, {len(plan['pages'])} pages")
        return plan

    def _fit(self, tpl: str, ladder: list[tuple[str, str, str]]):
        """Shrink first (down the ladder); only drop stories when even the smallest sizes overflow."""
        found = None
        for i, (n, w, a) in enumerate(ladder):
            plan = self._try(tpl, n, w, a)
            if plan is None:
                continue
            # a smaller size is only worth it if it saves a whole page
            if found is None or len(plan["pages"]) < len(found[0]["pages"]):
                plan["dropped"], plan["sizes"] = [], {"news": n, "weather": w, "agenda": a}
                found = (plan, list(self.stories), i)
            if len(found[0]["pages"]) <= 2:
                break
        if found:
            if found[2] > 0:
                self.log.append(f"layout: shrank to {found[0]['sizes']} to save a page")
            return found
        backup = list(self.stories)
        dropped: list[str] = []
        n, w, a = ladder[-1]
        try:
            while len(self.stories) > 1:
                victim = min(self.stories[1:], key=lambda c: c.relevance)  # never the lead
                self.stories.remove(victim)
                dropped.append(victim.title)
                plan = self._try(tpl, n, w, a)
                if plan is not None:
                    plan["dropped"], plan["sizes"] = dropped, {"news": n, "weather": w, "agenda": a}
                    return plan, list(self.stories), len(ladder) - 1
            return None
        finally:
            self.stories = backup

    def _try(self, tpl: str, news_size: str, w_size: str, a_size: str) -> dict | None:
        g = self.geo
        first: list[dict] = [{"type": "item", "item": {"kind": "masthead", "width": "full"}}]
        if "brief" in self.h:
            first.append({"type": "item", "item": {"kind": "brief", "width": "full"}})
        leftovers: list[Candidate] = []
        jump = None
        score = 0.0
        if tpl in ("lead", "lead-nojump"):
            block, leftovers, jump, used, cap = self.front_lead(allow_jump=tpl == "lead")
        elif tpl == "trio":
            if len(self.stories) < 3:
                return None
            block, leftovers, jump, used, cap = self.front_trio()
        else:
            block, used, cap = None, 0.0, 1.0
        off_front: list[str] = []
        if block and self.news_front_only:
            off_front, leftovers, jump = [c.title for c in leftovers], [], None
        if block:
            first.append(block)
            on_front = [s for s in self.stories if s not in leftovers and s.title not in off_front]
            score = sum(s.relevance for s in on_front) + used / cap
            inside = self.inside(leftovers, jump, news_size, w_size, a_size)
            pages = [first] + inside
        else:
            # no news today: weather and agenda go right under the masthead
            used_front = sum(self.h[k] for k in ("masthead", "brief") if k in self.h) + g.block_gap * (len(first) - 1)
            inside = pages = self.inside([], None, news_size, w_size, a_size,
                                         start=first, start_free=g.content_height - used_front)
        if len(pages) > self.max_pages:
            return None
        free_last = self._free_last if inside else 0
        if self.quote:
            qh = self.h[self.key("quote", self.quote.id)]
            if inside and qh + g.block_gap <= free_last - g.safety:
                q = {"type": "item", "item": {"kind": "quote", "id": self.quote.id, "width": "full"}}
                last = pages[-1]
                # the vote sheet always closes the paper: the quote goes right above it
                at = len(last) - 1 if last and last[-1].get("item", {}).get("kind") == "votes" else len(last)
                last.insert(at, q)
        score -= 0.5 * len(pages)  # a shorter paper is a better paper
        return {"template": "lead" if tpl == "lead-nojump" else tpl,
                "pages": [{"blocks": p} for p in pages], "score": score, "off_front": off_front}


def headers_into_columns(plan: dict) -> dict:
    """Insert the 'More News' header above inside news columns."""
    out = copy.deepcopy(plan)
    for page in out["pages"]:
        blocks = []
        for b in page["blocks"]:
            if b.get("header"):
                blocks.append({"type": "item", "item": {"kind": "news-header", "title": b["header"], "width": "full"}})
                b = {**b}
                b.pop("header")
                blocks.append({**b, "_nogap": True})
            else:
                blocks.append(b)
        page["blocks"] = blocks
    return out


def story_codes(plan: dict) -> dict[str, str]:
    """Number the printed stories 1..n in reading order (page, column, top to bottom)."""
    order: list[str] = []

    def visit(items):
        for it in items:
            if it.get("kind") == "story" and it["id"] not in order:
                order.append(it["id"])

    for page in plan["pages"]:
        for b in page["blocks"]:
            if b["type"] != "columns":
                continue
            for col in b["cols"]:
                visit(col.get("top", []))
                for sub in col.get("sub", []):
                    visit(sub)
                visit(col.get("items", []))
    return {sid: str(i + 1) for i, sid in enumerate(order)}


def apply_codes(cands: dict[str, dict], codes: dict[str, str]) -> None:
    """Print each story's code next to it and list only printed stories on the vote sheet."""
    for sid, code in codes.items():
        cands[sid]["code"] = code
    votes = cands.get("votes")
    if votes:
        rows = [{**r, "code": codes[r["id"]]} for r in votes["data"]["stories"] if r["id"] in codes]
        votes["data"]["stories"] = sorted(rows, key=lambda r: int(r["code"]))


def make_edition(planner: Planner, preferred: str | None, templates: list[str]) -> tuple[bytes, dict, dict]:
    """Plan, render and verify. Shrinks the usable height a little if Typst disagrees.

    Returns (pdf, plan, {story id: printed code}).
    """
    measured = copy.deepcopy(planner.cands)
    plan = planner.plan(preferred, templates)
    for attempt in range(3):
        rplan = headers_into_columns(plan)
        codes = story_codes(rplan)
        cands = copy.deepcopy(measured)
        apply_codes(cands, codes)
        pdf = render(planner.geo, planner.style, planner.meta, cands, rplan)
        pages = page_count(pdf)
        if pages == len(plan["pages"]):
            planner.cands.update(cands)
            return pdf, rplan, codes
        planner.log.append(f"layout: render had {pages} pages, planned {len(plan['pages'])}; retrying tighter")
        planner.geo = Geometry(**{**planner.geo.__dict__, "safety": planner.geo.safety + 4})
        plan = planner.plan(preferred, templates)
    raise RuntimeError("layout did not converge")
