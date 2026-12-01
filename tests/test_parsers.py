import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from collectors import docker_error, parse_docker_state, parse_pm2_jlist, parse_systemctl_show, read_battery  # noqa: E402
from github import gh_error, map_github  # noqa: E402


# ---------------- systemctl

def test_systemctl_active():
    out = ("LoadState=loaded\nActiveState=active\nSubState=running\n"
           "ActiveEnterTimestampMonotonic=100000000\nMemoryCurrent=52428800\nNRestarts=2\n")
    r = parse_systemctl_show(out, now_mono=160.0)
    assert r["status"] == "active"
    assert r["uptime"] == 60.0
    assert r["memory"] == 52428800
    assert r["restarts"] == 2


def test_systemctl_failed_and_unset_memory():
    out = "LoadState=loaded\nActiveState=failed\nSubState=failed\nMemoryCurrent=[not set]\n"
    r = parse_systemctl_show(out, 0)
    assert r["status"] == "failed" and "memory" not in r and "uptime" not in r
    r = parse_systemctl_show(out.replace("[not set]", "18446744073709551615"), 0)
    assert "memory" not in r


def test_systemctl_inactive_missing_and_crashloop():
    assert parse_systemctl_show("LoadState=loaded\nActiveState=inactive\nSubState=dead\n", 0)["status"] == "inactive"
    assert parse_systemctl_show("LoadState=not-found\nActiveState=inactive\n", 0)["status"] == "unknown"
    loop = parse_systemctl_show("LoadState=loaded\nActiveState=activating\nSubState=auto-restart\n", 0)
    assert loop["status"] == "failed"


# ---------------- pm2

PM2 = [
    {"name": "digital-board", "monit": {"memory": 1000, "cpu": 1},
     "pm2_env": {"status": "online", "pm_uptime": 1_000_000, "restart_time": 3,
                 "pm_out_log_path": "/x/out.log", "pm_err_log_path": "/x/err.log",
                 "SECRET_KEY": "hunter2", "env": {"DB_PASSWORD": "hunter2"}}},
    {"name": "worker", "monit": {"memory": 5}, "pm2_env": {"status": "stopped", "restart_time": 0}},
    {"name": "crashy", "monit": {"memory": 0}, "pm2_env": {"status": "errored"}},
]


def test_pm2_parse_and_no_env_leak():
    noise = "\x1b[31m>>>> In-memory PM2 is out-of-date, do:\n>>>> $ pm2 update\x1b[39m\n"
    r = parse_pm2_jlist(noise + json.dumps(PM2), now=1060.0)
    d = r["digital-board"]
    assert d["status"] == "active" and d["uptime"] == 60.0 and d["memory"] == 1000 and d["restarts"] == 3
    assert r["worker"]["status"] == "inactive" and "uptime" not in r["worker"]
    assert r["crashy"]["status"] == "failed"
    assert "hunter2" not in json.dumps(r)


def test_pm2_cluster_instances_merge():
    procs = [PM2[1], {**PM2[1], "pm2_env": {"status": "online", "restart_time": 1}, "monit": {"memory": 7}}]
    r = parse_pm2_jlist(json.dumps(procs), now=0)["worker"]
    assert r["status"] == "active" and r["memory"] == 12 and r["restarts"] == 1


def test_pm2_empty():
    assert parse_pm2_jlist("[]", 0) == {}
    assert parse_pm2_jlist("", 0) == {}


# ---------------- docker

def test_docker_states():
    run = parse_docker_state(json.dumps({"Status": "running", "Pid": 42, "StartedAt": "1970-01-01T00:01:00.123456789Z"}), now=120)
    assert run["status"] == "active" and run["uptime"] == 60 and run["pid"] == 42
    bad = parse_docker_state(json.dumps({"Status": "exited", "ExitCode": 137, "StartedAt": "0001-01-01T00:00:00Z"}), 0)
    assert bad["status"] == "failed"
    assert parse_docker_state(json.dumps({"Status": "exited", "ExitCode": 0}), 0)["status"] == "inactive"
    assert docker_error("permission denied while trying to connect to the Docker daemon socket").startswith("permission denied")
    assert docker_error("Error: No such object: nope") == "container not found"


# ---------------- battery

def _bat(tmp, name, now, full, status):
    d = tmp / name
    d.mkdir()
    (d / "energy_now").write_text(str(now))
    (d / "energy_full").write_text(str(full))
    (d / "status").write_text(status + "\n")


