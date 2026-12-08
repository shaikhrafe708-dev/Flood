(() => {
'use strict';

/* ---------- config & helpers ---------- */
const API = location.protocol.startsWith('http') ? '' : 'http://127.0.0.1:8000';
const WSBASE = (API || location.origin).replace(/^http/, 'ws');
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;
const SEV = {
  low: ['Low', '#7fd1a0'], moderate: ['Moderate', '#f2c14e'],
  high: ['High', '#f08a3c'], severe: ['Severe', '#e5484d'],
};
const sevOf = pct => pct < 2 ? 'low' : pct < 5 ? 'moderate' : pct < 10 ? 'high' : 'severe';
const fmt = (v, d = 0) => Number(v).toLocaleString('en-IN', { minimumFractionDigits: d, maximumFractionDigits: d });
const MODE_HINT = {
  auto: 'Uses real satellite files if you have them, otherwise a synthetic demo scene.',
  demo: 'Synthetic flood scene. Works offline with no downloads.',
  real: 'Downloads Sentinel-1 from Google Earth Engine if the files are missing.',
};

const state = {
  regions: [], region: null, result: null, points: [],
  mode: 'auto', view: 'flood', base: 'dark', frame: 0,
  playing: false, running: false, split: 0.5, opacity: 0.85, showZones: false,
};
let layers = {}, bboxRect = null, timer = null;

function toast(msg, kind = 'info') {
  const t = document.createElement('div');
  t.className = 'toast ' + kind; t.textContent = msg;
  $('#toasts').append(t);
  setTimeout(() => t.classList.add('out'), 4200);
  setTimeout(() => t.remove(), 4800);
}

async function getJSON(url, opts) {
  const r = await fetch(API + url, opts);
  if (!r.ok) {
    let detail = r.statusText;
    try { detail = (await r.json()).detail || detail; } catch (_) {}
    const e = new Error(detail); e.status = r.status; throw e;
  }
  return r.json();
}

/* animated numbers */
const nums = new WeakMap();
function setNum(el, v, dec = 0) {
  const prev = nums.get(el);
  if (prev && prev.raf) cancelAnimationFrame(prev.raf);
  const from = prev ? prev.v : 0;
  if (reduceMotion || from === v) { el.textContent = fmt(v, dec); nums.set(el, { v }); return; }
  const t0 = performance.now(), dur = 450;
  const step = now => {
    const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 3);
    const cur = from + (v - from) * e;
    el.textContent = fmt(cur, dec);
    nums.set(el, k < 1 ? { v: cur, raf: requestAnimationFrame(step) } : { v });
  };
  nums.set(el, { v: from, raf: requestAnimationFrame(step) });
}

/* ---------- map ---------- */
const map = L.map('map', { zoomControl: false, zoomSnap: 0.25, minZoom: 4 }).setView([22.6, 80.2], 5);
L.control.zoom({ position: 'topleft' }).addTo(map);
const TRANSPARENT = 'data:image/gif;base64,R0lGODlhAQABAAAAACH5BAEKAAEALAAAAAABAAEAAAICTAEAOw==';
// Built-in basemap: a labelled lat/lon grid drawn locally. Sits under the online tiles and shows when they can't load.
const OfflineGrid = L.GridLayer.extend({
  createTile(coords) {
    const size = this.getTileSize(), z = coords.z, m = this._map;
    const tile = document.createElement('canvas'); tile.width = size.x; tile.height = size.y;
    const ctx = tile.getContext('2d');
    ctx.fillStyle = '#0b1620'; ctx.fillRect(0, 0, size.x, size.y);
    const step = z <= 4 ? 10 : z <= 6 ? 5 : z <= 7 ? 2 : z <= 8 ? 1 : z <= 10 ? 0.5 : z <= 11 ? 0.2 : 0.1;
    const nw = m.unproject(coords.scaleBy(size), z), se = m.unproject(coords.add([1, 1]).scaleBy(size), z);
    const ox = coords.x * size.x, oy = coords.y * size.y;
    ctx.lineWidth = 1; ctx.strokeStyle = 'rgba(143,165,180,.22)'; ctx.fillStyle = 'rgba(143,165,180,.7)'; ctx.font = '11px sans-serif';
    for (let lng = Math.ceil(nw.lng / step) * step; lng <= se.lng; lng += step) {
      const x = Math.round(m.project(L.latLng(nw.lat, lng), z).x - ox) + 0.5;
      ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, size.y); ctx.stroke();
      ctx.fillText(`${+lng.toFixed(2)}\u00b0E`, x + 4, 12);
    }
    for (let lat = Math.floor(nw.lat / step) * step; lat >= se.lat; lat -= step) {
      const y = Math.round(m.project(L.latLng(lat, nw.lng), z).y - oy) + 0.5;
      ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(size.x, y); ctx.stroke();
      ctx.fillText(`${+lat.toFixed(2)}\u00b0N`, 4, y - 4);
    }
    return tile;
  },
});
new OfflineGrid({ zIndex: 1, tileSize: 256 }).addTo(map);
const bases = {
  // OpenStreetMap needs no API key. The 'dark-tiles' CSS class turns it into a dark map.
  dark: L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    { maxZoom: 19, zIndex: 2, className: 'dark-tiles', errorTileUrl: TRANSPARENT, attribution: '&copy; OpenStreetMap contributors' }),
  sat: L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    { maxZoom: 18, zIndex: 2, errorTileUrl: TRANSPARENT, attribution: 'Tiles &copy; Esri' }),
};
bases.dark.addTo(map);
let tileErrors = 0;
Object.values(bases).forEach(l => {
  l.on('tileerror', () => { if (++tileErrors >= 3) $('#netChip').hidden = false; });
  l.on('tileload', e => { if (e.tile && e.tile.src === TRANSPARENT) return; tileErrors = 0; $('#netChip').hidden = true; });
});
addEventListener('offline', () => { $('#netChip').hidden = false; });
map.createPane('before').style.zIndex = 410;
map.createPane('after').style.zIndex = 420;
map.createPane('zones').style.zIndex = 435;
const beacons = {};

