'use strict';
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// ---- auth: optional token, given once as /#token=..., kept in localStorage
const TOKEN = (() => {
  const m = location.hash.match(/token=([^&]+)/);
  if (m) history.replaceState(null, '', location.pathname);
  const t = m ? decodeURIComponent(m[1]) : '';
  try { if (t) localStorage.setItem('dashToken', t); return t || localStorage.getItem('dashToken') || ''; } catch { return t; }
})();

async function api(path) {
  const r = await fetch(path.slice(1), { // relative, so it also works under an nginx sub-path
 headers: TOKEN ? { Authorization: 'Bearer ' + TOKEN } : {}, cache: 'no-store' });
  if (r.status === 401) { $('#auth').hidden = false; throw new Error('unauthorized'); }
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

// ---- formatting
let META = { stale_after: 15, timezone: 'Asia/Jakarta', interval: 3, warn: 85, crit: 95 };
const gib = (b) => (b / 2 ** 30).toFixed(1);
const mem = (b) => (b == null ? '—' : b >= 2 ** 30 ? gib(b) + ' GiB' : (b / 2 ** 20).toFixed(0) + ' MiB');
function dur(s) {
  if (s == null) return '—';
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h` : h ? `${h}h ${m}m` : m ? `${m}m` : `${Math.floor(s)}s`;
}
const fmtTime = (epoch, opts) => new Intl.DateTimeFormat('en-GB', { timeZone: META.timezone, ...opts }).format(new Date(epoch));
const when = (epoch) => (epoch ? fmtTime(epoch * 1000, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) + ' WIB' : '—');
const level = (p) => (p >= META.crit ? 'crit' : p >= META.warn ? 'warn' : '');

// ---- header clock + staleness (ticks every second)
let lastOk = 0, lastAge = 0;
setInterval(tick, 1000);
function tick() {
  $('#clock').textContent = fmtTime(Date.now(), { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' }) + ' WIB';
  const el = $('#updated');
  if (!lastOk) return;
  const age = Math.round(lastAge + (Date.now() - lastOk) / 1000);
  const stale = age > META.stale_after;
  el.classList.toggle('stale', stale);
  el.textContent = stale ? `STALE · ${age}s` : `updated ${age}s ago`;
}
tick();

// ---- server stats
function setBar(parent, id, label, pct, text, cls) {
  let r = document.getElementById(id);
  if (!r) {
    r = document.createElement('div');
    r.className = 'stat'; r.id = id;
    r.innerHTML = '<span class="lbl"></span><div class="bar"><i></i></div><span class="val"></span>';
    parent.append(r);
  }
  r.querySelector('.lbl').textContent = label;
  const i = r.querySelector('i');
  i.style.width = Math.min(100, pct || 0) + '%';
  i.className = cls;
  r.querySelector('.val').textContent = text;
  return r;
}

function renderServer(s) {
  const el = $('#server');
  setBar(el, 'b-cpu', 'CPU', s.cpu.percent, s.cpu.percent.toFixed(0) + '%', level(s.cpu.percent))
    .title = s.cpu.cores.map((c, i) => `core ${i}: ${c.toFixed(0)}%`).join('\n');
  setBar(el, 'b-ram', 'RAM', s.ram.percent, `${gib(s.ram.used)} / ${gib(s.ram.total)} GiB`, level(s.ram.percent));
  setBar(el, 'b-swap', 'Swap', s.swap.percent, s.swap.total ? `${gib(s.swap.used)} / ${gib(s.swap.total)} GiB` : 'none', level(s.swap.percent));
  s.disks.forEach((d, i) => {
    const r = d.error
      ? setBar(el, 'b-disk' + i, d.label, 0, d.error, 'off')
      : setBar(el, 'b-disk' + i, d.label, d.percent, `${d.percent.toFixed(0)}% · ${gib(d.total)} GiB`, level(d.percent));
    r.title = d.path;
  });
  const b = s.battery;
  const old = document.getElementById('b-bat');
  if (!b) { old?.remove(); }
  else {
    const charging = ['Charging', 'Full', 'Not charging'].includes(b.status);
    setBar(el, 'b-bat', 'Battery', b.percent, `${b.percent.toFixed(0)}% ${charging ? '⚡' : ''} ${b.status}`,
      b.percent < 15 && !charging ? 'crit' : b.percent < 30 && !charging ? 'warn' : '');
  }
  const cores = $('#cores');
  s.cpu.cores.forEach((c, i) => setBar(cores, 'core' + i, '#' + i, c, c.toFixed(0) + '%', level(c)));

  $('#host').textContent = s.hostname;
  document.title = s.hostname + ' · dashboard';
  $('#uptime').textContent = 'up ' + dur(s.uptime);
  $('#load').textContent = s.load.join(' / ');
}

// ---- services (rows persist so expanded <details> stay open across polls)
const BADGE = { active: 'Active', inactive: 'Inactive', failed: 'Failed', unknown: 'Unknown' };
const DOT = { active: 'ok', failed: 'crit', inactive: 'warn', unknown: '' };

function renderServices(list) {
  const root = $('#services');
  list.forEach((s, idx) => {
    let d = document.getElementById('svc' + idx);
    if (!d) {
      d = document.createElement('details');
      d.className = 'svc'; d.id = 'svc' + idx;
      d.innerHTML = '<summary><span class="dot"></span><span class="nm"></span><span class="badge"></span></summary>' +
        '<div class="svc-body"><dl class="kv"></dl><pre class="logs">Loading logs…</pre></div>';
      d.addEventListener('toggle', () => d.open && loadLogs(s.name, d.querySelector('.logs')));
      root.append(d);
    }
    d.querySelector('.dot').className = 'dot ' + DOT[s.status];
    d.querySelector('.nm').innerHTML = esc(s.name) + (s.status !== 'active' && s.detail ? `<small>${esc(s.detail)}</small>` : '');
    const badge = d.querySelector('.badge');
    badge.className = 'badge ' + s.status;
    badge.textContent = BADGE[s.status] || 'Unknown';
    const rows = [
      ['Type', `${s.type} · ${s.target}`],
      ['State', s.detail || s.status],
      ['Uptime', dur(s.uptime)],
      ['Memory', mem(s.memory)],
      ['Last (re)start', when(s.since)],
    ];
    if (s.restarts != null) rows.push(['Restarts', s.restarts]);
    d.querySelector('.kv').innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${esc(v)}</dd>`).join('') +
      (s.url ? `<dt>URL</dt><dd><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.url)}</a></dd>` : '');
  });
}

