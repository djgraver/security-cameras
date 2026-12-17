/* camwatch browser app. Plain JS, no build step. */
'use strict';

// ---------- helpers ----------
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
const enc = encodeURIComponent;
const ICONS = {
  live: '<path d="M23 7l-7 5 7 5V7z"/><rect x="1" y="5" width="15" height="14" rx="2"/>',
  events: '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
  playback: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 1 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.68 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 1 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.68a1.65 1.65 0 0 0 1-1.51V3a2 2 0 1 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 1 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>',
  shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
  shieldoff: '<path d="M19.69 14a6.9 6.9 0 0 0 .31-2V5l-8-3-3.16 1.18"/><path d="M4.73 4.73L4 5v7c0 6 8 10 8 10a20.29 20.29 0 0 0 5.62-4.38"/><line x1="1" y1="1" x2="23" y2="23"/>',
  x: '<line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/>',
  left: '<polyline points="15 18 9 12 15 6"/>', right: '<polyline points="9 18 15 12 9 6"/>',
  check: '<polyline points="20 6 9 17 4 12"/>', trash: '<polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>',
  person: '<path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  car: '<path d="M5 17h14M5 17a2 2 0 1 1-4 0v-5l2-5h14l3 5v5a2 2 0 1 1-4 0M5 17a2 2 0 1 0 4 0m6 0a2 2 0 1 0 4 0"/>',
  bike: '<circle cx="5.5" cy="17.5" r="3.5"/><circle cx="18.5" cy="17.5" r="3.5"/><path d="M15 6h2l3 11.5M5.5 17.5L9 9h6l-6.5 8.5H15"/>',
  paw: '<circle cx="11" cy="4" r="2"/><circle cx="18" cy="8" r="2"/><circle cx="20" cy="16" r="2"/><path d="M9 10a5 5 0 0 1 5 5v3.5a3.5 3.5 0 0 1-6.84 1.045Q6.52 17.48 4.46 16.84A3.5 3.5 0 0 1 5.5 10Z"/>',
  grid: '<rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/>',
  camera: '<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/>',
  box: '<rect x="3" y="3" width="18" height="18" rx="2"/>', zone: '<polygon points="3 11 12 3 21 9 18 21 5 19"/>',
  play: '<polygon points="6 3 20 12 6 21 6 3"/>', pause: '<rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/>',
  back10: '<polyline points="1 4 1 10 7 10"/><path d="M3.51 15a9 9 0 1 0 2.13-9.36L1 10"/>',
  fwd10: '<polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>',
  next: '<polygon points="5 4 15 12 5 20 5 4"/><line x1="19" y1="5" x2="19" y2="19"/>',
  prev: '<polygon points="19 20 9 12 19 4 19 20"/><line x1="5" y1="19" x2="5" y2="5"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
  wifi: '<line x1="1" y1="1" x2="23" y2="23"/><path d="M16.72 11.06A10.94 10.94 0 0 1 19 12.55M5 12.55a10.94 10.94 0 0 1 5.17-2.39M10.71 5.05A16 16 0 0 1 22.58 9M1.42 9a15.91 15.91 0 0 1 4.7-2.88M8.53 16.11a6 6 0 0 1 6.95 0"/><line x1="12" y1="20" x2="12.01" y2="20"/>',
  bell: '<path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>',
  film: '<rect x="2" y="2" width="20" height="20" rx="2.18"/><line x1="7" y1="2" x2="7" y2="22"/><line x1="17" y1="2" x2="17" y2="22"/><line x1="2" y1="12" x2="22" y2="12"/>',
  full: '<path d="M8 3H5a2 2 0 0 0-2 2v3m18 0V5a2 2 0 0 0-2-2h-3m0 18h3a2 2 0 0 0 2-2v-3M3 16v3a2 2 0 0 0 2 2h3"/>',
};
const icon = (n, cls = '') => `<svg class="i ${cls}" viewBox="0 0 24 24">${ICONS[n] || ''}</svg>`;

const TYPES = [
  {key: 'person', label: 'People', icon: 'person', classes: ['person']},
  {key: 'vehicle', label: 'Vehicles', icon: 'car', classes: ['car', 'truck', 'bus', 'motorcycle']},
  {key: 'bicycle', label: 'Bicycles', icon: 'bike', classes: ['bicycle']},
  {key: 'animal', label: 'Animals', icon: 'paw', classes: ['dog', 'cat']},
];
const typeOf = label => (TYPES.find(t => t.classes.includes(label)) || {key: 'other'}).key;
const iconOf = label => icon((TYPES.find(t => t.classes.includes(label)) || {icon: 'box'}).icon, 'lbl-' + typeOf(label));
const plural = (n, w) => n > 1 ? `${n} ${w === 'person' ? 'people' : w + 's'}` : w;
function summary(labels) {
  const e = Object.entries(labels || {}).sort((a, b) => b[1] - a[1]);
  if (!e.length) return 'Activity';
  const s = e.map(([k, n]) => plural(n, k)).join(', ');
  return s[0].toUpperCase() + s.slice(1);
}
const mainLabel = labels => Object.entries(labels || {}).sort((a, b) => b[1] - a[1])[0]?.[0] || 'box';

const fmtTime = t => new Date(t * 1000).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit'});
const fmtTimeS = t => new Date(t * 1000).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit', second: '2-digit'});
function dayKey(t) { const d = new Date(t * 1000); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; }
function dayName(key) {
  const today = dayKey(Date.now() / 1000), yest = dayKey(Date.now() / 1000 - 86400);
  if (key === today) return 'Today';
  if (key === yest) return 'Yesterday';
  const [y, m, d] = key.split('-').map(Number);
  return new Date(y, m - 1, d).toLocaleDateString([], {weekday: 'long', day: 'numeric', month: 'long'});
}
function fmtDur(s) { s = Math.max(1, Math.round(s)); return s < 60 ? `${s}s` : s < 3600 ? `${Math.floor(s / 60)}m ${String(s % 60).padStart(2, '0')}s` : `${Math.floor(s / 3600)}h ${Math.floor(s % 3600 / 60)}m`; }
function fmtBytes(b) { const u = ['B', 'KB', 'MB', 'GB', 'TB']; let i = 0; while (b >= 1024 && i < 4) { b /= 1024; i++; } return `${b.toFixed(i > 2 ? 1 : 0)} ${u[i]}`; }
function ago(t) { const s = Date.now() / 1000 - t; return s < 60 ? 'just now' : s < 3600 ? `${Math.floor(s / 60)} min ago` : s < 86400 ? `${Math.floor(s / 3600)} h ago` : fmtTime(t); }

async function api(path, opts = {}) {
  const o = {headers: {}, ...opts};
  if (o.body && typeof o.body !== 'string') { o.body = JSON.stringify(o.body); o.headers['Content-Type'] = 'application/json'; }
  const r = await fetch(path, o);
  if (r.status === 401 && !path.startsWith('/api/auth')) { state.authed = false; route(); throw new Error('login required'); }
  let data = null;
  try { data = await r.json(); } catch (_) {}
  if (!r.ok) throw new Error((data && (data.detail || data.error)) || `Error ${r.status}`);
  return data;
}

function toast(html, onclick, ms = 6000, plain = false) {
  const el = document.createElement('div');
  el.className = 'toast' + (plain ? ' plain' : '');
  el.innerHTML = html;
  el.onclick = () => { el.remove(); onclick && onclick(); };
  $('#toasts').prepend(el);
  setTimeout(() => el.remove(), ms);
  while ($('#toasts').children.length > 4) $('#toasts').lastChild.remove();
}
const say = msg => toast(`<div>${esc(msg)}</div>`, null, 3500, true);

let audioCtx;
function chime() {
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    const t = audioCtx.currentTime;
    [880, 1320].forEach((f, i) => {
      const o = audioCtx.createOscillator(), g = audioCtx.createGain();
      o.frequency.value = f; o.type = 'sine';
      g.gain.setValueAtTime(0.0001, t + i * 0.16); g.gain.exponentialRampToValueAtTime(0.25, t + i * 0.16 + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t + i * 0.16 + 0.35);
      o.connect(g).connect(audioCtx.destination); o.start(t + i * 0.16); o.stop(t + i * 0.16 + 0.4);
    });
  } catch (_) {}
}

// ---------- state ----------
const state = {
  authed: null, setupNeeded: false, status: null, settings: null,
  cols: +(localStorage.cols || 2), showBoxes: localStorage.showBoxes === '1',
  evFilter: {camera: '', type: '', unreviewed: false, day: ''},
};
const camName = id => (state.status?.cameras.find(c => c.id === id) || {}).name || id;
let cleanup = [];
function onLeave(fn) { cleanup.push(fn); }