function boundsOf(r) { return [[r.bbox[1], r.bbox[0]], [r.bbox[3], r.bbox[2]]]; }
function fitRegion(r) {
  map.flyToBounds(boundsOf(r), {
    paddingTopLeft: [30, 80], paddingBottomRight: [innerWidth > 900 ? 360 : 30, 160],
    maxZoom: 11, duration: reduceMotion ? 0 : 1.1,
  });
}

function clearLayers() { Object.values(layers).forEach(l => map.removeLayer(l)); layers = {}; }

function renderLayers() {
  clearLayers();
  const r = state.result; if (!r) return;
  const b = boundsOf(r);
  const mk = (url, pane, cls, op) =>
    L.imageOverlay(url, b, { pane, className: cls, opacity: op, interactive: false }).addTo(map);
  if (state.view === 'compare') {
    layers.before = mk(r.images.before, 'before', 'sar', 1);
    layers.after = mk(r.images.after, 'after', 'sar', 1);
    layers.flood = mk(r.images.flood, 'after', 'mask flood-img', state.opacity);
  } else if (state.view === 'radar') {
    layers.after = mk(r.images.after, 'after', 'sar', 0.95);
    layers.flood = mk(r.images.flood, 'after', 'mask flood-img', state.opacity);
  } else {
    layers.perm = mk(r.images.permanent, 'after', 'mask', 0.9);
    layers.flood = mk(r.images.flood, 'after', 'mask flood-img', state.opacity);
  }
  renderZones();
  $('#divider').hidden = state.view !== 'compare';
  updateClip(); syncOverlay();
}

function renderZones() {
  const r = state.result;
  if (!r || !r.zones || !state.showZones) return;
  layers.zones = L.geoJSON(r.zones, {
    pane: 'zones',
    style: f => { const c = SEV[f.properties.severity][1]; return { color: c, weight: 1.2, fillColor: c, fillOpacity: f.properties.severity === 'low' ? 0.04 : 0.24 }; },
    onEachFeature: (f, l) => l.bindTooltip(`<span class="zone-label">${f.properties.name}</span><br>${fmt(f.properties.pct, 1)}% flooded, ${fmt(f.properties.flooded_km2)} km²`, { sticky: true }),
  }).addTo(map);
}

function updateClip() {
  const pb = map.getPane('before'), pa = map.getPane('after');
  if (state.view !== 'compare' || !state.result) { pb.style.clip = ''; pa.style.clip = ''; return; }
  const size = map.getSize(), x = state.split * size.x;
  const nw = map.containerPointToLayerPoint([0, 0]);
  const se = map.containerPointToLayerPoint(size);
  const cx = map.containerPointToLayerPoint([x, 0]).x;
  pb.style.clip = `rect(${nw.y}px,${cx}px,${se.y}px,${nw.x}px)`;
  pa.style.clip = `rect(${nw.y}px,${se.x}px,${se.y}px,${cx}px)`;
  const d = $('#divider'); d.style.left = x + 'px';
  $('.grip', d).setAttribute('aria-valuenow', Math.round(state.split * 100));
}
map.on('move zoom resize viewreset zoomend moveend', updateClip);

/* divider dragging */
(() => {
  const grip = $('.grip');
  const setSplit = clientX => {
    const r = $('#map').getBoundingClientRect();
    state.split = Math.min(0.97, Math.max(0.03, (clientX - r.left) / r.width));
    updateClip();
  };
  grip.addEventListener('pointerdown', e => {
    grip.setPointerCapture(e.pointerId);
    const move = ev => setSplit(ev.clientX);
    const up = () => { grip.removeEventListener('pointermove', move); grip.removeEventListener('pointerup', up); };
    grip.addEventListener('pointermove', move); grip.addEventListener('pointerup', up);
    map.dragging.disable(); grip.addEventListener('pointerup', () => map.dragging.enable(), { once: true });
  });
  grip.addEventListener('keydown', e => {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      state.split = Math.min(0.97, Math.max(0.03, state.split + (e.key === 'ArrowLeft' ? -0.03 : 0.03)));
      updateClip(); e.preventDefault();
    }
  });
})();

