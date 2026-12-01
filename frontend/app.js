'use strict';
const $ = (s, root = document) => root.querySelector(s);
const $$ = (s, root = document) => [...root.querySelectorAll(s)];
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

// ---- icons (stroke paths from the design)
const ICONS = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  server: '<rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01M16 6.5h2M16 17.5h2"/>',
  layers: '<path d="m12 3 10 5-10 5L2 8l10-5Z"/><path d="m2 12 10 5 10-5M2 16l10 5 10-5"/>',
  activity: '<path d="M2 12h5l3-8 4 16 3-8h5"/>',
  arrow: '<path d="M5 12h14m-5-5 5 5-5 5"/>',
  chevron: '<path d="m8 10 4 4 4-4"/>',
  refresh: '<path d="M20 7v5h-5M4 17v-5h5"/><path d="M6 7a7 7 0 0 1 12-1l2 3M4 15l2 3a7 7 0 0 0 12-1"/>',
  external: '<path d="M14 3h7v7m0-7L10 14M10 4H5a2 2 0 0 0-2 2v13a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-5"/>',
  cpu: '<rect x="5" y="5" width="14" height="14" rx="3"/><rect x="9" y="9" width="6" height="6" rx="1"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3"/>',
  ram: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10v4m5-4v4m5-4v4M7 18v3m5-3v3m5-3v3"/>',
  disk: '<path d="m5 4-3 10v5a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-5L19 4Z"/><path d="M2 14h20m-6 3h.01m3 0h.01"/>',
  battery: '<rect x="2" y="6" width="18" height="12" rx="2"/><path d="M23 10v4M6 10v4m4-4v4m4-4v4"/>',
  github: '<path d="M9 19c-5 1-5-3-7-3m14 6v-4a4 4 0 0 0-1-3c4 0 7-2 7-6a5 5 0 0 0-2-4 5 5 0 0 0 0-4s-2 0-4 2a14 14 0 0 0-8 0C6 1 4 1 4 1a5 5 0 0 0 0 4 5 5 0 0 0-2 4c0 4 3 6 7 6a4 4 0 0 0-1 3v4"/>',
  branch: '<circle cx="6" cy="5" r="2"/><circle cx="18" cy="6" r="2"/><circle cx="6" cy="19" r="2"/><path d="M6 7v10m0-4c8 0 12-1 12-5"/>',
  commit: '<circle cx="12" cy="12" r="4"/><path d="M2 12h6m8 0h6"/>',
  pr: '<circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="19" r="2"/><path d="M6 7v10m12 0V8a3 3 0 0 0-3-3h-3m3-3-3 3 3 3"/>',
  issue: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="1.5"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  wallet: '<rect x="3" y="5" width="18" height="15" rx="3"/><path d="M3 9h18m-6 4h6v4h-6Z"/>',
  cloud: '<path d="M6 18h13a4 4 0 0 0 0-8 6 6 0 0 0-11-2 5 5 0 0 0-2 10Z"/>',
  down: '<path d="M12 4v14m-6-6 6 6 6-6"/>',
  up: '<path d="M12 20V6m-6 6 6-6 6 6"/>',
  heart: '<path d="M12 20s-7-4.4-9-9a4.8 4.8 0 0 1 9-3 4.8 4.8 0 0 1 9 3c-2 4.6-9 9-9 9Z"/>',
  moon: '<path d="M21 13a9 9 0 1 1-10-10 7 7 0 0 0 10 10Z"/>',
  sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M4.9 4.9l1.4 1.4m11.4 11.4 1.4 1.4M2 12h2m16 0h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/>',
  shield: '<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6Z"/><path d="m8 12 3 3 5-6"/>',
};
const icon = (name, size = 19, sw = 1.65) =>
  `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" stroke-linecap="round" stroke-linejoin="round">${ICONS[name] || ''}</svg>`;
$$('[data-icon]').forEach((el) => { el.innerHTML = icon(el.dataset.icon, +el.dataset.size || 19); });

// ---- theme: saved choice wins, otherwise follow the OS
const root = document.documentElement, darkMq = matchMedia('(prefers-color-scheme: dark)');
function applyTheme(t) {
  root.dataset.theme = t;
  $('#theme').innerHTML = icon(t === 'dark' ? 'sun' : 'moon', 17);
  $('meta[name=theme-color]').content = t === 'dark' ? '#111513' : '#f7f8fa';
}
applyTheme(root.dataset.theme);
$('#theme').addEventListener('click', () => {
  const t = root.dataset.theme === 'dark' ? 'light' : 'dark';
  try { localStorage.setItem('dashTheme', t); } catch {}
  applyTheme(t);
});
darkMq.addEventListener('change', (e) => { let saved; try { saved = localStorage.getItem('dashTheme'); } catch {} if (!saved) applyTheme(e.matches ? 'dark' : 'light'); });

// tinted tile: service logo, app logo
const TINTS = ['#ee965b', '#d67b7a', '#68717c', '#8a7bc4', '#e6a04b', '#7689e4', '#489b78', '#b7a07b'];
const tint = (name) => TINTS[[...name].reduce((a, c) => a + c.charCodeAt(0), 0) % TINTS.length];
function logo(name, kind, color, cls = 'service-logo') {
  color = color || tint(name);
  const inner = kind === 'dots' ? `<span class="tailscale">${'<i></i>'.repeat(9)}</span>`
    : ICONS[kind] ? icon(kind, cls === 'app-logo' ? 17 : 22, 1.8) : esc(name.trim()[0]?.toUpperCase() || '?');
  return `<span class="${cls}" style="color:${esc(color)};background:${esc(color)}14">${inner}</span>`;
}

