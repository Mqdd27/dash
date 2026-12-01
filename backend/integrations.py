"""Kantong and boso integrations, plus the small TTL cache GitHub also uses.

Secrets come only from env (~/.config/dashboard.env) and go only into request headers.
Responses are reduced to the numbers the UI shows.
"""
import base64
import json
import re
import os
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta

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


def year_grid(totals, today, level):
    """GitHub-style weeks (Sunday first) for the last year: [[{date, count, level}]]."""
    start = today - timedelta(days=364)
    start -= timedelta(days=(start.weekday() + 1) % 7)
    weeks = []
    for w in range(0, (today - start).days + 1, 7):
        days = [start + timedelta(days=w + i) for i in range(7)]
        weeks.append([{"date": d.isoformat(), "count": totals.get(d.isoformat(), 0),
                       "level": level(totals.get(d.isoformat(), 0))} for d in days if d <= today])
    return weeks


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
    weeks = year_grid(totals, today, boso_level)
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


# ---------------------------------------------------------------- mhealth (Apple Health steps + sleep)
# Same math as mhealth's web/src/lib/health.js, so the numbers match its own dashboard.

def _stage(v):
    v = v.lower()
    return "deep" if "deep" in v else "rem" if "rem" in v else "awake" if "awake" in v else "inbed" if "bed" in v else "core"


def _pick_source(raw):  # iPhone + Watch both log the night: keep the one with stage detail, else the biggest
    by = {}
    for x in raw:
        by.setdefault(x["source"], []).append(x)
    if len(by) < 2:
        return raw
    staged = [l for l in by.values() if any(re.search("deep|rem|core", x["value"], re.I) for x in l)]
    return max(staged or list(by.values()), key=len)


def mhealth_stats(data, tz, today):
    t = lambda x: datetime.fromisoformat(x.replace("Z", "+00:00")).astimezone(tz)  # noqa: E731  (3.10 has no "Z")
    hourly = {}  # per hour keep the source with the most steps (iPhone and Watch count the same walk)
    for x in data.get("steps") or []:
        d = t(x["start"])
        src = hourly.setdefault((d.date().isoformat(), d.hour), {})
        src[x["source"]] = src.get(x["source"], 0) + float(x["value"])
    steps = {}
    for (day, _), by in hourly.items():
        steps[day] = steps.get(day, 0) + max(by.values())
    steps = {k: round(v) for k, v in steps.items()}

    raw = {}  # a night belongs to the date of start + 12h: 11 PM Mon and 3 AM Tue are both "Tue"
    for x in data.get("sleep") or []:
        raw.setdefault((t(x["start"]) + timedelta(hours=12)).date().isoformat(), []).append(x)
    nights = {}
    for k, xs in raw.items():
        segs = [(t(x["start"]), t(x["end"]), _stage(x["value"])) for x in _pick_source(xs)]
        asleep = [sg for sg in segs if sg[2] not in ("awake", "inbed")]
        if asleep:
            nights[k] = {"asleep": round(sum((e - b).total_seconds() for b, e, _ in asleep) / 60),
                         "bed": min(b for b, _, _ in segs).strftime("%H:%M"),
                         "wake": max(e for _, e, _ in asleep).strftime("%H:%M")}

    cfg = data.get("config") or {}
    goal, sleep_goal = int(cfg.get("stepGoal") or 10000), int(cfg.get("sleepGoalMin") or 480)
    week = [(today - timedelta(days=i)).isoformat() for i in range(7)]
    have = [steps[d] for d in week if d in steps]
    slept = [nights[d]["asleep"] for d in week if d in nights]
    last = max(nights) if nights else None
    level = lambda v: 0 if not v else 1 if v < goal * .5 else 2 if v < goal * .75 else 3 if v < goal else 4  # noqa: E731
    return {
        "weeks": year_grid(steps, today, level), "step_goal": goal, "sleep_goal": sleep_goal,
        "today_steps": steps.get(today.isoformat(), 0),
        "avg_steps_7": round(sum(have) / len(have)) if have else None,
        "goal_hits_7": sum(v >= goal for v in have),
        "year_steps": sum(steps.values()),
        "last_night": {"date": last, **nights[last]} if last else None,
        "avg_sleep_7": round(sum(slept) / len(slept)) if slept else None,
        "last_sync": (data.get("lastSync") or {}).get("at"),
    }


def mhealth(cfg, tz, today):
    user, pw = os.environ.get("MHEALTH_USER"), os.environ.get("MHEALTH_PASS")
    base = cfg.get("url", "http://127.0.0.1:8095").rstrip("/")
    q = urllib.parse.urlencode({"from": f"{today - timedelta(days=372)}T00:00:00Z",
                                "to": datetime.now(tz).isoformat(timespec="seconds")})
    headers = {"Authorization": "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()} if user else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{base}/api/data?{q}", headers=headers), timeout=15) as r:
            data = json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            return {"error": "mhealth: login refused (set MHEALTH_USER / MHEALTH_PASS in ~/.config/dashboard.env)"}
        return {"error": http_error("mhealth", e)}
    except Exception as e:
        return {"error": http_error("mhealth", e)}
    return mhealth_stats(data, tz, today)