async function loadLogs(name, pre) {
  try {
    const r = await api('/api/services/' + encodeURIComponent(name) + '/logs');
    pre.textContent = r.lines.length ? r.lines.join('\n') : '(no log lines)';
    pre.scrollTop = pre.scrollHeight;
  } catch (e) { pre.textContent = 'Could not load logs: ' + e.message; }
}

// ---- top apps
let topSort = 'cpu', lastTop = null;
document.querySelectorAll('[data-sort]').forEach((b) => b.addEventListener('click', () => {
  topSort = b.dataset.sort;
  document.querySelectorAll('[data-sort]').forEach((x) => x.classList.toggle('on', x === b));
  if (lastTop) renderTop(lastTop);
}));

function renderTop(top) {
  lastTop = top;
  $('#top').innerHTML = top[topSort].map((p) => {
    const v = p[topSort];
    return `<li><span class="nm" title="${esc(p.name)}">${esc(p.name)}</span>` +
      `<div class="bar"><i class="${level(v)}" style="width:${Math.min(100, v)}%"></i></div><span class="val">${v.toFixed(1)}%</span></li>`;
  }).join('');
}

// ---- poll loop
async function poll() {
  try {
    const d = await api('/api/stats');
    META = { ...META, ...d.meta };
    if (d.updated) {
      lastOk = Date.now(); lastAge = d.age;
      renderServer(d.system);
      renderServices(d.services);
      renderTop(d.top);
      $('#auth').hidden = true;
    }
  } catch (e) { console.warn('poll failed', e); }
  tick();
  setTimeout(poll, META.interval * 1000);
}
poll();

// ---- row 2: tabs + show more
document.querySelectorAll('[data-tab]').forEach((b) => b.addEventListener('click', () => {
  document.querySelectorAll('[data-tab]').forEach((x) => x.classList.toggle('on', x === b));
  document.querySelectorAll('[data-pane]').forEach((p) => { p.hidden = p.dataset.pane !== b.dataset.tab; });
  $('#more').hidden = b.dataset.tab !== 'gh';
  if (b.dataset.tab === 'kantong') loadKantong();
  if (b.dataset.tab === 'boso') loadBoso();
}));
$('#more').addEventListener('click', () => {
  const m = $('#gh-more');
  m.hidden = !m.hidden;
  $('#more').textContent = m.hidden ? 'Show more' : 'Show less';
});

// ---- GitHub
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const monthName = (ym) => { const [y, m] = ym.split('-'); return `${['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][m - 1]} ${y}`; };
const nowMonth = () => fmtTime(Date.now(), { year: 'numeric', month: '2-digit' }).split('/').reverse().join('-');