/* ---------- regions ---------- */
function renderRegionList() {
  const ul = $('#regionList'); ul.innerHTML = '';
  state.regions.forEach(r => {
    const li = document.createElement('li');
    const b = document.createElement('button');
    b.setAttribute('aria-pressed', state.region === r.id);
    b.className = r.has_result ? 'ready' : '';
    b.innerHTML = `<span class="nm">${r.name}<small>${r.has_result ? 'Analysis ready' : 'Not analyzed yet'}</small></span><span class="dot"></span>`;
    b.addEventListener('click', () => selectRegion(r.id));
    li.append(b); ul.append(li);
  });
  Object.entries(beacons).forEach(([id, m]) => {
    const el = m.getElement(); if (el) el.classList.toggle('active', id === state.region);
  });
}

function addBeacons() {
  state.regions.forEach(r => {
    const c = [(r.bbox[1] + r.bbox[3]) / 2, (r.bbox[0] + r.bbox[2]) / 2];
    const m = L.marker(c, {
      icon: L.divIcon({ className: 'beacon', html: '<span></span>', iconSize: [22, 22] }),
      keyboard: false,
    }).addTo(map);
    m.bindTooltip(r.name, { direction: 'top', offset: [0, -8] });
    m.on('click', () => selectRegion(r.id));
    beacons[r.id] = m;
  });
}

function showEmpty(title, body) {
  $('#emptyTitle').textContent = title; $('#emptyBody').textContent = body; $('#empty').hidden = false;
}

function clearResult() {
  pause(); clearLayers(); state.result = null; state.points = [];
  $('#insight').hidden = true; $('#strip').hidden = true; $('#divider').hidden = true; updateClip();
}

async function selectRegion(id, { fly = true } = {}) {
  if (state.running) return;
  state.region = id;
  const reg = state.regions.find(r => r.id === id);
  $('#analyzeBtn').disabled = false;
  $('#rail').classList.remove('open');
  if (bboxRect) map.removeLayer(bboxRect);
  bboxRect = L.rectangle(boundsOf(reg), { color: '#35e0d0', weight: 1.2, dashArray: '4 6', fill: false, interactive: false }).addTo(map);
  renderRegionList();
  try {
    const r = await getJSON(`/api/regions/${id}/result?mode=${state.mode}`);
    $('#empty').hidden = true;
    setResult(r, { autoplay: false });
    if (fly) fitRegion(reg);
  } catch (e) {
    clearResult();
    if (e.status === 404) showEmpty(reg.name, 'No analysis yet. Press Analyze region to map the flooding here.');
    else toast('Could not load the result: ' + e.message, 'error');
    if (fly) fitRegion(reg);
  }
}

/* ---------- result ---------- */
function monthRange(a) {
  if (!a) return '';
  const f = s => new Date(s + 'T00:00:00').toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
  return `${f(a[0])} to ${f(a[1])}`;
}

function setResult(r, { autoplay }) {
  pause();
  state.result = r;
  state.points = [{ label: 'Before the flood', short: 'Before', v: 0 },
    ...r.frames.map(f => ({ label: f.label, short: f.label, v: f.flooded_km2, mask: f.mask }))];
  r.frames.forEach(f => { const i = new Image(); i.src = API + f.mask; });   // preload for smooth playback
  const reg = state.regions.find(x => x.id === r.region);

  $('#iName').textContent = r.name;
  const mode = $('#iMode'); mode.textContent = r.mode === 'demo' ? 'Demo data (synthetic)' : 'Real satellite data';
  mode.className = 'chip ' + (r.mode === 'demo' ? 'warn' : 'good');
  $('#iMethod').textContent = r.method === 'unet' ? 'U-Net model' : 'Threshold method';
  $('#fArea').textContent = fmt(r.stats.region_area_km2) + ' km²';
  $('#fPeriod').textContent = r.mode === 'demo' ? 'Synthetic scene' : monthRange(reg && reg.after);
  $('#fTime').textContent = r.seconds + ' s';
  nums.delete($('#nFlood')); nums.delete($('#nPct')); nums.delete($('#nPerm'));
  setNum($('#nPerm'), r.stats.permanent_water_km2, 1);

  renderAlerts(r); renderZoneList(r); renderExposure(r);
  const rr = $('#fRainRow'); rr.hidden = r.rainfall_mm == null;
  if (r.rainfall_mm != null) $('#fRain').textContent = fmt(r.rainfall_mm) + ' mm' + (r.mode === 'demo' ? ' (synthetic)' : '');
  $('#reportBtn').href = `${API}/api/regions/${r.region}/report.pdf?mode=${r.mode}`;

  $('#empty').hidden = true; $('#insight').hidden = false; $('#strip').hidden = false;
  state.frame = autoplay ? 0 : state.points.length - 1;
  renderLayers();
  requestAnimationFrame(() => { buildHydro(); setFrame(state.frame); if (autoplay) setTimeout(play, 500); });
}

function renderAlerts(r) {
  const box = $('#alerts'); box.innerHTML = '';
  (r.alerts || []).forEach(a => {
    const d = document.createElement('div'); d.className = 'alert ' + a.level;
    const b = document.createElement('b'); b.textContent = a.title;
    const s = document.createElement('span'); s.textContent = a.detail;
    d.append(b, s); box.append(d);
  });
  box.hidden = !box.children.length;
}