// ---------- router ----------
function parseHash() {
  const [path, q] = (location.hash.slice(1) || '/live').split('?');
  const parts = path.split('/').filter(Boolean);
  return {view: parts[0] || 'live', arg: parts[1] ? decodeURIComponent(parts[1]) : null, q: new URLSearchParams(q || '')};
}
window.addEventListener('hashchange', route);
let mounted = null;
async function route() {
  const pre = parseHash();
  // Opening an event or a single camera on top of the current page: don't rebuild the page.
  if (state.authed && mounted === pre.view && pre.arg && (pre.view === 'events' || pre.view === 'live')) {
    return pre.view === 'events' ? openViewer(pre.arg) : openSingle(pre.arg);
  }
  cleanup.forEach(f => { try { f(); } catch (_) {} }); cleanup = []; mounted = null;
  if (state.authed === null || state.authed === false) {
    const s = await api('/api/auth/state');
    state.setupNeeded = s.setup_needed; state.authed = s.logged_in;
  }
  if (!state.authed) return renderLogin();
  if (!state.settings) await loadSettings();
  if (!state.status) await loadStatus();
  startSSE();
  const r = parseHash();
  if (!state.settings.cameras.length && r.view !== 'settings') { mounted = null; return renderShell('live', renderOnboarding); }
  const views = {live: renderLive, events: renderEvents, playback: renderPlayback, settings: renderSettings};
  const v = r.view in views ? r.view : 'live';
  renderShell(v, el => views[v](el, r));
  mounted = v;
}
async function loadSettings() { state.settings = await api('/api/settings'); }
async function loadStatus() { state.status = await api('/api/status'); updateChrome(); }

// ---------- shell ----------
function unreviewedCount() { return Object.values(state.status?.today || {}).reduce((a, c) => a + (c.unreviewed || 0), 0); }
function renderShell(active, body) {
  const tabs = [['live', 'Live'], ['events', 'Events'], ['playback', 'Playback'], ['settings', 'Settings']];
  const n = unreviewedCount();
  const link = ([k, l]) => `<a href="#/${k}" class="${k === active ? 'on' : ''}">${icon(k)}<span>${l}</span>${k === 'events' ? `<span class="badge ev-badge ${n ? '' : 'hide'}">${n}</span>` : ''}</a>`;
  $('#app').innerHTML = `
    <header class="top"><div class="brand"><img src="/icon.svg" alt="">camwatch</div>
      <nav class="nav">${tabs.map(link).join('')}</nav><div class="spacer"></div>
      <button class="arm" id="arm"></button></header>
    <main id="main"></main>
    <nav class="tabbar">${tabs.map(link).join('')}</nav>`;
  $('#arm').onclick = toggleArm;
  updateChrome();
  body($('#main'));
}
function updateChrome() {
  const a = $('#arm');
  if (a && state.status) {
    const on = state.status.armed;
    a.className = 'arm ' + (on ? 'on' : 'off');
    a.innerHTML = `${icon(on ? 'shield' : 'shieldoff')}<span class="lbl">${on ? 'Alerts on' : 'Alerts paused'}</span>`;
    a.title = on ? 'Alerts are on. Click to pause them (recording continues).' : 'Alerts are paused. Click to turn them on.';
  }
  const n = unreviewedCount();
  $$('.ev-badge').forEach(b => { b.textContent = n > 99 ? '99+' : n; b.classList.toggle('hide', !n); });
}
async function toggleArm() {
  const r = await api('/api/arm', {method: 'POST', body: {armed: !state.status.armed}});
  state.status.armed = r.armed; updateChrome();
  say(r.armed ? 'Alerts are on' : 'Alerts paused. Cameras keep recording.');
}

// ---------- live updates (Server-Sent Events) ----------
let sse, statusTimer;
function startSSE() {
  if (sse) return;
  sse = new EventSource('/api/stream');
  sse.onmessage = m => {
    const msg = JSON.parse(m.data);
    if (msg.type === 'event_start') {
      const e = msg.event;
      const cam = state.settings.cameras.find(c => c.id === e.camera);
      if (state.status.armed && (!cam || cam.alerts) && !e.continued) {
        toast(`<img src="/media/${e.snapshot}"><div><b>${esc(e.camera_name)}</b><span>${esc(summary(e.labels))} · ${fmtTime(e.start)}</span></div>`,
          () => location.hash = `#/events/${enc(e.id)}`);
        if (state.settings.alerts.sound) chime();
      }
      loadStatus();
      document.dispatchEvent(new CustomEvent('cw-event', {detail: msg}));
    } else if (msg.type === 'event_end' || msg.type === 'event_clip') {
      document.dispatchEvent(new CustomEvent('cw-event', {detail: msg}));
    } else if (msg.type === 'armed') {
      state.status.armed = msg.armed; updateChrome();
    }
  };
  statusTimer = setInterval(() => loadStatus().then(() => document.dispatchEvent(new Event('cw-status'))).catch(() => {}), 3000);
}

// ---------- login ----------
function renderLogin() {
  const setup = state.setupNeeded;
  $('#app').innerHTML = `<div class="center"><form class="login" id="lf">
    <img src="/icon.svg" alt=""><h1>${setup ? 'Welcome to camwatch' : 'camwatch'}</h1>
    <p>${setup ? 'Choose a password. You\'ll use it to open camwatch on your phone and computer.' : 'Enter your password'}</p>
    <input class="inp" type="password" id="pw" placeholder="Password" autocomplete="${setup ? 'new-password' : 'current-password'}" autofocus>
    ${setup ? '<input class="inp" type="password" id="pw2" placeholder="Same password again" autocomplete="new-password">' : ''}
    <button class="btn pri" type="submit">${setup ? 'Create password' : 'Open'}</button>
    <div class="err" id="err"></div></form></div>`;
  $('#lf').onsubmit = async e => {
    e.preventDefault();
    const pw = $('#pw').value;
    try {
      if (setup) {
        if (pw !== $('#pw2').value) throw new Error("The passwords don't match");
        await api('/api/auth/setup', {method: 'POST', body: {password: pw}});
      } else await api('/api/auth/login', {method: 'POST', body: {password: pw}});
      state.authed = true; state.setupNeeded = false; route();
    } catch (err) { $('#err').textContent = err.message; }
  };
}

// ---------- onboarding ----------
function renderOnboarding(el) {
  el.innerHTML = `<div class="onb"><h1>Connect your recorder</h1>
    <p class="muted">camwatch reads the video straight from your Swann DVR over your home network. Enter the DVR's address and the password you use on the DVR itself.</p>
    <div id="dvr"></div></div>`;
  dvrForm($('#dvr'), () => { location.hash = '#/live'; route(); });
}

function dvrForm(el, done) {
  const d = state.settings.dvr;
  el.innerHTML = `<div class="card" style="padding:16px">
    <div class="row" style="align-items:flex-start">
      <div class="field" style="flex:2;min-width:180px"><label>DVR IP address</label><input class="inp" id="dh" placeholder="192.168.1.20" value="${esc(d.host)}" inputmode="decimal"></div>
      <div class="field" style="flex:1;min-width:90px"><label>RTSP port</label><input class="inp" id="dp" value="${esc(d.port)}" inputmode="numeric"></div></div>
    <div class="row" style="align-items:flex-start">
      <div class="field" style="flex:1;min-width:140px"><label>DVR username</label><input class="inp" id="du" value="${esc(d.user)}" autocomplete="off"></div>
      <div class="field" style="flex:1;min-width:140px"><label>DVR password</label><input class="inp" id="dw" type="password" value="${esc(d.password)}" autocomplete="off"></div></div>
    <div class="row"><button class="btn pri" id="find">${icon('camera')}Find cameras</button><span id="fstat" class="muted"></span></div>
    <div class="err" id="ferr"></div>
    <p class="dim" style="font-size:13px;margin:12px 0 0">Find the IP in your router's device list (look for a device named like "DVR" or "Swann") or on the DVR: Main Menu → Network. If nothing is found, check RTSP is turned on in the DVR's network settings.</p>
  </div><div id="found"></div>`;
  $('#find').onclick = async () => {
    $('#ferr').textContent = ''; $('#found').innerHTML = '';
    $('#find').disabled = true; $('#fstat').innerHTML = '<span class="spin"></span> Looking for cameras, this takes up to a minute…';
    try {
      const r = await api('/api/dvr/probe', {method: 'POST', body: {host: $('#dh').value, port: $('#dp').value, user: $('#du').value, password: $('#dw').value}});
      $('#fstat').textContent = '';
      if (!r.channels.length) throw new Error('Connected, but no cameras sent video.');
      const defaults = ['Front Door', 'Driveway', 'Backyard', 'Back Door'];
      const existing = state.settings.cameras;
      $('#found').innerHTML = `<h2>Found ${r.channels.length} camera${r.channels.length > 1 ? 's' : ''}</h2><div class="found">${r.channels.map((c, i) => `
        <div class="card"><img src="${c.preview}"><div>
          <div class="field" style="margin:0 0 6px"><input class="inp ch-name" data-ch="${c.channel}" data-sub="${c.sub ? 1 : 0}" value="${esc(existing[i]?.name || defaults[i] || 'Camera ' + c.channel)}"></div>
          <span class="dim" style="font-size:12px">Channel ${c.channel} · ${c.resolution}</span></div></div>`).join('')}</div>
        <button class="btn pri" id="add">${icon('check')}Use these cameras</button>`;
      $('#add').onclick = async () => {
        const channels = $$('.ch-name').map(i => ({channel: +i.dataset.ch, name: i.value.trim(), sub: i.dataset.sub === '1'}));
        await api('/api/dvr/apply', {method: 'POST', body: {channels}});
        await loadSettings(); await loadStatus();
        say('Cameras added. Draw a detection zone for each one in Settings.');
        done && done();
      };
    } catch (err) { $('#fstat').textContent = ''; $('#ferr').textContent = err.message; }
    $('#find').disabled = false;
  };
}