def test_battery_two_packs(tmp_path):
    _bat(tmp_path, "BAT0", 20, 100, "Not charging")
    _bat(tmp_path, "BAT1", 60, 100, "Charging")
    (tmp_path / "BAT1" / "power_now").write_text("20")  # µW; both packs: 200 - 80 = 120 µWh to fill at 20 µW = 6 h
    b = read_battery(str(tmp_path))
    assert (b["percent"], b["status"]) == (40.0, "Charging")
    assert [(p["name"], p["percent"], p["status"]) for p in b["packs"]] == [("BAT0", 20.0, "Not charging"), ("BAT1", 60.0, "Charging")]
    assert b["time_left"] == 6 * 3600


# ---------------- github

def _gh_response():
    week = {"contributionDays": [{"date": "2026-11-29", "contributionCount": 3, "contributionLevel": "SECOND_QUARTILE"}]}
    return {"data": {"viewer": {
        "login": "Mqdd27",
        "year": {"contributionCalendar": {"totalContributions": 1080, "weeks": [week]}},
        "month": {
            "totalCommitContributions": 344, "totalPullRequestContributions": 3, "totalIssueContributions": 2,
            "commitContributionsByRepository": [
                {"repository": {"nameWithOwner": "Mqdd27/Kantong", "url": "u"}, "contributions": {"totalCount": 300}}],
            "pullRequestContributionsByRepository": [{
                "repository": {"nameWithOwner": "Mqdd27/Kantong", "url": "u"},
                "contributions": {"totalCount": 3, "nodes": [
                    {"pullRequest": {"title": "a", "url": "1", "state": "MERGED", "merged": True}},
                    {"pullRequest": {"title": "b", "url": "2", "state": "OPEN", "merged": False}},
                    {"pullRequest": {"title": "c", "url": "3", "state": "CLOSED", "merged": False}}]}}],
            "issueContributionsByRepository": [{
                "repository": {"nameWithOwner": "Mqdd27/peron", "url": "u2"},
                "contributions": {"totalCount": 2, "nodes": [
                    {"issue": {"title": "x", "url": "4", "state": "CLOSED"}},
                    {"issue": {"title": "y", "url": "5", "state": "OPEN"}}]}}],
            "repositoryContributions": {"nodes": [
                {"repository": {"nameWithOwner": "Mqdd27/new", "url": "u3", "createdAt": "2026-11-02T00:00:00Z"}}]},
        }}}}


def test_github_mapping():
    r = map_github(_gh_response())
    assert r["total"] == 1080
    assert r["weeks"][0][0] == {"date": "2026-11-29", "count": 3, "level": 2}
    assert r["summary"] == {"commits": 344, "prs_opened": 3, "prs_merged": 1, "issues_opened": 2,
                            "issues_closed": 1, "repos_touched": 2}
    pr = r["prs"][0]
    assert (pr["merged"], pr["open"], pr["closed"]) == (1, 1, 1)
    assert [i["state"] for i in pr["items"]] == ["MERGED", "OPEN", "CLOSED"]
    assert r["repos_created"][0]["repo"] == "Mqdd27/new"


def test_github_errors():
    assert "not installed" in gh_error(127, "gh not found")
    assert "gh auth login" in gh_error(4, "To get started with GitHub CLI, please run:  gh auth login")


# ---------------- Kantong / boso

from datetime import date  # noqa: E402

from integrations import boso_stats, map_kantong, turso_rows  # noqa: E402


def test_kantong_mapping():
    s = {"month": "2026-11-01", "in": 100, "out": 70, "net": 30, "by_category": [
        {"type": "in", "category": "Salary", "total": 100, "count": 1},
        {"type": "out", "category": "Rent", "total": 50, "count": 1},
        {"type": "out", "category": "Food", "total": 20, "count": 9}]}
    r = map_kantong(s, top=5)
    assert r["month"] == "2026-11" and r["net"] == 30
    assert [c["category"] for c in r["top"]] == ["Rent", "Food"]  # income excluded


def test_turso_rows():
    resp = {"results": [{"type": "ok", "response": {"type": "execute", "result": {"rows": [
        [{"type": "text", "value": "2026-11-29"}, {"type": "integer", "value": "25"}],
        [{"type": "text", "value": "2026-11-30"}, {"type": "null"}]]}}}, {"type": "ok"}]}
    assert turso_rows(resp) == [["2026-11-29", "25"], ["2026-11-30", None]]