function renderZoneList(r) {
  const sec = $('#zoneSec'), ul = $('#zoneList'); ul.innerHTML = '';
  const feats = r.zones ? [...r.zones.features].sort((a, b) => b.properties.pct - a.properties.pct).slice(0, 5) : [];
  sec.hidden = !feats.length;
  $('#zoneTitle').textContent = r.zone_kind === 'district' ? 'Most affected districts' : 'Most affected zones';
  feats.forEach(f => {
    const p = f.properties, li = document.createElement('li'), b = document.createElement('button');
    b.innerHTML = `<i style="background:${SEV[p.severity][1]}"></i><span></span><span class="pc">${fmt(p.pct, 1)}%</span><span class="km">${fmt(p.flooded_km2)} km²</span>`;
    b.children[1].textContent = p.name;
    b.addEventListener('click', () => {
      setZones(true);
      const bounds = L.geoJSON(f).getBounds();
      map.flyToBounds(bounds, { paddingTopLeft: [30, 80], paddingBottomRight: [innerWidth > 900 ? 360 : 30, 160], maxZoom: 12, duration: reduceMotion ? 0 : 0.9 });
    });
    li.append(b); ul.append(li);
  });
}

function renderExposure(r) {
  const ex = r.exposure, sec = $('#expoSec'); sec.hidden = !ex; if (!ex) return;
  [['#epeople', ex.people, 0], ['#ecrop', ex.cropland_km2, 1], ['#ebuilt', ex.builtup_km2, 1]].forEach(([id, v, d]) => {
    nums.delete($(id)); setNum($(id), v, d);
  });
  $('#expoNote').textContent = ex.source === 'synthetic'
    ? 'Synthetic demo estimate. Real mode uses WorldPop and ESA WorldCover.'
    : `Indicative estimate from ${ex.source}.`;
}

function setZones(on) {
  state.showZones = on; $('#zonesToggle').setAttribute('aria-pressed', on);
  if (state.result) renderLayers();
}

function syncOverlay() {
  const fl = layers.flood; if (!fl) return;
  const p = state.points[state.frame];
  if (!p || state.frame === 0) { fl.setOpacity(0); return; }
  if (fl._url !== API + p.mask) fl.setUrl(API + p.mask);
  fl.setOpacity(state.opacity);
}

function setFrame(i) {
  const n = state.points.length; if (!n) return;
  state.frame = Math.max(0, Math.min(n - 1, i));
  const p = state.points[state.frame], s = state.result.stats;
  syncOverlay();
  const pct = 100 * p.v / s.region_area_km2, sev = sevOf(pct), [label, color] = SEV[sev];
  setNum($('#nFlood'), p.v, 0); setNum($('#nPct'), pct, 1);
  $('#sevBadge span').textContent = label; $('#sevBadge i').style.background = color;
  const gf = $('#gFill'); gf.style.fill = color; gf.style.transform = `scaleY(${Math.min(pct / 15, 1)})`;
  const area = s.region_area_km2, perm = s.permanent_water_km2;
  const dry = Math.max(0, area - p.v - perm);
  const [mf, mp, md] = $$('#mix i');
  mf.style.width = (100 * p.v / area) + '%'; mp.style.width = (100 * perm / area) + '%'; md.style.width = (100 * dry / area) + '%';
  $('#lFlood').textContent = fmt(p.v) + ' km²'; $('#lPerm').textContent = fmt(perm) + ' km²'; $('#lDry').textContent = fmt(dry) + ' km²';
  $('#rLabel').textContent = p.label;
  $('#rVal').textContent = state.frame === 0 ? 'Before any flooding' : fmt(p.v) + ' km² flooded';
  const ex = $('#exportMask');
  if (state.frame === 0) { ex.setAttribute('aria-disabled', 'true'); ex.removeAttribute('href'); }
  else {
    ex.removeAttribute('aria-disabled'); ex.href = API + p.mask;
    ex.download = `flood_${state.result.region}_${p.label.replace(/\s+/g, '_')}.png`;
  }
  movePlayhead();
}

/* ---------- hydrograph / timeline ---------- */
const geo = { w: 0, h: 0, pL: 14, pR: 14, pT: 16, pB: 22, max: 1 };
const hx = i => geo.pL + (state.points.length === 1 ? 0 : i / (state.points.length - 1)) * (geo.w - geo.pL - geo.pR);
const hy = v => geo.pT + (1 - v / geo.max) * (geo.h - geo.pT - geo.pB);

function curve(pts) {
  let d = `M${pts[0][0]},${pts[0][1]}`;
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1], [x1, y1] = pts[i], xm = (x0 + x1) / 2;
    d += ` C${xm},${y0} ${xm},${y1} ${x1},${y1}`;
  }
  return d;
}