// ---- auth: optional token, given once as /#token=..., kept in localStorage
const TOKEN = (() => {
  const m = location.hash.match(/token=([^&]+)/);
  if (m) history.replaceState(null, '', location.pathname);
  const t = m ? decodeURIComponent(m[1]) : '';
  try { if (t) localStorage.setItem('dashToken', t); return t || localStorage.getItem('dashToken') || ''; } catch { return t; }
})();
async function api(path) {
  const r = await fetch(path.slice(1), { // relative, so it also works under a proxy sub-path
    headers: TOKEN ? { Authorization: 'Bearer ' + TOKEN } : {}, cache: 'no-store' });
  if (r.status === 401) { $('#auth').hidden = false; throw new Error('unauthorized'); }
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.json();
}

// ---- formatting
let META = { stale_after: 15, timezone: 'Asia/Jakarta', interval: 3, warn: 85, crit: 95 };
const gib = (b) => (b / 2 ** 30).toFixed(1);
const size = (b) => (b >= 2 ** 40 ? (b / 2 ** 40).toFixed(1) + ' TB' : (b / 2 ** 30).toFixed(0) + ' GB');
const mem = (b) => (b == null ? '—' : b >= 2 ** 30 ? gib(b) + ' GB' : (b / 2 ** 20).toFixed(0) + ' MB');
function dur(s) {
  if (s == null) return '—';
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d ? `${d}d ${h}h ${m}m` : h ? `${h}h ${m}m` : m ? `${m}m` : `${Math.floor(s)}s`;
}
const fmtTime = (epoch, opts) => new Intl.DateTimeFormat('en-GB', { timeZone: META.timezone, ...opts }).format(new Date(epoch));
const when = (epoch) => (epoch ? fmtTime(epoch * 1000, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) + ' WIB' : '—');
const level = (p) => (p >= META.crit ? 'crit' : p >= META.warn ? 'warn' : '');
const plural = (n, w) => `${n.toLocaleString()} ${n === 1 ? w : (/s$/.test(w) ? w + 'e' : w.replace(/y$/, 'ie')) + 's'}`;
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const LONG_MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const monthName = (ym) => `${LONG_MONTHS[+ym.slice(5, 7) - 1]} ${ym.slice(0, 4)}`;
const nowMonth = () => fmtTime(Date.now(), { year: 'numeric', month: '2-digit' }).split('/').reverse().join('-');
const idr = new Intl.NumberFormat('id-ID', { style: 'currency', currency: 'IDR', maximumFractionDigits: 0 });

// ---- pages (sidebar nav): sections declare which pages show them via data-show
const PAGES = ['Overview', 'Servers', 'Services', 'Activity'];
function route() {
  const page = PAGES.find((p) => '#' + p.toLowerCase() === location.hash) || 'Overview';
  $$('[data-show]').forEach((el) => { el.hidden = !el.dataset.show.split(' ').includes(page); });
  $$('.nav-item').forEach((a) => a.classList.toggle('active', a.dataset.page === page));
  $('#grid').classList.toggle('services-focus', page === 'Services');
  document.body.dataset.page = page;
  $('#page-title').textContent = $('#crumb').textContent = page;
  document.title = `${page} · nest`;
}
window.addEventListener('hashchange', route);
route();

