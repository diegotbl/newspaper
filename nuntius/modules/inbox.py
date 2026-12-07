"""E-mail module: messages from the last 24 hours that ask the reader to act.

The Claude session reads the inbox through the Gmail connector (Python has no
access to it), judges which messages need an action and writes
`inputs/email_raw.json`. Only what the paper prints leaves the inbox: sender
name, subject and one line saying what to do. No addresses, no message bodies.

    {"window": "last 24 hours", "checked": 23,
     "items": [{"from": "Ana Souza", "subject": "Contrato para revisão",
                "action": "Review the contract and reply", "due": "Mon 8",
                "priority": "high", "received": "2026-12-05T18:20:00-03:00"}]}

`checked` is how many messages were read in the window. Rules here: drop
senders and subjects listed in the config, clip long lines, put urgent items
first and then the most recent.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

from ..context import EditionContext
from ..contract import Body, Candidate, ModuleOutput

EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF☀-➿️‍]")
MAX = {"from": 32, "subject": 90, "action": 110, "due": 20}


def _clip(text: str | None, n: int) -> str | None:
    if not text:
        return None
    t = " ".join(EMOJI_RE.sub("", str(text)).split())
    return t if len(t) <= n else t[: n - 1].rsplit(" ", 1)[0] + "…"


def _matches(value: str, patterns: list[str]) -> bool:
    return any(re.search(p, value or "", re.IGNORECASE) for p in patterns)


def build(raw: dict, ctx: EditionContext, module_cfg: dict) -> dict:
    tz = ctx.window_start.tzinfo
    ignore_from = module_cfg.get("ignore_senders", [])
    ignore_subj = module_cfg.get("ignore_subjects", [])
    items = []
    for e in raw.get("items", []):
        if not e.get("subject") or not e.get("action"):
            continue
        if _matches(e.get("from", ""), ignore_from) or _matches(e["subject"], ignore_subj):
            continue
        received = None
        if e.get("received"):
            try:
                r = dt.datetime.fromisoformat(e["received"])
                r = (r if r.tzinfo else r.replace(tzinfo=tz)).astimezone(tz)
                received = r.strftime("%a %H:%M")
                sort_key = r.timestamp()
            except ValueError:
                sort_key = 0.0
        else:
            sort_key = 0.0
        items.append({
            "from": _clip(e.get("from"), MAX["from"]) or "Unknown sender",
            "subject": _clip(e["subject"], MAX["subject"]),
            "action": _clip(e["action"], MAX["action"]),
            "due": _clip(e.get("due"), MAX["due"]),
            "priority": "high" if e.get("priority") == "high" else "normal",
            "received": received,
            "_t": sort_key,
        })
    items.sort(key=lambda i: (i["priority"] != "high", -i["_t"]))
    for i in items:
        i.pop("_t")
    checked = int(raw.get("checked", len(items)))
    return {"window": raw.get("window", "last 24 hours"), "items": items,
            "others": max(checked - len(items), 0)}


def summary(data: dict) -> str:
    n = len(data["items"])
    if not n:
        return "No e-mail waiting for an answer."
    return f"{n} e-mail{'s' if n > 1 else ''} waiting for you, first from {data['items'][0]['from']}."


def run(ctx: EditionContext, module_cfg: dict, raw_file: Path) -> ModuleOutput:
    now = dt.datetime.now(dt.timezone.utc)
    try:
        raw = json.loads(raw_file.read_text(encoding="utf-8"))
        data = build(raw, ctx, module_cfg)
    except Exception as exc:
        return ModuleOutput(module="email", generated_at=now, status="error", error=f"{type(exc).__name__}: {exc}")
    urgent = any(i["priority"] == "high" for i in data["items"])
    cand = Candidate(id="email", module="email", kind="email", title="E-mail", body=Body(short=summary(data)),
                     data=data, relevance=0.9 if urgent else 0.7, reason="messages that ask for an action",
                     empty=not data["items"])
    return ModuleOutput(module="email", generated_at=now, candidates=[cand])