function buildHydro() {
  const svg = $('#hydro'), box = $('#hydroWrap').getBoundingClientRect();
  if (!state.points.length || box.width < 10) return;
  geo.w = box.width; geo.h = box.height;
  geo.max = Math.max(1, ...state.points.map(p => p.v)) * 1.12;
  svg.setAttribute('viewBox', `0 0 ${geo.w} ${geo.h}`);
  const pts = state.points.map((p, i) => [hx(i), hy(p.v)]);
  const base = geo.h - geo.pB;
  const line = curve(pts);
  const area = `${line} L${pts[pts.length - 1][0]},${base} L${pts[0][0]},${base} Z`;
  const every = Math.ceil(state.points.length / Math.max(2, Math.floor((geo.w - 40) / 64)));
  let ticks = '';
  state.points.forEach((p, i) => {
    ticks += `<line class="tick" x1="${hx(i)}" x2="${hx(i)}" y1="${base}" y2="${base + 4}"/>`;
    if (i % every === 0 || i === state.points.length - 1) {
      const anchor = i === 0 ? 'start' : i === state.points.length - 1 ? 'end' : 'middle';
      ticks += `<text x="${hx(i)}" y="${geo.h - 4}" text-anchor="${anchor}">${p.short}</text>`;
    }
  });
  svg.innerHTML = `
    <defs>
      <linearGradient id="hg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#35e0d0" stop-opacity=".55"/><stop offset="1" stop-color="#35e0d0" stop-opacity=".04"/></linearGradient>
      <clipPath id="playClip"><rect id="playClipRect" x="0" y="0" width="0" height="${geo.h}"/></clipPath>
    </defs>
    <line class="tick" x1="${geo.pL}" x2="${geo.w - geo.pR}" y1="${base}" y2="${base}"/>
    <path class="area-base" d="${area}"/><path class="line-base" d="${line}"/>
    <g clip-path="url(#playClip)"><path d="${area}" fill="url(#hg)"/><path class="line-play" d="${line}"/></g>
    ${ticks}
    <line class="head" id="head" x1="0" x2="0" y1="${geo.pT - 6}" y2="${base}"/>
    <circle class="dot" id="hdot" r="6" cx="0" cy="0"/>`;
  movePlayhead();
}

function movePlayhead() {
  const head = $('#head'); if (!head || !state.points.length) return;
  const x = hx(state.frame), y = hy(state.points[state.frame].v);
  head.setAttribute('x1', x); head.setAttribute('x2', x);
  const d = $('#hdot'); d.setAttribute('cx', x); d.setAttribute('cy', y);
  $('#playClipRect').setAttribute('width', x);
  const tip = $('#tip'); tip.textContent = fmt(state.points[state.frame].v) + ' km²';
  tip.style.left = Math.max(34, Math.min(geo.w - 34, x)) + 'px'; tip.classList.add('on');
}

(() => {
  const svg = $('#hydro');
  const seek = e => {
    const r = svg.getBoundingClientRect(), px = (e.clientX - r.left) * (geo.w / r.width);
    let best = 0, bd = 1e9;
    state.points.forEach((_, i) => { const d = Math.abs(hx(i) - px); if (d < bd) { bd = d; best = i; } });
    if (best !== state.frame) setFrame(best);
  };
  let drag = false;
  svg.addEventListener('pointerdown', e => { drag = true; svg.setPointerCapture(e.pointerId); pause(); seek(e); });
  svg.addEventListener('pointermove', e => { if (drag) seek(e); });
  svg.addEventListener('pointerup', () => { drag = false; });
  svg.addEventListener('keydown', e => {
    if (e.key === 'ArrowLeft') { pause(); setFrame(state.frame - 1); e.preventDefault(); }
    if (e.key === 'ArrowRight') { pause(); setFrame(state.frame + 1); e.preventDefault(); }
  });
  new ResizeObserver(() => { if (state.result) buildHydro(); }).observe($('#hydroWrap'));
})();

function play() {
  if (!state.result) return;
  if (state.frame >= state.points.length - 1) setFrame(0);
  state.playing = true; updatePlayBtn();
  clearInterval(timer);
  timer = setInterval(() => {
    if (state.frame >= state.points.length - 1) { pause(); return; }
    setFrame(state.frame + 1);
  }, 800);
}
function pause() { state.playing = false; clearInterval(timer); updatePlayBtn(); }
function updatePlayBtn() {
  $('#icPlay').toggleAttribute('hidden', state.playing); $('#icPause').toggleAttribute('hidden', !state.playing);
  $('#playBtn').setAttribute('aria-label', state.playing ? 'Pause flood timeline' : 'Play flood timeline');
}
$('#playBtn').addEventListener('click', () => state.playing ? pause() : play());
addEventListener('keydown', e => {
  if (!state.result || /^(INPUT|BUTTON|A|TEXTAREA)$/.test(document.activeElement.tagName) || e.target.closest('.grip, #hydro')) return;
  if (e.code === 'Space') { e.preventDefault(); state.playing ? pause() : play(); }
  if (e.key === 'ArrowRight') { pause(); setFrame(state.frame + 1); }
  if (e.key === 'ArrowLeft') { pause(); setFrame(state.frame - 1); }
});