// ---- clock + staleness (ticks every second)
let lastOk = 0, lastAge = 0;
function tick() {
  $('#clock').textContent = fmtTime(Date.now(), { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', second: '2-digit' }) + ' WIB';
  if (!lastOk) return;
  const age = Math.round(lastAge + (Date.now() - lastOk) / 1000);
  const stale = age > META.stale_after;
  $('#online').classList.toggle('stale', stale);
  $('#online span:last-child').textContent = stale ? `Stale · ${age}s` : 'Online';
  $('#live').classList.toggle('stale', stale);
  $('#live').lastChild.textContent = stale ? ' Stale' : ' Live';
  const u = $('#updated');
  u.classList.toggle('stale', stale);
  u.textContent = stale ? `STALE · ${age}s` : age < 2 ? 'Updated just now' : `Updated ${age}s ago`;
}
setInterval(tick, 1000);
tick();

// ---- server strip + resources
const RES_COLORS = { CPU: '#70a994', Memory: '#8b9dc5', Swap: '#9bb3a8', Storage: '#b7a07b', Battery: '#78a997' };
function resource(id, name, ic, pct, valueText, detail, right, lvl, color) {
  let r = document.getElementById(id);
  if (!r) {
    r = document.createElement('button');
    r.className = 'resource'; r.id = id;
    r.addEventListener('click', () => openResource(id));
    r.innerHTML = `<span class="resource-icon">${icon(ic, 17)}</span><div class="resource-content">` +
      '<div class="resource-title"><strong></strong><span></span></div><div class="progress-track"><div></div></div>' +
      '<div class="resource-detail"><span class="d"></span><span class="r"></span></div></div>';
    $('#resources').append(r);
  }
  $('strong', r).textContent = name;
  const v = $('.resource-title > span', r);
  v.className = lvl;
  v.innerHTML = valueText;
  const bar = $('.progress-track > div', r);
  bar.style.width = Math.min(100, pct || 0) + '%';
  bar.style.background = lvl === 'crit' ? 'var(--crit)' : lvl === 'warn' ? 'var(--warn)' : color;
  $('.d', r).textContent = detail;
  $('.r', r).textContent = right || '';
  return r;
}
const pctText = (p) => `${Math.round(p)}<small>%</small>`;

function renderServer(s) {
  $('#host').textContent = $('#profile-host').textContent = s.hostname;
  $('#avatar').textContent = $('#avatar-small').textContent = (s.hostname[0] || 'M').toUpperCase();
  $('#os').innerHTML = [s.os, s.machine, `load ${s.load.join(' ')}`].filter(Boolean).map(esc).join('<i>·</i>');
  $('#uptime').textContent = dur(s.uptime);
  $('#profile-sub').textContent = s.machine || 'Personal homelab';

  const issues = [];
  const cpuL = level(s.cpu.percent);
  resource('r-cpu', 'CPU', 'cpu', s.cpu.percent, pctText(s.cpu.percent), s.cpu_model || `${s.cpu.cores.length} cores`,
    s.cpu.temp != null ? `${s.cpu.temp}°C` : '', cpuL, RES_COLORS.CPU)
    .title = s.cpu.cores.map((c, i) => `core ${i}: ${c.toFixed(0)}%`).join('\n');
  resource('r-ram', 'Memory', 'ram', s.ram.percent, pctText(s.ram.percent), `${gib(s.ram.used)} / ${gib(s.ram.total)} GB`, '', level(s.ram.percent), RES_COLORS.Memory);
  resource('r-swap', 'Swap', 'ram', s.swap.percent, s.swap.total ? pctText(s.swap.percent) : '—',
    s.swap.total ? `${gib(s.swap.used)} / ${gib(s.swap.total)} GB` : 'No swap', '', level(s.swap.percent), RES_COLORS.Swap);
  for (const [k, x] of [['CPU', cpuL], ['Memory', level(s.ram.percent)], ['Swap', level(s.swap.percent)]]) if (x) issues.push([k, x]);
  s.disks.forEach((d, i) => {
    const name = i ? `Storage ${i + 1}` : 'Storage';
    if (d.error) { resource('r-disk' + i, name, 'disk', 0, '—', `${d.path} · ${d.error}`, '', '', RES_COLORS.Storage); issues.push([name, 'warn']); return; }
    const l = level(d.percent);
    resource('r-disk' + i, name, 'disk', d.percent, pctText(d.percent), `${size(d.used)} / ${size(d.total)} · ${d.path}`, '', l, RES_COLORS.Storage);
    if (l) issues.push([name, l]);
  });
  const b = s.battery;
  if (!b) document.getElementById('r-bat')?.remove();
  else {
    const plugged = ['Charging', 'Full', 'Not charging'].includes(b.status);
    const l = plugged ? '' : b.percent < 15 ? 'crit' : b.percent < 30 ? 'warn' : '';
    resource('r-bat', 'Battery', 'battery', b.percent, pctText(b.percent), plugged ? `Plugged in · ${b.status}` : 'On battery · Discharging', '', l, RES_COLORS.Battery);
    if (l) issues.push(['Battery', l]);
  }
  const worst = issues.some(([, l]) => l === 'crit') ? 'crit' : issues.length ? 'warn' : '';
  $('#res-dot').className = 'status-dot ' + worst;
  $('#res-foot').textContent = issues.length ? `Needs attention: ${issues.map(([n]) => n).join(', ')}` : 'Looking good. All resources within limits.';
}

// ---- services
const STATE = { active: 'Active', inactive: 'Inactive', failed: 'Failed', unknown: 'Unknown' };
const DOT = { active: '', inactive: 'warn', failed: 'crit', unknown: 'off' };
let services = [];
function renderServices(list) {
  services = list;
  const up = list.filter((s) => s.status === 'active').length, down = list.length - up;
  $('#svc-count').textContent = $('#nav-count').textContent = list.length;
  $('#svc-health').textContent = down ? `${down} need${down === 1 ? 's' : ''} attention` : 'All healthy';
  $('#svc-health').classList.toggle('bad', down > 0);
  $('#health-text').textContent = down ? `${plural(down, 'service')} down` : 'All systems operational';
  $('#health-dot').className = 'status-dot ' + (list.some((s) => s.status === 'failed') ? 'crit' : down ? 'warn' : '');
  $('#health-bars').innerHTML = list.map((s) => `<i class="${s.status}" title="${esc(s.name)}: ${STATE[s.status]}"></i>`).join('');
  $('#health-count').textContent = `${up}/${list.length} up`;

  const root = $('#services');
  list.forEach((s, i) => {
    let row = document.getElementById('svc' + i);
    if (!row) {
      row = document.createElement('button');
      row.className = 'service-row'; row.id = 'svc' + i;
      row.addEventListener('click', () => openService(i));
      root.append(row);
    }
    row.classList.toggle('extra', i >= 5 && s.status === 'active'); // Overview shows 5, plus any that are down
    const sub = s.status !== 'active' && s.detail ? s.detail : s.sub || `${s.type} · ${s.target}`;
    row.innerHTML = logo(s.name, s.icon, s.color) +
      `<span class="service-text"><strong>${esc(s.name)}</strong><small>${esc(sub)}</small></span>` +
      `<span class="state-label ${s.status}"><span class="status-dot ${DOT[s.status]}"></span>${STATE[s.status]}</span>` +
      `<span class="row-arrow">${icon('chevron', 14)}</span>`;
  });
  if ($('#svc-dialog').open) fillService(openIdx);
}

// service detail dialog (native <dialog>: Esc closes it, focus is handled)
let openIdx = -1;
function fillService(i) {
  const s = services[i];
  if (!s) return;
  const rows = [['Status', `${STATE[s.status]}${s.detail ? ' · ' + s.detail : ''}`], ['Uptime', dur(s.uptime)], ['Memory', mem(s.memory)],
    ['Last (re)start', when(s.since)], ...(s.restarts != null ? [['Restarts', s.restarts]] : []), ['Type', s.type], ['Target', s.target]];
  $('#svc-dialog-body').innerHTML = logo(s.name, s.icon, s.color) +
    `<h2>${esc(s.name)}</h2><p class="modal-sub">${esc(s.sub || `${s.type} · ${s.target}`)}</p>` +
    `<div class="modal-status ${s.status}"><span class="status-dot ${DOT[s.status]}"></span>${s.status === 'active' ? 'Healthy and running' : STATE[s.status]}</div>` +
    `<dl>${rows.map(([k, v]) => `<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}` +
    (s.url ? `<div><dt>URL</dt><dd><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.url)}</a></dd></div>` : '') + '</dl>';
}
async function openService(i) {
  openIdx = i;
  fillService(i);
  const pre = $('#svc-logs');
  pre.textContent = 'Loading logs…';
  $('#svc-dialog').showModal();
  try {
    const r = await api('/api/services/' + encodeURIComponent(services[i].name) + '/logs');
    if (openIdx !== i) return;
    pre.textContent = r.lines.length ? r.lines.join('\n') : '(no log lines)';
    pre.scrollTop = pre.scrollHeight;
  } catch (e) { pre.textContent = 'Could not load logs: ' + e.message; }
}
$$('.modal-close').forEach((b) => b.addEventListener('click', () => b.closest('dialog').close()));
$$('dialog').forEach((d) => d.addEventListener('click', (e) => { if (e.target === e.currentTarget) d.close(); })); // backdrop

// ---- top apps, with a sparkline from the values seen in this browser session
let topSort = 'cpu', lastTop = null;
const seen = { cpu: new Map(), mem: new Map() };
$$('[data-sort]').forEach((b) => b.addEventListener('click', () => {
  topSort = b.dataset.sort;
  $$('[data-sort]').forEach((x) => x.classList.toggle('selected', x === b));
  if (lastTop) renderTop(lastTop);
}));
function sparkline(values, color) {
  if (values.length < 2) return '<svg class="sparkline"></svg>';
  const max = Math.max(...values, 0.1), step = 104 / (values.length - 1);
  const pts = values.map((v, i) => `${(i * step).toFixed(1)},${(28 - (v / max) * 24).toFixed(1)}`).join(' ');
  return `<svg class="sparkline" viewBox="0 0 104 30" preserveAspectRatio="none"><polyline points="${pts}" fill="none" stroke="${color}" stroke-width="1.5" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>`;
}
function renderTop(top, record) {
  lastTop = top;
  if (record) for (const k of ['cpu', 'mem']) for (const p of top[k]) {
    const h = seen[k].get(p.name) || [];
    h.push(p[k]);
    seen[k].set(p.name, h.slice(-20)); // ~1 minute
  }
  $('#apps-metric').textContent = topSort === 'cpu' ? 'CPU USAGE' : 'RAM USAGE';
  $('#top').innerHTML = top[topSort].map((p, i) => {
    const c = tint(p.name);
    return `<div class="app-row"><span class="app-number">${i + 1}</span>${logo(p.name, null, c, 'app-logo')}` +
      `<span class="app-name" title="${esc(p.name)}">${esc(p.name)}</span>${sparkline(seen[topSort].get(p.name) || [], c)}` +
      `<span class="app-value">${p[topSort].toFixed(1)}<small>%</small></span></div>`;
  }).join('');
}

// ---- poll loop
let pollTimer;
async function poll() {
  clearTimeout(pollTimer);
  try {
    const d = await api('/api/stats');
    META = { ...META, ...d.meta };
    if (d.updated) {
      lastOk = Date.now(); lastAge = d.age;
      renderServer(d.system);
      lastSys = d.system;
      renderServices(d.services);
      renderTop(d.top, true);
      if ($('#res-dialog').open) fillResource();
      $('#apps-foot').textContent = `${plural(d.top.count, 'process')} running · ${gib(d.system.ram.used)} GB memory in use`;
      $('#auth').hidden = true;
    }
  } catch (e) { console.warn('poll failed', e); }
  tick();
  pollTimer = setTimeout(poll, META.interval * 1000);
}
poll();
$('#refresh').addEventListener('click', async () => {
  const b = $('#refresh');
  b.classList.add('spinning');
  await Promise.all([poll(), loadTab(true)]);
  setTimeout(() => b.classList.remove('spinning'), 400);
});

// ---- heatmap (shared by GitHub and boso). weeks: [[{date, count, level 0-4}]]
function heatmapHTML(weeks, unit) {
  let cells = '', months = '', lastMonth = -1, lastLabel = -9;
  weeks.forEach((w, col) => {
    if (col === 0) cells += '<span class="heat-cell pad"></span>'.repeat(new Date(w[0].date + 'T00:00:00Z').getUTCDay());
    const mo = +w[0].date.slice(5, 7) - 1;
    if (mo !== lastMonth && col - lastLabel > 2) { months += `<span style="grid-column:${col + 1}">${MONTHS[mo]}</span>`; lastLabel = col; }
    lastMonth = mo;
    cells += w.map((d) => `<span class="heat-cell level-${d.level}" title="${unit === 'XP' ? d.count + ' XP' : plural(d.count, unit)} · ${d.date}"></span>`).join('');
  });
  return `<div class="heatmap-scroll"><div class="heatmap" style="--weeks:${weeks.length}">` +
    `<div class="month-labels">${months}</div><div class="heatmap-main">` +
    '<div class="day-labels"><span></span><span>Mon</span><span></span><span>Wed</span><span></span><span>Fri</span><span></span></div>' +
    `<div class="heatmap-cells">${cells}</div></div></div></div>` +
    `<div class="heatmap-footer"><div>Less ${[0, 1, 2, 3, 4].map((l) => `<span class="heat-cell level-${l}"></span>`).join('')} More</div></div>`;
}
const scrollHeatmapEnd = () => $$('.heatmap-scroll').forEach((w) => { w.scrollLeft = w.scrollWidth; });

function stat(ic, value, label, cls = '') {
  return `<div><span class="stat-icon ${ic === 'activity' ? 'streak' : ''}">${icon(ic, 18)}</span>` +
    `<span style="min-width:0"><strong class="${cls}">${value}</strong><small>${esc(label)}</small></span></div>`;
}
// GitHub-style streak: consecutive days with contributions, today may still be empty
function ghStreak(weeks) {
  const days = weeks.flat();
  let i = days.length - 1, n = 0;
  if (days[i] && !days[i].count) i--;
  for (; i >= 0 && days[i].count; i--) n++;
  return n;
}

// ---- contribution card tabs
let tab = 'gh';
const tabCache = {};
$$('[data-tab]').forEach((b) => b.addEventListener('click', () => {
  tab = b.dataset.tab;
  $$('[data-tab]').forEach((x) => x.classList.toggle('active', x === b));
  $('.activity-section').classList.toggle('off', tab !== 'gh'); // GitHub's timeline belongs to the GitHub tab
  loadTab();
}));

function setLink(href, text) {
  const a = $('#tab-link');
  a.hidden = !href;
  if (href) { a.href = href; a.innerHTML = `${esc(text)} ${icon('external', 13)}`; }
}
function showError(msg) {
  $('#tab-title').innerHTML = `<p class="error">${esc(msg)}</p>`;
  $('#tab-body').innerHTML = ''; $('#tab-stats').innerHTML = '';
}

async function loadTab(force) {
  const t = tab, month = nowMonth();
  const url = { gh: '/api/github?month=' + month, kantong: '/api/kantong?month=' + month, boso: '/api/boso', torrents: '/api/torrents', health: '/api/mhealth' }[t];
  if (force || !tabCache[t]) {
    try { tabCache[t] = await api(url); } catch (e) { tabCache[t] = { error: e.message }; }
  }
  if (t !== tab) return; // user switched tabs meanwhile
  const d = tabCache[t];
  setLink(t === 'gh' ? d.login && `https://github.com/${d.login}` : t === 'kantong' ? META.kantong_url : t === 'boso' ? META.boso_url : t === 'health' ? META.mhealth_url : null,
    t === 'gh' ? '@' + d.login : t === 'kantong' ? 'Open Kantong' : t === 'health' ? 'Open MHealth' : 'Open Boso');
  if (d.error) return showError(d.error);
  ({ gh: renderGithub, kantong: renderKantong, boso: renderBoso, torrents: renderTorrents, health: renderHealth })[t](d);
  scrollHeatmapEnd();
}