// ---------- live pictures ----------
// Live view fetches one JPEG at a time and asks for the next as soon as it arrives. No connection
// stays open, so feeds can't jam the browser's connection limit, and a dropped picture just retries.
// It pauses while the page is hidden (phone locked, other tab), which also lets the server stop the feed.
const feeds = new Set();
function livePic(img, url, onState) {
  let stop = false, obj = null, fails = 0, ctl = null, timer = null;
  const tick = async () => {
    if (stop) return;
    if (document.hidden) { timer = setTimeout(tick, 1000); return; }
    const t0 = Date.now();
    try {
      ctl = new AbortController();
      const r = await fetch(url + (url.includes('?') ? '&' : '?') + 't=' + t0, {signal: ctl.signal, cache: 'no-store'});
      if (r.status === 401) { stop = true; return; }
      if (!r.ok) throw new Error(r.status);
      const b = await r.blob();
      if (stop) return;
      const u = URL.createObjectURL(b);
      img.src = u; if (obj) URL.revokeObjectURL(obj); obj = u;
      if (fails) onState && onState(true);
      fails = 0;
    } catch (e) {
      if (stop) return;
      fails++; if (fails === 2) onState && onState(false);
    }
    timer = setTimeout(tick, fails ? Math.min(5000, 1000 * fails) : Math.max(50, 150 - (Date.now() - t0)));
  };
  const h = {stop() { stop = true; clearTimeout(timer); ctl && ctl.abort(); if (obj) URL.revokeObjectURL(obj); feeds.delete(h); }};
  feeds.add(h); tick();
  return h;
}

// ---------- live ----------
function renderLive(el, r) {
  const cams = state.settings.cameras.filter(c => c.enabled);
  el.innerHTML = `<div class="live-head"><h1>Live</h1>
    <div class="seg" id="cols">${[1, 2, 3].map(n => `<button data-n="${n}" class="${state.cols === n ? 'on' : ''}" title="${n} per row">${n}</button>`).join('')}</div></div>
    <div class="grid" id="grid" style="--cols:${state.cols}">${cams.map(c => `
      <div class="tile" data-id="${c.id}"><img class="v" alt="">
        <div class="tags"></div><div class="ov"><span class="dot"></span><span class="nm">${esc(c.name)}</span><span class="info muted" style="font-size:12px"></span></div></div>`).join('')}</div>
    ${cams.length ? '' : `<div class="empty">${icon('camera')}<div>All cameras are turned off. Turn them on in Settings.</div></div>`}`;
  $$('#cols button').forEach(b => b.onclick = () => { localStorage.cols = state.cols = +b.dataset.n; renderLive(el, r); });
  $$('.tile').forEach(t => t.onclick = () => location.hash = `#/live/${t.dataset.id}`);
  const paint = () => {
    for (const c of state.status.cameras) {
      const t = $(`.tile[data-id="${c.id}"]`); if (!t) continue;
      t.classList.toggle('event', !!c.event);
      $('.dot', t).style.background = c.connected ? 'var(--ok)' : 'var(--bad)';
      const seen = {}; c.seeing.forEach(s => seen[s.label] = (seen[s.label] || 0) + 1);
      $('.tags', t).innerHTML = (c.event ? `<span class="pill red">${iconOf(mainLabel(c.event_labels)).replace(/lbl-\w+/, '')}${esc(summary(c.event_labels))}</span>` : '') +
        (c.recording ? '<span class="pill rec"><span class="dot"></span>REC</span>' : '');
      $('.info', t).textContent = c.connected ? '' : 'Offline';
      let off = $('.offline', t);
      if (!c.connected && !off) { t.insertAdjacentHTML('beforeend', `<div class="offline">${icon('wifi')}<span>Connecting…</span></div>`); }
      if (c.connected && off) off.remove();
    }
  };
  paint();
  document.addEventListener('cw-status', paint); onLeave(() => document.removeEventListener('cw-status', paint));
  let tileFeeds = [];
  const startTiles = () => { tileFeeds = $$('.tile').map(t => livePic($('img.v', t), `/cam/${t.dataset.id}/live.jpg`)); };
  const stopTiles = () => { tileFeeds.forEach(f => f.stop()); tileFeeds = []; };
  startTiles();
  state._tiles = {start: startTiles, stop: stopTiles};
  onLeave(() => { stopTiles(); state._tiles = null; });
  if (r.arg) openSingle(r.arg);
}

function openSingle(id) {
  const cams = state.settings.cameras.filter(c => c.enabled);
  let idx = Math.max(0, cams.findIndex(c => c.id === id));
  const ov = document.createElement('div'); ov.className = 'single'; document.body.appendChild(ov);
  state._tiles && state._tiles.stop();  // grid feeds pause while full screen is open
  let feed = null, boxTimer = null;
  const draw = () => {
    const c = cams[idx];
    feed && feed.stop(); clearInterval(boxTimer);
    ov.innerHTML = `<div class="bar"><button class="btn icon ghost" id="sx">${icon('x')}</button><div class="t">${esc(c.name)}</div>
        <button class="btn sm ghost ${state.showBoxes ? 'on' : ''}" id="sb" title="Show what the detector sees">${icon('box')}<span>Detections</span></button></div>
      <div class="stage"><div class="pic"><img alt=""><svg class="boxes" viewBox="0 0 1 1" preserveAspectRatio="none"></svg></div></div>
      ${cams.length > 1 ? `<div class="navarrow l ghost" id="sl">${icon('left')}</div><div class="navarrow r ghost" id="sr">${icon('right')}</div>` : ''}
      <div class="foot"><a class="btn ghost" id="ssnap" download="${esc(c.name)}.jpg">${icon('camera')}Snapshot</a>
        <button class="btn ghost" id="spb">${icon('playback')}Playback</button>
        <button class="btn ghost" id="sev">${icon('events')}Events</button></div>`;
    const img = $('.pic img', ov);
    feed = livePic(img, `/cam/${c.id}/live.jpg?hd=1`);
    $('#ssnap', ov).onclick = () => { $('#ssnap', ov).href = img.src; };
    const boxes = async () => {
      const svg = $('svg.boxes', ov); if (!svg) return;
      if (!state.showBoxes) { svg.innerHTML = ''; return; }
      try {
        const d = await api(`/api/cameras/${c.id}/detections`);
        svg.innerHTML = d.boxes.map(b => `<rect x="${b.box[0]}" y="${b.box[1]}" width="${b.box[2] - b.box[0]}" height="${b.box[3] - b.box[1]}" class="${b.in_zone ? 'in' : 'out'}"/>`).join('');
      } catch (_) {}
    };
    boxes(); boxTimer = setInterval(boxes, 1000);
    $('#sx', ov).onclick = close;
    $('#sb', ov).onclick = () => { state.showBoxes = !state.showBoxes; localStorage.showBoxes = state.showBoxes ? '1' : '0'; draw(); };
    if ($('#sl', ov)) { $('#sl', ov).onclick = () => go(-1); $('#sr', ov).onclick = () => go(1); }
    $('#spb', ov).onclick = () => { close(); location.hash = `#/playback/${c.id}?t=${Math.floor(Date.now() / 1000 - 30)}`; };
    $('#sev', ov).onclick = () => { close(); state.evFilter.camera = c.id; location.hash = '#/events'; };
  };
  const go = d => { idx = (idx + d + cams.length) % cams.length; history.replaceState(null, '', `#/live/${cams[idx].id}`); draw(); };
  const key = e => { if (e.key === 'Escape') close(); if (e.key === 'ArrowLeft') go(-1); if (e.key === 'ArrowRight') go(1); };
  let sx = null;
  ov.addEventListener('touchstart', e => sx = e.touches[0].clientX, {passive: true});
  ov.addEventListener('touchend', e => { if (sx !== null) { const dx = e.changedTouches[0].clientX - sx; if (Math.abs(dx) > 60) go(dx < 0 ? 1 : -1); } sx = null; });
  function close() { if (!ov.isConnected) return; feed && feed.stop(); clearInterval(boxTimer); ov.remove(); state._tiles && state._tiles.start(); document.removeEventListener('keydown', key); if (location.hash.startsWith('#/live/')) history.replaceState(null, '', '#/live'); }
  document.addEventListener('keydown', key);
  onLeave(close);
  draw();
}