/* ---------- controls ---------- */
function bindSeg(id, attr, onPick) {
  const seg = $(id);
  seg.addEventListener('click', e => {
    const b = e.target.closest('button'); if (!b) return;
    $$('button', seg).forEach(x => x.setAttribute('aria-checked', x === b));
    onPick(b.dataset[attr]);
  });
}
bindSeg('#modeSeg', 'mode', m => {
  state.mode = m; $('#modeHint').textContent = MODE_HINT[m];
  if (state.region && !state.running) selectRegion(state.region, { fly: false });
});
bindSeg('#viewSeg', 'view', v => { state.view = v; renderLayers(); });
bindSeg('#baseSeg', 'base', b => {
  map.removeLayer(bases[state.base]); state.base = b; bases[b].addTo(map);   // keep its own zIndex (above the offline grid)
});
$('#zonesToggle').addEventListener('click', () => setZones(state.showZones ? false : true));
$('#opacity').addEventListener('input', e => { state.opacity = e.target.value / 100; syncOverlay(); });
$('#modeHint').textContent = MODE_HINT.auto;
$('#railToggle').addEventListener('click', () => {
  const open = $('#rail').classList.toggle('open'); $('#railToggle').setAttribute('aria-expanded', open);
});
$('#copySummary').addEventListener('click', async () => {
  const r = state.result, p = state.points[state.frame]; if (!r) return;
  const pct = 100 * p.v / r.stats.region_area_km2;
  const text = `FloodWatch India: ${r.name}. ${fmt(p.v)} km² flooded (${fmt(pct, 1)}% of ${fmt(r.stats.region_area_km2)} km²), ` +
    `severity ${SEV[sevOf(pct)][0].toLowerCase()}. Detected with the ${r.method === 'unet' ? 'U-Net model' : 'threshold method'}.` +
    (r.exposure ? ` About ${fmt(r.exposure.people)} people live in flooded areas.` : '') +
    (r.mode === 'demo' ? ' Synthetic demo data.' : '');
  try { await navigator.clipboard.writeText(text); toast('Summary copied'); } catch (_) { toast('Could not copy. Select the text manually.', 'error'); }
});

/* ---------- analysis run (WebSocket) ---------- */
function setProgress(pct, msg) {
  $('#barFill').style.width = pct + '%';
  const ol = $('#steps');
  const last = ol.lastElementChild;
  if (last) last.classList.add('done');
  const li = document.createElement('li'); li.textContent = msg; ol.append(li);
  while (ol.children.length > 6) ol.firstElementChild.remove();
}

function finishRun() {
  state.running = false; $('#analyzeBtn').disabled = !state.region; $('#analyzeBtn').textContent = 'Analyze region';
  setTimeout(() => { if (!state.running) $('#progress').hidden = true; }, 1600);
}

function analyze() {
  if (!state.region || state.running) return;
  state.running = true; pause();
  $('#analyzeBtn').disabled = true; $('#analyzeBtn').textContent = 'Analyzing';
  $('#progress').hidden = false; $('#steps').innerHTML = ''; $('#barFill').style.width = '0%';
  $('#rail').classList.remove('open');
  let finished = false;
  const fail = msg => { if (finished) return; finished = true; toast(msg, 'error'); finishRun(); };
  let ws;
  try { ws = new WebSocket(`${WSBASE}/ws/analyze/${state.region}?mode=${state.mode}`); }
  catch (e) { fail('Could not open a connection to the backend.'); return; }
  ws.onmessage = ev => {
    const d = JSON.parse(ev.data);
    if (d.error) return fail('Analysis failed: ' + d.error);
    setProgress(d.progress, d.message);
    if (d.done) {
      finished = true; finishRun();
      $('#empty').hidden = true;
      setResult(d.result, { autoplay: true });
      toast(`Analysis finished in ${d.result.seconds} s`);
      if (d.notified && d.notified.some(n => n.ok)) setTimeout(() => toast('Alert sent to your phone'), 900);
      else if (d.notified && d.notified.some(n => !n.ok)) setTimeout(() => toast('Phone alert failed: ' + d.notified.find(n => !n.ok).error, 'error'), 900);
      loadHistory(); refreshRegions();
    }
  };
  ws.onerror = () => fail('Could not reach the backend. Check that uvicorn is running.');
  ws.onclose = () => fail('The connection closed before the analysis finished.');
}
$('#analyzeBtn').addEventListener('click', analyze);

