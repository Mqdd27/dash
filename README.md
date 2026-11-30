# mqdd dashboard

A read-only dashboard for the home server, accessed over Tailscale only. It uses FastAPI and psutil on the backend and vanilla JS on the frontend, with no build step.

```
backend/   app.py (API, 3s collector loop, token check) · collectors.py · github.py · integrations.py (Kantong, boso)
frontend/  index.html · style.css · app.js (polls /api/stats every 3s)
tests/     test_parsers.py (pm2 JSON, systemctl, docker, battery, GitHub, Kantong, boso)
config.yaml · dashboard.service
```

## Setup (on `mqdd`, as user `mqdd`, no sudo)

```bash
sudo install -d -o mqdd -g mqdd /opt/dash   # one-time; the only sudo step
git clone git@github.com:Mqdd27/dash.git /opt/dash && cd /opt/dash
python3 -m venv .venv          # if this fails: sudo apt install python3-venv
.venv/bin/pip install -r backend/requirements.txt
.venv/bin/pytest -q tests
.venv/bin/python backend/app.py   # http://100.115.174.40:8787
```

Run it as a service:

```bash
mkdir -p ~/.config/systemd/user
cp dashboard.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now dashboard
loginctl enable-linger mqdd       # keep it running after logout / at boot
journalctl --user -u dashboard -f
```

The unit expects the repo at `/opt/dash`. If it's somewhere else, edit `WorkingDirectory` and `ExecStart`.

## Permissions the user needs (all read-only, no root)

| Feature | Needs |
|---|---|
| systemd status | nothing (`systemctl show` works unprivileged) |
| systemd logs | `mqdd` in group `adm` or `systemd-journal` (`id` to check). If missing, the log pane shows journalctl's hint. |
| docker | `mqdd` in group `docker`. If missing, the row shows "permission denied". |
| pm2 | same user that runs pm2. pm2 is found automatically under `~/.nvm`; if it isn't, set `pm2:` in config.yaml. |
| GitHub | `gh auth login` as `mqdd`. If gh stores the token in a keyring that the user service can't reach, see the note below. |

## Set the token (recommended)

Without a token, anyone on your tailnet can read the API. To set one:

```bash
echo "DASHBOARD_TOKEN=$(openssl rand -hex 24)" > ~/.config/dashboard.env
chmod 600 ~/.config/dashboard.env
systemctl --user restart dashboard
```

Open `http://100.115.174.40:8787/#token=<value>` once. The browser saves the token in localStorage and removes it from the URL. Static files are public. Every `/api/*` request needs `Authorization: Bearer <token>`.

## Add a service

Add one line under `services:` in `config.yaml`, then run `systemctl --user restart dashboard`:

```yaml
- {name: My App, type: systemd, target: myapp}          # system unit
- {name: Bot, type: pm2, target: bot}                   # pm2 process name
- {name: DB, type: docker, target: postgres-1}          # container name
- {name: Thing, type: tcp, target: "127.0.0.1:9000", url: "http://100.115.174.40:9000"}
```

The status is one of Active, Inactive, Failed or Unknown. The detail text (for example "permission denied" or "unit not found") appears next to the name.

## What each card reads

- **Header**: `socket.gethostname()`, `psutil.boot_time()`, `os.getloadavg()`. The clock runs in the browser in Asia/Jakarta time.
- **Server Stats**:
  - CPU: `psutil.cpu_percent(percpu=True)`. Hover the CPU bar or open "Per-core CPU" to see each core.
  - RAM and swap: `virtual_memory()` and `swap_memory()`.
  - Disks: `disk_usage()`, but only if the path is a mount point. If `/data` isn't mounted, the bar shows "not mounted".
  - Battery: `/sys/class/power_supply/BAT*`, summed across BAT0 and BAT1 (the T480 has two packs), with `psutil.sensors_battery()` as a fallback. The row is hidden when there's no battery.
