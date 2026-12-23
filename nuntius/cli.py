"""Command line used by the daily Claude session (see prompts/daily-edition.md).

    python -m nuntius context  [--date D]          # what to do today (JSON)
    python -m nuntius weather  [--date D] [--raw-file F]
    python -m nuntius quote    [--date D]
    python -m nuntius email    [--date D]          # email_raw.json -> email.json
    python -m nuntius weight   [--date D]          # weight_raw.json -> weight.json (weekly)
    python -m nuntius fx       [--date D] [--raw-file F]  # PTAX dollar and euro -> fx.json (Mondays)
    python -m nuntius travel   [--date D] [--lat X --lon Y]  # agenda_raw.json -> travel.json (city of the day)
    python -m nuntius agenda   [--date D]          # agenda_raw.json -> agenda.json
    python -m nuntius feeds    [--date D]          # news feeds -> feeds_raw.json (headlines by outlet)
    python -m nuntius article  URL                 # an article's text (for outlets the web tool cannot open)
    python -m nuntius uploads  [--seen ID]         # photos sent in the project chat (vote sheets)
    python -m nuntius feedback [--date D]          # votes_raw.json -> state/interests.yaml
    python -m nuntius validate [--date D]          # check every inputs/*.json
    python -m nuntius build    [--date D] [--style S]
    python -m nuntius commit   [--date D] [--sent] # save state after delivery
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys

from .config import load_config
from .context import build_context
from .contract import Editorial, ModuleOutput


def _print(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=str))


def _glossary() -> dict:
    """config/glossary.yaml: what the reader's calendar abbreviations and events mean."""
    import yaml
    from . import ROOT
    path = ROOT / "config" / "glossary.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


def cmd_context(cfg, ctx, args) -> int:
    from .editor import module_due
    from .feedback import load_profile, profile_summary
    from .state import published_news
    ncfg = cfg.module("news")
    interests = profile_summary(load_profile(), ctx.date)
    since = ctx.date - dt.timedelta(days=ncfg.get("avoid_repeat_days", 14))
    _print({
        **ctx.as_dict(),
        "paused": ctx.paused_reason is not None,
        "language": cfg.newspaper.language,
        "calendars": [c for c in cfg.module("agenda").get("calendars", []) if c.get("enabled", True)],
        "glossary": _glossary(),
        "news": {
            "max_stories": ncfg.get("max_stories", 8),
            "min_stories": ncfg.get("min_stories", 3),
            "topics": ncfg.get("topics", []),
            "interests": interests,
            "recently_published": [{"title": i["title"], "key": i["key"], "url": i.get("url")}
                                   for i in published_news(since)
                                   if i["date"] != ctx.date.isoformat()],
        },
        "email_module": {"enabled": module_due(cfg, "email", ctx.date),
                         "window_hours": cfg.module("email").get("window_hours", 24)},
        "weight": {"due": module_due(cfg, "weight", ctx.date), "source": cfg.module("weight").get("source"),
                   "sheet": cfg.module("weight").get("sheet"),
                   "csv": cfg.module("weight").get("csv")},
        "fx": {"due": module_due(cfg, "fx", ctx.date)},
        "votes": {"enabled": cfg.votes_enabled()},   # needs printing.enabled too
        "delivery": cfg.delivery.model_dump(),
        "printing": cfg.printing.model_dump(),
    })
    return 0


def cmd_weather(cfg, ctx, args) -> int:
    from .modules import weather
    out = weather.run(ctx, cfg.module("weather"), args.raw_file)
    out.write(ctx.inputs / "weather.json")
    # with a fallback, `reason` says why the first service was not used
    print(f"weather: {out.status} " + (out.error or f"from {out.candidates[0].sources[0].name} ({out.candidates[0].reason})"))
    return 0


def cmd_quote(cfg, ctx, args) -> int:
    from .modules import quote
    out = quote.run(ctx, cfg.module("quote"))
    out.write(ctx.inputs / "quote.json")
    print(f"quote: {out.status} {out.error or ''}".strip())
    return 0


def cmd_email(cfg, ctx, args) -> int:
    from .modules import inbox
    out = inbox.run(ctx, cfg.module("email"), ctx.inputs / "email_raw.json")
    out.write(ctx.inputs / "email.json")
    print(f"email: {out.status} {out.error or ''}".strip())
    return 0