function renderGithub(g) {
  const s = g.summary, m = MONTHS[+g.month.slice(5, 7) - 1];
  $('#tab-title').innerHTML = `<div><strong>${g.total.toLocaleString()}</strong><span>contributions in the last year</span></div>`;
  $('#tab-body').innerHTML = heatmapHTML(g.weeks, 'contribution');
  const streak = ghStreak(g.weeks);
  $('#tab-stats').innerHTML =
    stat('commit', s.commits.toLocaleString(), `Commits in ${m}`) +
    stat('pr', `${s.prs_opened} <span class="days-unit">· ${s.prs_merged} merged</span>`, `Pull requests in ${m}`) +
    stat('branch', s.repos_touched, `Repositories in ${m}`) +
    stat('activity', `${streak} <span class="days-unit">${streak === 1 ? 'day' : 'days'}</span>`, 'Current streak');
}

function renderKantong(k) {
  $('#tab-title').innerHTML = `<div><strong>${idr.format(k.out)}</strong><span>spent in ${monthName(k.month)}</span></div>`;
  const max = Math.max(1, ...k.top.map((c) => c.total));
  $('#tab-body').innerHTML = k.top.length
    ? '<div class="spend-list">' + k.top.map((c) =>
      `<div class="resource"><span class="resource-icon">${icon('wallet', 17)}</span><div class="resource-content">` +
      `<div class="resource-title"><strong>${esc(c.category || 'Uncategorized')}</strong><span>${idr.format(c.total)}</span></div>` +
      `<div class="progress-track"><div style="width:${(c.total / max) * 100}%;background:#b7a07b"></div></div>` +
      `<div class="resource-detail"><span>${plural(c.count, 'transaction')}</span><span>${Math.round((c.total / Math.max(1, k.out)) * 100)}% of spending</span></div></div></div>`).join('') + '</div>'
    : '<p class="empty">No spending this month.</p>';
  $('#tab-stats').innerHTML =
    stat('arrow', idr.format(k.in), 'Money in') +
    stat('wallet', idr.format(k.out), 'Money out') +
    stat('layers', idr.format(k.net), 'Net', k.net < 0 ? 'neg' : '') +
    stat('activity', k.top[0] ? esc(k.top[0].category || 'Uncategorized') : '—', 'Top category');
}

