"""Assemble one edition from the module outputs in editions/<date>/inputs."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

from .config import Config
from .context import EditionContext
from .contract import Candidate, Editorial, EditionMetadata, ModuleOutput
from .editor import Planner, make_edition, module_due, select_stories, story_key
from .layout import Geometry
from .modules.weather import summary_line

MODULE_LABELS = {"news": "News", "weather": "Weather", "agenda": "Agenda", "quote": "Quote"}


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
    for name in ("weather", "agenda", "news", "quote"):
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


def build(cfg: Config, ctx: EditionContext, style: str | None = None, template: str | None = None) -> dict:
    log: list[str] = []
    outputs, errors = load_inputs(ctx)
    editorial = load_editorial(ctx)
    log.extend(editorial.notes)

    def first(module: str) -> Candidate | None:
        out = outputs.get(module)
        if not out or out.status != "ok" or not out.candidates or not module_due(cfg, module, ctx.date):
            return None
        return out.candidates[0]

    for name in ("weather", "agenda", "news"):
        out = outputs.get(name)
        if cfg.module(name).get("required") and (out is None or out.status != "ok"):
            why = out.error if out and out.error else "no data"
            errors.append(f"{MODULE_LABELS[name]} ({why[:60]})")
            log.append(f"{name}: missing — {why}")

    stories = select_stories(cfg, ctx, outputs.get("news"), editorial, log)
    weather, agenda, quote = first("weather"), first("agenda"), first("quote")

    md = EditionMetadata()
    for out in outputs.values():
        for k, v in out.metadata.model_dump(exclude_none=True).items():
            if v:
                setattr(md, k, v)

    present = [n for n, c in (("news", stories), ("weather", weather), ("agenda", agenda), ("quote", quote)) if c]
    years = ctx.date.year - cfg.newspaper.first_edition_date.year + 1
    meta = {
        "name": cfg.newspaper.name,
        "number": ctx.number,
        "weekday": ctx.date.strftime("%A"),
        "date_long": ctx.date_long,
        "liturgical_day": md.liturgical_day or "",
        "city": md.city_of_day or ctx.city,
        "index": " · ".join(MODULE_LABELS[n] for n in present),
        "summary": editorial.summary,
        "errors": errors,
        "left_ear": f"Vol. {roman(years)}",
        "right_ear_top": "Today's weather",
        "right_ear": summary_line(weather.data) if weather else "—",
    }
    notice = md.travel_notice or ctx.travel_notice
    if notice:
        meta["summary"] = (notice + " " + (meta["summary"] or "")).strip()
    cands = {c.id: c.model_dump(exclude_none=True) for c in [*stories, weather, agenda, quote] if c}

    geo = Geometry()
    style = style or cfg.layout.style
    planner = Planner(geo, style, meta, cands, stories, weather, agenda, quote, cfg.layout.max_pages)
    pdf, plan = make_edition(planner, template or editorial.template, cfg.layout.front_templates)
    log.extend(planner.log)

    printed_ids = plan_item_ids(plan)
    printed_stories = [c for c in stories if c.id in printed_ids]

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
        "stories": [{"id": c.id, "key": story_key(c), "title": c.title,
                     "url": c.sources[0].url if c.sources else None} for c in printed_stories],
        "quote": quote.data if quote and quote.id in printed_ids else None,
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