def cmd_weight(cfg, ctx, args) -> int:
    from .editor import module_due
    from .modules import weight
    if not module_due(cfg, "weight", ctx.date):
        print("weight: not due today")
        return 0
    wcfg = cfg.module("weight")
    raw = ctx.inputs / "weight_raw.json"
    if wcfg.get("source") == "google_health" and not raw.exists():
        from .sources import google_health
        try:
            # more than the chart shows: the 7-day average and the 21-point trend need ~27 days
            since = ctx.date - dt.timedelta(days=max(int(wcfg.get("fetch_days", 60)), 35))
            rows = google_health.fetch(since, cfg.schedule.tz)
            raw.parent.mkdir(parents=True, exist_ok=True)
            raw.write_text(json.dumps({"measurements": rows}, indent=1), encoding="utf-8")
        except google_health.NotConfigured as exc:
            print(f"weight: skipped ({exc})")
            return 0
        except Exception as exc:
            print(f"weight: Google Health failed ({type(exc).__name__}: {exc})")
    out = weight.run(ctx, wcfg, raw)
    out.write(ctx.inputs / "weight.json")
    print(f"weight: {out.status} {out.error or ''}".strip())
    return 0


def cmd_fx(cfg, ctx, args) -> int:
    from .editor import module_due
    from .modules import fx
    if not module_due(cfg, "fx", ctx.date):
        print("fx: not due today")
        return 0
    out = fx.run(ctx, cfg.module("fx"), args.raw_file or ctx.inputs / "fx_raw.json")
    out.write(ctx.inputs / "fx.json")
    print(f"fx: {out.status} {out.error or ''}".strip())
    return 0


def cmd_agenda(cfg, ctx, args) -> int:
    from .modules import agenda
    raw = ctx.inputs / "agenda_raw.json"
    out = agenda.run(ctx, cfg.module("agenda"), raw)
    out.write(ctx.inputs / "agenda.json")
    print(f"agenda: {out.status} {out.error or ''}".strip())
    return 0


def cmd_travel(cfg, ctx, args) -> int:
    from . import travel
    if not cfg.location.travel_detection:
        print("travel: detection is off (location.travel_detection)")
        return 0
    res = travel.run(cfg, ctx.date, ctx.inputs / "agenda_raw.json", ctx.inputs / "travel.json",
                     lat=args.lat, lon=args.lon)
    _print(res)
    return 0


def cmd_feeds(cfg, ctx, args) -> int:
    from .sources import news_feeds
    ncfg = cfg.module("news")
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=ncfg.get("feed_hours", 30))
    feeds = news_feeds.read_feeds(ncfg.get("feeds", []), since, ncfg.get("feed_items", 15))
    ctx.inputs.mkdir(parents=True, exist_ok=True)
    (ctx.inputs / "feeds_raw.json").write_text(
        json.dumps({"since": since.isoformat(), "feeds": feeds}, indent=1, ensure_ascii=False), encoding="utf-8")
    for f in feeds:
        print(f"{f['name']}: {len(f['items'])} item(s)" + (f" — ERROR {f['error']}" if "error" in f else ""))
    return 0