function renderBoso(b) {
  $('#tab-title').innerHTML = `<div><strong>${b.year_xp.toLocaleString()} XP</strong><span>earned in the last year</span></div>`;
  $('#tab-body').innerHTML = heatmapHTML(b.weeks, 'XP');
  $('#tab-stats').innerHTML =
    stat('activity', `${b.current} <span class="days-unit">${b.current === 1 ? 'day' : 'days'}</span>`, 'Current streak') +
    stat('branch', `${b.longest} <span class="days-unit">${b.longest === 1 ? 'day' : 'days'}</span>`, 'Longest streak') +
    stat('commit', `${b.today} <span class="days-unit">/ ${b.goal} XP</span>`, b.today >= b.goal ? 'Today · goal met' : 'Today · goal not met yet') +
    stat('clock', b.goal + ' <span class="days-unit">XP</span>', 'Daily goal');
}
loadTab();
setInterval(() => { delete tabCache.gh; delete tabCache.kantong; delete tabCache.boso; loadTab(); }, 15 * 60 * 1000);

// ---- contribution activity (selected month), in the design's activity-row style
const monthInput = $('#month');
{ // last 12 months, newest first (same span as the heatmap)
  const [y, m] = nowMonth().split('-').map(Number);
  monthInput.innerHTML = Array.from({ length: 12 }, (_, i) => {
    const d = new Date(Date.UTC(y, m - 1 - i, 1)), ym = d.toISOString().slice(0, 7);
    return `<option value="${ym}">${monthName(ym)}</option>`;
  }).join('');
}
let actData = null;
async function loadActivity() {
  const month = monthInput.value || nowMonth();
  let g;
  try { g = await api('/api/github?month=' + month); } catch (e) { g = { error: e.message }; }
  if (month !== monthInput.value) return;
  actData = g;
  renderActivity();
}
function row(kind, iconCls, title, body, time) {
  return `<div class="activity-row" data-kind="${kind}"><span class="timeline-icon ${iconCls}">${icon({ commit: 'commit', pr: 'pr', issue: 'issue', repo: 'branch' }[kind], 17)}</span>` +
    `<div><strong>${title}</strong>${body}</div>${time ? `<time>${time}</time>` : ''}</div>`;
}
const repoLink = (r) => `<a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.repo)}</a>`;
function itemList(items) {
  return items.length ? `<ul>${items.slice(0, 8).map((i) => `<li><a href="${esc(i.url)}" target="_blank" rel="noopener">${esc(i.title)}</a> · ${esc(i.state.toLowerCase())}</li>`).join('')}</ul>` : '';
}
function renderActivity() {
  const g = actData, el = $('#timeline'), filter = $('#act-filter').value;
  if (!g) return;
  if (g.error) { el.innerHTML = `<p class="error" style="padding-bottom:18px">${esc(g.error)}</p>`; return; }
  const maxC = Math.max(1, ...g.commits.map((c) => c.count));
  const rows = [
    ...g.commits.map((c) => row('commit', '', `Pushed ${plural(c.count, 'commit')} <span>to</span> ${repoLink(c)}`,
      `<div class="commit-bar"><div class="progress-track"><div style="width:${(c.count / maxC) * 100}%;background:#70a994"></div></div></div>`)),
    ...g.prs.map((p) => row('pr', 'purple', `Opened ${plural(p.total, 'pull request')} <span>in</span> ${repoLink(p)}`,
      `<div class="tags">${['merged', 'open', 'closed'].filter((k) => p[k]).map((k) => `<span class="tag ${k}">${p[k]} ${k}</span>`).join('')}</div>${itemList(p.items)}`)),
    ...g.issues.map((p) => row('issue', 'amber', `Opened ${plural(p.total, 'issue')} <span>in</span> ${repoLink(p)}`,
      `<div class="tags">${['open', 'closed'].filter((k) => p[k]).map((k) => `<span class="tag ${k}">${p[k]} ${k}</span>`).join('')}</div>${itemList(p.items)}`)),
    ...g.repos_created.map((r) => row('repo', '', `Created repository ${repoLink(r)}`, '',
      fmtTime(Date.parse(r.created), { day: 'numeric', month: 'short' }))),
  ].filter((h) => filter === 'all' || h.includes(`data-kind="${filter}"`));
  el.innerHTML = `<div class="activity-date">${monthName(g.month).toUpperCase()}</div>` +
    (rows.length ? rows.join('') : `<p class="empty" style="padding-bottom:18px">No ${filter === 'all' ? 'contribution activity' : 'matching activity'} in ${monthName(g.month)}.</p>`);
}
monthInput.addEventListener('change', loadActivity);
$('#act-filter').addEventListener('change', renderActivity);
loadActivity();

