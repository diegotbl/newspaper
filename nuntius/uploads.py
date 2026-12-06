"""Photos the reader sends in the Claude project chat (vote sheets).

Files uploaded in the project land in /mnt/project-files/uploads/hearth/,
named by id, without extension. `new_images` lists the image files of the
last days that the daily run has not looked at yet; `mark_seen` records one
so it is never looked at again (state/uploads_seen.json).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path

from . import state

UPLOADS_DIR = Path("/mnt/project-files/uploads/hearth")

_MAGIC = (
    (b"\xff\xd8\xff", "jpeg"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"GIF8", "gif"),
)


def image_kind(path: Path) -> str | None:
    try:
        head = path.open("rb").read(16)
    except OSError:
        return None
    for magic, kind in _MAGIC:
        if head.startswith(magic):
            return kind
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[4:8] == b"ftyp" and head[8:12] in (b"heic", b"heix", b"mif1", b"msf1", b"avif"):
        return "heic"
    return None


def seen() -> set[str]:
    return {i["id"] for i in state._load("uploads_seen.json")}


def mark_seen(upload_id: str, note: str = "") -> None:
    items = [i for i in state._load("uploads_seen.json") if i["id"] != upload_id]
    items.append({"id": upload_id, "date": dt.date.today().isoformat(), "note": note})
    state._save("uploads_seen.json", items)


def new_images(base: Path = UPLOADS_DIR, days: int = 7, now: dt.datetime | None = None) -> list[dict]:
    """Unseen image uploads from the last `days` days, oldest first."""
    if not base.is_dir():
        return []
    now = now or dt.datetime.now()
    limit = now - dt.timedelta(days=days)
    done = seen()
    out = []
    for p in base.iterdir():
        if not p.is_file() or p.name in done:
            continue
        mtime = dt.datetime.fromtimestamp(p.stat().st_mtime)
        if mtime < limit:
            continue
        kind = image_kind(p)
        if kind:
            out.append({"id": p.name, "path": str(p), "kind": kind, "uploaded": mtime.isoformat(timespec="minutes")})
    return sorted(out, key=lambda i: i["uploaded"])