def test_boso_streak():
    today = date(2026, 11, 30)
    totals = {"2026-11-27": 20, "2026-11-28": 30, "2026-11-29": 25, "2026-11-30": 5,  # today not met yet
              "2026-10-01": 20, "2026-10-02": 20, "2026-10-03": 20, "2026-10-04": 20}
    r = boso_stats(totals, goal=20, today=today)
    assert r["current"] == 3 and r["longest"] == 4 and r["today"] == 5
    assert r["weeks"][-1][-1] == {"date": "2026-11-30", "count": 5, "level": 1}
    assert date.fromisoformat(r["weeks"][0][0]["date"]).weekday() == 6  # grid starts on Sunday
    assert boso_stats({"2026-11-28": 20}, 20, today)["current"] == 0  # missed yesterday -> broken


def test_map_qbit_whitelists_and_sorts():
    from integrations import map_qbit
    r = map_qbit([
        {"name": "a", "state": "uploading", "progress": 1, "dlspeed": 0, "upspeed": 10, "save_path": "/secret", "hash": "x"},
        {"name": "b", "state": "downloading", "progress": 0.5, "dlspeed": 500, "upspeed": 0},
    ])
    assert [t["name"] for t in r["torrents"]] == ["b", "a"]
    assert "save_path" not in r["torrents"][0] and "hash" not in r["torrents"][1]
    assert (r["dl"], r["up"]) == (500, 10)


def test_parse_du_total_and_top():
    from collectors import parse_du
    out = "210\t/data/arr\n6\t/data/opencloud\n1\t/data/lost+found\n217\t/data\n"
    r = parse_du(out, "du: cannot read directory '/data/x': Permission denied\n", "/data", top=2)
    assert r["total"] == 217 and r["denied"] == 1
    assert [(f["name"], f["bytes"]) for f in r["folders"]] == [("arr", 210), ("opencloud", 6)]
    assert parse_du("5\t/usr\n9\t/\n", "", "/")["total"] == 9


def test_alert_step_waits_then_resolves():
    from alerts import step
    st = {}
    assert step(st, {"svc:A": "A down"}, 0, 60) == []          # too new
    assert step(st, {"svc:A": "A down"}, 61, 60) == ["A down"]  # lasted long enough
    assert step(st, {"svc:A": "A down"}, 120, 60) == []         # sent once only
    assert step(st, {}, 130, 60) == ["✅ Resolved: A is active again"]
    assert step(st, {"svc:B": "B down"}, 0, 60) == [] and step(st, {}, 5, 60) == []  # flap: never alerted, no resolve


def test_alert_problems():
    from alerts import problems
    snap = {"services": [{"name": "A", "status": "active"}, {"name": "B", "status": "failed", "detail": "exit 1"}],
            "system": {"disks": [{"path": "/data", "percent": 97.3, "used": 97, "total": 100}], "battery": None, "cpu": {"temp": 50}}}
    p = problems(snap, {"thresholds": {"crit": 95}})
    assert set(p) == {"svc:B", "disk:/data"} and "exit 1" in p["svc:B"]


def test_mhealth_stats_dedupes_sources_and_groups_nights():
    from datetime import date
    from zoneinfo import ZoneInfo
    from integrations import mhealth_stats
    data = {"config": {"stepGoal": 1000, "sleepGoalMin": 480}, "lastSync": {"at": "x"},
            "steps": [  # same hour from iPhone and Watch: keep the bigger, don't add
                {"start": "2026-12-01T01:00:00Z", "end": "2026-12-01T02:00:00Z", "value": "600", "source": "iPhone"},
                {"start": "2026-12-01T01:00:00Z", "end": "2026-12-01T02:00:00Z", "value": "700", "source": "Apple Watch"},
                {"start": "2026-12-01T03:00:00Z", "end": "2026-12-01T04:00:00Z", "value": "400", "source": "iPhone"}],
            "sleep": [  # 23:00-03:00 WIB = night of Dec 1; the iPhone copy (no stages) is ignored
                {"start": "2026-11-30T16:00:00Z", "end": "2026-11-30T18:00:00Z", "value": "Asleep Core", "source": "Watch"},
                {"start": "2026-11-30T18:00:00Z", "end": "2026-11-30T18:30:00Z", "value": "Awake", "source": "Watch"},
                {"start": "2026-11-30T18:30:00Z", "end": "2026-11-30T20:00:00Z", "value": "Asleep Deep", "source": "Watch"},
                {"start": "2026-11-30T16:00:00Z", "end": "2026-11-30T20:00:00Z", "value": "Asleep", "source": "iPhone"}]}
    r = mhealth_stats(data, ZoneInfo("Asia/Jakarta"), date(2026, 12, 1))
    assert r["today_steps"] == 1100 and r["goal_hits_7"] == 1
    assert r["last_night"] == {"date": "2026-12-01", "asleep": 210, "bed": "23:00", "wake": "03:00"}
    assert r["weeks"][-1][-1] == {"date": "2026-12-01", "count": 1100, "level": 4}