// ---- qBittorrent: active torrents (read-only)
const speed = (b) => (b >= 2 ** 20 ? (b / 2 ** 20).toFixed(1) + ' MB/s' : (b / 2 ** 10).toFixed(0) + ' KB/s');
const TSTATE = { downloading: 'Downloading', uploading: 'Seeding', forcedUP: 'Seeding', forcedDL: 'Downloading',
  stalledDL: 'Stalled', metaDL: 'Fetching metadata', checkingDL: 'Checking', checkingUP: 'Checking', queuedDL: 'Queued' };
function renderTorrents(d) {
  const n = (states) => d.torrents.filter((t) => states.includes(t.state)).length;
  $('#tab-title').innerHTML = `<div><strong>${d.torrents.length}</strong><span>active ${d.torrents.length === 1 ? 'torrent' : 'torrents'}</span></div>`;
  $('#tab-body').innerHTML = d.torrents.length ? '<div class="torrent-list">' + d.torrents.slice(0, 8).map((t) => {
    const done = t.progress >= 1, pct = Math.floor(t.progress * 1000) / 10;
    const eta = !done && t.eta > 0 && t.eta < 8640000 ? ` · ${dur(t.eta)} left` : '';
    return `<div class="torrent"><div class="resource-title"><strong title="${esc(t.name)}">${esc(t.name)}</strong><span>${pct}<small>%</small></span></div>` +
      `<div class="progress-track"><div style="width:${pct}%;background:${done ? '#70a994' : '#6b8fd6'}"></div></div>` +
      `<div class="resource-detail"><span>${esc(TSTATE[t.state] || t.state)} · ${mem(t.size)}${eta}</span>` +
      `<span class="rates">${icon('down', 12)}${speed(t.dlspeed)} ${icon('up', 12)}${speed(t.upspeed)}</span></div></div>`;
  }).join('') + '</div>' : '<p class="empty">Nothing downloading or seeding right now.</p>';
  $('#tab-stats').innerHTML =
    stat('down', n(['downloading', 'forcedDL', 'metaDL', 'stalledDL']), 'Downloading') +
    stat('up', n(['uploading', 'forcedUP']), 'Seeding') +
    stat('down', speed(d.dl), 'Download speed') +
    stat('up', speed(d.up), 'Upload speed');
}
setInterval(() => { if (tab === 'torrents') loadTab(true); }, 5000); // live while the tab is open