// ---------- events ----------
function evCard(e) {
  const dur = e.end ? fmtDur(e.end - e.start) : 'Live';
  return `<div class="ev ${e.reviewed ? 'seen' : ''}" data-id="${esc(e.id)}">
    <div class="th"><img loading="lazy" src="/media/${e.snapshot}" alt="">${e.reviewed ? '' : '<span class="new"></span>'}<span class="dur">${dur}</span></div>
    <div class="meta"><div class="a">${iconOf(mainLabel(e.labels))}<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">${esc(summary(e.labels))}</span></div>
    <div class="b"><span>${esc(camName(e.camera))} · ${fmtTime(e.start)}</span>${e.note ? `<span class="note ${e.note}">${e.note === 'false' ? 'False alert' : 'Real'}</span>` : ''}</div></div></div>`;
}

function renderEvents(el, r) {
  if (r.arg) { renderEventsList(el); return openViewer(r.arg); }
  renderEventsList(el);
}

function renderEventsList(el) {
  const f = state.evFilter;
  const cams = state.settings.cameras;
  el.innerHTML = `<div class="live-head"><h1>Events</h1><button class="btn sm" id="allrev">${icon('check')}Mark all seen</button></div>
    <div class="ev-filters">
      <div class="chips" id="fc"><button class="chip ${!f.camera ? 'on' : ''}" data-v="">All cameras</button>${cams.map(c => `<button class="chip ${f.camera === c.id ? 'on' : ''}" data-v="${c.id}">${esc(c.name)}</button>`).join('')}</div>
      <div class="chips" id="ft"><button class="chip ${!f.type ? 'on' : ''}" data-v="">Everything</button>${TYPES.map(t => `<button class="chip ${f.type === t.key ? 'on' : ''}" data-v="${t.key}">${t.label}</button>`).join('')}
        <button class="chip ${f.unreviewed ? 'on' : ''}" id="fu">Not seen yet</button>
        <button class="chip ${f.note === 'real' ? 'on' : ''}" id="fr">Marked real</button></div>
    </div><div id="evlist"></div><div id="more" style="padding:20px;text-align:center"></div>`;
  $$('#fc .chip').forEach(b => b.onclick = () => { f.camera = b.dataset.v; renderEventsList(el); });
  $$('#ft .chip[data-v]').forEach(b => b.onclick = () => { f.type = b.dataset.v; renderEventsList(el); });
  $('#fu').onclick = () => { f.unreviewed = !f.unreviewed; renderEventsList(el); };
  $('#fr').onclick = () => { f.note = f.note === 'real' ? '' : 'real'; renderEventsList(el); };
  $('#allrev').onclick = async () => { await api('/api/events-reviewed', {method: 'POST', body: {camera: f.camera || null}}); await loadStatus(); renderEventsList(el); };

  let items = [], done = false, loading = false;
  const list = $('#evlist');
  async function more() {
    if (done || loading) return; loading = true;
    $('#more').innerHTML = '<span class="spin"></span>';
    const before = items.length ? items[items.length - 1].start : '';
    const q = new URLSearchParams({limit: 60});
    if (f.camera) q.set('camera', f.camera);
    if (f.unreviewed) q.set('unreviewed', 'true');
    if (f.note) q.set('note', f.note);
    if (before) q.set('before', before);
    let rows = await api('/api/events?' + q);
    if (rows.length < 60) done = true;
    if (f.type) rows = rows.filter(e => Object.keys(e.labels).some(l => typeOf(l) === f.type));
    items = items.concat(rows);
    paint();
    loading = false;
    $('#more').innerHTML = done ? (items.length ? '<span class="dim">That\'s everything</span>' : '') : '';
    if (!done && rows.length === 0) more();
  }
  function paint() {
    if (!items.length) { list.innerHTML = done ? `<div class="empty">${icon('events')}<div>No events${f.camera || f.type || f.unreviewed || f.note ? ' match these filters' : ' yet'}.</div></div>` : ''; return; }
    const groups = {};
    items.forEach(e => (groups[dayKey(e.start)] = groups[dayKey(e.start)] || []).push(e));
    list.innerHTML = Object.entries(groups).map(([k, evs]) => `<h2>${dayName(k)} <span class="dim" style="text-transform:none;letter-spacing:0">· ${evs.length}</span></h2><div class="ev-grid">${evs.map(evCard).join('')}</div>`).join('');
    $$('.ev', list).forEach(c => c.onclick = () => location.hash = `#/events/${enc(c.dataset.id)}`);
  }
  const io = new IntersectionObserver(es => es[0].isIntersecting && more(), {rootMargin: '400px'});
  io.observe($('#more')); onLeave(() => io.disconnect());
  const live = ev => { if (ev.detail.type === 'event_start' && !f.unreviewed) { items = []; done = false; more(); } };
  document.addEventListener('cw-event', live); onLeave(() => document.removeEventListener('cw-event', live));
  state._evItems = () => items;
  more();
}

async function openViewer(id) {
  const m = document.createElement('div'); m.className = 'modal'; document.body.appendChild(m);
  const close = () => { const v = $('video', m); if (v) { v.pause(); v.src = ''; } m.remove(); document.removeEventListener('keydown', key); if (location.hash.startsWith('#/events/')) history.replaceState(null, '', '#/events'); };
  const key = e => { if (e.key === 'Escape') close(); if (e.key === 'ArrowRight') step(1); if (e.key === 'ArrowLeft') step(-1); };
  document.addEventListener('keydown', key);
  m.onclick = e => { if (e.target === m) close(); };
  onLeave(close);
  let e;
  try { e = await api('/api/events/' + enc(id)); } catch (err) { m.innerHTML = `<div class="viewer"><div class="empty">This event no longer exists.</div></div>`; setTimeout(close, 1500); return; }
  const step = d => {
    const items = state._evItems ? state._evItems() : [];
    const i = items.findIndex(x => x.id === e.id);
    const n = items[i + d]; if (n) { close(); location.hash = `#/events/${enc(n.id)}`; }
  };
  const onClip = ev => { if (ev.detail.type === 'event_clip' && ev.detail.event.id === e.id && m.isConnected && !e.clip) { e.clip = ev.detail.event.clip; draw(); } };
  document.addEventListener('cw-event', onClip);
  onLeave(() => document.removeEventListener('cw-event', onClip));
  if (!e.reviewed) { api('/api/events/' + enc(id), {method: 'POST', body: {reviewed: 1}}).then(() => { loadStatus(); const c = $(`.ev[data-id="${CSS.escape(id)}"]`); if (c) { c.classList.add('seen'); $('.new', c)?.remove(); } }); }
  const draw = () => {
    m.innerHTML = `<div class="viewer">
      <div class="vhead"><button class="btn icon" id="vp" title="Newer">${icon('left')}</button><div class="t"><b>${esc(camName(e.camera))}: ${esc(summary(e.labels))}</b>
        <span>${dayName(dayKey(e.start))}, ${fmtTimeS(e.start)}${e.end ? ' · ' + fmtDur(e.end - e.start) : ' · happening now'}</span></div>
        <button class="btn icon" id="vn" title="Older">${icon('right')}</button><button class="btn icon" id="vx">${icon('x')}</button></div>
      ${e.clip ? `<video src="/media/${e.clip}" poster="/media/${e.snapshot}" controls autoplay muted playsinline></video>`
        : `<div class="noclip"><img src="/media/${e.snapshot}" alt=""><span class="pill">${e.end ? (state.settings.recording.enabled ? 'Preparing the clip…' : 'No clip: 24/7 recording is off') : 'Still happening. The clip is made when it ends.'}</span></div>`}
      <div class="acts">
        <button class="btn ${e.note === 'real' ? 'ok' : ''}" id="vreal">${icon('check')}Real</button>
        <button class="btn ${e.note === 'false' ? 'danger' : ''}" id="vfalse">${icon('x')}False alert</button>
        <div class="spacer"></div>
        <button class="btn" id="vtl">${icon('playback')}<span>Full recording</span></button>
        ${e.clip ? `<a class="btn" href="/media/${e.clip}?download=1">${icon('download')}</a>` : ''}
        <button class="btn danger" id="vdel">${icon('trash')}</button></div></div>`;
    $('#vx', m).onclick = close;
    $('#vp', m).onclick = () => step(-1); $('#vn', m).onclick = () => step(1);
    const note = async n => { e.note = e.note === n ? '' : n; await api('/api/events/' + enc(e.id), {method: 'POST', body: {reviewed: 1, note: e.note}}); draw(); say(e.note === 'false' ? 'Marked as a false alert' : e.note === 'real' ? 'Marked real. Real events are kept until you delete them.' : 'Mark removed'); };
    $('#vreal', m).onclick = () => note('real');
    $('#vfalse', m).onclick = () => note('false');
    $('#vtl', m).onclick = () => { close(); location.hash = `#/playback/${e.camera}?t=${Math.floor(e.start - 5)}`; };
    $('#vdel', m).onclick = async () => { await api('/api/events/' + enc(e.id), {method: 'DELETE'}); $(`.ev[data-id="${CSS.escape(e.id)}"]`)?.remove(); close(); say('Event deleted'); };
  };
  draw();
}