/* ---------- chat assistant (local LLM) ---------- */
const chatUI = (() => {
  const panel = $('#chat'), log = $('#cLog'), input = $('#cInput');
  let history = [], busy = false, ctrl = null, loaded = false;
  const QUICK = ['Summarize this analysis', 'Which zones are most at risk?', 'How reliable are these results?', 'Compare all analyzed regions'];
  const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  const inline = s => s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/`(.+?)`/g, '<code>$1</code>');
  function md(text) {
    let out = '', list = false;
    for (const ln of esc(text).split('\n')) {
      const m = ln.match(/^\s*(?:[-*]|\d+\.)\s+(.*)/);
      if (m) { if (!list) { out += '<ul>'; list = true; } out += '<li>' + inline(m[1]) + '</li>'; }
      else { if (list) { out += '</ul>'; list = false; } if (ln.trim()) out += '<p>' + inline(ln) + '</p>'; }
    }
    return out + (list ? '</ul>' : '');
  }
  const scroll = () => { log.scrollTop = log.scrollHeight; };
  function bubble(cls, html) {
    const d = document.createElement('div'); d.className = 'msg ' + cls; d.innerHTML = html; log.append(d); scroll(); return d;
  }
  function hello() {
    log.innerHTML = '';
    bubble('hello', 'Ask me about the flood analysis on screen: how big it is, which zones are worst, how it grew, or how reliable the model is. I answer from the numbers in this project and run fully on your laptop.');
    const row = $('#cChips'); row.innerHTML = '';
    QUICK.forEach(q => { const b = document.createElement('button'); b.type = 'button'; b.textContent = q; b.addEventListener('click', () => send(q)); row.append(b); });
    history = [];
  }
  const status = (msg, bad) => { const s = $('#cStatus'); s.textContent = msg; s.style.color = bad ? '#ff9a9d' : ''; };

  async function loadModels(quiet) {
    const sel = $('#cModel'), keep = sel.dataset.want || sel.value;
    try {
      const q = new URLSearchParams({ provider: $('#cProvider').value, base_url: $('#cUrl').value.trim() });
      const r = await getJSON('/api/chat/models?' + q);
      sel.innerHTML = '<option value="">First available</option>' + r.models.map(m => `<option>${esc(m)}</option>`).join('');
      if (keep && r.models.includes(keep)) sel.value = keep;
      status(r.models.length ? `Connected. ${r.models.length} model(s) found.` : 'Connected, but no models are installed.', !r.models.length);
      $('#cModelLine').textContent = 'Local AI: ' + (sel.value || r.models[0] || 'no model');
      return true;
    } catch (e) { if (!quiet) status(e.message, true); $('#cModelLine').textContent = 'Local AI not connected'; return false; }
  }
  async function loadConfig() {
    const c = await getJSON('/api/chat/config');
    $('#cProvider').value = c.provider; $('#cUrl').value = c.base_url; $('#cModel').dataset.want = c.model;
    $('#cModel').innerHTML = `<option value="">First available</option>` + (c.model ? `<option selected>${esc(c.model)}</option>` : '');
    return loadModels(true);
  }
  async function save() {
    try {
      await getJSON('/api/chat/config', { method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ provider: $('#cProvider').value, base_url: $('#cUrl').value.trim(), model: $('#cModel').value }) });
      $('#cModel').dataset.want = $('#cModel').value; status('Saved.'); await loadModels(true);
    } catch (e) { status(e.message, true); }
  }
  async function detect() {
    status('Looking for a local AI program');
    try {
      const found = await getJSON('/api/chat/detect');
      if (!found.length) { status('None found. Start Ollama or LM Studio (with its local server on), then try again.', true); return; }
      const f = found[0];
      $('#cProvider').value = f.provider; $('#cUrl').value = f.base_url;
      $('#cModel').innerHTML = '<option value="">First available</option>' + f.models.map(m => `<option>${esc(m)}</option>`).join('');
      status(`Found ${f.provider === 'ollama' ? 'Ollama' : 'a local server'} at ${f.base_url}. Press Save.`);
    } catch (e) { status(e.message, true); }
  }

  async function send(text) {
    text = (text || '').trim(); if (!text || busy) return;
    $('#cChips').innerHTML = '';
    bubble('user', esc(text).replace(/\n/g, '<br>'));
    history.push({ role: 'user', content: text });
    input.value = ''; input.style.height = 'auto';
    const out = bubble('bot', '<span class="typing"><i></i><i></i><i></i></span>');
    busy = true; $('#cSend').classList.add('stop'); $('#cSend').innerHTML = '&#9632;'; $('#cSend').setAttribute('aria-label', 'Stop');
    ctrl = new AbortController();
    let acc = '';
    try {
      const res = await fetch(API + '/api/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, signal: ctrl.signal,
        body: JSON.stringify({ region: state.region, mode: state.result ? state.result.mode : state.mode, messages: history }),
      });
      if (!res.ok) {
        let d = res.statusText; try { d = (await res.json()).detail || d; } catch (_) {}
        out.className = 'msg err'; out.textContent = d; history.pop(); return;
      }
      const reader = res.body.getReader(), dec = new TextDecoder();
      for (;;) {
        const { value, done } = await reader.read(); if (done) break;
        acc += dec.decode(value, { stream: true }); out.innerHTML = md(acc) || '<span class="typing"><i></i><i></i><i></i></span>'; scroll();
      }
      if (!acc.trim()) { out.className = 'msg err'; out.textContent = 'The model returned an empty answer. Try again, or pick a different model in settings.'; history.pop(); }
      else history.push({ role: 'assistant', content: acc });
    } catch (e) {
      if (e.name === 'AbortError') { if (acc.trim()) history.push({ role: 'assistant', content: acc }); else { out.remove(); history.pop(); } }
      else { out.className = 'msg err'; out.textContent = 'Connection problem: ' + e.message; history.pop(); }
    } finally {
      busy = false; ctrl = null; const b = $('#cSend'); b.classList.remove('stop'); b.innerHTML = '&#10148;'; b.setAttribute('aria-label', 'Send');
    }
  }

  function open(on) {
    panel.hidden = !on; $('#chatToggle').setAttribute('aria-pressed', on);
    if (on && !loaded) { loaded = true; hello(); loadConfig().then(ok => { if (!ok) { $('#cSettings').hidden = false; $('#cGear').setAttribute('aria-expanded', true); status('Start your local AI program, then press Detect.', true); } }).catch(() => {}); }
    if (on) setTimeout(() => input.focus(), 50);
  }
  $('#chatToggle').addEventListener('click', () => open(panel.hidden));
  $('#cClose').addEventListener('click', () => open(false));
  $('#cNew').addEventListener('click', () => { if (ctrl) ctrl.abort(); hello(); });
  $('#cGear').addEventListener('click', () => { const s = $('#cSettings'); s.hidden = !s.hidden; $('#cGear').setAttribute('aria-expanded', !s.hidden); });
  $('#cSave').addEventListener('click', save); $('#cDetect').addEventListener('click', detect); $('#cRefresh').addEventListener('click', () => loadModels(false));
  $('#cForm').addEventListener('submit', e => { e.preventDefault(); if (busy && ctrl) ctrl.abort(); else send(input.value); });
  input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (!busy) send(input.value); } });
  input.addEventListener('input', () => { input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 110) + 'px'; });
  return { open };
})();

