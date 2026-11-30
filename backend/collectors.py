"""System, process and service collectors. All read-only, no root needed.

parse_* / read_battery are pure-ish and unit-tested in tests/test_parsers.py.
"""
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache

import psutil


def run(cmd, timeout=5, env=None):
    """Run a command without a shell. Never raises: returns (rc, stdout, stderr)."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
        return p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        return 127, "", f"{cmd[0]} not found"
    except subprocess.TimeoutExpired:
        return 124, "", f"{cmd[0]} timed out"


def _read(d, name):
    try:
        with open(os.path.join(d, name)) as f:
            return f.read().strip()
    except OSError:
        return None


# ---------------------------------------------------------------- system

def read_battery(base="/sys/class/power_supply"):
    """Combined battery %. The T480 has two packs (BAT0 + BAT1), so sum energy across all."""
    now = full = power = 0
    statuses, packs = [], []
    for b in sorted(glob.glob(os.path.join(base, "BAT*"))):
        for n, f in (("energy_now", "energy_full"), ("charge_now", "charge_full")):
            vn, vf = _read(b, n), _read(b, f)
            if vn and vf:
                now, full = now + int(vn), full + int(vf)
                packs.append({"name": os.path.basename(b), "percent": round(int(vn) * 100 / int(vf), 1)})
                break
        s = _read(b, "status")
        if s:
            statuses.append(s)
        if packs and packs[-1]["name"] == os.path.basename(b):
            packs[-1]["status"] = s or "Unknown"
        pw = _read(b, "power_now")  # µW, only on energy_* batteries
        if pw and pw.isdigit():
            power += int(pw)
    if full:
        status = next((s for s in ("Charging", "Discharging") if s in statuses),
                      statuses[0] if statuses else "Unknown")
        out = {"percent": round(now * 100 / full, 1), "status": status, "packs": packs,
               "watts": round(power / 1e6, 1) if power else None}
        if power and status in ("Charging", "Discharging"):  # energy (µWh) / power (µW) = hours
            out["time_left"] = round((now if status == "Discharging" else full - now) / power * 3600)
        return out
    b = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    if b is None:
        return None
    status = "Discharging" if not b.power_plugged else ("Full" if b.percent >= 100 else "Charging")
    return {"percent": round(b.percent, 1), "status": status}


def disk(label, path):
    out = {"label": label, "path": path}
    if path != "/" and not os.path.ismount(path):
        return {**out, "error": "not mounted"}  # else disk_usage would silently report /
    try:
        u = psutil.disk_usage(path)
    except OSError as e:
        return {**out, "error": e.strerror or "unreadable"}
    part = next((p for p in psutil.disk_partitions() if p.mountpoint == path), None)
    return {**out, "percent": u.percent, "used": u.used, "total": u.total, "free": u.free,
            "device": part.device if part else None, "fstype": part.fstype if part else None}


@lru_cache(maxsize=None)
def host_info():
    """Static facts, read once: OS name, machine model, CPU model (all world-readable)."""
    os_name = cpu = ""
    try:
        with open("/etc/os-release") as f:
            os_name = next((l.split("=", 1)[1].strip().strip('"') for l in f if l.startswith("PRETTY_NAME=")), "")
    except OSError:
        pass
    try:
        with open("/proc/cpuinfo") as f:
            cpu = next((l.split(":", 1)[1].strip() for l in f if l.startswith("model name")), "")
    except OSError:
        pass
    cpu = re.sub(r"\((R|TM)\)|CPU|@.*", "", cpu).replace("  ", " ").strip()  # "Intel Core i5-8350U"
    return {"os": os_name, "machine": _read("/sys/class/dmi/id", "product_version") or "", "cpu_model": cpu}


def core_temps():
    t = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else {}
    return [{"label": x.label, "temp": round(x.current)} for x in t.get("coretemp", []) if x.label.startswith("Core")]


def cpu_temp():
    t = psutil.sensors_temperatures() if hasattr(psutil, "sensors_temperatures") else {}
    for key in ("coretemp", "k10temp", "thinkpad", "acpitz"):
        if t.get(key):
            return round(t[key][0].current)
    return None


def system(cfg):
    cores = psutil.cpu_percent(percpu=True)  # since previous call = one loop interval
    vm, sw = psutil.virtual_memory(), psutil.swap_memory()
    return {
        "hostname": socket.gethostname(),
        "uptime": time.time() - psutil.boot_time(),
        "load": [round(x, 2) for x in os.getloadavg()],
        **host_info(),
        "cpu": {"percent": round(sum(cores) / len(cores), 1), "cores": cores, "temp": cpu_temp(),
                "core_temps": core_temps(), "mhz": round(f.current) if (f := psutil.cpu_freq()) else None,
                "max_mhz": round(f.max) if f and f.max else None},
        # htop-style split: used (apps) / buffers / cache; buffers+cached are 0 where not reported
        "ram": {"percent": vm.percent, "used": vm.total - vm.available, "total": vm.total, "available": vm.available,
                "apps": max(0, vm.total - vm.free - vm.buffers - vm.cached) if hasattr(vm, "cached") else vm.total - vm.available,
                "buffers": getattr(vm, "buffers", 0), "cached": getattr(vm, "cached", 0)},
        "swap": {"percent": sw.percent, "used": sw.used, "total": sw.total, "free": sw.free},
        "disks": [disk(d["label"], d["path"]) for d in cfg.get("disks", [])],
        "battery": read_battery(),
    }


def top_apps(n=5):
    """Top processes grouped by name. CPU is % of the whole machine (like the CPU bar)."""
    groups, count = {}, 0
    # process_iter caches Process objects, so cpu_percent is a delta since the last loop.
    # AccessDenied -> attr is None, NoSuchProcess -> skipped; both handled by psutil.
    for p in psutil.process_iter(["name", "cpu_percent", "memory_percent"]):
        i = p.info
        count += 1
        if not i["name"]:
            continue
        g = groups.setdefault(i["name"], [0.0, 0.0])
        g[0] += i["cpu_percent"] or 0
        g[1] += i["memory_percent"] or 0
    ncpu = psutil.cpu_count() or 1
    rows = [{"name": k, "cpu": round(c / ncpu, 1), "mem": round(m, 1)} for k, (c, m) in groups.items()]
    return {
        "count": count,
        "cpu": sorted(rows, key=lambda r: -r["cpu"])[:n],
        "mem": sorted(rows, key=lambda r: -r["mem"])[:n],
    }


# ---------------------------------------------------------------- biggest folders

def parse_du(out, err, path, top=6):
    """`du -x -d1 -B1` lines are "bytes<TAB>dir"; the line for `path` itself is the total."""
    sizes = {}
    for line in out.splitlines():
        n, _, d = line.partition("\t")
        if n.isdigit():
            sizes[d] = int(n)
    total = sizes.pop(path.rstrip("/") or "/", None)
    rows = sorted(({"name": os.path.basename(d) or d, "bytes": b} for d, b in sizes.items()), key=lambda r: -r["bytes"])
    return {"total": total, "folders": rows[:top], "denied": err.count("Permission denied"), "scanned": time.time()}


_du_cache, _du_lock = {}, threading.Lock()


def biggest_folders(path, ttl=3600):
    """Top-level folder sizes of one mount. Slow (seconds on /), so: on demand, lowest CPU+IO priority,
    one scan at a time, cached an hour. No sudo, so unreadable folders are skipped and counted."""
    with _du_lock:
        hit = _du_cache.get(path)
        if hit and time.time() - hit["scanned"] < (60 if "error" in hit else ttl):
            return hit
        rc, out, err = run(["nice", "-n19", "ionice", "-c3", "du", "-x", "-d1", "-B1", path], timeout=180)
        if not out:  # rc 1 with output just means some folders were unreadable
            r = {"error": "scan timed out" if rc == 124 else (err.strip().splitlines() or ["du failed"])[-1][:120],
                 "scanned": time.time()}
        else:
            r = parse_du(out, err, path)
        _du_cache[path] = r
        return r


# ---------------------------------------------------------------- services

SYSTEMD_PROPS = "LoadState,ActiveState,SubState,ActiveEnterTimestampMonotonic,MemoryCurrent,NRestarts"


def parse_systemctl_show(text, now_mono):
    kv = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    if kv.get("LoadState") == "not-found":
        return {"status": "unknown", "detail": "unit not found"}
    state, sub = kv.get("ActiveState", ""), kv.get("SubState", "")
    status = {"active": "active", "reloading": "active", "inactive": "inactive", "failed": "failed"}.get(state)
    if status is None:  # activating/deactivating; a crash loop shows as activating (auto-restart)
        status = "failed" if sub == "auto-restart" else "unknown"
    out = {"status": status, "detail": f"{state} ({sub})" if state else "no data"}
    mono = int(kv.get("ActiveEnterTimestampMonotonic") or 0)
    if status == "active" and mono:
        out["uptime"] = max(0.0, now_mono - mono / 1e6)  # systemd and Python share CLOCK_MONOTONIC
    mem = kv.get("MemoryCurrent", "")
    if mem.isdigit() and int(mem) < 2**63:  # 2^64-1 / [not set] mean "unknown"
        out["memory"] = int(mem)
    if kv.get("NRestarts", "").isdigit():
        out["restarts"] = int(kv["NRestarts"])
    return out


PM2_STATUS = {"online": "active", "stopped": "inactive", "stopping": "inactive",
              "one-launch-status": "inactive", "errored": "failed"}


def parse_pm2_jlist(text, now):
    """name -> status dict. Only whitelisted fields: pm2_env contains the app's env vars."""
    m = re.search(r"^\[", text, re.M)  # pm2 may print (coloured) warnings before the JSON
    procs = json.JSONDecoder().raw_decode(text[m.start():])[0] if m else []
    out = {}
    for p in procs:
        env = p.get("pm2_env") or {}
        st = env.get("status", "")
        started = (env.get("pm_uptime") or 0) / 1000
        cur = {
            "status": PM2_STATUS.get(st, "unknown"),
            "detail": st,
            "memory": (p.get("monit") or {}).get("memory") or 0,
            "restarts": env.get("restart_time") or 0,
            "logs": [x for x in (env.get("pm_out_log_path"), env.get("pm_err_log_path")) if x],
        }
        if started:
            cur["since"] = started
            if st == "online":
                cur["uptime"] = max(0.0, now - started)
        prev = out.get(p.get("name"))
        if prev:  # cluster mode: several instances share a name
            cur["memory"] += prev["memory"]
            cur["restarts"] += prev["restarts"]
            cur["logs"] = prev["logs"]
            if prev["status"] == "active":
                cur["status"], cur["detail"] = "active", prev["detail"]
        out[p.get("name")] = cur
    return out