// ---- resource detail dialog (htop-style), live while open
let lastSys = null, openRes = null;
const barColor = (p, base) => (p >= META.crit ? 'var(--crit)' : p >= META.warn ? 'var(--warn)' : base);
const meter = (parts) => `<div class="meter">${parts.map(([pct, color, label]) =>
  `<i style="width:${Math.max(0, Math.min(100, pct))}%;background:${color}" title="${esc(label || '')}"></i>`).join('')}</div>`;
const facts = (rows) => `<dl>${rows.filter(([, v]) => v != null && v !== '').map(([k, v]) => `<div><dt>${k}</dt><dd>${v}</dd></div>`).join('')}</dl>`;
const procList = (rows, key, title) => `<h3>${title}</h3><div class="proc-list">${rows.map((p) =>
  `<div><span>${esc(p.name)}</span>${meter([[p[key], RES_COLORS[key === 'cpu' ? 'CPU' : 'Memory']]])}<b>${p[key].toFixed(1)}%</b></div>`).join('')}</div>`;

function openResource(id) {
  openRes = id;
  fillResource();
  $('#res-dialog').showModal();
}
function fillResource() {
  const s = lastSys, id = openRes, top = lastTop;
  if (!s || !id) return;
  let h = '';
  if (id === 'r-cpu') {
    const c = s.cpu;
    h = `<h2>CPU <span>${Math.round(c.percent)}%</span></h2><p class="modal-sub">${esc(s.cpu_model || 'Processor')} · ${c.cores.length} threads${c.mhz ? ` · ${(c.mhz / 1000).toFixed(2)} GHz` : ''}</p>` +
      '<div class="core-grid">' + c.cores.map((p, i) =>
        `<div class="core"><span>${i}</span>${meter([[p, barColor(p, RES_COLORS.CPU)]])}<b>${p.toFixed(1)}%</b></div>`).join('') + '</div>' +
      facts([['Load average', s.load.join(' · ')], ['Package temperature', c.temp != null ? c.temp + '°C' : null],
        ['Core temperatures', c.core_temps?.length ? c.core_temps.map((t) => `${t.temp}°`).join(' · ') : null],
        ['Max frequency', c.max_mhz ? (c.max_mhz / 1000).toFixed(2) + ' GHz' : null]]) +
      (top ? procList(top.cpu, 'cpu', 'Top processes') : '');
  } else if (id === 'r-ram') {
    const r = s.ram, pc = (b) => (b / r.total) * 100;
    const split = r.cached || r.buffers;
    h = `<h2>Memory <span>${Math.round(r.percent)}%</span></h2><p class="modal-sub">${gib(r.used)} GB used of ${gib(r.total)} GB · ${gib(r.available)} GB available</p>` +
      meter(split ? [[pc(r.apps), RES_COLORS.Memory, 'Apps'], [pc(r.buffers), '#7fb0c9', 'Buffers'], [pc(r.cached), '#d4b56f', 'Cache']]
        : [[r.percent, RES_COLORS.Memory, 'Used']]) +
      (split ? `<div class="legend"><span><i style="background:${RES_COLORS.Memory}"></i>Apps ${mem(r.apps)}</span><span><i style="background:#7fb0c9"></i>Buffers ${mem(r.buffers)}</span><span><i style="background:#d4b56f"></i>Cache ${mem(r.cached)}</span></div>` : '') +
      facts([['Used (not reclaimable)', mem(r.used)], ['Available', mem(r.available)], ['Total', mem(r.total)]]) +
      (top ? procList(top.mem, 'mem', 'Top processes') : '');
  } else if (id === 'r-swap') {
    const w = s.swap;
    h = `<h2>Swap <span>${w.total ? Math.round(w.percent) + '%' : '—'}</span></h2><p class="modal-sub">${w.total ? 'Disk space used when memory runs out' : 'No swap configured'}</p>` +
      (w.total ? meter([[w.percent, barColor(w.percent, RES_COLORS.Swap)]]) + facts([['Used', mem(w.used)], ['Free', mem(w.free)], ['Total', mem(w.total)]]) : '');
  } else if (id.startsWith('r-disk')) {
    const i = +id.slice(6), d = s.disks[i], name = i ? `Storage ${i + 1}` : 'Storage';
    h = `<h2>${name} <span>${d.error ? '—' : Math.round(d.percent) + '%'}</span></h2><p class="modal-sub">${esc(d.label)} · ${esc(d.path)}</p>` +
      (d.error ? `<p class="error">${esc(d.error)}</p>` : meter([[d.percent, barColor(d.percent, RES_COLORS.Storage)]]) +
        facts([['Used', size(d.used)], ['Free', size(d.free)], ['Total', size(d.total)], ['Device', esc(d.device)], ['Filesystem', esc(d.fstype)], ['Mounted at', esc(d.path)]]) +
        foldersHTML(i, d));
  } else if (id === 'r-bat' && s.battery) {
    const b = s.battery;
    const left = b.time_left ? `${dur(b.time_left)} ${b.status === 'Charging' ? 'until full' : 'remaining'}` : null;
    h = `<h2>Battery <span>${Math.round(b.percent)}%</span></h2><p class="modal-sub">${esc(b.status)}${left ? ' · ' + left : ''}</p>` +
      meter([[b.percent, RES_COLORS.Battery]]) +
      (b.packs?.length > 1 ? '<h3>Packs</h3><div class="proc-list">' + b.packs.map((p) =>
        `<div><span>${esc(p.name)} · ${esc(p.status)}</span>${meter([[p.percent, RES_COLORS.Battery]])}<b>${p.percent}%</b></div>`).join('') + '</div>' : '') +
      facts([['Power draw', b.watts ? b.watts + ' W' : null], ['Time left', left]]);
  }
  $('#res-dialog-body').innerHTML = h;
}