/* ---------- phone alerts ---------- */
const notifyUI = (() => {
  let timer = null;
  const status = (msg, kind = '') => { const s = $('#nStatus'); s.textContent = msg; s.className = 'hint ' + kind; };
  const body = () => ({
    enabled: $('#nEnabled').checked, ntfy_topic: $('#nTopic').value.trim(),
    min_severity: $('#nSev [aria-checked="true"]').dataset.sev,
    telegram_chat: $('#nTgChat').value.trim(),
    ...($('#nTgToken').value ? { telegram_token: $('#nTgToken').value.trim() } : {}),
  });
  async function save() {
    try {
      const c = await getJSON('/api/notify', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body()) });
      $('#nTgToken').value = ''; if (c.has_telegram_token) $('#nTgToken').placeholder = 'Token saved';
      status(c.enabled ? 'Alerts are on. Saved.' : 'Alerts are off.', c.enabled ? 'ok' : '');
    } catch (e) { status(e.message, 'bad'); }
  }
  const later = () => { clearTimeout(timer); timer = setTimeout(save, 500); };
  async function load() {
    try {
      const c = await getJSON('/api/notify');
      $('#nEnabled').checked = c.enabled; $('#nTopic').value = c.ntfy_topic; $('#nTgChat').value = c.telegram_chat;
      if (c.has_telegram_token) $('#nTgToken').placeholder = 'Token saved';
      $$('#nSev button').forEach(b => b.setAttribute('aria-checked', b.dataset.sev === c.min_severity));
    } catch (_) {}
  }
  $('#nGen').addEventListener('click', () => {
    const a = new Uint8Array(6); crypto.getRandomValues(a);
    $('#nTopic').value = 'floodwatch-' + [...a].map(x => (x % 36).toString(36)).join('');
    save();
  });
  $('#nEnabled').addEventListener('change', save);
  $('#nTopic').addEventListener('input', later); $('#nTgChat').addEventListener('input', later); $('#nTgToken').addEventListener('input', later);
  bindSeg('#nSev', 'sev', save);
  $('#nTest').addEventListener('click', async () => {
    await save(); status('Sending a test alert');
    try {
      const res = await getJSON('/api/notify/test', { method: 'POST' });
      const bad = res.find(r => !r.ok);
      if (bad) { status(bad.error, 'bad'); toast(bad.error, 'error'); }
      else { status('Test sent. Check your phone.', 'ok'); toast('Test alert sent. Check your phone.'); }
    } catch (e) { status(e.message, 'bad'); }
  });
  return { load };
})();

/* ---------- history, status, boot ---------- */
function timeAgo(ts) {
  const s = Math.max(1, Math.round(Date.now() / 1000 - ts));
  if (s < 60) return 'just now';
  if (s < 3600) return Math.round(s / 60) + ' min ago';
  if (s < 86400) return Math.round(s / 3600) + ' h ago';
  return Math.round(s / 86400) + ' d ago';
}

async function loadHistory() {
  try {
    const rows = await getJSON('/api/history?limit=8');
    const ul = $('#history'); ul.innerHTML = '';
    if (!rows.length) { ul.innerHTML = '<li class="muted">No runs yet.</li>'; return; }
    rows.forEach(r => {
      const reg = state.regions.find(x => x.id === r.region);
      const li = document.createElement('li');
      li.innerHTML = `<i style="background:${(SEV[r.severity] || SEV.low)[1]}"></i>
        <b>${reg ? reg.name.split(' (')[0] : r.region}</b><span class="km">${fmt(r.flooded_km2)} km²</span>
        <span class="t">${r.mode === 'demo' ? 'Demo' : 'Real'}, ${r.method === 'unet' ? 'U-Net' : 'threshold'}, ${timeAgo(r.ts)}</span>`;
      ul.append(li);
    });
  } catch (_) { /* history is optional */ }
}

async function refreshRegions() {
  try { state.regions = await getJSON('/api/regions'); renderRegionList(); } catch (_) {}
}

async function checkHealth() {
  const sys = $('#sys');
  try {
    const h = await getJSON('/api/health');
    sys.className = 'sys ok';
    $('#sysText').textContent = h.model_available ? 'Backend connected, U-Net model ready' : 'Backend connected, using the threshold method until a U-Net is trained';
    return true;
  } catch (_) {
    sys.className = 'sys bad';
    $('#sysText').textContent = 'Backend not reachable. Start it with uvicorn.';
    return false;
  }
}

(async function boot() {
  if (await checkHealth()) { await refreshRegions(); addBeacons(); renderRegionList(); loadHistory(); notifyUI.load(); }
  else {
    const retry = setInterval(async () => {
      if (await checkHealth()) { clearInterval(retry); await refreshRegions(); addBeacons(); renderRegionList(); loadHistory(); notifyUI.load(); }
    }, 4000);
  }
})();
})();