def parse_docker_state(text, now):
    st = json.loads(text)
    s = st.get("Status", "")
    if s == "running":
        status = "active"
    elif s in ("restarting", "dead") or (s == "exited" and st.get("ExitCode")):
        status = "failed"
    elif s in ("exited", "created", "paused"):
        status = "inactive"
    else:
        status = "unknown"
    out = {"status": status, "detail": s, "pid": st.get("Pid") or None}
    try:  # "2026-11-30T03:00:00.123456789Z" -> drop nanoseconds
        since = datetime.fromisoformat(st["StartedAt"][:19] + "+00:00").timestamp()
        if since > 0:
            out["since"] = since
            if status == "active":
                out["uptime"] = max(0.0, now - since)
    except (KeyError, ValueError):
        pass
    return out


def docker_error(stderr):
    e = stderr.lower()
    if "permission denied" in e:
        return "permission denied (add user to docker group)"
    if "no such object" in e or "no such container" in e:
        return "container not found"
    return stderr.strip().splitlines()[0][:120] if stderr.strip() else "docker error"


def tcp_check(target):
    host, _, port = str(target).rpartition(":")
    try:
        socket.create_connection((host or "127.0.0.1", int(port)), timeout=1).close()
        return {"status": "active", "detail": f"port {port} open"}
    except OSError:
        return {"status": "inactive", "detail": f"port {port} closed"}