function renderHeatmap(g) {
  $('#gh-total').innerHTML = `<b>${g.total.toLocaleString()}</b> contributions in the last year · <a href="https://github.com/${esc(g.login)}" target="_blank" rel="noopener">@${esc(g.login)}</a>`;
  $('#heatmap').innerHTML = heatmapHTML(g.weeks, 'contribution');
  const wrap = $('#heatmap').parentElement; wrap.scrollLeft = wrap.scrollWidth;
}

// weeks: [[{date, count, level 0-4}]], first week may start mid-week
function heatmapHTML(weeks, unit) {
  let cells = '', months = '', lastMonth = -1, lastLabelCol = -9;
  weeks.forEach((w, col) => {
    if (col === 0) cells += '<i class="pad"></i>'.repeat(new Date(w[0].date + 'T00:00:00Z').getUTCDay());
    const mo = +w[0].date.slice(5, 7) - 1;
    if (mo !== lastMonth && col - lastLabelCol > 2) {
      months += `<span style="grid-column:${col + 1}">${MONTHS[mo]}</span>`;
      lastLabelCol = col;
    }
    lastMonth = mo;
    cells += w.map((d) => `<i class="l${d.level}" title="${unit === 'XP' ? d.count + ' XP' : plural(d.count, unit)} on ${d.date}"></i>`).join('');
  });
  return `<span></span><div class="hm-months">${months}</div>` +
    `<div class="hm-days"><span></span><span>Mon</span><span></span><span>Wed</span><span></span><span>Fri</span><span></span></div>` +
    `<div class="hm-grid">${cells}</div>` +
    `<div class="hm-legend">Less ${[0, 1, 2, 3, 4].map((l) => `<i style="background:var(--hm${l})"></i>`).join('')} More</div>`;
}

// ---- Kantong (monthly money summary, IDR)
const idr = new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR', maximumFractionDigits: 0 });
async function loadKantong() {
  const el = $('#kantong');
  let k;
  try { k = await api('/api/kantong'); } catch (e) { k = { error: e.message }; }
  if (k.error) { el.innerHTML = `<p class="error">${esc(k.error)}</p>`; return; }
  const max = Math.max(1, ...k.top.map((c) => c.total));
  el.innerHTML =
    `<div class="chips"><div class="chips-title">${monthName(k.month)}</div>` +
    [['In', k.in, 'pos'], ['Out', k.out, ''], ['Net', k.net, k.net < 0 ? 'neg' : 'pos']]
      .map(([n, v, c]) => `<div class="chip ${c}"><b>${idr.format(v)}</b><span>${n}</span></div>`).join('') + '</div>' +
    (k.top.length
      ? `<div class="chips-title" style="margin-top:14px">Top spending</div><div class="tl-rows">` + k.top.map((c) =>
        `<div class="tl-row"><span class="nm">${esc(c.category || 'Uncategorized')}</span><span class="cbar">${idr.format(c.total)} · ${plural(c.count, 'transaction')}` +
        `<span class="bar"><i class="warn" style="width:${(c.total / max) * 100}%"></i></span></span></div>`).join('') + '</div>'
      : '<p class="empty">No spending this month.</p>');
}

// ---- boso (learning streak, from Turso)
async function loadBoso() {
  const el = $('#boso');
  let b;
  try { b = await api('/api/boso'); } catch (e) { b = { error: e.message }; }
  if (b.error) { el.innerHTML = `<p class="error">${esc(b.error)}</p>`; return; }
  const goalMet = b.today >= b.goal;
  el.innerHTML =
    `<div class="chips" style="margin:0 0 14px">` +
    [['🔥 ' + plural(b.current, 'day'), 'Current streak'], [plural(b.longest, 'day'), 'Longest streak'],
      [`${b.today} / ${b.goal} XP`, goalMet ? 'Today · goal met' : 'Today · goal not met yet'], [b.year_xp.toLocaleString() + ' XP', 'Last 12 months']]
      .map(([v, n]) => `<div class="chip"><b>${v}</b><span>${n}</span></div>`).join('') + '</div>' +
    `<div class="hm-wrap"><div class="heatmap">${heatmapHTML(b.weeks, 'XP')}</div></div>`;
  const wrap = el.querySelector('.hm-wrap'); wrap.scrollLeft = wrap.scrollWidth;
}

function renderSummary(g) {
  const s = g.summary;
  const chips = [['Commits', s.commits], ['PRs opened', s.prs_opened], ['PRs merged', s.prs_merged],
    ['Issues opened', s.issues_opened], ['Issues closed', s.issues_closed], ['Repos touched', s.repos_touched]];
  $('#gh-summary').innerHTML = `<div class="chips-title">${monthName(g.month)}</div>` +
    chips.map(([k, v]) => `<div class="chip"><b>${v}</b><span>${k}</span></div>`).join('');
  $('#gh-more').innerHTML = g.commits.length
    ? `<div class="chips-title">Commits by repository</div>` + commitRows(g.commits)
    : '<p class="empty">No commits this month.</p>';
}