// ---------- playback ----------
function renderPlayback(el, r) {
  const cams = state.settings.cameras;
  let camId = r.arg || localStorage.pbCam || cams[0]?.id;
  if (!cams.find(c => c.id === camId)) camId = cams[0]?.id;
  const t0 = +r.q.get('t') || 0;
  let day = r.q.get('day') || dayKey(t0 || Date.now() / 1000);
  let segs = [], evs = [], dayStart = 0, cur = -1, playT = t0 || null, speed = 1;
  let vStart = 0, vSpan = 86400;  // visible window on the timeline
  localStorage.pbCam = camId;

  el.innerHTML = `<div class="live-head" style="flex-wrap:wrap"><h1>Playback</h1>
      <div class="daynav"><button class="btn icon" id="dprev">${icon('left')}</button><input type="date" id="dday" value="${day}" max="${dayKey(Date.now() / 1000)}"><button class="btn icon" id="dnext">${icon('right')}</button></div></div>
    <div class="chips" id="pcam" style="margin-bottom:12px">${cams.map(c => `<button class="chip ${c.id === camId ? 'on' : ''}" data-id="${c.id}">${esc(c.name)}</button>`).join('')}</div>
    <div class="pb">
      <div class="player"><video id="pv" playsinline muted></video><span class="pill clock" id="pclock"></span><div class="gap hide" id="pgap">${icon('film')}<span id="pgapt"></span></div></div>
      <div class="controls">
        <button class="btn icon" id="pprev" title="Previous event">${icon('prev')}</button>
        <button class="btn icon" id="pb10" title="Back 10 seconds">${icon('back10')}</button>
        <button class="btn icon pri" id="pplay">${icon('play')}</button>
        <button class="btn icon" id="pf10" title="Forward 10 seconds">${icon('fwd10')}</button>
        <button class="btn icon" id="pnext" title="Next event">${icon('next')}</button>
        <div class="seg" id="pspeed">${[1, 2, 4, 8, 16].map(s => `<button data-s="${s}" class="${s === 1 ? 'on' : ''}">${s}×</button>`).join('')}</div>
        <div class="spacer"></div>
        <a class="btn sm" id="pdl" title="Download this part">${icon('download')}</a>
      </div>
      <div class="tl-wrap"><div class="row" style="justify-content:space-between;margin-bottom:6px">
          <div class="seg" id="pzoom">${[[86400, '24h'], [21600, '6h'], [3600, '1h'], [900, '15m']].map(([s, l]) => `<button data-s="${s}" class="${s === 86400 ? 'on' : ''}">${l}</button>`).join('')}</div>
          <span class="dim" style="font-size:12px" id="phint">Click the timeline to jump. Drag to move.</span></div>
        <canvas id="ptl"></canvas>
        <div class="tl-legend"><span><i style="background:rgba(79,140,255,.45)"></i>Recorded</span><span><i style="background:var(--person)"></i>Person</span><span><i style="background:var(--vehicle)"></i>Vehicle</span><span><i style="background:var(--animal)"></i>Animal</span></div></div>
      <div id="pevs"></div>
    </div>`;
  const v = $('#pv'), cv = $('#ptl'), ctx = cv.getContext('2d');

  async function load(keepT) {
    localStorage.pbCam = camId;
    const d = await api(`/api/recordings/${camId}?day=${day}`);
    segs = d.segments; evs = d.events.sort((a, b) => a.start - b.start); dayStart = d.day_start;
    const startAt = keepT && keepT >= dayStart && keepT < dayStart + 86400 ? keepT :
      (dayKey(Date.now() / 1000) === day && segs.length ? Math.max(dayStart, Date.now() / 1000 - 60) : (segs[0]?.start ?? dayStart));
    if (dayKey(Date.now() / 1000) === day) zoomTo(3600, startAt); else { vStart = dayStart; vSpan = 86400; setZoomBtn(); }
    $('#pevs').innerHTML = evs.length ? `<h2>${evs.length} event${evs.length > 1 ? 's' : ''} on this day</h2><div class="chips" style="flex-wrap:wrap">${evs.slice().reverse().map(e => `<button class="chip" data-t="${e.start}">${iconOf(mainLabel(e.labels)).replace('class="i', 'style="width:14px;height:14px;vertical-align:-2px" class="i')} ${fmtTime(e.start)}</button>`).join('')}</div>` : '';
    $$('#pevs .chip').forEach(b => b.onclick = () => { seek(+b.dataset.t - 3); zoomTo(3600, +b.dataset.t); });
    if (!segs.length) { cur = -1; v.removeAttribute('src'); v.load(); showGap(state.settings.recording.enabled ? 'No recordings for this camera on this day.' : 'Recording is turned off in Settings.'); playT = startAt; draw(); return; }
    seek(startAt);
  }
  function showGap(msg) { if (!v.isConnected) return; $('#pgap').classList.toggle('hide', !msg); $('#pgapt').textContent = msg || ''; }
  function segAt(t) { return segs.findIndex(s => t >= s.start && t < s.end + 0.5); }
  function seek(t) {
    let i = segAt(t);
    if (i < 0) {
      const n = segs.findIndex(s => s.start > t);
      if (n < 0) { playT = t; showGap(`No recording at ${fmtTimeS(t)}.`); v.pause(); draw(); return; }
      i = n; t = segs[n].start;
    }
    showGap('');
    const s = segs[i];
    playT = t;
    const off = Math.max(0, t - s.start);
    if (cur !== i || !v.src.endsWith(s.file)) {
      cur = i;
      v.src = '/media/' + s.file;
      v.addEventListener('loadedmetadata', () => { try { v.currentTime = off; } catch (_) {} v.playbackRate = speed; v.play().catch(() => {}); }, {once: true});
    } else { v.currentTime = off; v.play().catch(() => {}); }
    $('#pdl').href = '/media/' + s.file + '?download=1';
    history.replaceState(null, '', `#/playback/${camId}?day=${day}&t=${Math.floor(t)}`);
    draw();
  }
  v.addEventListener('timeupdate', () => {
    if (cur < 0 || !v.isConnected) return;
    playT = segs[cur].start + v.currentTime;
    $('#pclock').textContent = new Date(playT * 1000).toLocaleString([], {weekday: 'short', hour: 'numeric', minute: '2-digit', second: '2-digit'});
    if (playT < vStart || playT > vStart + vSpan) { vStart = Math.min(dayStart + 86400 - vSpan, Math.max(dayStart, playT - vSpan * 0.1)); }
    draw();
  });
  v.addEventListener('play', () => $('#pplay').innerHTML = icon('pause'));
  v.addEventListener('pause', () => $('#pplay').innerHTML = icon('play'));
  v.addEventListener('ended', async () => {
    if (cur < 0) return;
    if (cur + 1 < segs.length) { seek(segs[cur + 1].start); return; }
    // last segment may still be recording: refresh and continue
    const at = playT;
    const d = await api(`/api/recordings/${camId}?day=${day}`); segs = d.segments;
    if (segs[cur] && segs[cur].end > at + 2) { const i = cur; cur = -1; seek(at); }
    else if (cur + 1 < segs.length) seek(segs[cur + 1].start);
  });
  v.addEventListener('error', () => { if (cur >= 0) showGap('This browser can\'t play this recording. Turn on "Make recordings playable in any browser" in Settings → Recording.'); });

  $('#pplay').onclick = () => { if (cur < 0) { seek(playT || dayStart); return; } v.paused ? v.play() : v.pause(); };
  $('#pb10').onclick = () => seek((playT || dayStart) - 10);
  $('#pf10').onclick = () => seek((playT || dayStart) + 10);
  $('#pnext').onclick = () => { const e = evs.find(e => e.start > (playT || 0) + 4); e ? seek(e.start - 3) : say('No later events on this day'); };
  $('#pprev').onclick = () => { const e = evs.slice().reverse().find(e => e.start < (playT || 0) - 6); e ? seek(e.start - 3) : say('No earlier events on this day'); };
  $$('#pspeed button').forEach(b => b.onclick = () => { speed = +b.dataset.s; v.playbackRate = speed; $$('#pspeed button').forEach(x => x.classList.toggle('on', x === b)); });
  $$('#pzoom button').forEach(b => b.onclick = () => zoomTo(+b.dataset.s, playT || dayStart + 43200));
  $$('#pcam .chip').forEach(b => b.onclick = () => { camId = b.dataset.id; $$('#pcam .chip').forEach(x => x.classList.toggle('on', x === b)); cur = -1; load(playT); });
  const setDay = k => { day = k; $('#dday').value = k; cur = -1; load(); };
  $('#dday').onchange = () => $('#dday').value && setDay($('#dday').value);
  $('#dprev').onclick = () => setDay(dayKey(dayStart - 43200));
  $('#dnext').onclick = () => { const k = dayKey(dayStart + 86400 + 43200); if (k <= dayKey(Date.now() / 1000)) setDay(k); };

  function setZoomBtn() { $$('#pzoom button').forEach(x => x.classList.toggle('on', +x.dataset.s === vSpan)); }
  function zoomTo(span, center) { vSpan = span; vStart = Math.min(dayStart + 86400 - span, Math.max(dayStart, center - span / 2)); setZoomBtn(); draw(); }

  // timeline drawing
  let hoverX = null;
  function draw() {
    const dpr = window.devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight;
    if (cv.width !== W * dpr) { cv.width = W * dpr; cv.height = H * dpr; }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, W, H);
    const X = t => (t - vStart) / vSpan * W;
    // ticks
    const steps = [60, 300, 900, 1800, 3600, 7200, 10800];
    const step = steps.find(s => W / (vSpan / s) >= 56) || 10800;
    ctx.font = '11px system-ui'; ctx.fillStyle = '#646b7a'; ctx.strokeStyle = '#262c3a'; ctx.lineWidth = 1;
    for (let t = Math.ceil((vStart - dayStart) / step) * step + dayStart; t <= vStart + vSpan; t += step) {
      const x = Math.round(X(t)) + .5; ctx.beginPath(); ctx.moveTo(x, 18); ctx.lineTo(x, H - 4); ctx.stroke();
      ctx.fillText(new Date(t * 1000).toLocaleTimeString([], {hour: 'numeric', minute: step < 3600 ? '2-digit' : undefined}), x + 3, 12);
    }
    // recordings lane
    ctx.fillStyle = '#1e2330'; ctx.fillRect(0, 46, W, 30);
    ctx.fillStyle = 'rgba(79,140,255,.45)';
    for (const s of segs) { const a = X(s.start), b = X(s.end); if (b < 0 || a > W) continue; ctx.fillRect(a, 46, Math.max(1.5, b - a), 30); }
    // events lane
    const col = {person: '#4f8cff', vehicle: '#f59e0b', animal: '#a78bfa', bicycle: '#22c55e', other: '#94a3b8'};
    for (const e of evs) {
      const a = X(e.start), b = X(e.end || e.start + 5); if (b < 0 || a > W) continue;
      ctx.fillStyle = col[typeOf(mainLabel(e.labels))] || col.other;
      ctx.beginPath(); ctx.roundRect(a, 24, Math.max(4, b - a), 16, 3); ctx.fill();
    }
    // now marker
    const nx = X(Date.now() / 1000); if (nx > 0 && nx < W) { ctx.fillStyle = 'rgba(255,255,255,.08)'; ctx.fillRect(nx, 18, W - nx, H - 18); }
    // hover
    if (hoverX !== null) { ctx.strokeStyle = 'rgba(255,255,255,.35)'; ctx.beginPath(); ctx.moveTo(hoverX + .5, 18); ctx.lineTo(hoverX + .5, H); ctx.stroke(); }
    // playhead
    if (playT) { const x = X(playT); if (x >= 0 && x <= W) { ctx.fillStyle = '#ef4444'; ctx.fillRect(x - 1, 18, 2, H - 18); ctx.beginPath(); ctx.arc(x, 20, 4, 0, 7); ctx.fill(); } }
    if (hoverX !== null) {
      const label = fmtTimeS(vStart + hoverX / W * vSpan);
      const w = ctx.measureText(label).width + 10, x = Math.min(W - w, Math.max(0, hoverX - w / 2));
      ctx.fillStyle = '#eef0f4'; ctx.beginPath(); ctx.roundRect(x, 0, w, 16, 4); ctx.fill(); ctx.fillStyle = '#0b0d12'; ctx.fillText(label, x + 5, 12);
    }
  }
  let drag = null;
  cv.addEventListener('pointerdown', e => { drag = {x: e.clientX, vs: vStart, moved: false}; cv.setPointerCapture(e.pointerId); });
  cv.addEventListener('pointermove', e => {
    const rect = cv.getBoundingClientRect(); hoverX = e.clientX - rect.left;
    if (drag) { const dx = e.clientX - drag.x; if (Math.abs(dx) > 4) drag.moved = true;
      if (drag.moved) vStart = Math.min(dayStart + 86400 - vSpan, Math.max(dayStart, drag.vs - dx / rect.width * vSpan)); }
    draw();
  });
  cv.addEventListener('pointerup', e => { const rect = cv.getBoundingClientRect(); if (drag && !drag.moved) seek(vStart + (e.clientX - rect.left) / rect.width * vSpan); drag = null; });
  cv.addEventListener('pointerleave', () => { hoverX = null; draw(); });
  cv.addEventListener('wheel', e => {
    e.preventDefault(); const rect = cv.getBoundingClientRect(); const at = vStart + (e.clientX - rect.left) / rect.width * vSpan;
    const span = Math.min(86400, Math.max(300, vSpan * (e.deltaY > 0 ? 1.25 : 0.8)));
    vStart = Math.min(dayStart + 86400 - span, Math.max(dayStart, at - (at - vStart) * span / vSpan)); vSpan = span; setZoomBtn(); draw();
  }, {passive: false});
  const rs = () => draw(); window.addEventListener('resize', rs); onLeave(() => window.removeEventListener('resize', rs));
  const key = e => { if (e.target.tagName === 'INPUT') return; if (e.key === ' ') { e.preventDefault(); $('#pplay').click(); } if (e.key === 'ArrowLeft') seek(playT - 10); if (e.key === 'ArrowRight') seek(playT + 10); };
  document.addEventListener('keydown', key); onLeave(() => document.removeEventListener('keydown', key));
  onLeave(() => { v.pause(); v.removeAttribute('src'); v.load(); });
  const live = ev => { if (ev.detail.event?.camera === camId && day === dayKey(Date.now() / 1000)) api(`/api/recordings/${camId}?day=${day}`).then(d => { segs = d.segments; evs = d.events.sort((a, b) => a.start - b.start); draw(); }); };
  document.addEventListener('cw-event', live); onLeave(() => document.removeEventListener('cw-event', live));
  if (!camId) { el.innerHTML = `<div class="empty">${icon('camera')}<div>No cameras yet.</div></div>`; return; }
  load(t0 || null);
}

