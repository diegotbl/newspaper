"""Weight from the Google Health API (successor of the Fitbit Web API).

The reader logs his weight in the Google Health app ("Log" > Weight). This
reads it back with a refresh token obtained once with
`scripts/google_health_auth.py` (a Google Cloud project in Personal mode, so
no verification and no 7-day expiry). Credentials come from the environment:

    GOOGLE_HEALTH_CLIENT_ID, GOOGLE_HEALTH_CLIENT_SECRET, GOOGLE_HEALTH_REFRESH_TOKEN

The list response is parsed defensively: the public docs name the `weight`
data type and its `weightGrams` field but do not show the full list schema,
so the parser looks for `weightGrams` and the first timestamp in each point.
"""

from __future__ import annotations

import datetime as dt
import os
import re

import requests

TOKEN_URL = "https://oauth2.googleapis.com/token"
LIST_URL = "https://health.googleapis.com/v4/users/me/dataTypes/weight/dataPoints"
SCOPE = "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly"
ENV = ("GOOGLE_HEALTH_CLIENT_ID", "GOOGLE_HEALTH_CLIENT_SECRET", "GOOGLE_HEALTH_REFRESH_TOKEN")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}([T ]\d{2}:\d{2}.*)?$")


class NotConfigured(RuntimeError):
    pass


def credentials() -> tuple[str, str, str]:
    vals = tuple(os.environ.get(k, "").strip() for k in ENV)
    if not all(vals):
        raise NotConfigured("Google Health is not connected (set " + ", ".join(ENV) + ")")
    return vals  # type: ignore[return-value]


def access_token(timeout: float = 20) -> str:
    cid, secret, refresh = credentials()
    r = requests.post(TOKEN_URL, data={"client_id": cid, "client_secret": secret, "refresh_token": refresh,
                                       "grant_type": "refresh_token"}, timeout=timeout)
    r.raise_for_status()
    return r.json()["access_token"]


def _find(obj, key: str):
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        for v in obj.values():
            found = _find(v, key)
            if found is not None:
                return found
    elif isinstance(obj, list):
        for v in obj:
            found = _find(v, key)
            if found is not None:
                return found
    return None


def _first_time(obj) -> str | None:
    if isinstance(obj, str):
        return obj if ISO_RE.match(obj) else None
    if isinstance(obj, dict):
        for k in ("physicalTime", "time", "startTime", "civilTime", "date"):
            if k in obj:
                t = _first_time(obj[k])
                if t:
                    return t
        for v in obj.values():
            t = _first_time(v)
            if t:
                return t
    if isinstance(obj, list):
        for v in obj:
            t = _first_time(v)
            if t:
                return t
    return None


def parse_points(points: list[dict], tz) -> list[dict]:
    out: list = []
    for p in points:
        grams = _find(p, "weightGrams")
        when = _first_time(p.get("sampleTime", p))
        if grams is None or not when:
            continue
        t = dt.datetime.fromisoformat(when.replace("Z", "+00:00")) if "T" in when else dt.datetime.fromisoformat(when + "T12:00:00")
        t = t.astimezone(tz) if t.tzinfo else t.replace(tzinfo=tz)
        out.append((t, {"date": t.date().isoformat(), "kg": round(float(grams) / 1000, 2)}))
    out.sort(key=lambda x: x[0])   # time order: the module keeps the last weighing of each day
    return [row for _, row in out]


def fetch(since: dt.date, tz, timeout: float = 30, max_pages: int = 20) -> list[dict]:
    token = access_token()
    headers = {"Authorization": f"Bearer {token}"}
    params: dict = {"pageSize": 1000}
    points: list[dict] = []
    for _ in range(max_pages):
        r = requests.get(LIST_URL, headers=headers, params=params, timeout=timeout)
        r.raise_for_status()
        body = r.json()
        points.extend(body.get("dataPoints", body.get("points", [])))
        nxt = body.get("nextPageToken")
        if not nxt:
            break
        params["pageToken"] = nxt
    return [m for m in parse_points(points, tz) if m["date"] >= since.isoformat()]