function commitRows(commits) {
  const max = Math.max(1, ...commits.map((c) => c.count));
  return `<div class="tl-rows">${commits.map((c) => `<div class="tl-row"><a class="nm" href="${esc(c.url)}" target="_blank" rel="noopener">${esc(c.repo)}</a>` +
    `<span class="cbar">${c.count} commit${c.count === 1 ? '' : 's'}<span class="bar"><i style="width:${(c.count / max) * 100}%"></i></span></span></div>`).join('')}</div>`;
}

const ICON = {
  commit: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="8" cy="8" r="3"/><path d="M1 8h4M11 8h4"/></svg>',
  repo: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M3 2.5h9.5v10H4.5A1.5 1.5 0 0 1 3 11V2.5zM3 11a1.5 1.5 0 0 1 1.5-1.5h8"/></svg>',
  pr: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="4" cy="3.5" r="1.5"/><circle cx="4" cy="12.5" r="1.5"/><circle cx="12" cy="12.5" r="1.5"/><path d="M4 5v6M12 11V6.5A2 2 0 0 0 10 4.5H7"/></svg>',
  issue: '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6"><circle cx="8" cy="8" r="6"/><circle cx="8" cy="8" r="1" fill="currentColor"/></svg>',
};
const plural = (n, w) => `${n} ${n === 1 ? w : w.replace(/y$/, 'ie') + 's'}`;

function groupRows(groups, kind) {
  return `<div class="tl-rows">${groups.map((g) => {
    const counts = (kind === 'pr' ? ['merged', 'open', 'closed'] : ['open', 'closed'])
      .filter((k) => g[k]).map((k) => `<span class="n ${k}">${g[k]} ${k}</span>`).join('');
    const items = g.items.map((i) => `<li><a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.title)}</a> · ${esc(i.state.toLowerCase())}</li>`).join('');
    return `<details><summary class="tl-row"><span class="nm">${esc(g.repo)}</span><span>${counts}</span></summary><ul>${items}</ul></details>`;
  }).join('')}</div>`;
}

function renderTimeline(g) {
  $('#act-title').textContent = monthName(g.month);
  const sum = (arr, k) => arr.reduce((a, x) => a + x[k], 0);
  const parts = [];
  if (g.commits.length) parts.push(['commit', `Created ${plural(sum(g.commits, 'count'), 'commit')} in ${plural(g.commits.length, 'repository')}`, commitRows(g.commits)]);
  if (g.repos_created.length) parts.push(['repo', `Created ${plural(g.repos_created.length, 'repository')}`,
    `<div class="tl-rows">${g.repos_created.map((r) => `<div class="tl-row"><a class="nm" href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.repo)}</a><span class="muted">${esc(r.created.slice(0, 10))}</span></div>`).join('')}</div>`]);
  if (g.prs.length) parts.push(['pr', `Opened ${plural(sum(g.prs, 'total'), 'pull request')} in ${plural(g.prs.length, 'repository')}`, groupRows(g.prs, 'pr')]);
  if (g.issues.length) parts.push(['issue', `Opened ${plural(sum(g.issues, 'total'), 'issue')} in ${plural(g.issues.length, 'repository')}`, groupRows(g.issues, 'issue')]);
  $('#timeline').innerHTML = parts.length
    ? `<div class="tl">${parts.map(([ic, h, body]) => `<div class="tl-item"><span class="ico">${ICON[ic]}</span><h3>${h}</h3>${body}</div>`).join('')}</div>`
    : `<p class="empty">No contribution activity in ${monthName(g.month)}.</p>`;
}

async function loadGithub(month) {
  let g;
  try { g = await api('/api/github?month=' + month); } catch (e) { g = { error: e.message }; }
  const current = month === nowMonth(), selected = month === monthInput.value;
  if (g.error) {
    const msg = `<p class="error">${esc(g.error)}</p>`;
    if (current) { $('#gh-total').innerHTML = msg; $('#heatmap').innerHTML = ''; $('#gh-summary').innerHTML = ''; }
    if (selected) $('#timeline').innerHTML = msg;
    return;
  }
  if (current) { renderHeatmap(g); renderSummary(g); }
  if (selected) renderTimeline(g);
}

const monthInput = $('#month');
monthInput.value = monthInput.max = nowMonth();
monthInput.addEventListener('change', () => monthInput.value && loadGithub(monthInput.value));
loadGithub(monthInput.value);
setInterval(() => loadGithub(nowMonth()), 15 * 60 * 1000);
