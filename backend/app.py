"""Read-only home server dashboard. Run: python backend/app.py"""
import hmac
import logging
import os
import re
import sys
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

import uvicorn
import yaml
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import alerts
import collectors
import github
import integrations

ROOT = Path(__file__).resolve().parent.parent
with open(os.environ.get("DASHBOARD_CONFIG", ROOT / "config.yaml")) as f:
    CFG = yaml.safe_load(f)
TOKEN = os.environ.get("DASHBOARD_TOKEN", "")
TZ = CFG.get("timezone", "Asia/Jakarta")
log = logging.getLogger("dashboard")

snapshot = {"updated": 0}


def loop():
    global snapshot
    interval = CFG.get("interval", 3)
    alerter = alerts.Alerter(CFG)
    while True:
        start = time.time()
        try:
            snapshot = {
                "system": collectors.system(CFG),
                "top": collectors.top_apps(),
                "services": collectors.services(CFG),
                "updated": time.time(),
            }
        except Exception:  # keep last snapshot; the UI flags it as stale
            log.exception("collect failed")
        try:
            alerter.check(snapshot)
        except Exception:
            log.exception("alert check failed")
        time.sleep(max(0.5, interval - (time.time() - start)))


@asynccontextmanager
async def lifespan(_):
    threading.Thread(target=loop, daemon=True).start()
    yield


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)


@app.middleware("http")
async def auth(request: Request, call_next):
    if TOKEN and request.url.path.startswith("/api/"):
        given = request.headers.get("authorization", "")[len("Bearer "):]
        if not hmac.compare_digest(given.encode(), TOKEN.encode()):
            return JSONResponse({"error": "unauthorized"}, status_code=401)
    resp = await call_next(request)
    # dashboard is live data + small assets: never let a browser or Cloudflare serve a stale copy
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.get("/api/stats")
def stats():
    s = snapshot
    return {
        **s,
        "age": time.time() - s["updated"] if s["updated"] else None,
        "meta": {"stale_after": CFG.get("stale_after", 15), "timezone": TZ,
                 "interval": CFG.get("interval", 3), **CFG.get("thresholds", {"warn": 85, "crit": 95}),
                 "kantong_url": (CFG.get("kantong") or {}).get("url"), "boso_url": (CFG.get("boso") or {}).get("url"),
                 "mhealth_url": (CFG.get("mhealth") or {}).get("link")},
    }


@app.get("/api/services/{name}/logs")
def service_logs(name: str):
    s = next((s for s in CFG.get("services") or [] if s["name"] == name), None)
    if not s:  # only configured services; the name never reaches a shell
        raise HTTPException(404, "unknown service")
    return {"lines": collectors.service_logs(s, CFG)}


def valid_month(month):
    if month and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month):
        return month
    return datetime.now(ZoneInfo(TZ)).strftime("%Y-%m")


@app.get("/api/github")
def gh(month: Optional[str] = None):
    return github.get(valid_month(month), CFG.get("github", {}).get("cache_minutes", 15) * 60)


@app.get("/api/kantong")
def kantong(month: Optional[str] = None):
    month, cfg = valid_month(month), CFG.get("kantong") or {}
    return integrations.cached("kantong:" + month, 60, lambda: integrations.kantong(cfg, month))


@app.get("/api/boso")
def boso():
    today, cfg = datetime.now(ZoneInfo(TZ)).date(), CFG.get("boso") or {}
    return integrations.cached("boso", 300, lambda: integrations.boso(cfg, today))


@app.get("/api/disks/{i}/folders")
def disk_folders(i: int):
    disks = CFG.get("disks") or []
    if not 0 <= i < len(disks):  # only configured mounts, never a path from the client
        raise HTTPException(404, "unknown disk")
    return collectors.biggest_folders(disks[i]["path"])


@app.get("/api/mhealth")
def mhealth():
    tz = ZoneInfo(TZ)
    return integrations.cached("mhealth", 300, lambda: integrations.mhealth(CFG.get("mhealth") or {}, tz, datetime.now(tz).date()))


@app.get("/api/torrents")
def torrents():
    return integrations.cached("qbit", 5, lambda: integrations.qbit(CFG.get("qbittorrent") or {}))


app.mount("/", StaticFiles(directory=ROOT / "frontend", html=True), name="static")

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    host = str(CFG.get("bind", "127.0.0.1"))
    if host in ("0.0.0.0", "::", ""):
        sys.exit("refusing to bind all interfaces: set bind to the Tailscale IP or 127.0.0.1")
    if not TOKEN:
        log.warning("DASHBOARD_TOKEN not set: API is open to anyone on the tailnet")
    uvicorn.run(app, host=host, port=int(CFG.get("port", 8787)), access_log=False)