def _proc_tree_rss(pid):
    try:
        p = psutil.Process(pid)
        return sum(x.memory_info().rss for x in [p, *p.children(recursive=True)])
    except psutil.Error:
        return None


def pm2_cmd(cfg):
    """pm2 is a node script under nvm: also put its bin dir on PATH so `node` resolves."""
    pm2 = cfg.get("pm2") or shutil.which("pm2") or next(
        iter(sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/pm2")), reverse=True)), None)
    if not pm2:
        return None, None
    env = {**os.environ, "PATH": os.path.dirname(pm2) + os.pathsep + os.environ.get("PATH", "")}
    return pm2, env


def pm2_list(cfg):
    pm2, env = pm2_cmd(cfg)
    if not pm2:
        return None, "pm2 not found (set pm2: in config.yaml)"
    rc, out, err = run([pm2, "jlist"], env=env)
    if rc != 0:
        return None, (err.strip().splitlines() or ["pm2 error"])[0][:120]
    try:
        return parse_pm2_jlist(out, time.time()), None
    except ValueError:
        return None, "could not parse pm2 jlist"


def check(s, pm2_procs, pm2_err):
    t, target = s["type"], s["target"]
    if t == "systemd":
        scope = ["--user"] if s.get("user") else []  # user: true = a `systemctl --user` unit of this account
        rc, out, err = run(["systemctl", *scope, "show", target, "-p", SYSTEMD_PROPS, "--no-pager"])
        if rc != 0:
            return {"status": "unknown", "detail": (err.strip() or "systemctl error")[:120]}
        r = parse_systemctl_show(out, time.monotonic())
        if "uptime" in r:
            r["since"] = time.time() - r["uptime"]
        return r
    if t == "pm2":
        if pm2_procs is None:
            return {"status": "unknown", "detail": pm2_err}
        r = dict(pm2_procs.get(target) or {"status": "inactive", "detail": "not in pm2 list"})
        r.pop("logs", None)
        return r
    if t == "docker":
        rc, out, err = run(["docker", "inspect", "-f", "{{json .State}}", target])
        if rc != 0:
            return {"status": "unknown", "detail": docker_error(err)}
        r = parse_docker_state(out, time.time())
        pid = r.pop("pid")
        if pid:
            r["memory"] = _proc_tree_rss(pid)  # /proc/<pid>/statm is world-readable
        return r
    if t == "tcp":
        return tcp_check(target)
    return {"status": "unknown", "detail": f"unknown type {t}"}


def services(cfg):
    svcs = cfg.get("services") or []
    pm2_procs, pm2_err = pm2_list(cfg) if any(s["type"] == "pm2" for s in svcs) else (None, None)

    def one(s):
        r = {"status": "unknown", "detail": ""}
        try:
            r.update(check(s, pm2_procs, pm2_err))
        except Exception as e:  # one broken check must not blank the whole card
            r["detail"] = f"check error: {type(e).__name__}"
        return {"name": s["name"], "type": s["type"], "target": str(s["target"]), "url": s.get("url"),
                "sub": s.get("sub"), "icon": s.get("icon"), "color": s.get("color"), **r}

    with ThreadPoolExecutor(8) as ex:  # slow tcp/docker checks run in parallel
        return list(ex.map(one, svcs))


# ---------------------------------------------------------------- logs (on demand, read-only)

def _tail(path, n=20, block=65536):
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - block))
            return f.read().decode("utf-8", "replace").splitlines()[-n:]
    except OSError as e:
        return [f"[{os.path.basename(path)}: {e.strerror}]"]


def service_logs(s, cfg):
    t, target = s["type"], s["target"]
    if t == "systemd":
        scope = ["--user"] if s.get("user") else []
        rc, out, err = run(["journalctl", *scope, "-u", target, "-n", "20", "--no-pager", "-o", "short-iso"])
        return (out + err).splitlines()[-25:]
    if t == "docker":
        rc, out, err = run(["docker", "logs", "--tail", "20", target])
        if rc != 0:
            return [docker_error(err)]
        return (out + err).splitlines()[-40:]
    if t == "pm2":
        procs, err = pm2_list(cfg)
        if procs is None:
            return [err]
        p = procs.get(target)
        if not p:
            return ["not in pm2 list"]
        return [line for path in p["logs"] for line in [f"== {os.path.basename(path)} ==", *_tail(path)]]
    return ["no logs for tcp port checks"]
