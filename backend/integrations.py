"""Kantong and boso integrations, plus the small TTL cache GitHub also uses.

Secrets come only from env (~/.config/dashboard.env) and go only into request headers.
Responses are reduced to the numbers the UI shows.
"""
import json
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta

_cache = {}
_lock = threading.Lock()


def cached(key, ttl, fn):
    """Call fn() at most once per ttl per key. Errors are cached 60s so a down API isn't hammered."""
    with _lock:  # also serialises fetches = simple rate limit
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < hit[1]:
            return hit[2]
        data = fn()
        _cache[key] = (time.time(), 60 if "error" in data else ttl, data)
        return data


def http_json(url, token, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.load(r)


def http_error(name, e):
    if isinstance(e, urllib.error.HTTPError):
        return f"{name}: HTTP {e.code}" + (" (check the token)" if e.code in (401, 403) else "")
    if isinstance(e, urllib.error.URLError):
        return f"{name} unreachable: {e.reason}"
    return f"{name}: {type(e).__name__}"


# ---------------------------------------------------------------- Kantong

def map_kantong(s, top=5):
    out = [c for c in s.get("by_category") or [] if c.get("type") == "out"]
    return {
        "month": (s.get("month") or "")[:7],
        "in": s.get("in", 0), "out": s.get("out", 0), "net": s.get("net", 0),
        "top": sorted(out, key=lambda c: -c["total"])[:top],
    }


def kantong(cfg, month):
    token = os.environ.get("KANTONG_TOKEN")
    if not token:
        return {"error": "KANTONG_TOKEN not set in ~/.config/dashboard.env"}
    base = cfg.get("url", "http://127.0.0.1:8090").rstrip("/")
    try:
        return map_kantong(http_json(f"{base}/api/summary?month={month}", token))
    except Exception as e:
        return {"error": http_error("Kantong", e)}


# ---------------------------------------------------------------- boso (Turso)

BOSO_SQL = """SELECT json_extract(data, '$.localDate') AS day, SUM(json_extract(data, '$.xp')) AS xp
FROM sync_docs WHERE kind = 'activity'
  AND user_id = COALESCE((SELECT id FROM users WHERE email = ?), (SELECT MIN(id) FROM users))
GROUP BY day"""


def turso_rows(resp):
    """Hrana-over-HTTP pipeline response -> list of plain value lists."""
    r = resp["results"][0]
    if r.get("type") == "error":
        raise ValueError(r["error"].get("message", "turso error"))
    return [[None if c["type"] == "null" else c["value"] for c in row] for row in r["response"]["result"]["rows"]]


def boso_level(xp):  # same thresholds as boso's own heatmap (apps/web/src/lib/stats.ts)
    return 0 if xp <= 0 else 1 if xp < 10 else 2 if xp < 30 else 3 if xp < 60 else 4


def boso_stats(totals, goal, today):
    """totals: {YYYY-MM-DD: xp}. Mirrors boso's streak(): today not met yet still counts to yesterday."""
    met = lambda d: totals.get(d.isoformat(), 0) >= goal  # noqa: E731
    current, day = 0, today if met(today) else today - timedelta(days=1)
    while met(day):
        current, day = current + 1, day - timedelta(days=1)
    longest = run = 0
    prev = None
    for d in sorted(date.fromisoformat(k) for k in totals if met(date.fromisoformat(k))):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        longest, prev = max(longest, run), d
    start = today - timedelta(days=364)
    start -= timedelta(days=(start.weekday() + 1) % 7)  # back to Sunday, like the GitHub grid
    weeks = []
    for w in range(0, (today - start).days + 1, 7):
        days = [start + timedelta(days=w + i) for i in range(7)]
        weeks.append([{"date": d.isoformat(), "count": totals.get(d.isoformat(), 0),
                       "level": boso_level(totals.get(d.isoformat(), 0))} for d in days if d <= today])
    year = sum(v for k, v in totals.items() if k >= (today - timedelta(days=364)).isoformat())
    return {"current": current, "longest": longest, "goal": goal,
            "today": totals.get(today.isoformat(), 0), "year_xp": year, "weeks": weeks}


def boso(cfg, today):
    url, token = os.environ.get("TURSO_DATABASE_URL"), os.environ.get("TURSO_AUTH_TOKEN")
    if not url or not token:
        return {"error": "TURSO_DATABASE_URL / TURSO_AUTH_TOKEN not set in ~/.config/dashboard.env"}
    body = {"requests": [{"type": "execute", "stmt": {"sql": BOSO_SQL, "args": [
        {"type": "text", "value": os.environ.get("BOSO_EMAIL", "")}]}}, {"type": "close"}]}
    try:
        rows = turso_rows(http_json(url.replace("libsql://", "https://", 1).rstrip("/") + "/v2/pipeline", token, body))
    except Exception as e:
        return {"error": http_error("Turso", e) if not isinstance(e, ValueError) else f"Turso: {e}"[:160]}
    totals = {d: int(float(xp or 0)) for d, xp in rows if d}
    return boso_stats(totals, int(cfg.get("daily_goal", 20)), today)


# ---------------------------------------------------------------- qBittorrent

QBIT_FIELDS = ("name", "state", "progress", "dlspeed", "upspeed", "eta", "size", "num_seeds", "num_leechs")
_qbit_sid = None


def map_qbit(torrents):
    rows = [{k: t.get(k) for k in QBIT_FIELDS} for t in torrents]  # whitelist: no paths, hashes, trackers
    return {"torrents": sorted(rows, key=lambda t: -(t["dlspeed"] or 0) - (t["upspeed"] or 0)),
            "dl": sum(t["dlspeed"] or 0 for t in rows), "up": sum(t["upspeed"] or 0 for t in rows)}


def qbit(cfg):
    """Active torrents via the WebUI API. Login with QBIT_USERNAME/QBIT_PASSWORD, SID kept in memory."""
    global _qbit_sid
    user, pw = os.environ.get("QBIT_USERNAME"), os.environ.get("QBIT_PASSWORD")
    if not (user and pw):
        return {"error": "QBIT_USERNAME / QBIT_PASSWORD not set in ~/.config/dashboard.env"}
    base = cfg.get("url", "http://127.0.0.1:8080").rstrip("/")

    def login():
        body = urllib.parse.urlencode({"username": user, "password": pw}).encode()
        req = urllib.request.Request(base + "/api/v2/auth/login", data=body, headers={"Referer": base})
        with urllib.request.urlopen(req, timeout=10) as r:
            sid = next((c.split(";")[0].split("=", 1)[1] for c in r.headers.get_all("Set-Cookie") or []
                        if c.startswith("SID=")), None)
            if not sid:  # qBittorrent answers 200 "Fails." on a bad password
                raise PermissionError
            return sid

    def info():
        req = urllib.request.Request(base + "/api/v2/torrents/info?filter=active", headers={"Cookie": "SID=" + _qbit_sid})
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)

    try:
        if not _qbit_sid:
            _qbit_sid = login()
        try:
            return map_qbit(info())
        except urllib.error.HTTPError as e:
            if e.code != 403:
                raise
            _qbit_sid = login()  # session expired
            return map_qbit(info())
    except PermissionError:
        _qbit_sid = None
        return {"error": "qBittorrent login failed (check QBIT_USERNAME / QBIT_PASSWORD)"}
    except Exception as e:
        _qbit_sid = None
        return {"error": http_error("qBittorrent", e)}