// ---------- settings ----------
const sw = (id, on) => `<label class="switch"><input type="checkbox" id="${id}" ${on ? 'checked' : ''}><span></span></label>`;
const segHtml = (id, opts, val) => `<div class="seg" id="${id}">${opts.map(([v, l]) => `<button data-v="${v}" class="${String(v) === String(val) ? 'on' : ''}">${l}</button>`).join('')}</div>`;
function segBind(root, id, fn) { $$(`#${id} button`, root).forEach(b => b.onclick = () => { $$(`#${id} button`, root).forEach(x => x.classList.toggle('on', x === b)); fn(b.dataset.v); }); }
async function saveSection(section, values, msg = 'Saved') { await api('/api/settings/' + section, {method: 'PUT', body: values}); await loadSettings(); say(msg); }

function renderSettings(el) {
  const s = state.settings, st = state.status;
  const disk = st.disk;
  const pct = Math.min(100, Math.round(disk.recordings_bytes / (s.recording.max_gb * 1024 ** 3) * 100));
  el.innerHTML = `<div class="set"><h1>Settings</h1>
    <h2>Cameras</h2><div class="sec" id="camlist">${s.cameras.map(c => {
      const cs = st.cameras.find(x => x.id === c.id) || {};
      const what = TYPES.filter(t => t.classes.some(k => c.classes.includes(k))).map(t => t.label.toLowerCase()).join(', ') || 'nothing';
      return `<div class="item click" data-id="${c.id}"><img class="thumb" loading="lazy" src="/cam/${c.id}/snapshot.jpg?w=192&t=${Date.now()}" onerror="this.style.visibility='hidden'">
        <div class="txt"><b>${esc(c.name)}</b><span><span class="dot" style="background:${!c.enabled ? 'var(--dim)' : cs.connected ? 'var(--ok)' : 'var(--bad)'}"></span>
        ${!c.enabled ? 'Off' : cs.connected ? `Watching for ${what}${c.zone.length ? ' in a zone' : ''}` : 'Not connected'}${c.enabled && !c.alerts ? ' · alerts off' : ''}</span></div>${icon('right', 'dim')}</div>`;
    }).join('')}
      <div class="item click" id="adddvr"><div class="txt"><b style="color:var(--acc)">${icon('plus')} Find cameras on the DVR</b><span>Change the DVR address or password, or add cameras</span></div></div></div>

    <h2>Alerts</h2><div class="sec">
      <div class="item"><div class="txt"><b>Alerts</b><span>Pause alerts when you're home and busy outside. Recording continues.</span></div>${sw('s-armed', st.armed)}</div>
      <div class="item"><div class="txt"><b>Notifications on this device</b><span id="pushtxt">Checking…</span></div><button class="btn sm" id="pushbtn">Turn on</button></div>
      <div class="item"><div class="txt"><b>Sound while camwatch is open</b><span>Plays a chime in this browser tab when someone is detected</span></div>${sw('s-sound', s.alerts.sound)}</div>
      <div class="item"><div class="txt"><b>Wait between alerts</b><span>Per camera, so one visitor doesn't send ten alerts</span></div>
        <select class="inp" id="s-quiet" style="width:auto">${[[30, '30 sec'], [60, '1 min'], [120, '2 min'], [300, '5 min'], [600, '10 min']].map(([v, l]) => `<option value="${v}" ${+s.alerts.quiet_s === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <details class="item" style="display:block"><summary class="muted" style="cursor:pointer">Also send to the ntfy app (optional)</summary>
        <div class="row" style="margin-top:10px"><input class="inp" id="s-ntfy" placeholder="https://ntfy.sh/your-secret-topic" value="${esc(s.alerts.ntfy_url)}" style="flex:1"><button class="btn sm" id="s-ntfy-save">Save</button></div></details>
    </div>

    <h2>Recording</h2><div class="sec">
      <div class="item"><div class="txt"><b>Record 24/7</b><span>Keeps continuous video for the Playback page. Your DVR keeps its own recordings too.</span></div>${sw('s-rec', s.recording.enabled)}</div>
      <div class="item"><div class="txt"><b>Keep recordings for</b><span>Older video is deleted automatically</span></div>
        <select class="inp" id="s-keep" style="width:auto">${[3, 7, 14, 30, 60, 90].map(d => `<option value="${d}" ${+s.recording.keep_days === d ? 'selected' : ''}>${d} days</option>`).join('')}</select></div>
      <div class="item"><div class="txt"><b>Maximum space</b><span>${fmtBytes(disk.recordings_bytes)} of ${s.recording.max_gb} GB used · ${fmtBytes(disk.disk_free)} free on disk. Oldest video is deleted first.</span>
        <div class="bar-meter" style="margin-top:8px"><i style="width:${pct}%"></i></div></div>
        <div class="row" style="flex-wrap:nowrap"><input class="inp" id="s-maxgb" value="${s.recording.max_gb}" style="width:80px" inputmode="numeric"><span class="muted">GB</span></div></div>
      <div class="item"><div class="txt"><b>Keep events for</b><span>Events you mark as real are kept until you delete them</span></div>
        <select class="inp" id="s-evkeep" style="width:auto">${[7, 14, 30, 60, 90, 365].map(d => `<option value="${d}" ${+s.events_keep_days === d ? 'selected' : ''}>${d} days</option>`).join('')}</select></div>
      <div class="item"><div class="txt"><b>Make recordings playable in any browser</b><span>Only needed if playback shows an error. Uses much more CPU.</span></div>${sw('s-trans', s.recording.transcode)}</div>
    </div>

    <h2>Detection</h2><div class="sec">
      <div class="item"><div class="txt"><b>Checks per second</b><span>How often each camera is checked for people and vehicles. 1 is plenty for a driveway. Each check takes the newest keyframe from the DVR.</span></div>
        ${segHtml('s-fps', [[0.5, '½'], [1, '1'], [2, '2']], s.detect.analyze_fps)}</div>
      <div class="item"><div class="txt"><b>Detector</b><span>Accurate spots small or distant people better and uses about 2.5× the CPU. Takes effect after a restart.</span></div>
        ${segHtml('s-model', [['fast', 'Fast'], ['accurate', 'Accurate']], s.detect.model)}</div>
      <div class="item"><div class="txt"><b>Status</b><span>camwatch is using ${st.cpu ?? '…'}% CPU (100% is one core).</span><span>${st.cameras.map(c => `${esc(c.name)}: ${c.connected ? `${c.fps} pictures/s from the DVR${c.keyframes_only ? ' (keyframes)' : ''}, ${c.detect_ms} ms per check` : 'offline'}${c.rec_error ? ' · recording error' : ''}`).join('<br>')}</span></div></div>
    </div>

    <h2>Account</h2><div class="sec">
      <details class="item" style="display:block"><summary style="cursor:pointer;font-weight:600">Change password</summary>
        <div style="margin-top:12px;max-width:340px"><div class="field"><input class="inp" type="password" id="pw-old" placeholder="Current password"></div>
        <div class="field"><input class="inp" type="password" id="pw-new" placeholder="New password"></div>
        <button class="btn pri sm" id="pw-save">Change password</button><div class="err" id="pw-err"></div></div></details>
      <div class="item click" id="logout"><div class="txt"><b style="color:#fca5a5">Log out of this browser</b></div></div>
    </div><p class="dim" style="text-align:center;font-size:12px;margin:24px 0">camwatch</p></div>`;

  $$('#camlist .item[data-id]').forEach(i => i.onclick = () => cameraSheet(i.dataset.id, () => renderSettings(el)));
  $('#adddvr').onclick = () => {
    const sh = sheet('Find cameras', p => dvrForm(p, () => { sh.close(); renderSettings(el); }));
  };
  $('#s-armed').onchange = async e => { const r = await api('/api/arm', {method: 'POST', body: {armed: e.target.checked}}); state.status.armed = r.armed; updateChrome(); };
  $('#s-sound').onchange = e => { saveSection('alerts', {sound: e.target.checked}); if (e.target.checked) chime(); };
  $('#s-quiet').onchange = e => saveSection('alerts', {quiet_s: +e.target.value});
  $('#s-ntfy-save').onclick = () => saveSection('alerts', {ntfy_url: $('#s-ntfy').value.trim()});
  $('#s-rec').onchange = e => saveSection('recording', {enabled: e.target.checked}, e.target.checked ? 'Recording on' : 'Recording off');
  $('#s-keep').onchange = e => saveSection('recording', {keep_days: +e.target.value});
  $('#s-maxgb').onchange = e => saveSection('recording', {max_gb: Math.max(1, +e.target.value || 200)});
  $('#s-evkeep').onchange = e => saveSection('events_keep_days', {value: +e.target.value});
  $('#s-trans').onchange = e => saveSection('recording', {transcode: e.target.checked});
  segBind(el, 's-fps', v => saveSection('detect', {analyze_fps: +v}));
  segBind(el, 's-model', v => saveSection('detect', {model: v}, 'Saved. Restart camwatch to switch detector.'));
  $('#pw-save').onclick = async () => {
    try { await api('/api/auth/change', {method: 'POST', body: {old: $('#pw-old').value, new: $('#pw-new').value}}); say('Password changed. Other devices need to log in again.'); $('#pw-old').value = $('#pw-new').value = ''; $('#pw-err').textContent = ''; }
    catch (err) { $('#pw-err').textContent = err.message; }
  };
  $('#logout').onclick = async () => { await api('/api/auth/logout', {method: 'POST'}); state.authed = false; state.settings = state.status = null; if (sse) { sse.close(); sse = null; clearInterval(statusTimer); } route(); };
  pushUI();
}

async function pushUI() {
  const txt = $('#pushtxt'), btn = $('#pushbtn');
  if (!txt) return;
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !window.isSecureContext) {
    txt.innerHTML = window.isSecureContext ? 'This browser doesn\'t support notifications. On iPhone, first add camwatch to the Home Screen (Share → Add to Home Screen) and open it from there.'
      : 'Needs a secure (https) address. See "Phone notifications" in the README for the 5-minute Tailscale setup.';
    btn.classList.add('hide'); return;
  }
  const reg = await navigator.serviceWorker.register('/sw.js');
  let sub = await reg.pushManager.getSubscription();
  const paint = () => {
    if (Notification.permission === 'denied') { txt.textContent = 'Blocked in this browser\'s site settings. Allow notifications for this site, then reload.'; btn.classList.add('hide'); return; }
    txt.textContent = sub ? 'On. This device gets an alert with a snapshot, even when camwatch is closed.' : 'Get alerts on this phone or computer, even when camwatch is closed';
    btn.textContent = sub ? 'Send test' : 'Turn on';
    btn.classList.toggle('pri', !sub);
  };
  btn.onclick = async () => {
    if (sub) { const r = await api('/api/push/test', {method: 'POST'}); say(r.sent ? `Test sent to ${r.sent} device${r.sent > 1 ? 's' : ''}` : 'No devices to send to'); return; }
    try {
      const perm = await Notification.requestPermission();
      if (perm !== 'granted') { paint(); return; }
      const {key} = await api('/api/push/key');
      const raw = atob(key.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - key.length % 4) % 4));
      sub = await reg.pushManager.subscribe({userVisibleOnly: true, applicationServerKey: Uint8Array.from(raw, c => c.charCodeAt(0))});
      await api('/api/push/subscribe', {method: 'POST', body: {subscription: sub.toJSON()}});
      say('Notifications are on for this device');
    } catch (err) { say('Could not turn on notifications: ' + err.message); }
    paint();
  };
  paint();
}

function sheet(title, fill) {
  const s = document.createElement('div'); s.className = 'sheet';
  s.innerHTML = `<div class="panel"><div class="ph"><button class="btn icon" id="shx">${icon('x')}</button><h1>${esc(title)}</h1><div id="sha"></div></div><div id="shb"></div></div>`;
  document.body.appendChild(s);
  const close = () => { s.remove(); document.removeEventListener('keydown', key); };
  const key = e => e.key === 'Escape' && close();
  document.addEventListener('keydown', key);
  s.onclick = e => { if (e.target === s) close(); };
  $('#shx', s).onclick = close;
  onLeave(close);
  fill($('#shb', s), $('#sha', s));
  return {close, el: s};
}

function cameraSheet(id, onDone) {
  const c = JSON.parse(JSON.stringify(state.settings.cameras.find(x => x.id === id)));
  const sens = {low: 'Only clear, close-up people and vehicles. Fewest false alerts.', medium: 'Recommended for most cameras.', high: 'Also small or distant people, and in poor light. More false alerts.'};
  const sh = sheet(c.name, (b, actions) => {
    actions.innerHTML = `<button class="btn pri" id="csave">Save</button>`;
    b.innerHTML = `
      <div class="field"><label>Name</label><input class="inp" id="cname" value="${esc(c.name)}"></div>
      <div class="sec" style="margin-bottom:16px">
        <div class="item"><div class="txt"><b>Camera on</b><span>Off stops live view, detection and recording</span></div>${sw('cen', c.enabled)}</div>
        <div class="item"><div class="txt"><b>Send alerts</b><span>Events are still saved when this is off</span></div>${sw('cal', c.alerts)}</div>
        <div class="item"><div class="txt"><b>Record 24/7</b></div>${sw('crec', c.record)}</div></div>
      <div class="field"><label>Alert me about</label><div class="checks">${TYPES.map(t => `<label><input type="checkbox" value="${t.key}" ${t.classes.some(k => c.classes.includes(k)) ? 'checked' : ''}>${icon(t.icon)}${t.label}</label>`).join('')}</div></div>
      <div class="field"><label>Sensitivity</label>${segHtml('csens', [['low', 'Low'], ['medium', 'Medium'], ['high', 'High']], c.sensitivity)}<span class="dim" id="csensd" style="font-size:13px">${sens[c.sensitivity]}</span></div>
      <div class="field"><label>Detection zone</label>
        <span class="dim" style="font-size:13px;margin-bottom:4px">Tap around the area to watch, such as the driveway and gate. Leave out the street and next door. Someone counts when their feet or middle are inside. Drag the dots to adjust.</span>
        <div class="zone-wrap"><canvas id="zc"></canvas></div>
        <div class="row" style="margin-top:8px"><button class="btn sm" id="zundo">Undo</button><button class="btn sm" id="zclear">Clear (watch whole picture)</button><span class="dim" id="zinfo" style="font-size:13px"></span></div></div>
      <details style="margin:18px 0"><summary class="muted" style="cursor:pointer">Advanced</summary>
        <div class="field" style="margin-top:10px"><label>Stream address (RTSP)</label><input class="inp" id="curl" value="${esc(c.url)}"></div></details>
      <button class="btn danger" id="cdel">${icon('trash')}Remove camera</button>`;
    segBind(b, 'csens', v => { c.sensitivity = v; $('#csensd', b).textContent = sens[v]; });
    zoneEditor($('#zc', b), c, b);
    $('#csave', actions).onclick = async () => {
      const keys = $$('.checks input:checked', b).map(i => i.value);
      const classes = TYPES.filter(t => keys.includes(t.key)).flatMap(t => t.classes);
      if (!classes.length) { say('Pick at least one thing to alert about'); return; }
      await api('/api/cameras/' + id, {method: 'PUT', body: {name: $('#cname', b).value.trim() || c.name, enabled: $('#cen', b).checked, alerts: $('#cal', b).checked,
        record: $('#crec', b).checked, classes, sensitivity: c.sensitivity, zone: c.zone, url: $('#curl', b).value.trim()}});
      await loadSettings(); await loadStatus(); say('Camera saved'); sh.close(); onDone && onDone();
    };
    $('#cdel', b).onclick = async () => {
      if ($('#cdel', b).dataset.sure !== '1') { $('#cdel', b).dataset.sure = '1'; $('#cdel', b).innerHTML = icon('trash') + 'Tap again to remove'; return; }
      await api('/api/cameras/' + id, {method: 'DELETE'}); await loadSettings(); await loadStatus(); sh.close(); onDone && onDone();
    };
  });
}

function zoneEditor(cv, cam, root) {
  const ctx = cv.getContext('2d'); const img = new Image();
  let pts = cam.zone.map(p => [...p]), dragI = -1, moved = false;
  const sync = () => { cam.zone = pts.length >= 3 ? pts : []; $('#zinfo', root).textContent = pts.length === 0 ? 'Watching the whole picture' : pts.length < 3 ? `Add ${3 - pts.length} more point${pts.length === 2 ? '' : 's'}` : `${pts.length} points`; };
  function draw() {
    if (!img.width) return;
    const W = cv.width, H = cv.height; ctx.drawImage(img, 0, 0, W, H);
    if (pts.length) {
      ctx.save(); ctx.fillStyle = 'rgba(0,0,0,.45)'; ctx.beginPath(); ctx.rect(0, 0, W, H);
      if (pts.length >= 3) { pts.forEach(([x, y], i) => i ? ctx.lineTo(x * W, y * H) : ctx.moveTo(x * W, y * H)); ctx.closePath(); }
      ctx.fill('evenodd'); ctx.restore();
      ctx.beginPath(); pts.forEach(([x, y], i) => i ? ctx.lineTo(x * W, y * H) : ctx.moveTo(x * W, y * H)); if (pts.length >= 3) ctx.closePath();
      ctx.strokeStyle = '#fbbf24'; ctx.lineWidth = Math.max(2, W / 400); ctx.stroke();
      const r = Math.max(6, W / 110);
      pts.forEach(([x, y]) => { ctx.beginPath(); ctx.arc(x * W, y * H, r, 0, 7); ctx.fillStyle = '#fbbf24'; ctx.fill(); ctx.strokeStyle = '#000'; ctx.lineWidth = 2; ctx.stroke(); });
    }
  }
  img.onload = () => { cv.width = img.width; cv.height = img.height; draw(); };
  img.onerror = () => { cv.width = 1280; cv.height = 720; ctx.fillStyle = '#111'; ctx.fillRect(0, 0, 1280, 720); ctx.fillStyle = '#888'; ctx.font = '32px system-ui'; ctx.fillText('No picture from this camera yet', 380, 360); };
  img.src = `/cam/${cam.id}/snapshot.jpg?t=${Date.now()}`;
  const pos = e => { const r = cv.getBoundingClientRect(); return [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; };
  cv.addEventListener('pointerdown', e => {
    const [x, y] = pos(e); const r = cv.getBoundingClientRect(); const tol = 18 / r.width;
    dragI = pts.findIndex(([px, py]) => Math.hypot(px - x, (py - y) * r.height / r.width) < tol); moved = false;
    cv.setPointerCapture(e.pointerId);
  });
  cv.addEventListener('pointermove', e => { if (dragI >= 0) { pts[dragI] = pos(e).map(v => +v.toFixed(4)); moved = true; draw(); } });
  cv.addEventListener('pointerup', e => { if (dragI < 0 || !moved) { if (dragI < 0) pts.push(pos(e).map(v => +v.toFixed(4))); } dragI = -1; sync(); draw(); });
  $('#zundo', root).onclick = () => { pts.pop(); sync(); draw(); };
  $('#zclear', root).onclick = () => { pts = []; sync(); draw(); };
  sync();
}

// ---------- start ----------
if ('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/sw.js').catch(() => {});
route();