// biggest folders: scanned by the server only when a Storage popup opens, cached there for an hour
const folderScans = {};
const bytes = (b) => (b >= 2 ** 30 ? (b / 2 ** 30).toFixed(1) + ' GB' : b >= 2 ** 20 ? (b / 2 ** 20).toFixed(0) + ' MB' : (b / 2 ** 10).toFixed(0) + ' KB');
function foldersHTML(i, d) {
  const f = folderScans[i];
  if (!f) {
    folderScans[i] = 'loading';
    api(`/api/disks/${i}/folders`).catch((e) => ({ error: e.message })).then((r) => { folderScans[i] = r; fillResource(); });
  }
  if (!f || f === 'loading') return '<h3>Biggest folders</h3><p class="empty">Scanning folders… this can take a few seconds.</p>';
  if (f.error) { delete folderScans[i]; return `<h3>Biggest folders</h3><p class="error">${esc(f.error)}</p>`; }
  const ago = Math.max(0, Math.round((Date.now() / 1000 - f.scanned) / 60));
  return '<h3>Biggest folders</h3><div class="proc-list folder-list">' + f.folders.map((x) =>
    `<div><span title="${esc(d.path.replace(/\/$/, '') + '/' + x.name)}">${esc(x.name)}</span>${meter([[(x.bytes / d.used) * 100, RES_COLORS.Storage]])}<b>${bytes(x.bytes)}</b></div>`).join('') + '</div>' +
    `<p class="scan-note">Scanned ${ago ? ago + ' min ago' : 'just now'}` +
    (f.denied ? ` · ${plural(f.denied, 'folder')} not readable without root, so totals may be a bit low` : '') + '.</p>';
}

// ---- mhealth: Apple Health steps + sleep (numbers computed server-side the same way mhealth does)
const hm = (m) => (m == null ? '—' : `${Math.floor(m / 60)}h ${String(Math.round(m % 60)).padStart(2, '0')}m`);
function renderHealth(h) {
  $('#tab-title').innerHTML = `<div><strong>${h.today_steps.toLocaleString()}</strong><span>steps today · goal ${h.step_goal.toLocaleString()}</span></div>`;
  $('#tab-body').innerHTML = heatmapHTML(h.weeks, 'step');
  const n = h.last_night;
  const synced = h.last_sync ? fmtTime(Date.parse(h.last_sync), { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : 'never';
  $('#tab-stats').innerHTML =
    stat('activity', h.avg_steps_7 != null ? h.avg_steps_7.toLocaleString() : '—', `Avg steps, 7 days · goal hit ${h.goal_hits_7}×`) +
    stat('moon', hm(n?.asleep), n ? `Last night · ${n.bed}–${n.wake}` : 'Last night · no data') +
    stat('clock', hm(h.avg_sleep_7), `Avg sleep, 7 nights · goal ${hm(h.sleep_goal)}`) +
    stat('refresh', esc(synced), 'Last sync from iPhone');
}