- **Services**: each type is checked as follows:

  | Type | Status from | Logs from |
  |---|---|---|
  | systemd | `systemctl show -p ActiveState,…,MemoryCurrent,NRestarts` | `journalctl -u <unit> -n 20` |
  | pm2 | `pm2 jlist`, run once per cycle (only whitelisted fields; pm2_env holds your app's env vars, which are never returned) | last 20 lines of the pm2 out and err log files |
  | docker | `docker inspect -f '{{json .State}}'`; memory is the RSS of the container's process tree | `docker logs --tail 20` |
  | tcp | a 1s connect | none |

  Logs load only when you expand a row.
- **Top Apps**: `psutil.process_iter`, grouped by name. CPU is the percentage of the whole machine. The toggle switches between CPU and RAM sorting.
- **GitHub / Contribution activity**: one `gh api graphql` call per month with two aliases: the calendar (last year) and `contributionsCollection(from, to)` for the month. Results are cached for 15 minutes; errors are cached for 60 seconds. The gh token never passes through this app.

Collection runs in a background thread every 3 seconds. Requests only read the in-memory snapshot. The UI shows **STALE** when data is older than 15 seconds.

## Telegram alerts

Sends a message when a service is not active, a disk passes `thresholds.crit`, the battery drains
below 20%, or the CPU hits 90°C. A problem must last `alerts.after_seconds` (60) first, then you get
one message, plus one "Resolved" message when it clears. Add to `~/.config/dashboard.env`:

```
TELEGRAM_BOT_TOKEN=123456:ABC...   # from @BotFather
TELEGRAM_CHAT_ID=123456789         # your chat id; message the bot once first
```

Test: `set -a; . ~/.config/dashboard.env; .venv/bin/python backend/alerts.py --test`,
then `systemctl --user restart dashboard`.

## Public access via Cloudflare Tunnel

The app binds `127.0.0.1:8787`. The existing `cloudflared` tunnel is managed from the Cloudflare dashboard (`--token-file`), so nothing changes on the server:

1. Go to Zero Trust → Networks → Tunnels → your tunnel → **Public Hostname** → Add, and route `dash.<your-domain>` to `HTTP` `localhost:8787`.
2. Put a **Cloudflare Access** application on that hostname (for example, an email one-time code for your address only). The page is now on the internet, and `DASHBOARD_TOKEN` alone shouldn't be the only lock.
3. Open `https://dash.<your-domain>/#token=<DASHBOARD_TOKEN>` once.

## Behind nginx (optional)

Set `bind: 127.0.0.1` in config.yaml, then add:

```nginx
location /dash/ {
    proxy_pass http://127.0.0.1:8787/;
    proxy_set_header Authorization $http_authorization;
}
```

The frontend uses relative paths, so it works under a sub-path like `/dash/`. The app refuses to start if it's told to bind `0.0.0.0` or `::`.

## GitHub under systemd

The user service has `HOME` set, so gh reads `~/.config/gh/hosts.yml`. If `gh auth status` works in your shell but the card says "not logged in", gh is probably storing the token in a desktop keyring. Fix it with one of these:

- Run `gh auth login --insecure-storage`, which stores the token in hosts.yml (readable only by you).
- Put `GH_TOKEN=...` in `~/.config/dashboard.env` (chmod 600).

## Kantong and boso tabs

Both tabs load when you open them. Their secrets go in `~/.config/dashboard.env` (chmod 600), next to `DASHBOARD_TOKEN`:

```bash
KANTONG_TOKEN=...            # same value as API_TOKEN in Kantong's .env
TURSO_DATABASE_URL=libsql://<db>.turso.io
TURSO_AUTH_TOKEN=...         # a read-only token is enough: turso db tokens create <db> --read-only
BOSO_EMAIL=...               # optional; defaults to the first boso account
```

- **Kantong** calls `GET <kantong.url>/api/summary?month=YYYY-MM` (cached 60s). It shows money in, out and net for the month, plus the top 5 spending categories.
- **boso** runs one SQL query on Turso (cached 5 min). It sums the `activity` docs in `sync_docs` per day, then computes the current and longest streak the same way boso's own `stats.ts` does. It also shows today's XP against the goal and a 12-month heatmap. `boso.daily_goal` in config.yaml must match the daily goal set in the boso app, because that setting lives only in the browser.

Restart after editing the env file: `systemctl --user restart dashboard`.

## Next steps

1. Confirm OpenCloud's port in `config.yaml` (it's currently `9200`).
2. Optionally add Kantong budget bars from `GET /api/budget` (spent vs limit per category).