def cmd_article(cfg, ctx, args) -> int:
    from .sources import news_feeds
    if not args.url:
        print("article: give the URL", file=sys.stderr)
        return 2
    try:
        _print(news_feeds.fetch_article(args.url))
    except Exception as exc:
        print(f"article: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


def source_counts(news_path) -> dict[str, int]:
    """How many news candidates cite each outlet (first source only)."""
    out = ModuleOutput.read(news_path)
    counts: dict[str, int] = {}
    for c in out.candidates:
        srcs = getattr(c, "sources", None) or []
        if srcs:
            name = srcs[0]["name"] if isinstance(srcs[0], dict) else srcs[0].name
            name = re.sub(r"\s*\(.*\)$", "", name).strip().lower()
            counts[name] = counts.get(name, 0) + 1
    return counts


RAW_FILES = {"feeds_raw.json", "agenda_raw.json", "travel.json", "weight_raw.json", "fx_raw.json", "votes_raw.json", "email_raw.json"}


def cmd_uploads(cfg, ctx, args) -> int:
    from . import uploads
    if args.seen:
        uploads.mark_seen(args.seen, args.note or "")
        print(f"uploads: {args.seen} marked as seen")
        return 0
    found = uploads.new_images()
    if not uploads.UPLOADS_DIR.is_dir():
        print(f"uploads: {uploads.UPLOADS_DIR} not found (no project files here)", file=sys.stderr)
    _print(found)
    return 0


def cmd_feedback(cfg, ctx, args) -> int:
    from .context import EDITIONS_DIR
    from .feedback import apply
    raw = ctx.inputs / "votes_raw.json"
    if not raw.exists():
        print("feedback: no votes_raw.json today (nothing to do)")
        return 0
    _print(apply(json.loads(raw.read_text(encoding="utf-8")), EDITIONS_DIR, ctx.date))
    return 0


def cmd_validate(cfg, ctx, args) -> int:
    ok = True
    for path in sorted(ctx.inputs.glob("*.json")):
        if path.name in RAW_FILES:
            continue
        try:
            if path.name == "editorial.json":
                Editorial.model_validate_json(path.read_text(encoding="utf-8"))
            else:
                out = ModuleOutput.read(path)
                print(f"{path.name}: {out.status}, {len(out.candidates)} candidate(s)")
                if path.name == "news.json":
                    counts = source_counts(path)
                    total = sum(counts.values())
                    top = max(counts.items(), key=lambda kv: kv[1], default=None)
                    if top and total >= 4 and top[1] * 2 > total:
                        print(f"news.json: WARNING {top[1]} of {total} stories come from {top[0]}; "
                              "spread them across outlets (prompts/daily-edition.md, step 3)")
                continue
            print(f"{path.name}: ok")
        except Exception as exc:
            ok = False
            print(f"{path.name}: INVALID\n{exc}")
    return 0 if ok else 1


def cmd_build(cfg, ctx, args) -> int:
    from .edition import build
    rec = build(cfg, ctx, args.style, args.template)
    _print({k: rec[k] for k in ("date", "number", "pages", "template", "pdf", "sha256", "errors", "email", "log")})
    return 0


def cmd_commit(cfg, ctx, args) -> int:
    from . import state
    rec = json.loads((ctx.dir / "edition.json").read_text(encoding="utf-8"))
    state.record_news(ctx.date, rec["stories"])
    if rec.get("quote"):
        state.record_quote(ctx.date, rec["quote"]["book"], rec["quote"]["number"])
    state.record_edition({"date": rec["date"], "number": rec["number"], "pages": rec["pages"],
                          "template": rec["template"], "errors": rec["errors"], "sent": args.sent,
                          "modules": rec.get("modules", [])})
    print(f"state saved for {ctx.date} ({len(rec['stories'])} stories)")
    return 0


COMMANDS = {
    "context": cmd_context, "weather": cmd_weather, "quote": cmd_quote, "agenda": cmd_agenda, "travel": cmd_travel, "weight": cmd_weight, "fx": cmd_fx, "feedback": cmd_feedback, "feeds": cmd_feeds, "article": cmd_article, "uploads": cmd_uploads, "email": cmd_email,
    "validate": cmd_validate, "build": cmd_build, "commit": cmd_commit,
}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="nuntius")
    p.add_argument("command", choices=COMMANDS)
    p.add_argument("url", nargs="?", help="article: the article's URL")
    p.add_argument("--date", type=dt.date.fromisoformat, help="edition date (default: today, local time)")
    p.add_argument("--config", help="path to newspaper.yaml")
    p.add_argument("--raw-file", type=lambda s: __import__("pathlib").Path(s), help="weather: saved Open-Meteo or MET Norway response; fx: saved PTAX closings")
    p.add_argument("--style", help="build: font set (classic, victorian, telegraph)")
    p.add_argument("--template", help="build: force a front template (lead, trio)")
    p.add_argument("--lat", type=float, help="travel: latitude of the detected city (if geocoding is blocked)")
    p.add_argument("--lon", type=float, help="travel: longitude of the detected city")
    p.add_argument("--sent", action="store_true", help="commit: the e-mail was sent")
    p.add_argument("--seen", help="uploads: mark this upload id as looked at")
    p.add_argument("--note", help="uploads: what the upload was (with --seen)")
    args = p.parse_args(argv)
    cfg = load_config(args.config)
    ctx = build_context(cfg, args.date)
    if ctx.paused_reason and args.command not in ("context",):
        print(f"generation paused: {ctx.paused_reason}", file=sys.stderr)
        return 3
    return COMMANDS[args.command](cfg, ctx, args)
