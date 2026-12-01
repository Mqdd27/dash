"""Telegram alerts from the collector loop: a problem must last `after` seconds before it alerts,
and alerts once more when it clears. Env: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID.
Test: python backend/alerts.py --test
"""
import json
import logging
import os
import socket
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("dashboard.alerts")


def problems(snap, cfg):
    """{key: message} for everything wrong in one snapshot."""
    crit = (cfg.get("thresholds") or {}).get("crit", 95)
    s, out = snap["system"], {}
    for svc in snap["services"]:
        if svc["status"] != "active":
            out["svc:" + svc["name"]] = f"🔴 {svc['name']} is {svc['status']}" + (f" ({svc['detail']})" if svc.get("detail") else "")
    for d in s["disks"]:
        if d.get("error"):
            out["disk:" + d["path"]] = f"🟠 {d['path']} {d['error']}"
        elif d["percent"] >= crit:
            out["disk:" + d["path"]] = f"🟠 {d['path']} is {d['percent']:.0f}% full ({(d['total'] - d['used']) / 2**30:.0f} GB free)"
    b = s.get("battery")
    if b and b["status"] == "Discharging" and b["percent"] < 20:
        out["battery"] = f"🔋 On battery, {b['percent']:.0f}% left (power cut?)"
    t = s["cpu"].get("temp")
    if t is not None and t >= 90:
        out["temp"] = f"🌡 CPU at {t}°C"
    return out


def step(state, current, now, after):
    """Advance alert state. state: {key: {"since", "msg", "sent"}}. Returns messages to send."""
    msgs = []
    for k, m in current.items():
        st = state.setdefault(k, {"since": now, "sent": False})
        st["msg"] = m
        if not st["sent"] and now - st["since"] >= after:
            st["sent"] = True
            msgs.append(m)
    for k in [k for k in state if k not in current]:
        if state.pop(k)["sent"]:
            msgs.append("✅ Resolved: " + resolved_text(k))
    return msgs


def resolved_text(key):
    kind, _, name = key.partition(":")
    return {"svc": f"{name} is active again", "disk": f"{name} is back under the limit",
            "battery": "back on mains power", "temp": "CPU temperature is normal"}.get(kind) or key


def send(text):
    token, chat = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
    if not (token and chat):
        return False
    body = json.dumps({"chat_id": chat, "text": f"[{socket.gethostname()}] {text}"}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body,
                                 headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=10).close()
        return True
    except urllib.error.HTTPError as e:  # Telegram's reason, e.g. "chat not found"; never the URL (has the token)
        try:
            reason = json.load(e).get("description")
        except Exception:
            reason = None
        log.warning("telegram send failed: HTTP %s %s", e.code, reason or "")
        return False
    except Exception as e:
        log.warning("telegram send failed: %s", type(e).__name__)
        return False


class Alerter:
    def __init__(self, cfg):
        self.cfg, self.state = cfg, {}
        self.after = (cfg.get("alerts") or {}).get("after_seconds", 60)
        self.on = bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))

    def check(self, snap):
        if not self.on:
            return
        for m in step(self.state, problems(snap, self.cfg), time.time(), self.after):
            threading.Thread(target=send, args=(m,), daemon=True).start()  # never block the collector


if __name__ == "__main__":
    import sys
    if "--test" in sys.argv:
        logging.basicConfig(format="%(message)s")
        print("sent" if send("✅ Test alert from the dashboard") else
              "not sent (reason above): TELEGRAM_CHAT_ID must be your numeric id, and you must message the bot first")
