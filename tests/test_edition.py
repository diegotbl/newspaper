"""End-to-end: build real PDFs from fixtures and check the layout rules."""

import json
import shutil

import pytest

from nuntius.edition import build, plan_item_ids
from nuntius.modules import agenda, quote, weather

from .conftest import FIX


def prepare(ctx, cfg, news=True, n_copies=1, with_quote=False):
    ctx.inputs.mkdir(parents=True, exist_ok=True)
    weather.run(ctx, cfg.module("weather"), FIX / "open_meteo_sample.json").write(ctx.inputs / "weather.json")
    shutil.copy(FIX / "agenda_raw_sample.json", ctx.inputs / "agenda_raw.json")
    agenda.run(ctx, cfg.module("agenda"), ctx.inputs / "agenda_raw.json").write(ctx.inputs / "agenda.json")
    if news:
        data = json.loads((FIX / "news_sample.json").read_text())
        stories = data["candidates"]
        extra = []
        for k in range(1, n_copies):
            for s in stories:
                extra.append({**s, "id": f"{s['id']}-{k}", "title": s["title"] + f" ({k})",
                              "relevance": max(0.0, s["relevance"] - 0.05 * k),
                              "sources": [{"name": "x", "url": f"https://example.com/{s['id']}/{k}"}]})
        data["candidates"] = stories + extra
        (ctx.inputs / "news.json").write_text(json.dumps(data))
    if with_quote:
        quote.run(ctx, {"books": ["testbook"]}, base=FIX / "quotes").write(ctx.inputs / "quote.json")


def test_sample_edition(ctx, cfg):
    prepare(ctx, cfg, with_quote=True)
    rec = build(cfg, ctx)
    assert 1 <= rec["pages"] <= 3
    assert rec["errors"] == []
    ids = plan_item_ids(rec["plan"])
    assert {"weather", "agenda"} <= ids
    assert any(i.startswith("quote-") for i in ids)  # there is room left on page 2


@pytest.mark.parametrize("template", ["lead", "trio"])
def test_templates(ctx, cfg, template):
    prepare(ctx, cfg)
    rec = build(cfg, ctx, template=template)
    assert rec["template"] == template
    assert rec["pages"] <= 3


def test_too_much_news_respects_page_limit(ctx, cfg):
    cfg.modules["news"]["max_stories"] = 24
    prepare(ctx, cfg, n_copies=3)
    rec = build(cfg, ctx)
    assert rec["pages"] <= cfg.layout.max_pages
    # even when the page limit is tight, only the news shrinks: every other module stays whole
    assert rec["plan"]["sizes"]["weather"] == "long"
    assert rec["plan"]["sizes"]["agenda"] == "long"


def test_no_news_and_failed_weather(ctx, cfg, tmp_path):
    prepare(ctx, cfg, news=False)
    (ctx.inputs / "weather.json").write_text(json.dumps(
        {"module": "weather", "generated_at": "2026-12-06T07:00:00Z", "status": "error", "error": "timeout"}))
    rec = build(cfg, ctx)
    assert rec["pages"] == 1 or rec["pages"] == 2
    assert any("Weather" in e for e in rec["errors"])
    assert any("News" in e for e in rec["errors"])


@pytest.mark.parametrize("n_stories", [3, 4, 5, 6, 7, 8])
def test_inside_news_never_leaves_empty_columns(ctx, cfg, n_stories):
    cfg.modules["news"]["max_stories"] = n_stories
    prepare(ctx, cfg)
    rec = build(cfg, ctx, template="trio")
    for page in rec["plan"]["pages"][1:]:
        for b in page["blocks"]:
            if b.get("type") == "columns":
                assert all(col.get("items") or col.get("sub") for col in b["cols"]), b["widths"]
                if len(b["cols"]) < 3:  # fewer stories than columns: they share the full width
                    assert b["widths"] in (["full"], ["half", "half"])
