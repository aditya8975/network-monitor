/* Network Monitor front-end. All data comes from /api/*; nothing is hardcoded. */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));

async function api(url, opts = {}) {
  const o = {headers: {'Content-Type': 'application/json'}, ...opts};
  if (o.body && typeof o.body !== 'string') o.body = JSON.stringify(o.body);
  let r;
  try { r = await fetch(url, o); } catch { throw new Error('Cannot reach the server. Is the application still running?'); }
  let d = null; try { d = await r.json(); } catch {}
  if (!r.ok) throw new Error((d && d.error) || `Request failed (${r.status})`);
  return d;
}
function toast(msg, type = 'success') {
  const el = document.createElement('div');
  el.className = `toast align-items-center text-bg-${type} border-0`;
  el.innerHTML = `<div class="d-flex"><div class="toast-body">${esc(msg)}</div><button class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
  $('#toasts').appendChild(el);
  const t = new bootstrap.Toast(el, {delay: 4000}); t.show();
  el.addEventListener('hidden.bs.toast', () => el.remove());
}
const fail = e => toast(e.message, 'danger');
const parseTs = s => s ? new Date(s.replace(' ', 'T') + 'Z') : null;
const fmtTs = s => { const d = parseTs(s); return d ? d.toLocaleString() : '–'; };
const fmtBytes = n => { if (n == null) return '–'; const u = ['B','KB','MB','GB','TB']; let i = 0; while (n >= 1024 && i < 4) { n /= 1024; i++; } return n.toFixed(i ? 1 : 0) + ' ' + u[i]; };
const fmtUptime = s => { const d = Math.floor(s / 86400), h = Math.floor(s % 86400 / 3600), m = Math.floor(s % 3600 / 60); return (d ? d + 'd ' : '') + h + 'h ' + m + 'm'; };
const pct = v => v == null ? '–' : v.toFixed(1) + '%';
const ms = v => v == null ? '–' : v + ' ms';
const statusDot = s => `<span class="dot ${esc(s)}"></span>${esc(s[0].toUpperCase() + s.slice(1))}`;
const sevBadge = s => `<span class="badge sev-${esc(s)}">${esc(s)}</span>`;
const empty = (icon, msg, cols) => `<tr><td colspan="${cols}"><div class="empty"><i class="bi ${icon}"></i>${msg}</div></td></tr>`;
const barClass = v => v >= 90 ? 'bg-danger' : v >= 75 ? 'bg-warning' : 'bg-success';
function busy(btn, on) { btn.disabled = on; btn.dataset.html ??= btn.innerHTML; btn.innerHTML = on ? '<span class="spinner-border spinner-border-sm"></span>' : btn.dataset.html; }
function debounce(fn, t = 200) { let h; return (...a) => { clearTimeout(h); h = setTimeout(() => fn(...a), t); }; }

/* ---------- theme, nav, live indicator ---------- */
function setTheme(t) {
  document.documentElement.setAttribute('data-bs-theme', t); localStorage.setItem('nm-theme', t);
  $('#themeBtn i').className = 'bi ' + (t === 'dark' ? 'bi-sun' : 'bi-moon-stars');
  Object.values(charts).forEach(c => { applyChartTheme(c); c.update('none'); });
}
$('#themeBtn').onclick = () => setTheme(document.documentElement.getAttribute('data-bs-theme') === 'dark' ? 'light' : 'dark');
$('#menuBtn').onclick = () => $('#sidebar').classList.toggle('open');
setInterval(() => $('#clock').textContent = new Date().toLocaleString(), 1000);
function live(ok) { $('#liveDot').className = 'dot ' + (ok ? 'online' : 'offline'); $('#liveText').textContent = ok ? 'Monitoring active' : 'Server unreachable'; }

/* ---------- charts ---------- */
const charts = {};
function applyChartTheme(c) {
  const dark = document.documentElement.getAttribute('data-bs-theme') === 'dark';
  Chart.defaults.color = dark ? '#a8b6c1' : '#495760';
  const grid = dark ? '#26343f' : '#dde4ea';
  if (c.options.scales) Object.values(c.options.scales).forEach(s => { s.grid = {color: grid}; s.ticks = {...s.ticks, color: Chart.defaults.color}; });
}
function chart(id, type, data, options = {}) {
  if (charts[id]) { charts[id].data = data; charts[id].update('none'); return charts[id]; }
  const c = new Chart($('#' + id), {type, data, options: {responsive: true, maintainAspectRatio: false, animation: false,
    plugins: {legend: {display: data.datasets.length > 1 || type === 'doughnut'}}, ...options}});
  applyChartTheme(c); c.update('none'); charts[id] = c; return c;
}
const pctScale = {y: {min: 0, max: 100, ticks: {callback: v => v + '%'}}, x: {ticks: {maxTicksLimit: 8}}};
const timeLabels = h => h.map(p => parseTs(p.ts).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}));
const line = (label, data, color) => ({label, data, borderColor: color, backgroundColor: color + '33', fill: true, tension: .3, pointRadius: 0, borderWidth: 2});

/* ---------- pages ---------- */
const pages = {};

pages.dashboard = {every: 5000, async load() {
  const d = await api('/api/dashboard'), s = d.system;
  $('#c-total').textContent = d.devices.total; $('#c-online').textContent = d.devices.online;
  $('#c-offline').textContent = d.devices.offline; $('#c-alerts').textContent = d.active_alerts;
  $('#c-cpu').textContent = pct(s.cpu_percent); $('#c-ram').textContent = pct(s.ram_percent);
  $('#c-disk').textContent = pct(s.disk_percent); $('#c-uptime').textContent = fmtUptime(s.uptime_seconds);
  $('#c-net').innerHTML = s.internet_ok == null ? 'Checking…' : s.internet_ok ? '<span class="text-success">Connected</span>' : '<span class="text-danger">Down</span>';
  $('#c-lat').textContent = d.avg_latency == null ? 'N/A' : d.avg_latency + ' ms';
  $('#c-lat').title = 'Average over ' + d.latency_source;
  const h = d.history, L = timeLabels(h);
  chart('chCpu', 'line', {labels: L, datasets: [line('CPU %', h.map(p => p.cpu_percent), '#4d8dff')]}, {scales: pctScale});
  chart('chRam', 'line', {labels: L, datasets: [line('RAM %', h.map(p => p.ram_percent), '#1f9d8a')]}, {scales: pctScale});
  chart('chDisk', 'doughnut', {labels: ['Used', 'Free'], datasets: [{data: [s.disk_used, s.disk_total - s.disk_used], backgroundColor: ['#e08a00', '#2fbf71'], borderWidth: 0}]},
    {plugins: {tooltip: {callbacks: {label: c => c.label + ': ' + fmtBytes(c.raw)}}}});
  const av = d.availability.filter(a => a.checks > 0);
  $('#availEmpty').classList.toggle('d-none', av.length > 0); $('#chAvail').parentElement.classList.toggle('d-none', !av.length);
  if (av.length) chart('chAvail', 'bar', {labels: av.map(a => a.name), datasets: [{label: 'Availability %', data: av.map(a => +(a.up / a.checks * 100).toFixed(1)), backgroundColor: '#1f9d8a'}]}, {scales: {y: {min: 0, max: 100}}});
  const ab = d.alerts_by_day;
  $('#alertsEmpty').classList.toggle('d-none', ab.length > 0); $('#chAlerts').parentElement.classList.toggle('d-none', !ab.length);
  if (ab.length) chart('chAlerts', 'bar', {labels: ab.map(a => a.day), datasets: [
    {label: 'Critical', data: ab.map(a => a.critical), backgroundColor: '#dc3545'}, {label: 'Warning', data: ab.map(a => a.warning), backgroundColor: '#e08a00'},
    {label: 'Info', data: ab.map(a => a.information), backgroundColor: '#0d6efd'}]}, {scales: {x: {stacked: true}, y: {stacked: true, ticks: {precision: 0}}}});
  $('#recentAlerts').innerHTML = d.recent_alerts.length ? '<table class="table table-sm mb-0"><tbody>' + d.recent_alerts.map(a =>
    `<tr><td>${sevBadge(a.severity)}</td><td>${esc(a.title)}</td><td class="text-secondary">${esc(a.description)}</td><td class="text-nowrap">${fmtTs(a.created_at)}</td></tr>`).join('') + '</tbody></table>'
    : '<div class="empty"><i class="bi bi-check-circle"></i>No open alerts. Everything looks healthy.</div>';
}};

pages.system = {every: 5000, prev: null, async init() {
  $('#range').onchange = () => this.history();
  const i = await api('/api/system/info'), f = i.info;
  const rows = [['Hostname', f.hostname], ['Operating system', f.os + ' (' + f.architecture + ')'], ['OS build', f.os_version], ['Processor', f.processor],
    ['Cores', `${f.cpu_physical_cores ?? '?'} physical / ${f.cpu_logical_cores} logical`], ['CPU frequency', f.cpu_freq_mhz ? f.cpu_freq_mhz + ' MHz' : 'Not available'], ['Boot time', f.boot_time]];
  $('#sysinfo').innerHTML = '<dl class="row mb-0">' + rows.map(r => `<dt class="col-sm-4">${esc(r[0])}</dt><dd class="col-sm-8">${esc(r[1])}</dd>`).join('') + '</dl>' +
    (f.disks.length ? '<hr><b>Drives</b>' + f.disks.map(d => `<div class="small mt-1">${esc(d.mount)} (${esc(d.fstype)}) – ${fmtBytes(d.used)} / ${fmtBytes(d.total)} (${d.percent}%)</div>`).join('') : '');
  this.ifaces(i.interfaces); await this.history();
}, ifaces(list) {
  $('#ifaces').innerHTML = list.length ? list.map(n => `<tr><td>${esc(n.name)}</td><td>${statusDot(n.is_up ? 'online' : 'offline')}</td><td>${esc(n.ipv4.join(', ') || '–')}</td><td class="small">${esc(n.mac || '–')}</td><td>${n.speed_mbps ? n.speed_mbps + ' Mbps' : '–'}</td><td>${fmtBytes(n.bytes_sent)}</td><td>${fmtBytes(n.bytes_recv)}</td></tr>`).join('') : empty('bi-ethernet', 'No network interfaces could be read.', 7);
}, async history() {
  const h = await api('/api/system/history?minutes=' + $('#range').value), L = h.map(p => parseTs(p.ts).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}));
  chart('chHist', 'line', {labels: L, datasets: [{...line('CPU', h.map(p => p.cpu_percent), '#4d8dff'), fill: false}, {...line('RAM', h.map(p => p.ram_percent), '#1f9d8a'), fill: false}, {...line('Disk', h.map(p => p.disk_percent), '#e08a00'), fill: false}]}, {scales: pctScale});
}, async load() {
  const s = await api('/api/system/current');
  for (const [k, v, extra] of [['cpu', s.cpu_percent, ''], ['ram', s.ram_percent, `${fmtBytes(s.ram_used)} used · ${fmtBytes(s.ram_available)} available of ${fmtBytes(s.ram_total)}`], ['disk', s.disk_percent, `${fmtBytes(s.disk_total - s.disk_used)} free of ${fmtBytes(s.disk_total)}`]]) {
    $('#s-' + k).textContent = pct(v); const p = $('#p-' + k); p.style.width = (v || 0) + '%'; p.className = 'progress-bar ' + barClass(v || 0); $('#s-' + k + '2').textContent = extra;
  }
  $('#s-uptime').textContent = fmtUptime(s.uptime_seconds); $('#t-sent').textContent = 'Total sent: ' + fmtBytes(s.net_sent); $('#t-recv').textContent = 'Total received: ' + fmtBytes(s.net_recv);
  const now = Date.now();
  if (this.prev && s.net_sent != null) { const dt = (now - this.prev.t) / 1000; $('#t-up').textContent = fmtBytes(Math.max(0, (s.net_sent - this.prev.sent) / dt)) + '/s'; $('#t-down').textContent = fmtBytes(Math.max(0, (s.net_recv - this.prev.recv) / dt)) + '/s'; }
  this.prev = {t: now, sent: s.net_sent, recv: s.net_recv};
  if (!this.n || ++this.n % 6 === 0) { this.n = this.n || 1; api('/api/system/info').then(i => this.ifaces(i.interfaces)).catch(() => {}); }
}};

pages.devices = {data: [], every: 15000, modal: null, async init() {
  this.modal = new bootstrap.Modal('#devModal'); this.hist = new bootstrap.Modal('#histModal');
  ['#q', '#fStatus', '#fType'].forEach(s => $(s).addEventListener('input', () => this.render()));
  $('#addBtn').onclick = () => this.edit();
  $('#checkAll').onclick = async e => { busy(e.currentTarget, true); try { await api('/api/devices/check-all', {method: 'POST'}); toast('All devices checked'); await this.load(); } catch (x) { fail(x); } busy(e.currentTarget, false); };
  $('#devForm').onsubmit = async e => { e.preventDefault(); const f = Object.fromEntries(new FormData(e.target)), id = f.id; delete f.id; $('#devErr').classList.add('d-none');
    try { await api(id ? '/api/devices/' + id : '/api/devices', {method: id ? 'PUT' : 'POST', body: f}); this.modal.hide(); toast(id ? 'Device updated' : 'Device added'); await this.load();
      if (!id) { const nd = this.data.find(d => d.ip_address === f.ip_address.trim() || d.name === f.name); if (nd) api(`/api/devices/${nd.id}/check`, {method: 'POST'}).then(() => this.load()).catch(() => {}); } }
    catch (x) { $('#devErr').textContent = x.message; $('#devErr').classList.remove('d-none'); } };
  $('#rows').onclick = e => { const b = e.target.closest('button'); if (!b) return; const id = +b.dataset.id, d = this.data.find(x => x.id === id); if (b.dataset.a === 'check') this.check(b, id); else if (b.dataset.a === 'edit') this.edit(d); else if (b.dataset.a === 'del') this.del(d); else if (b.dataset.a === 'hist') this.showHist(d); };
}, async load() { this.data = await api('/api/devices'); this.render(); }, render() {
  const q = $('#q').value.toLowerCase(), st = $('#fStatus').value, ty = $('#fType').value;
  const rows = this.data.filter(d => (!st || d.status === st) && (!ty || d.device_type === ty) && (!q || [d.name, d.ip_address, d.location, d.description].join(' ').toLowerCase().includes(q)));
  $('#rows').innerHTML = rows.length ? rows.map(d => `<tr><td>${statusDot(d.status)}</td><td><b>${esc(d.name)}</b><div class="small text-secondary">${esc(d.description)}</div></td><td>${esc(d.ip_address)}</td><td>${esc(d.device_type)}</td><td>${esc(d.location)}</td><td>${ms(d.response_time_ms)}</td><td>${d.packet_loss == null ? '–' : d.packet_loss + '%'}</td><td class="small">${fmtTs(d.last_checked)}</td><td class="small">${fmtTs(d.last_success)}</td>
    <td class="text-end text-nowrap"><button class="btn btn-sm btn-outline-secondary" data-a="check" data-id="${d.id}" title="Check now"><i class="bi bi-arrow-repeat"></i></button> <button class="btn btn-sm btn-outline-secondary" data-a="hist" data-id="${d.id}" title="History"><i class="bi bi-clock-history"></i></button> <a class="btn btn-sm btn-outline-secondary" href="/maintenance?device=${d.id}" title="Maintenance"><i class="bi bi-tools"></i></a> <button class="btn btn-sm btn-outline-secondary" data-a="edit" data-id="${d.id}" title="Edit"><i class="bi bi-pencil"></i></button> <button class="btn btn-sm btn-outline-danger" data-a="del" data-id="${d.id}" title="Delete"><i class="bi bi-trash"></i></button></td></tr>`).join('')
    : empty('bi-hdd-network', this.data.length ? 'No devices match your filters.' : 'No devices registered yet. Use “Add device” to start monitoring.', 10);
}, edit(d) { const f = $('#devForm'); f.reset(); $('#devErr').classList.add('d-none'); $('#devTitle').textContent = d ? 'Edit device' : 'Add device';
  for (const k of ['id', 'name', 'ip_address', 'device_type', 'location', 'description']) f.elements[k].value = d ? d[k] ?? '' : (k === 'device_type' ? 'Computer' : ''); this.modal.show();
}, async check(b, id) { busy(b, true); try { const r = await api(`/api/devices/${id}/check`, {method: 'POST'}); toast(`${r.name} is ${r.status}`, r.status === 'online' ? 'success' : 'warning'); await this.load(); } catch (x) { fail(x); busy(b, false); }
}, async del(d) { if (!confirm(`Delete “${d.name}” and all its history and maintenance records?`)) return; try { await api('/api/devices/' + d.id, {method: 'DELETE'}); toast('Device deleted'); await this.load(); } catch (x) { fail(x); }
}, async showHist(d) { $('#histTitle').textContent = d.name + ' – availability history'; $('#histRows').innerHTML = '<tr><td colspan="4" class="loading">Loading…</td></tr>'; this.hist.show();
  try { const h = await api(`/api/devices/${d.id}/history`), up = h.filter(x => x.status === 'online').length;
    $('#histSummary').textContent = h.length ? `Last ${h.length} checks: ${(up / h.length * 100).toFixed(1)}% available` : '';
    $('#histRows').innerHTML = h.length ? h.map(x => `<tr><td>${fmtTs(x.checked_at)}</td><td>${statusDot(x.status)}</td><td>${ms(x.response_time_ms)}</td><td>${x.packet_loss ?? '–'}%</td></tr>`).join('') : empty('bi-clock-history', 'No checks recorded yet.', 4); } catch (x) { fail(x); }
}};

pages.diagnostics = {async init() {
  $$('form[data-tool]').forEach(f => f.onsubmit = async e => { e.preventDefault(); const tool = f.dataset.tool, out = $('#out-' + tool), btn = f.querySelector('button');
    out.innerHTML = '<div class="loading"><span class="spinner-border spinner-border-sm"></span> Running…</div>'; busy(btn, true);
    try { const r = await api('/api/diagnostics/' + tool, {method: 'POST', body: Object.fromEntries(new FormData(f))}); out.innerHTML = this['r_' + tool](r); }
    catch (x) { out.innerHTML = `<div class="alert alert-danger mb-0">${esc(x.message)}</div>`; } busy(btn, false); });
  $('#reloadIp').onclick = () => this.ip(); await this.ip();
}, r_ping: r => `<div class="alert alert-${r.reachable ? 'success' : 'danger'} py-2">${r.reachable ? 'Reply received' : 'No reply'} from ${esc(r.host)} · sent ${r.sent}, received ${r.received}, loss ${r.packet_loss}% · avg ${ms(r.avg_ms)}</div><pre class="out">${esc(r.output)}</pre>`,
r_dns: r => (r.error ? `<div class="alert alert-warning py-2">${esc(r.error)}</div>` : `<div class="alert alert-success py-2">Resolved ${esc(r.host)} → ${esc(r.addresses.join(', '))}${r.reverse ? ' · reverse: ' + esc(r.reverse) : ''}</div>`) + (r.nslookup ? `<pre class="out">${esc(r.nslookup)}</pre>` : ''),
r_port: r => `<div class="alert alert-${r.open ? 'success' : 'danger'} mb-0">${esc(r.host)}:${r.port} – ${r.open ? 'OPEN' : 'CLOSED'} · ${esc(r.message)}${r.latency_ms ? ' · ' + r.latency_ms + ' ms' : ''}</div>`,
async ip() { try { const r = await api('/api/diagnostics/ipconfig'); const up = r.interfaces.filter(i => i.is_up && i.ipv4.length);
  $('#ipSummary').innerHTML = `<div class="mb-2">Hostname: <b>${esc(r.hostname)}</b></div>` + (up.length ? up.map(i => `<div>${esc(i.name)}: <b>${esc(i.ipv4.join(', '))}</b></div>`).join('') : '<div class="text-secondary">No active IPv4 interface found.</div>');
  $('#ifaceRows').innerHTML = r.interfaces.length ? r.interfaces.map(i => `<tr><td>${esc(i.name)}</td><td>${statusDot(i.is_up ? 'online' : 'offline')}</td><td>${esc(i.ipv4.join(', ') || '–')}</td><td class="small">${esc(i.ipv6.join(', ') || '–')}</td><td class="small">${esc(i.mac || '–')}</td><td>${i.speed_mbps ? i.speed_mbps + ' Mbps' : '–'}</td><td>${i.mtu ?? '–'}</td></tr>`).join('') : empty('bi-ethernet', 'No interfaces available.', 7);
  $('#ipRaw').textContent = r.raw || 'No output'; } catch (x) { fail(x); } }};

pages.alerts = {data: [], every: 10000, async init() { ['#q', '#fSev'].forEach(s => $(s).addEventListener('input', () => this.render())); $('#fStatus').onchange = () => this.load();
  $('#rows').onclick = async e => { const b = e.target.closest('button'); if (!b) return; try { await api(`/api/alerts/${b.dataset.id}/${b.dataset.a}`, {method: 'POST'}); toast(b.dataset.a === 'resolve' ? 'Alert resolved' : 'Alert acknowledged'); await this.load(); } catch (x) { fail(x); } };
}, async load() { this.data = await api('/api/alerts?status=' + encodeURIComponent($('#fStatus').value)); this.render(); }, render() {
  const q = $('#q').value.toLowerCase(), sv = $('#fSev').value;
  const rows = this.data.filter(a => (!sv || a.severity === sv) && (!q || [a.title, a.description, a.device_name, a.category].join(' ').toLowerCase().includes(q)));
  $('#rows').innerHTML = rows.length ? rows.map(a => `<tr><td>${sevBadge(a.severity)}</td><td><b>${esc(a.title)}</b><div class="small text-secondary">${esc(a.category)}</div></td><td>${esc(a.description)}</td><td>${esc(a.device_name || '–')}</td><td class="small">${fmtTs(a.created_at)}</td>
    <td><span class="badge text-bg-${a.status === 'active' ? 'danger' : a.status === 'acknowledged' ? 'warning' : 'secondary'}">${a.status}</span>${a.resolved_at ? `<div class="small text-secondary">${fmtTs(a.resolved_at)}</div>` : ''}</td>
    <td class="text-end text-nowrap">${a.status === 'active' ? `<button class="btn btn-sm btn-outline-warning" data-a="acknowledge" data-id="${a.id}">Acknowledge</button> ` : ''}${a.status !== 'resolved' ? `<button class="btn btn-sm btn-outline-success" data-a="resolve" data-id="${a.id}">Resolve</button>` : ''}</td></tr>`).join('')
    : empty('bi-bell-slash', 'No alerts match the current filters.', 7);
}};

pages.maintenance = {data: [], async init() {
  this.modal = new bootstrap.Modal('#mModal'); const devs = await api('/api/devices');
  const opts = devs.map(d => `<option value="${d.id}">${esc(d.name)} (${esc(d.ip_address)})</option>`).join('');
  $('#fDev').innerHTML = '<option value="">All devices</option>' + opts; $('#mDev').innerHTML = opts;
  const pre = new URLSearchParams(location.search).get('device'); if (pre) $('#fDev').value = pre;
  $('#fDev').onchange = () => this.load(); $('#q').oninput = () => this.render();
  $('#addBtn').onclick = () => { if (!devs.length) return toast('Register a device first (Network Devices page).', 'warning'); $('#mForm').reset(); $('#mErr').classList.add('d-none'); $('#mForm').maintenance_date.value = new Date().toLocaleDateString('en-CA'); if ($('#fDev').value) $('#mDev').value = $('#fDev').value; this.modal.show(); };
  $('#mForm').onsubmit = async e => { e.preventDefault(); try { await api('/api/maintenance', {method: 'POST', body: Object.fromEntries(new FormData(e.target))}); this.modal.hide(); toast('Maintenance record saved'); await this.load(); } catch (x) { $('#mErr').textContent = x.message; $('#mErr').classList.remove('d-none'); } };
  $('#rows').onclick = async e => { const b = e.target.closest('button'); if (!b || !confirm('Delete this maintenance record?')) return; try { await api('/api/maintenance/' + b.dataset.id, {method: 'DELETE'}); toast('Record deleted'); await this.load(); } catch (x) { fail(x); } };
}, async load() { this.data = await api('/api/maintenance?device_id=' + ($('#fDev').value || '')); this.render(); }, render() {
  const q = $('#q').value.toLowerCase(), today = new Date().toLocaleDateString('en-CA');
  const rows = this.data.filter(m => !q || [m.device_name, m.technician, m.issue, m.resolution].join(' ').toLowerCase().includes(q));
  $('#rows').innerHTML = rows.length ? rows.map(m => `<tr><td class="text-nowrap">${esc(m.maintenance_date)}</td><td>${esc(m.device_name)}<div class="small text-secondary">${esc(m.ip_address)}</div></td><td>${esc(m.technician)}</td><td>${esc(m.issue)}</td><td>${esc(m.resolution || '–')}</td>
    <td class="text-nowrap">${m.next_maintenance_date ? esc(m.next_maintenance_date) + (m.next_maintenance_date < today ? ' <span class="badge text-bg-warning">overdue</span>' : '') : '–'}</td><td><button class="btn btn-sm btn-outline-danger" data-id="${m.id}"><i class="bi bi-trash"></i></button></td></tr>`).join('')
    : empty('bi-tools', 'No maintenance records yet. Use “Add record” to log work on a device.', 7);
}};

pages.reports = {init() { $$('[data-preview]').forEach(b => b.onclick = async () => { $('#rTitle').textContent = b.dataset.label + ' report'; $('#rBody').className = 'loading'; $('#rBody').textContent = 'Loading…';
  try { const r = await api('/api/reports/' + b.dataset.preview); $('#rBody').className = '';
    $('#rBody').innerHTML = r.rows.length ? `<table class="table table-sm table-hover mb-0"><thead><tr>${r.headers.map(h => `<th>${esc(h)}</th>`).join('')}</tr></thead><tbody>${r.rows.map(row => '<tr>' + row.map(c => `<td>${esc(c ?? '')}</td>`).join('') + '</tr>').join('')}</tbody></table>` : '<div class="empty"><i class="bi bi-inbox"></i>This report has no data yet.</div>';
  } catch (x) { $('#rBody').className = 'empty'; $('#rBody').textContent = x.message; } }); }};

pages.settings = {async init() { const s = await api('/api/settings'); for (const [k, v] of Object.entries(s)) $('#setForm').elements[k].value = v;
  $('#setForm').onsubmit = async e => { e.preventDefault(); $('#setErr').classList.add('d-none'); const body = Object.fromEntries(new FormData(e.target));
    try { await api('/api/settings', {method: 'PUT', body}); toast('Settings saved – new intervals apply immediately'); } catch (x) { $('#setErr').textContent = x.message; $('#setErr').classList.remove('d-none'); } }; }};

/* ---------- bootstrap ---------- */
(async function main() {
  setTheme(document.documentElement.getAttribute('data-bs-theme'));
  const p = pages[document.body.dataset.page]; if (!p) return;
  const run = async () => { try { await p.load?.(); live(true); } catch (e) { live(false); if (!p.errShown) { fail(e); p.errShown = true; } return; } p.errShown = false; };
  try { await p.init?.(); } catch (e) { fail(e); }
  await run(); if (p.every) setInterval(() => { if (!document.hidden) run(); }, p.every);
})();
