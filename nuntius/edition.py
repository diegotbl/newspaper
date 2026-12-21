"""Assemble one edition from the module outputs in editions/<date>/inputs."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

from .config import Config
from .context import EditionContext, volume_number
from .contract import Candidate, Editorial, EditionMetadata, ModuleOutput
from .editor import Planner, make_edition, module_due, select_stories, story_key
from .layout import Geometry
from .modules.weather import ear_lines

MODULE_LABELS = {"news": "News", "weather": "Weather", "agenda": "Agenda", "email": "E-mail",
                 "weight": "Weight", "fx": "Exchange rates", "study": "Study Desk",
                 "quote": "Quote"}
EXTRAS = ("email", "fx", "weight", "study")   # full-width blocks after the agenda, in this order


def roman(n: int) -> str:
    vals = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"),
            (50, "L"), (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")]
    out = ""
    for v, s in vals:
        while n >= v:
            out, n = out + s, n - v
    return out


def plan_item_ids(plan: dict) -> set[str]:
    """Ids of every candidate that made it onto the pages."""
    ids: set[str] = set()
    for page in plan["pages"]:
        for b in page["blocks"]:
            if b["type"] == "item":
                if "id" in b["item"]:
                    ids.add(b["item"]["id"])
                continue
            for col in b["cols"]:
                for it in col.get("items", []) + col.get("top", []) + [x for sub in col.get("sub", []) for x in sub]:
                    ids.add(it["id"])
    return ids


def load_inputs(ctx: EditionContext) -> tuple[dict[str, ModuleOutput], list[str]]:
    outputs: dict[str, ModuleOutput] = {}
    errors: list[str] = []
    for name in MODULE_LABELS:
        path = ctx.inputs / f"{name}.json"
        if not path.exists():
            continue
        try:
            outputs[name] = ModuleOutput.read(path)
        except Exception as exc:  # invalid JSON from a module: skip the module, keep the edition
            errors.append(f"{name}: invalid output ({exc.__class__.__name__})")
    return outputs, errors


def load_editorial(ctx: EditionContext) -> Editorial:
    path = ctx.inputs / "editorial.json"
    if path.exists():
        return Editorial.model_validate(json.loads(path.read_text(encoding="utf-8")))
    return Editorial()


VOTE_TITLE_CHARS = 44   # one line in half the page width


def clip(text: str, n: int) -> str:
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def votes_candidate(cfg: Config, ctx: EditionContext, stories: list[Candidate]) -> Candidate | None:
    """The vote sheet at the end of the paper: one line per printed story (see feedback.py)."""
    if not stories or not cfg.votes_enabled():   # no vote sheet in the purely digital paper
        return None
    from .feedback import receipt_line
    from .state import feedback_log
    today = [r for r in feedback_log() if r.get("applied_on") == ctx.date.isoformat() and r.get("votes") is not None]
    receipt = " ".join(receipt_line(r) for r in today) or None
    rows = [{"id": c.id, "code": "00", "title": clip(c.title, VOTE_TITLE_CHARS), "topic": c.topic or ""}
            for c in stories]
    return Candidate(id="votes", module="votes", kind="votes", title="Your votes",
                     data={"stories": rows, "edition": ctx.number, "receipt": receipt},
                     relevance=1.0, reason="reader feedback")


def build(cfg: Config, ctx: EditionContext, style: str | None = None, template: str | None = None) -> dict:
    log: list[str] = []
    outputs, errors = load_inputs(ctx)
    editorial = load_editorial(ctx)
    log.extend(editorial.notes)

    def first(module: str) -> Candidate | None:
        out = outputs.get(module)
        if not out or out.status != "ok" or not out.candidates:
            return None
        if not module_due(cfg, module, ctx.date, out.candidates[0]):
            log.append(f"{module}: not due today (frequency)")
            return None
        if out.candidates[0].empty and cfg.module(module).get("omit_when_empty", False):
            log.append(f"{module}: nothing for the reader today, omitted (omit_when_empty)")
            return None
        return out.candidates[0]

    for name in MODULE_LABELS:
        if not module_due(cfg, name, ctx.date):
            continue
        out = outputs.get(name)
        if cfg.module(name).get("required") and (out is None or out.status != "ok"):
            why = out.error if out and out.error else "no data"
            errors.append(f"{MODULE_LABELS[name]} ({why[:60]})")
            log.append(f"{name}: missing — {why}")

    stories = select_stories(cfg, ctx, outputs.get("news"), editorial, log)
    weather, agenda, quote = first("weather"), first("agenda"), first("quote")
    extras = [c for c in (first(n) for n in EXTRAS) if c]
    votes = votes_candidate(cfg, ctx, stories)

    md = EditionMetadata()
    for out in outputs.values():
        for k, v in out.metadata.model_dump(exclude_none=True).items():
            if v:
                setattr(md, k, v)

    meta = {
        "name": cfg.newspaper.name,
        "number": ctx.number,
        "weekday": ctx.date.strftime("%A"),
        "date_long": ctx.date_long,
        "liturgical_day": md.liturgical_day or "",
        "liturgical_commemoration": md.liturgical_commemoration or "",
        "city": md.city_of_day or ctx.city,
        "summary": None,   # no "in brief" line (Diego reads the news itself); only a travel notice
        "errors": errors,
        "left_ear_top": f"Vol. {volume_number(cfg.newspaper.first_edition_date, ctx.date)}",
        "left_ear": str(ctx.date.year),
        "right_ear_top": "Today's weather",
        "right_ear": ear_lines(weather.data) if weather else "—",
    }
    notice = md.travel_notice or ctx.travel_notice
    if notice:
        meta["summary"] = notice
    cands = {c.id: c.model_dump(exclude_none=True) for c in [*stories, weather, agenda, *extras, votes, quote] if c}
    if votes:   # story numbers only matter for the vote sheet
        for c in stories:
            cands[c.id]["code"] = "00"   # placeholder while measuring; numbered after planning

    geo = Geometry()
    style = style or cfg.layout.style
    planner = Planner(geo, style, meta, cands, stories, weather, agenda, quote, cfg.layout.max_pages,
                      extras=[*extras, votes] if votes else extras,
                      news_front_only=bool(cfg.module("news").get("front_page_only", False)))
    pdf, plan, codes = make_edition(planner, template or editorial.template, cfg.layout.front_templates)
    log.extend(planner.log)

    printed_ids = plan_item_ids(plan)
    printed_stories = [c for c in stories if c.id in printed_ids]
    printed_modules = sorted({c.module for c in [weather, agenda, *extras, quote] if c and c.id in printed_ids}
                             | ({"news"} if printed_stories else set()))

    ctx.dir.mkdir(parents=True, exist_ok=True)
    pdf_path = ctx.dir / f"nuntius-aurorae-{ctx.date.isoformat()}.pdf"
    pdf_path.write_bytes(pdf)
    record = {
        "date": ctx.date.isoformat(),
        "number": ctx.number,
        "built_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "style": style,
        "template": plan["template"],
        "pages": len(plan["pages"]),
        "pdf": str(pdf_path),
        "sha256": hashlib.sha256(pdf).hexdigest(),
        "stories": [{"id": c.id, "key": story_key(c), "title": c.title, "code": codes.get(c.id),
                     "topic": c.topic, "tags": c.tags,
                     "url": c.sources[0].url if c.sources else None} for c in printed_stories],
        "modules": printed_modules,
        "quote": quote.data if quote and quote.id in printed_ids else None,
        "study": next((c.data for c in extras if c.module == "study" and c.id in printed_ids), None),
        "errors": errors,
        "log": log,
        "email": {
            "enabled": cfg.delivery.email_enabled,
            "to": cfg.delivery.email_to,
            "subject": cfg.delivery.subject.format(name=cfg.newspaper.name, number=ctx.number,
                                                   date_long=ctx.date_long),
        },
        "plan": plan,
    }
    (ctx.dir / "edition.json").write_text(json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8")
    return record
