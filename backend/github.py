"""GitHub contributions via `gh api graphql`. gh holds the token; we never read or log it."""
import json
import threading
import time
from datetime import datetime, timezone

from collectors import run

QUERY = """
query($from: DateTime!, $to: DateTime!) {
  viewer {
    login
    year: contributionsCollection {
      contributionCalendar { totalContributions weeks { contributionDays { date contributionCount contributionLevel } } }
    }
    month: contributionsCollection(from: $from, to: $to) {
      totalCommitContributions totalPullRequestContributions totalIssueContributions
      commitContributionsByRepository(maxRepositories: 25) { repository { nameWithOwner url } contributions { totalCount } }
      pullRequestContributionsByRepository(maxRepositories: 25) {
        repository { nameWithOwner url }
        contributions(first: 50) { totalCount nodes { pullRequest { title url state merged } } }
      }
      issueContributionsByRepository(maxRepositories: 25) {
        repository { nameWithOwner url }
        contributions(first: 50) { totalCount nodes { issue { title url state } } }
      }
      repositoryContributions(first: 25) { nodes { repository { nameWithOwner url createdAt } } }
    }
  }
}
"""

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

_cache = {}
_lock = threading.Lock()


def _group(items, kind):
    out = []
    for r in items:
        nodes = [n[kind] for n in r["contributions"]["nodes"] if n.get(kind)]
        g = {
            "repo": r["repository"]["nameWithOwner"], "url": r["repository"]["url"],
            "total": r["contributions"]["totalCount"],
            "open": sum(n["state"] == "OPEN" for n in nodes),
            "closed": sum(n["state"] == "CLOSED" and not n.get("merged") for n in nodes),
            "items": [{"title": n["title"], "url": n["url"], "state": n["state"]} for n in nodes],
        }
        if kind == "pullRequest":
            g["merged"] = sum(bool(n.get("merged")) for n in nodes)
            for i, n in zip(g["items"], nodes):
                if n.get("merged"):
                    i["state"] = "MERGED"
        out.append(g)
    return out


def map_github(resp):
    v = resp["data"]["viewer"]
    cal = v["year"]["contributionCalendar"]
    m = v["month"]
    commits = [{"repo": r["repository"]["nameWithOwner"], "url": r["repository"]["url"],
                "count": r["contributions"]["totalCount"]} for r in m["commitContributionsByRepository"]]
    prs = _group(m["pullRequestContributionsByRepository"], "pullRequest")
    issues = _group(m["issueContributionsByRepository"], "issue")
    created = [{"repo": n["repository"]["nameWithOwner"], "url": n["repository"]["url"],
                "created": n["repository"]["createdAt"]}
               for n in m["repositoryContributions"]["nodes"] if n.get("repository")]
    return {
        "login": v["login"],
        "total": cal["totalContributions"],
        "weeks": [[{"date": d["date"], "count": d["contributionCount"], "level": LEVELS.get(d["contributionLevel"], 0)}
                   for d in w["contributionDays"]] for w in cal["weeks"]],
        "summary": {
            "commits": m["totalCommitContributions"],
            "prs_opened": m["totalPullRequestContributions"],
            "prs_merged": sum(p["merged"] for p in prs),
            "issues_opened": m["totalIssueContributions"],
            "issues_closed": sum(i["closed"] for i in issues),  # of the issues opened this month
            "repos_touched": len({x["repo"] for x in commits + prs + issues}),
        },
        "commits": commits, "prs": prs, "issues": issues, "repos_created": created,
    }


def gh_error(rc, stderr):
    e = stderr.lower()
    if rc == 127:
        return "gh CLI not installed"
    if "auth login" in e or "not logged" in e or "authentication" in e:
        return "gh is not logged in. Run `gh auth login` as the dashboard user."
    return "GitHub request failed: " + (stderr.strip().splitlines() or ["unknown error"])[0][:160]


def fetch(month):
    y, mo = map(int, month.split("-"))
    start = datetime(y, mo, 1, tzinfo=timezone.utc)
    end = datetime(y + mo // 12, mo % 12 + 1, 1, tzinfo=timezone.utc)
    end = min(end, datetime.now(timezone.utc))
    if end <= start:
        return {"error": "month is in the future"}
    rc, out, err = run(["gh", "api", "graphql", "-f", "query=" + QUERY,
                        "-f", "from=" + start.isoformat(), "-f", "to=" + end.isoformat()], timeout=20)
    if rc != 0:
        return {"error": gh_error(rc, err)}
    try:
        return {**map_github(json.loads(out)), "month": month}
    except (ValueError, KeyError, TypeError):
        return {"error": "unexpected GitHub response"}


def get(month, ttl):
    """Cached per month. Errors are cached 60s so a logged-out gh isn't hammered."""
    with _lock:  # also serialises fetches = simple rate limit
        hit = _cache.get(month)
        if hit and time.time() - hit[0] < hit[1]:
            return hit[2]
        data = fetch(month)
        _cache[month] = (time.time(), 60 if "error" in data else ttl, data)
        return data
