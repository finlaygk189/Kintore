'use strict';

// Copy text. Phones only allow the modern clipboard on https pages, so on the plain http address
// fall back to the older way (a hidden text box), which works there too.
async function copyText(text) {
  if (navigator.clipboard && window.isSecureContext) {
    try { await navigator.clipboard.writeText(text); return true; } catch { /* try the old way */ }
  }
  const ta = document.createElement('textarea');
  ta.value = text;
  ta.setAttribute('readonly', '');
  ta.style.cssText = 'position:fixed;top:0;left:0;width:1px;height:1px;opacity:0;font-size:16px';
  (document.querySelector('dialog[open]') || document.body).append(ta);
  ta.focus();
  ta.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand('copy'); } catch { ok = false; }
  ta.remove();
  return ok;
}
// Kintore: gym tracker. Vanilla JS, no build step. Everything is built with h() (no innerHTML).

// ---------- Helpers ----------

function h(tag, attrs = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v == null) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'class') el.className = v;
    else if (k === 'value') el.value = v;
    else el.setAttribute(k, v === true ? '' : v);
  }
  for (const kid of kids.flat()) if (kid != null && kid !== false) el.append(kid);
  return el;
}

// replaceChildren() turns null into the text "null" and arrays into "[object]", so tidy the list first.
function fill(el, ...kids) {
  el.replaceChildren(...kids.flat(Infinity).filter((k) => k != null && k !== false));
  return el;
}

const SVGNS = 'http://www.w3.org/2000/svg';
function s(tag, attrs = {}, ...kids) {
  const el = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) el.setAttribute(k, v);
  for (const kid of kids.flat()) if (kid != null) el.append(kid);
  return el;
}
function icon(paths) {
  return s('svg', { class: 'i', viewBox: '0 0 24 24' }, ...paths.map((d) => s('path', { d })));
}
const ICONS = {
  more: ['M5 12h.01M12 12h.01M19 12h.01'],
  tick: ['M5 12l5 5 9-10'],
  plus: ['M12 5v14M5 12h14'],
  plate: ['M12 3a9 9 0 1 0 0 18a9 9 0 1 0 0-18M12 9a3 3 0 1 0 0 6a3 3 0 1 0 0-6'],
  edit: ['M4 20h4L19 9l-4-4L4 16v4z'],
};

class ApiError extends Error {}
class OfflineError extends ApiError {}
async function api(path, opts = {}) {
  const init = { method: opts.method || 'GET', headers: {}, credentials: 'same-origin' };
  if (opts.form) init.body = opts.form;
  else if (opts.body !== undefined) {
    init.headers['Content-Type'] = 'application/json';
    init.body = JSON.stringify(opts.body);
  }
  let res;
  try { res = await fetch(path, init); } catch { throw new OfflineError('You\'re offline. This will work again when you have signal.'); }
  if (res.status === 503) {
    const d = await res.clone().json().catch(() => null);
    if (d && d.offline) throw new OfflineError('You\'re offline. This will work again when you have signal.');
  }
  if (res.status === 401) { location.href = '/login'; throw new ApiError('Please log in'); }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError((data && data.error) || `Something went wrong (${res.status})`);
  return data;
}

let toastTimer;
function toast(msg) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.classList.add('show');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove('show'), 2600);
}
async function run(fn, done) {
  try { const r = await fn(); if (done) toast(done); return r; } catch (e) { toast(e.message); return undefined; }
}

const sheet = document.getElementById('sheet');
let sheetOnClose = null;
function openSheet(title, ...content) {
  document.getElementById('sheet-title').textContent = title;
  fill(document.getElementById('sheet-body'), ...content.flat().filter((c) => c != null && c !== false));
  if (!sheet.open) sheet.showModal();
  document.getElementById('sheet-body').scrollTop = 0;
}
function closeSheet() { if (sheet.open) sheet.close(); }
sheet.addEventListener('close', () => { const f = sheetOnClose; sheetOnClose = null; if (f) f(); });
document.getElementById('sheet-close').addEventListener('click', closeSheet);
sheet.addEventListener('click', (e) => { if (e.target === sheet) closeSheet(); });

function field(label, input) {
  const id = `f-${Math.random().toString(36).slice(2, 8)}`;
  input.id = id;
  return h('div', { class: 'field' }, h('label', { for: id }, label), input);
}
function select(options, value) {
  const el = h('select', {}, options.map((o) => (Array.isArray(o) ? h('option', { value: o[0] }, o[1]) : h('option', { value: o }, o))));
  el.value = value;
  return el;
}

const kg = (v) => (v == null || v === '' ? '' : `${+(+v).toFixed(2)}`);
function dur(sec) {
  if (sec == null) return '';
  const m = Math.floor(sec / 60), r = Math.round(sec % 60);
  return m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}:${String(r).padStart(2, '0')}`;
}
function mins(m) { return m >= 60 ? `${Math.floor(m / 60)}h ${m % 60}m` : `${m}m`; }
function parseDur(text) {
  if (text == null || text === '') return null;
  const t = String(text).trim();
  if (t.includes(':')) { const [a, b] = t.split(':'); return (+a || 0) * 60 + (+b || 0); }
  return Math.round(+t) || null;
}
const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
function niceDate(iso) {
  const d = new Date(`${iso.slice(0, 10)}T12:00:00`);
  return `${DAYS[d.getDay()]} ${d.getDate()} ${MONTHS[d.getMonth()]}${d.getFullYear() !== new Date().getFullYear() ? ` ${d.getFullYear()}` : ''}`;
}
function localISO(d = new Date()) {
  const p = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}
function setText(s0) {
  // How a set reads: "80 kg × 8", "12 reps", "1:00", "5 km in 25:00"
  const parts = [];
  if (s0.weight_kg) parts.push(`${kg(s0.weight_kg)} kg`);
  if (s0.reps) parts.push(s0.weight_kg ? `× ${s0.reps}` : `${s0.reps} reps`);
  if (s0.distance_km) parts.push(`${kg(s0.distance_km)} km`);
  if (s0.duration_sec) parts.push(s0.distance_km ? `in ${dur(s0.duration_sec)}` : dur(s0.duration_sec));
  return parts.join(' ') || '—';
}
// Photos and how-to steps (from the public-domain free-exercise-db), loaded once.
let media = {};
async function loadMedia() {
  try { media = await (await fetch('/exercises/index.json')).json(); } catch { media = {}; }
}
function thumb(name) {
  const m = media[name];
  return m && m.images.length ? h('span', { class: 'ico thumb' }, h('img', { src: `/exercises/${m.images[0]}`, alt: '', loading: 'lazy' }))
    : h('span', { class: 'ico' }, initials(name));
}
const initials = (name) => name.replace(/\(.*\)/, '').split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]).join('').toUpperCase();

// ---------- State ----------

const state = {
  tab: 'train',
  settings: { bar_kg: '20', plates: '25,20,15,10,5,2.5,1.25', default_rest: '90' },
  exercises: [], muscles: [], equipment: [],
  routines: [],
  draft: null,
  history: [], historyTotal: 0,
  exFilter: { q: '', muscle: 'All' },
  me: null, socialView: 'feed',
};
const view = document.getElementById('view');

function setTab(tab) {
  state.tab = tab;
  for (const b of document.querySelectorAll('.tabbar button')) {
    if (b.dataset.tab === tab) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
  }
  document.getElementById('title').textContent = { train: state.draft ? (state.draft.editing_id ? 'Edit workout' : 'Workout') : 'Train', history: 'History', social: 'Social', exercises: 'Exercises', body: 'Body' }[tab];
  window.scrollTo(0, 0);
  render();
}
for (const b of document.querySelectorAll('.tabbar button')) b.addEventListener('click', () => setTab(b.dataset.tab));

function render() {
  view.dataset.tab = state.tab === 'train' && state.draft ? 'logger' : state.tab;  // big screens lay each tab out differently
  if (state.tab === 'train') return state.draft ? renderLogger() : renderTrain();
  if (state.tab === 'history') return renderHistory();
  if (state.tab === 'social') return renderSocial();
  if (state.tab === 'exercises') return renderExercises();
  if (state.tab === 'body') return renderBody();
  return undefined;
}

async function loadExercises() {
  const d = await api('/api/exercises');
  state.exercises = d.exercises; state.muscles = d.muscles; state.equipment = d.equipment;
}
const exById = (id) => state.exercises.find((e) => e.id === id);

// ---------- Train: routines and starting a workout ----------

function nextRoutine() {
  // From Yotei (?start=Legs) first, otherwise the routine after the one done most recently.
  const want = new URLSearchParams(location.search).get('start');
  if (want) {
    const r = state.routines.find((x) => x.name.toLowerCase() === want.toLowerCase());
    if (r) return r;
  }
  const done = state.routines.filter((r) => r.last_done).sort((a, b) => b.last_done.localeCompare(a.last_done));
  if (!done.length) return state.routines[0];
  const i = state.routines.indexOf(done[0]);
  return state.routines[(i + 1) % state.routines.length];
}

function barChart(values, labels, opts = {}) {
  const W = 320, H = opts.height || 110, pad = 18;
  const max = Math.max(1, ...values);
  const bw = (W - 8) / values.length;
  const svg = s('svg', { class: 'chart', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': opts.label || 'Chart' });
  values.forEach((v, i) => {
    const bh = Math.max(3, (v / max) * (H - pad - 14));
    svg.append(s('rect', { class: `barr${v ? '' : ' zero'}`, x: 4 + i * bw + 3, y: H - pad - bh, width: bw - 6, height: bh, rx: 4 }));
    if (v && opts.showValues) svg.append(s('text', { class: 'lbl', x: 4 + i * bw + bw / 2, y: H - pad - bh - 4, 'text-anchor': 'middle' }, String(v)));
    if (labels[i]) svg.append(s('text', { class: 'lbl', x: 4 + i * bw + bw / 2, y: H - 4, 'text-anchor': 'middle' }, labels[i]));
  });
  return svg;
}

async function renderTrain() {
  let st = null, plan = null;
  try {
    [state.routines, st, plan] = await Promise.all([api('/api/routines'), api('/api/stats'), api('/api/yotei-plan').catch(() => null)]);
  } catch (e) { fill(view, h('p', { class: 'empty' }, e.message)); return; }
  if (state.tab !== 'train' || state.draft) return;
  if (state.routines.length) api(`/api/previous?ids=${routineIds()}`).catch(() => {});
  const nxt = nextRoutine();
  const thisWeek = st.weeks[st.weeks.length - 1];
  const parts = [];
  const side = [];
  const yp = yoteiPlanCard(plan);
  if (yp) parts.push(yp);  // the muscle map: beside everything else on big screens
  if (nxt) {
    parts.push(h('div', { class: 'next-card' },
      h('div', { class: 'k' }, new URLSearchParams(location.search).get('start') ? 'From Yotei' : 'Up next'),
      h('h2', {}, nxt.name),
      h('p', {}, nxt.exercises.map((e) => e.name.replace(/ \(.*\)/, '')).join(' · ') || 'No exercises yet'),
      h('button', { class: 'go', onclick: () => startRoutine(nxt) }, `Start ${nxt.name}`)));
  }
  parts.push(h('button', { class: 'secondary', style: 'margin-top:10px', onclick: () => startEmpty() }, 'Start an empty workout'));

  parts.push(h('div', { class: 'section-title' }, 'This week'),
    h('div', { class: 'stats-row' },
      h('div', { class: 'stat' }, h('div', { class: 'k' }, 'Workouts'), h('div', { class: 'v' }, String(thisWeek.workouts))),
      h('div', { class: 'stat' }, h('div', { class: 'k' }, 'Volume'), h('div', { class: 'v' }, `${(thisWeek.volume_kg / 1000).toFixed(1)}t`)),
      h('div', { class: 'stat' }, h('div', { class: 'k' }, 'Week streak'), h('div', { class: 'v' }, String(st.week_streak)))),
    h('div', { class: 'card', style: 'margin-top:8px' },
      h('div', { class: 'small muted', style: 'margin-bottom:4px' }, 'Workouts a week, last 12 weeks'),
      barChart(st.weeks.map((w) => w.workouts), st.weeks.map((w, i) => (i % 3 === 0 ? `${+w.week.slice(8)} ${MONTHS[+w.week.slice(5, 7) - 1]}` : '')), { showValues: true, label: 'Workouts per week' })));

  side.push(h('div', { class: 'section-title' }, 'Muscles trained, last 7 days'), heatmap(st.muscles_7d));
  const year = new Date().getFullYear();
  if (st.total_workouts) {
    parts.push(h('button', { class: 'secondary', style: 'margin-top:10px', onclick: () => showRecap(new Date().getMonth() < 1 ? year - 1 : year, st.first_year) },
      `Your ${new Date().getMonth() < 1 ? year - 1 : year} in Kintore`));
  }
  const routines = [];
  routines.push(h('div', { class: 'row between', style: 'margin:22px 2px 8px' },
    h('div', { class: 'section-title', style: 'margin:0' }, 'Routines'),
    h('button', { class: 'link', onclick: () => editRoutine(null) }, '+ New routine')));
  if (!state.routines.length) routines.push(h('p', { class: 'empty' }, 'No routines yet.'));
  const list = h('div', { class: 'routine-list' });
  routines.push(list);
  for (const r of state.routines) {
    list.append(h('div', { class: 'routine' },
      h('div', { class: 'row between' }, h('h3', {}, r.name), r.last_done ? h('span', { class: 'small muted' }, niceDate(r.last_done)) : null),
      h('p', {}, r.exercises.map((e) => `${e.sets} × ${e.name.replace(/ \(.*\)/, '')}`).join(', ') || 'Empty'),
      h('div', { class: 'actions' },
        h('button', { class: 'primary', onclick: () => startRoutine(r) }, 'Start'),
        h('button', { class: 'icon-btn', 'aria-label': `Edit ${r.name}`, onclick: () => editRoutine(r) }, icon(ICONS.edit)))));
  }
  fill(view, h('div', { class: 'train-grid' }, h('div', { class: 'train-main' }, ...parts), h('div', { class: 'train-side' }, ...side)), ...routines);
}

// Your gym times from Yotei: the next session, and any that a shift now clashes with (with Yotei's free time to move to).
function yoteiPlanCard(plan) {
  if (!plan || !plan.sessions) return null;
  const todayIso = localISO().slice(0, 10);
  const nowHm = localISO().slice(11, 16);
  const upcoming = plan.sessions.filter((x) => !x.done && (x.date > todayIso || x.end > nowHm));
  if (!upcoming.length) return null;
  const when = (x) => `${x.date === todayIso ? 'Today' : x.weekday} ${x.start}–${x.end}`;
  const next = upcoming[0];
  const clashes = upcoming.filter((x) => x.clashes.length);
  const box = h('div', { class: 'card yotei-plan' },
    h('div', { class: 'small muted' }, 'From Yotei'),
    h('div', { class: 'row between' }, h('b', {}, `${next.title}`), h('span', { class: 'small muted' }, when(next))));
  for (const c of clashes) {
    const row = h('div', { class: 'plan-clash' },
      h('p', {}, `${when(c)} clashes with ${c.clashes.join(', ')}.${c.suggest ? ` Free ${c.suggest.start}–${c.suggest.end} instead.` : ' No free time left that day.'}`));
    if (c.suggest && c.movable) {
      row.append(h('button', { class: 'secondary', onclick: async (e) => {
        e.target.disabled = true;
        try { const r = await api('/api/yotei-plan/move', { method: 'POST', body: { key: c.key, date: c.date } }); toast(`Moved in Yotei to ${r.moved.start}.`); render(); }
        catch (err) { toast(err.message); e.target.disabled = false; }
      } }, `Move to ${c.suggest.start}`));
    }
    box.append(row);
  }
  return box;
}

async function startRoutine(r) {
  if (state.draft && !confirm('You have a workout going. Throw it away and start this one?')) return;
  let d;
  try {
    d = await api(`/api/routines/${r.id}/start`, { method: 'POST' });
  } catch (e) {
    if (!(e instanceof OfflineError)) { toast(e.message); return; }
    d = await offlineStart(r);
  }
  history.replaceState(null, '', '/');
  setDraft(d);
  setTab('train');
}
// With no signal, start from the saved copy of the routine and last time's numbers (fetched earlier).
async function offlineStart(r) {
  let prev = {};
  try { prev = await api(`/api/previous?ids=${routineIds()}`); } catch { /* no numbers from last time */ }
  return { title: r.name, routine_id: r.id, started_at: localISO(), notes: '',
    exercises: r.exercises.map((e) => {
      const p = prev[e.exercise_id] || [];
      return { exercise_id: e.exercise_id, name: e.name, kind: e.kind, muscle: e.muscle, rest_sec: e.rest_sec ?? e.default_rest,
        target_reps: e.reps, notes: e.notes, superset: e.superset, previous: p,
        sets: Array.from({ length: e.sets || p.length || 3 }, (_, i) => blankSet(p[i] ? p[i].set_type : 'normal')) };
    }) };
}
function routineIds() {
  return [...new Set(state.routines.flatMap((r) => r.exercises.map((e) => e.exercise_id)))].sort((a, b) => a - b).join(',');
}

function warmCache() {
  for (const u of ['/api/settings', '/api/me', '/api/exercises', '/api/routines', '/api/stats', '/api/draft']) fetch(u).catch(() => {});
  api('/api/routines').then((rs) => { state.routines = rs; if (rs.length) fetch(`/api/previous?ids=${routineIds()}`).catch(() => {}); }).catch(() => {});
}

function startEmpty() {
  setDraft({ title: emptyTitle(), routine_id: null, started_at: localISO(), notes: '', exercises: [] });
  setTab('train');
  pickExercises((ids) => addExercisesToDraft(ids));
}
function emptyTitle() {
  const hr = new Date().getHours();
  return hr < 12 ? 'Morning workout' : hr < 17 ? 'Afternoon workout' : 'Evening workout';
}

// ---------- Routine editor ----------

function editRoutine(r) {
  const work = { id: r ? r.id : null, name: r ? r.name : '', notes: r ? r.notes || '' : '',
    exercises: r ? r.exercises.map((e) => ({ exercise_id: e.exercise_id, name: e.name, sets: e.sets, reps: e.reps || '', rest_sec: e.rest_sec, superset: e.superset })) : [] };
  showRoutineEditor(work);
}
function showRoutineEditor(work) {
  const name = h('input', { type: 'text', value: work.name, placeholder: 'e.g. Push day', maxlength: 60 });
  name.addEventListener('input', () => { work.name = name.value; });
  const list = h('div', { class: 'stack' });
  const draw = () => {
    fill(list, ...work.exercises.map((e, i) => {
      const sets = h('input', { class: 'num', type: 'number', inputmode: 'numeric', min: 1, max: 20, value: e.sets, 'aria-label': 'Sets' });
      sets.addEventListener('input', () => { e.sets = +sets.value || 1; });
      const reps = h('input', { class: 'num', type: 'text', value: e.reps, placeholder: '8-12', 'aria-label': 'Target reps', style: 'width:72px' });
      reps.addEventListener('input', () => { e.reps = reps.value; });
      return h('div', { class: 'card', style: 'padding:10px 12px' },
        h('div', { class: 'row between' }, h('b', {}, e.name),
          h('div', { class: 'row', style: 'gap:2px' },
            h('button', { class: 'link', 'aria-label': 'Move up', disabled: i === 0, onclick: () => { work.exercises.splice(i - 1, 0, work.exercises.splice(i, 1)[0]); draw(); } }, '↑'),
            h('button', { class: 'link', 'aria-label': 'Move down', disabled: i === work.exercises.length - 1, onclick: () => { work.exercises.splice(i + 1, 0, work.exercises.splice(i, 1)[0]); draw(); } }, '↓'),
            h('button', { class: 'link', style: 'color:var(--danger)', onclick: () => { work.exercises.splice(i, 1); draw(); } }, 'Remove'))),
        e.superset ? h('div', { class: 'small', style: `color:${ssColour(e.superset)};font-weight:700` }, `Superset ${e.superset}`) : null,
        h('div', { class: 'row', style: 'margin-top:6px' }, h('span', { class: 'small muted' }, 'Sets'), sets, h('span', { class: 'small muted' }, 'Reps'), reps,
          e.superset || i < work.exercises.length - 1 ? h('button', { class: 'link', style: 'margin-left:auto', onclick: () => { toggleSuperset(work.exercises, i); draw(); } },
            e.superset ? 'Unlink' : 'Superset ↓') : null));
    }));
    if (!work.exercises.length) list.append(h('p', { class: 'empty' }, 'No exercises yet.'));
  };
  draw();
  openSheet(work.id ? 'Edit routine' : 'New routine',
    field('Name', name), list,
    h('button', { class: 'secondary', onclick: () => pickExercises((ids) => {
      for (const id of ids) { const e = exById(id); work.exercises.push({ exercise_id: id, name: e.name, sets: 3, reps: '', rest_sec: null }); }
      showRoutineEditor(work);
    }, () => showRoutineEditor(work)) }, '+ Add exercises'),
    h('button', { class: 'primary', onclick: async () => {
      if (!work.name.trim()) { toast('Give it a name first.'); return; }
      const payload = { name: work.name, exercises: work.exercises };
      const ok = await run(() => api(work.id ? `/api/routines/${work.id}` : '/api/routines', { method: work.id ? 'PUT' : 'POST', body: payload }), 'Routine saved.');
      if (ok) { closeSheet(); render(); }
    } }, 'Save routine'),
    work.id ? h('button', { class: 'danger', onclick: async () => {
      if (!confirm(`Delete the routine "${work.name}"? Past workouts stay.`)) return;
      if (await run(() => api(`/api/routines/${work.id}`, { method: 'DELETE' }), 'Routine deleted.') !== undefined) { closeSheet(); render(); }
    } }, 'Delete routine') : null);
}

// ---------- Exercise picker ----------

function pickExercises(onDone, onCancel, already = []) {
  const picked = new Set(already);
  const q = h('input', { class: 'search', type: 'search', placeholder: 'Search exercises', 'aria-label': 'Search exercises' });
  let muscle = 'All';
  const chips = h('div', { class: 'chips' });
  const list = h('div', { class: 'ex-list' });
  const addBtn = h('button', { class: 'primary', disabled: !picked.size, onclick: () => { const ids = [...picked]; sheetOnClose = null; closeSheet(); onDone(ids); } }, 'Add');
  const drawChips = () => fill(chips, ...['All', ...state.muscles].map((m) => h('button', { class: 'chip', 'aria-pressed': String(m === muscle), onclick: () => { muscle = m; drawChips(); draw(); } }, m)));
  const draw = () => {
    const term = q.value.trim().toLowerCase();
    const found = state.exercises.filter((e) => (muscle === 'All' || e.muscle === muscle) && (!term || e.name.toLowerCase().includes(term)))
      .sort((a, b) => (b.times > 0) - (a.times > 0) || a.name.localeCompare(b.name));
    fill(list, ...found.slice(0, 150).map((e) => {
      const cb = h('input', { type: 'checkbox', 'aria-label': e.name });
      cb.checked = picked.has(e.id);
      const row = h('label', { class: `ex-row${picked.has(e.id) ? ' picked' : ''}` },
        thumb(e.name),
        h('span', { class: 'txt' }, h('div', { class: 'name' }, e.name), h('div', { class: 'sub' }, `${e.muscle} · ${e.equipment}${e.times ? ` · done ${e.times}×` : ''}`)), cb);
      cb.addEventListener('change', () => {
        if (cb.checked) picked.add(e.id); else picked.delete(e.id);
        row.classList.toggle('picked', cb.checked);
        addBtn.disabled = !picked.size;
        addBtn.textContent = picked.size ? `Add ${picked.size} exercise${picked.size > 1 ? 's' : ''}` : 'Add';
      });
      return row;
    }));
    if (!found.length) list.append(h('div', { class: 'empty' }, 'Nothing matches. Make it below.'));
  };
  q.addEventListener('input', draw);
  drawChips(); draw();
  if (picked.size) addBtn.textContent = `Add ${picked.size} exercise${picked.size > 1 ? 's' : ''}`;
  sheetOnClose = onCancel || null;
  openSheet('Add exercises', q, chips, list,
    h('button', { class: 'link', onclick: () => { sheetOnClose = null; newExercise((e) => pickExercises(onDone, onCancel, [...picked, e.id]), q.value); } }, '+ Make a new exercise'),
    h('div', { style: 'position:sticky;bottom:0;padding:8px 0;background:var(--bg)' }, addBtn));
  setTimeout(() => q.focus(), 50);
}

function exerciseForm(e = {}) {
  const name = h('input', { type: 'text', value: e.name || '', maxlength: 80 });
  const muscle = select(state.muscles, e.muscle || 'Chest');
  const equipment = select(state.equipment, e.equipment || 'Barbell');
  const kind = select([['weight', 'Weight and reps'], ['bodyweight', 'Bodyweight reps (+ optional weight)'], ['assisted', 'Assisted (kg of help)'], ['duration', 'Time'], ['distance', 'Distance and time']], e.kind || 'weight');
  const rest = h('input', { type: 'number', inputmode: 'numeric', min: 0, max: 900, value: e.rest_sec ?? state.settings.default_rest });
  const values = () => ({ name: name.value, muscle: muscle.value, equipment: equipment.value, kind: kind.value, rest_sec: rest.value });
  return { els: [field('Name', name), h('div', { class: 'grid2' }, field('Muscle', muscle), field('Equipment', equipment)), field('Logged as', kind), field('Rest timer (seconds)', rest)], values, name };
}
function newExercise(onMade, prefill = '') {
  const f = exerciseForm({ name: prefill });
  openSheet('New exercise', ...f.els,
    h('button', { class: 'primary', onclick: async () => {
      const e = await run(() => api('/api/exercises', { method: 'POST', body: f.values() }), 'Exercise added.');
      if (!e) return;
      await loadExercises();
      onMade(e);
    } }, 'Add exercise'));
}

// ---------- The workout in progress ----------

const SET_LABEL = { warmup: 'W', drop: 'D', failure: 'F' };
const REST_CHOICES = [0, 30, 45, 60, 75, 90, 120, 150, 180, 240, 300];
let saveTimer = null;

function setDraft(d) {
  state.draft = d;
  persist(true);
}
function persist(now = false) {
  const d = state.draft;
  try {
    if (d) localStorage.setItem('kintore:draft', JSON.stringify({ ...d, saved_at: Date.now() }));
    else localStorage.removeItem('kintore:draft');
  } catch { /* storage full or blocked */ }
  clearTimeout(saveTimer);
  if (!d) return;
  saveTimer = setTimeout(() => api('/api/draft', { method: 'PUT', body: { ...d, saved_at: Date.now() } }).catch(() => {}), now ? 0 : 1500);
}
async function clearDraft() {
  state.draft = null;
  stopTimer();
  try { localStorage.removeItem('kintore:draft'); localStorage.setItem('kintore:draft-cleared', String(Date.now())); } catch { /* */ }
  clearTimeout(saveTimer);
  await api('/api/draft', { method: 'DELETE' }).catch(() => {});
}

async function addExercisesToDraft(ids) {
  if (!ids.length) return;
  let prev = {};
  try { prev = await api(`/api/previous?ids=${ids.join(',')}`); } catch { /* no history, fine */ }
  for (const id of ids) {
    const e = exById(id);
    const p = prev[id] || [];
    state.draft.exercises.push({
      exercise_id: id, name: e.name, kind: e.kind, muscle: e.muscle, rest_sec: e.rest_sec, target_reps: null, notes: '',
      previous: p,
      sets: Array.from({ length: p.length || 3 }, (_, i) => blankSet(p[i] ? p[i].set_type : 'normal')),
    });
  }
  persist();
  render();
}
function blankSet(type = 'normal') {
  return { set_type: type, weight_kg: null, reps: null, rpe: null, distance_km: null, duration_sec: null, done: false };
}

function liveTotals(d) {
  let vol = 0, sets = 0;
  for (const e of d.exercises) for (const x of e.sets) {
    if (!x.done) continue;
    if (x.set_type !== 'warmup') sets++;
    if (e.kind === 'weight' && x.set_type !== 'warmup') vol += (+x.weight_kg || 0) * (+x.reps || 0);
  }
  return { vol: Math.round(vol), sets };
}

let clockTimer = null;
function renderLogger() {
  const d = state.draft;
  document.getElementById('title').textContent = d.editing_id ? 'Edit workout' : 'Workout';
  const title = h('input', { class: 'title-input', value: d.title, 'aria-label': 'Workout name', maxlength: 60 });
  title.addEventListener('input', () => { d.title = title.value; persist(); });
  const clock = h('div', { class: 'v' }, '0:00');
  const volEl = h('div', { class: 'v' }, '0 kg');
  const setsEl = h('div', { class: 'v' }, '0');
  const bodyBtn = h('button', { class: 'live-body', type: 'button', 'aria-label': 'Muscles worked this workout', onclick: () => showSessionMuscles(d) });
  const updateTotals = () => {
    const t = liveTotals(d); volEl.textContent = `${t.vol.toLocaleString()} kg`; setsEl.textContent = String(t.sets);
    fill(bodyBtn, miniBody(sessionMuscles(d)));
  };
  const tickClock = () => {
    const start = new Date(d.started_at);
    clock.textContent = d.editing_id ? mins(d.duration_min || 0) : dur(Math.max(0, (Date.now() - start) / 1000));
  };
  clearInterval(clockTimer);
  if (!d.editing_id) clockTimer = setInterval(() => (document.body.contains(clock) ? tickClock() : clearInterval(clockTimer)), 1000);
  tickClock(); updateTotals();

  const head = h('div', { class: 'live-head' },
    h('div', { class: 'm' }, h('div', { class: 'k' }, 'Time'), clock),
    h('div', { class: 'm' }, h('div', { class: 'k' }, 'Volume'), volEl),
    h('div', { class: 'm' }, h('div', { class: 'k' }, 'Sets'), setsEl),
    bodyBtn,
    h('button', { class: 'primary finish', onclick: () => finishWorkout() }, d.editing_id ? 'Save' : 'Finish'));

  const cards = d.exercises.map((e, ei) => exerciseCard(e, ei, updateTotals));
  fill(view, head, title, ...cards,
    d.exercises.length ? null : h('p', { class: 'empty' }, 'Add your first exercise to get going.'),
    h('div', { class: 'live-foot' },
      h('button', { class: 'primary', onclick: () => pickExercises((ids) => addExercisesToDraft(ids)) }, '+ Add exercises'),
      h('button', { class: 'danger', onclick: async () => {
        if (!confirm(d.editing_id ? 'Stop editing? Changes are lost.' : 'Discard this workout? Nothing will be saved.')) return;
        await clearDraft(); setTab(d.editing_id ? 'history' : 'train');
      } }, d.editing_id ? 'Cancel editing' : 'Discard workout')));
  drawTimer();
}

function exerciseCard(e, ei, updateTotals) {
  const d = state.draft;
  const kind = e.kind;
  const cols = kind === 'duration' ? ['Time'] : kind === 'distance' ? ['km', 'Time'] : [kind === 'bodyweight' ? '+kg' : kind === 'assisted' ? '−kg' : 'kg', 'Reps'];
  const body = h('tbody');
  const draw = () => {
    let n = 0;
    fill(body, ...e.sets.map((x, si) => {
      if (x.set_type !== 'warmup') n++;
      const prev = e.previous[si];
      const label = SET_LABEL[x.set_type] || String(n);
      const tr = h('tr', { class: x.done ? 'done' : '' });
      const inputs = [];
      const mk = (key, ph, mode = 'decimal', width) => {
        const isTime = key === 'duration_sec';
        const inp = h('input', { class: 'num', type: 'text', inputmode: isTime ? 'numeric' : mode,
          value: isTime ? (x[key] != null ? dur(x[key]) : '') : (x[key] ?? ''), placeholder: ph ?? '', 'aria-label': `Set ${label} ${key.replace('_', ' ')}`, style: width ? `width:${width}px` : null });
        inp.addEventListener('input', () => {
          x[key] = isTime ? parseDur(inp.value) : (inp.value === '' ? null : +inp.value.replace(',', '.'));
          persist(); updateTotals();
        });
        inp.addEventListener('focus', () => inp.select());
        inputs.push(inp);
        return h('td', {}, inp);
      };
      const ph = (key) => {
        if (prev && prev[key] != null) return key === 'duration_sec' ? dur(prev[key]) : kg(prev[key]);
        if (key === 'reps' && e.target_reps) return String(e.target_reps).split('-')[0];
        return '';
      };
      const cells = kind === 'duration' ? [mk('duration_sec', ph('duration_sec'), 'numeric', 80)]
        : kind === 'distance' ? [mk('distance_km', ph('distance_km')), mk('duration_sec', ph('duration_sec'), 'numeric', 72)]
          : [mk('weight_kg', ph('weight_kg')), mk('reps', ph('reps'), 'numeric')];
      tr.append(
        h('td', {}, h('button', { class: `set-no ${x.set_type}`, 'aria-label': `Set ${label} options`, onclick: () => setMenu(e, si, draw) }, label)),
        h('td', { class: 'prev' }, prev ? h('button', { 'aria-label': 'Use last time\'s numbers', onclick: () => {
          for (const k of ['weight_kg', 'reps', 'distance_km', 'duration_sec']) if (prev[k] != null) x[k] = prev[k];
          persist(); draw(); updateTotals();
        } }, setText(prev)) : '—'),
        ...cells,
        h('td', {}, h('button', { class: 'tick', 'aria-label': x.done ? `Untick set ${label}` : `Tick set ${label}`, 'aria-pressed': String(!!x.done), onclick: () => {
          if (!x.done) {
            // Empty boxes take the greyed-out numbers, like Hevy.
            for (const k of ['weight_kg', 'reps', 'distance_km', 'duration_sec']) {
              if (x[k] == null && prev && prev[k] != null) x[k] = prev[k];
            }
            if (x.reps == null && kind !== 'duration' && kind !== 'distance' && e.target_reps) x.reps = +String(e.target_reps).split('-')[0] || null;
            const hasNumbers = kind === 'duration' ? x.duration_sec : kind === 'distance' ? (x.distance_km || x.duration_sec) : x.reps;
            if (!hasNumbers) { toast(kind === 'duration' ? 'Enter a time first.' : kind === 'distance' ? 'Enter a distance or time first.' : 'Enter the reps first.'); return; }
            x.done = true;
            if (!d.editing_id && e.rest_sec > 0) {
              // In a superset, go straight to the next exercise; rest after the last one.
              const group = e.superset ? d.exercises.filter((o) => o.superset === e.superset) : [e];
              if (group[group.length - 1] === e) startTimer(e.rest_sec, e.superset ? `Superset ${e.superset}` : e.name);
              else toast(`Now ${group[group.indexOf(e) + 1].name}`);
            }
            if (navigator.vibrate) navigator.vibrate(15);
          } else {
            x.done = false;
          }
          persist(); draw(); updateTotals();
        } }, icon(ICONS.tick))));
      return tr;
    }));
  };
  draw();
  const note = h('input', { class: 'ex-note', type: 'text', value: e.notes || '', placeholder: 'Add a note (seat height, grip…)', 'aria-label': `${e.name} note`, maxlength: 300 });
  note.addEventListener('input', () => { e.notes = note.value; persist(); });
  const sub = [e.target_reps ? `Target ${e.target_reps} reps` : null, e.rest_sec ? `Rest ${dur(e.rest_sec)}` : 'Rest off'].filter(Boolean).join(' · ');
  const card = h('section', { class: `ex${e.superset ? ' ss' : ''}`, 'aria-label': e.name, style: e.superset ? `--ss:${ssColour(e.superset)}` : null },
    h('div', { class: 'ex-head' },
      h('div', {}, h('h3', {}, e.superset ? h('span', { class: 'ss-tag' }, `Superset ${e.superset}`) : null,
        h('button', { class: 'ex-name', onclick: () => showExercise(e.exercise_id) }, e.name)), h('div', { class: 'sub' }, sub)),
      h('button', { class: 'icon-btn', 'aria-label': `${e.name} options`, onclick: () => exerciseMenu(e, ei) }, icon(ICONS.more))),
    note,
    h('table', { class: 'sets' },
      h('thead', {}, h('tr', {}, h('th', {}, 'Set'), h('th', {}, 'Previous'), ...cols.map((c) => h('th', {}, c)), h('th', {}, h('span', { class: 'sr' }, '')))),
      body),
    h('button', { class: 'add-set', onclick: () => {
      const last = e.sets[e.sets.length - 1];
      const ns = blankSet('normal');
      if (last) for (const k of ['weight_kg', 'reps', 'distance_km', 'duration_sec']) ns[k] = last[k];
      e.sets.push(ns); persist(); draw();
    } }, '+ Add set'));
  return card;
}
const SS_COLOURS = ['#6B44C4', '#0E7490', '#B45309', '#BE185D', '#15803D'];
function ssColour(letter) { return SS_COLOURS[('ABCDEFGHIJ'.indexOf(letter) + 10) % SS_COLOURS.length]; }
function nextSupersetLetter(list) {
  const used = new Set(list.map((x) => x.superset).filter(Boolean));
  return 'ABCDEFGHIJ'.split('').find((l) => !used.has(l)) || 'A';
}
// Join exercise i with the one after it (or take it out of its superset).
function toggleSuperset(list, i) {
  const e = list[i], next = list[i + 1];
  if (e.superset) {
    const letter = e.superset;
    e.superset = null;
    const left = list.filter((x) => x.superset === letter);
    if (left.length === 1) left[0].superset = null;
    return;
  }
  if (!next) return;
  const letter = next.superset || nextSupersetLetter(list);
  e.superset = letter; next.superset = letter;
}

function setMenu(e, si, redraw) {
  const x = e.sets[si];
  const pick = (t) => { x.set_type = t; persist(); closeSheet(); redraw(); };
  openSheet('Set type',
    ...[['normal', 'Normal set'], ['warmup', 'Warm-up (not counted in volume or PRs)'], ['drop', 'Drop set'], ['failure', 'To failure']].map(([t, l]) =>
      h('button', { class: t === x.set_type ? 'primary' : 'secondary', onclick: () => pick(t) }, l)),
    h('button', { class: 'danger', onclick: () => { e.sets.splice(si, 1); persist(); closeSheet(); renderLogger(); } }, 'Remove this set'));
}

function exerciseMenu(e, ei) {
  const d = state.draft;
  const rest = select(REST_CHOICES.map((r) => [r, r ? dur(r) : 'Off']), REST_CHOICES.includes(e.rest_sec) ? e.rest_sec : 90);
  rest.addEventListener('change', () => { e.rest_sec = +rest.value; persist(); renderLogger(); });
  openSheet(e.name,
    field('Rest timer', rest),
    e.superset ? h('button', { class: 'secondary', onclick: () => { toggleSuperset(d.exercises, ei); persist(); closeSheet(); renderLogger(); } }, `Take out of superset ${e.superset}`)
      : ei < d.exercises.length - 1 ? h('button', { class: 'secondary', onclick: () => { toggleSuperset(d.exercises, ei); persist(); closeSheet(); renderLogger(); } },
        `Superset with ${d.exercises[ei + 1].name.replace(/ \(.*\)/, '')}`) : null,
    e.superset ? h('p', { class: 'hint' }, 'In a superset you do one set of each exercise back to back. The rest timer starts after the last one.') : null,
    e.kind === 'weight' ? h('button', { class: 'secondary', onclick: () => plateSheet(lastWeight(e)) }, 'Plate maths') : null,
    h('button', { class: 'secondary', onclick: () => showExercise(e.exercise_id) }, 'History and records'),
    h('button', { class: 'secondary', onclick: () => pickExercises(async (ids) => {
      if (!ids.length) return;
      const n = exById(ids[0]);
      let prev = {};
      try { prev = await api(`/api/previous?ids=${n.id}`); } catch { /* */ }
      Object.assign(e, { exercise_id: n.id, name: n.name, kind: n.kind, muscle: n.muscle, rest_sec: n.rest_sec, previous: prev[n.id] || [] });
      persist(); renderLogger();
    }) }, 'Replace exercise'),
    h('div', { class: 'btn-row' },
      h('button', { class: 'secondary', disabled: ei === 0, onclick: () => { d.exercises.splice(ei - 1, 0, d.exercises.splice(ei, 1)[0]); persist(); closeSheet(); renderLogger(); } }, 'Move up'),
      h('button', { class: 'secondary', disabled: ei === d.exercises.length - 1, onclick: () => { d.exercises.splice(ei + 1, 0, d.exercises.splice(ei, 1)[0]); persist(); closeSheet(); renderLogger(); } }, 'Move down')),
    h('button', { class: 'danger', onclick: () => { d.exercises.splice(ei, 1); persist(); closeSheet(); renderLogger(); } }, 'Remove exercise'));
}
function lastWeight(e) {
  const withW = [...e.sets].reverse().find((x) => x.weight_kg) || [...(e.previous || [])].reverse().find((x) => x.weight_kg);
  return withW ? withW.weight_kg : '';
}

// ---------- Plate maths ----------

const PLATE_COLOURS = { 25: '#C62828', 20: '#1565C0', 15: '#F9A825', 10: '#2E7D32', 5: '#ECEFF1', 2.5: '#37474F', 1.25: '#9E9E9E' };
function platesFor(total, bar, plates) {
  let side = (total - bar) / 2;
  if (side < 0) return null;
  const out = [];
  for (const p of plates) {
    while (side >= p - 1e-9) { out.push(p); side -= p; }
  }
  return { plates: out, left: Math.round(side * 2 * 100) / 100 };
}
function plateSheet(weight = '') {
  const plates = state.settings.plates.split(',').map(Number).filter(Boolean).sort((a, b) => b - a);
  const inp = h('input', { type: 'number', inputmode: 'decimal', step: '0.25', value: weight || '' });
  const barSel = select([['20', 'Olympic bar 20 kg'], ['15', 'Women\'s bar 15 kg'], ['10', 'EZ / light bar 10 kg'], ['0', 'No bar (plates only)']], state.settings.bar_kg);
  if (![...barSel.options].some((o) => o.value === barSel.value)) barSel.append(h('option', { value: state.settings.bar_kg }, `${state.settings.bar_kg} kg bar`)), barSel.value = state.settings.bar_kg;
  const out = h('div', { class: 'stack' });
  const draw = () => {
    const total = +inp.value, bar = +barSel.value;
    if (!total) { fill(out, h('p', { class: 'hint' }, 'Type the total weight you want on the bar.')); return; }
    const r = platesFor(total, bar, plates);
    if (!r) { fill(out, h('p', { class: 'hint' }, `That's less than the bar (${bar} kg).`)); return; }
    const vis = h('div', { class: 'plate-vis', 'aria-hidden': 'true' }, h('div', { class: 'bar' }), h('div', { class: 'collar' }),
      ...r.plates.map((p) => h('div', { class: 'p', style: `background:${PLATE_COLOURS[p] || '#795548'};height:${40 + Math.min(p, 25) * 3.4}px;width:${p >= 10 ? 18 : 12}px;${p === 5 ? 'color:#333;' : ''}` }, kg(p))));
    const counts = {};
    for (const p of r.plates) counts[p] = (counts[p] || 0) + 1;
    fill(out, vis,
      h('p', { style: 'text-align:center;margin:0;font-weight:700' }, r.plates.length ? 'On each side:' : 'Just the bar.'),
      h('div', { class: 'plate-list' }, Object.entries(counts).sort((a, b) => b[0] - a[0]).map(([p, c]) => h('span', { class: 'pill' }, `${c} × ${kg(p)} kg`))),
      r.left ? h('p', { class: 'hint', style: 'text-align:center' }, `${kg(r.left)} kg can't be made with your plates, so this loads ${kg(total - r.left)} kg.`) : null);
  };
  inp.addEventListener('input', draw); barSel.addEventListener('change', draw);
  draw();
  openSheet('Plate maths', h('div', { class: 'grid2' }, field('Total weight (kg)', inp), field('Bar', barSel)), out,
    h('p', { class: 'hint' }, `Plates you have: ${plates.map(kg).join(', ')} kg. Change them in Settings.`));
}

// ---------- Rest timer ----------
// Kept as an end time, so it's right even if the phone locks or the page reloads.

let timerTick = null, audioCtx = null, beep = null;
function timerState() { try { return JSON.parse(localStorage.getItem('kintore:timer') || 'null'); } catch { return null; } }
function saveTimer2(t) { try { if (t) localStorage.setItem('kintore:timer', JSON.stringify(t)); else localStorage.removeItem('kintore:timer'); } catch { /* */ } }
function startTimer(sec, name) {
  saveTimer2({ end: Date.now() + sec * 1000, total: sec, name });
  scheduleBeep(); syncPushTimer();
  drawTimer();
}
function stopTimer() { const had = !!timerState(); saveTimer2(null); cancelBeep(); if (had) syncPushTimer(); drawTimer(); }
function adjustTimer(by) {
  const t = timerState(); if (!t) return;
  t.end += by * 1000; t.total = Math.max(1, t.total + by);
  saveTimer2(t); scheduleBeep(); syncPushTimer(); drawTimer();
}
function cancelBeep() { if (beep) { try { beep.stop(); } catch { /* */ } beep = null; } }
function scheduleBeep() {
  // Booked ahead on the audio clock, so it still sounds if the browser slows the page down.
  cancelBeep();
  const t = timerState(); if (!t) return;
  try {
    audioCtx = audioCtx || new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === 'suspended') audioCtx.resume();
    const at = audioCtx.currentTime + Math.max(0, (t.end - Date.now()) / 1000);
    const osc = audioCtx.createOscillator(), gain = audioCtx.createGain();
    osc.frequency.value = 880; osc.connect(gain); gain.connect(audioCtx.destination);
    gain.gain.setValueAtTime(0, at);
    for (let i = 0; i < 3; i++) { gain.gain.setValueAtTime(0.25, at + i * 0.3); gain.gain.setValueAtTime(0, at + i * 0.3 + 0.15); }
    osc.start(at); osc.stop(at + 1);
    beep = osc;
  } catch { /* no sound available */ }
}
function drawTimer() {
  const box = document.getElementById('timer');
  const wrap = document.getElementById('wrap');
  const t = state.draft ? timerState() : null;
  clearInterval(timerTick);
  if (!t) { box.hidden = true; wrap.classList.remove('has-timer'); return; }
  box.hidden = false; wrap.classList.add('has-timer');
  const tEl = h('div', { class: 't' }), bar = h('div', { class: 'bar' }), k = h('div', { class: 'k' }, 'Rest');
  fill(box, h('div', { class: 'timer-in', role: 'timer', 'aria-label': 'Rest timer' },
    h('div', {}, k, tEl), h('div', { class: 'small', style: 'opacity:.8;overflow:hidden;text-overflow:ellipsis;white-space:nowrap' }, t.name || ''),
    h('button', { 'aria-label': 'Take 15 seconds off', onclick: () => adjustTimer(-15) }, '−15'),
    h('button', { 'aria-label': 'Add 15 seconds', onclick: () => adjustTimer(15) }, '+15'),
    h('button', { onclick: () => stopTimer() }, 'Skip'), bar));
  let buzzed = false;
  const upd = () => {
    const left = Math.round((t.end - Date.now()) / 1000);
    if (left > 0) {
      tEl.textContent = dur(left);
      bar.style.width = `${Math.max(0, Math.min(100, 100 - (left / t.total) * 100))}%`;
      box.classList.remove('over');
    } else {
      tEl.textContent = 'Go!'; k.textContent = 'Rest over'; bar.style.width = '100%';
      box.classList.add('over');
      if (!buzzed) { buzzed = true; if (navigator.vibrate) navigator.vibrate([200, 100, 200]); }
      if (left < -8) stopTimer();
    }
  };
  upd();
  timerTick = setInterval(upd, 250);
}

// ---------- Notifications ----------
// With these on, the server sends "Rest over" to this phone when the rest timer ends, even if the phone is
// locked or you're in another app (the beep only works while Kintore is open on screen).
// iPhones only allow this for apps added to the Home Screen and opened from there, on the https address.

function pushSupported() { return 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window && window.isSecureContext; }
function pushOn() { try { return pushSupported() && Notification.permission === 'granted' && localStorage.getItem('kintore:push') === '1'; } catch { return false; } }
function syncPushTimer() {
  if (!pushOn()) return;
  const t = timerState();
  const left = t ? (t.end - Date.now()) / 1000 : 0;
  (left > 0 ? api('/api/push/timer', { method: 'PUT', body: { in_sec: left, name: t.name || '' } })
    : api('/api/push/timer', { method: 'DELETE' })).catch(() => {});  // no signal: the beep still works on screen
}
function keyBytes(b64) {
  const s = atob(b64.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (b64.length % 4)) % 4));
  return Uint8Array.from(s, (c) => c.charCodeAt(0));
}
async function pushSubscription() {
  if (!pushSupported()) return null;
  const reg = await navigator.serviceWorker.ready;
  return reg.pushManager.getSubscription();
}
async function turnPushOn() {
  // Asked first, straight from the tap: iPhones only show the question in answer to a tap.
  const perm = await Notification.requestPermission();
  if (perm !== 'granted') throw new Error(perm === 'denied' ? 'Notifications are blocked for Kintore. Allow them in your phone\'s settings, then try again.' : 'Notifications weren\'t allowed.');
  const { key } = await api('/api/push');
  const reg = await navigator.serviceWorker.ready;
  let sub = await reg.pushManager.getSubscription();
  const want = keyBytes(key);
  const have = sub && sub.options && sub.options.applicationServerKey ? new Uint8Array(sub.options.applicationServerKey) : null;
  if (sub && have && (have.length !== want.length || have.some((b, i) => b !== want[i]))) { await sub.unsubscribe(); sub = null; }
  if (!sub) sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: want });
  await api('/api/push/subscribe', { method: 'POST', body: sub.toJSON() });
  try { localStorage.setItem('kintore:push', '1'); } catch { /* */ }
  syncPushTimer();
}
async function turnPushOff() {
  const sub = await pushSubscription().catch(() => null);
  if (sub) {
    await api('/api/push/unsubscribe', { method: 'POST', body: { endpoint: sub.endpoint } }).catch(() => {});
    await sub.unsubscribe().catch(() => {});
  }
  await api('/api/push/timer', { method: 'DELETE' }).catch(() => {});
  try { localStorage.removeItem('kintore:push'); } catch { /* */ }
}
// On opening the app, make sure the server still has this phone (the browser can change its push address).
async function refreshPush() {
  if (!pushOn()) return;
  try { const sub = await pushSubscription(); if (sub) await api('/api/push/subscribe', { method: 'POST', body: sub.toJSON() }); } catch { /* try again next time */ }
}
function notifyPage() {
  const box = h('div', { class: 'stack' });
  const httpsUrl = `https://${location.hostname}:8445`;
  const iphone = /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  const draw = async () => {
    if (!pushSupported()) {
      const steps = iphone
        ? [window.isSecureContext ? null : h('li', {}, 'Open Kintore on the secure address: ', h('b', {}, httpsUrl)),
          h('li', {}, 'Tap Share, then Add to Home Screen.'),
          h('li', {}, 'Open Kintore from the Home Screen icon and come back here.')]
        : [h('li', {}, 'Open Kintore on the secure address: ', h('b', {}, httpsUrl)), h('li', {}, 'Come back here and turn notifications on.')];
      fill(box, h('p', {}, 'Notifications can\'t be turned on here yet.'), h('ol', { class: 'hint', style: 'padding-left:20px;margin:0' }, steps.filter(Boolean)),
        h('p', { class: 'hint' }, iphone ? 'iPhones only let apps added to the Home Screen send notifications (iOS 16.4 or later).' : 'Browsers only allow notifications on secure (https) addresses.'));
      return;
    }
    if (Notification.permission === 'denied') {
      fill(box, h('p', {}, 'Notifications are blocked for Kintore.'),
        h('p', { class: 'hint' }, iphone ? 'Open your iPhone\'s Settings › Notifications › Kintore and turn on Allow Notifications, then come back here.' : 'Allow notifications for this site in your browser\'s settings, then come back here.'));
      return;
    }
    const on = pushOn() && !!(await pushSubscription().catch(() => null));
    fill(box,
      h('p', {}, on ? '✓ On for this phone. When your rest is over you\'ll get a notification, even if the phone is locked.' : 'Get a notification when your rest is over, even if the phone is locked or you\'re in another app.'),
      on ? h('button', { class: 'primary', onclick: async () => { await run(() => api('/api/push/test', { method: 'POST' }), 'Sent. It should arrive in a few seconds.'); } }, 'Send a test')
        : h('button', { class: 'primary', onclick: async () => { await run(turnPushOn, 'Notifications on.'); draw(); } }, 'Turn on notifications'),
      on ? h('button', { class: 'secondary', onclick: async () => { await run(turnPushOff, 'Notifications off.'); draw(); } }, 'Turn off') : null,
      h('p', { class: 'hint' }, 'This is set per phone, so turn it on on each one you use. The rest timer still beeps while Kintore is open.'));
  };
  draw();
  return box;
}

// ---------- Offline: workouts saved with no signal wait here and are sent later ----------

function outbox() { try { return JSON.parse(localStorage.getItem('kintore:outbox') || '[]'); } catch { return []; } }
function setOutbox(list) { try { localStorage.setItem('kintore:outbox', JSON.stringify(list)); } catch { /* */ } drawOffline(); }
let syncing = false;
async function syncOutbox() {
  const list = outbox();
  if (!list.length || syncing) return;
  syncing = true;
  let sent = 0;
  try {
    while (outbox().length) {
      const item = outbox()[0];
      try {
        await api('/api/workouts', { method: 'POST', body: item });
      } catch (e) {
        if (e instanceof OfflineError) break;
        toast(`Couldn't save "${item.title}": ${e.message}`);  // a real problem with it, so don't keep retrying
      }
      setOutbox(outbox().slice(1));
      sent++;
    }
  } finally { syncing = false; }
  if (sent && !outbox().length) { toast(`Back online: saved ${sent} workout${sent > 1 ? 's' : ''}.`); if (!state.draft) render(); }
}
function drawOffline() {
  let bar = document.getElementById('offline');
  const waiting = outbox().length;
  if (navigator.onLine && !waiting) { if (bar) bar.remove(); return; }
  if (!bar) { bar = h('div', { id: 'offline', class: 'offline', role: 'status' }); document.getElementById('top').after(bar); }
  bar.textContent = !navigator.onLine
    ? `No signal. Keep logging, it's saved on this phone.${waiting ? ` ${waiting} workout${waiting > 1 ? 's' : ''} waiting to upload.` : ''}`
    : `${waiting} workout${waiting > 1 ? 's' : ''} waiting to upload…`;
}
window.addEventListener('online', () => { drawOffline(); syncOutbox(); });
window.addEventListener('offline', drawOffline);
setInterval(() => { if (outbox().length) syncOutbox(); }, 30000);

// ---------- Finishing ----------

function finishWorkout() {
  const d = state.draft;
  const done = d.exercises.reduce((n, e) => n + e.sets.filter((x) => x.done).length, 0);
  const undone = d.exercises.reduce((n, e) => n + e.sets.filter((x) => !x.done).length, 0);
  if (!done) { toast('Tick at least one set first.'); return; }
  const title = h('input', { type: 'text', value: d.title, maxlength: 60 });
  const notes = h('textarea', { placeholder: 'How did it go?' }, d.notes || '');
  const upd = h('input', { type: 'checkbox' });
  const when = d.editing_id ? h('input', { type: 'datetime-local', value: d.started_at.slice(0, 16) }) : null;
  const length = d.editing_id ? h('input', { type: 'number', inputmode: 'numeric', min: 1, max: 600, value: d.duration_min || 60 }) : null;
  openSheet(d.editing_id ? 'Save changes' : 'Finish workout',
    field('Name', title), field('Notes', notes),
    when ? h('div', { class: 'grid2' }, field('Started', when), field('Minutes', length)) : null,
    undone && !d.editing_id ? h('p', { class: 'hint' }, `${undone} unticked set${undone > 1 ? 's' : ''} won't be saved.`) : null,
    d.routine_id && !d.editing_id ? h('label', { class: 'check' }, upd, 'Update the routine with today\'s exercises and set counts') : null,
    h('button', { class: 'primary', onclick: async (ev) => {
      ev.target.disabled = true;
      const exercises = d.exercises.map((e) => ({ ...e, sets: e.sets.filter((x) => d.editing_id || x.done).map((x) => ({ ...x, done: true })) }));
      let started = d.started_at, ended = localISO();
      if (d.editing_id) {
        started = `${when.value}:00`;
        ended = localISO(new Date(new Date(started).getTime() + (+length.value || 60) * 60000));
      }
      const payload = { title: title.value, notes: notes.value, routine_id: d.routine_id, started_at: started, ended_at: ended, exercises, update_routine: upd.checked };
      let w;
      try {
        w = await api(d.editing_id ? `/api/workouts/${d.editing_id}` : '/api/workouts', { method: d.editing_id ? 'PUT' : 'POST', body: payload });
      } catch (e) {
        ev.target.disabled = false;
        if (e instanceof OfflineError && !d.editing_id) {
          // No signal: keep it on the phone and send it when there is.
          setOutbox([...outbox(), payload]);
          await clearDraft();
          closeSheet();
          toast('No signal, so it\'s saved on this phone. It uploads by itself when you\'re back online.');
          setTab('train');
          return;
        }
        toast(e.message);
        return;
      }
      ev.target.disabled = false;
      const wasEdit = !!d.editing_id;
      await clearDraft();
      if (wasEdit) { closeSheet(); toast('Workout updated.'); setTab('history'); return; }
      showSummary(w);
      setTab('train');
    } }, d.editing_id ? 'Save changes' : 'Save workout'));
}

function showSummary(w) {
  openSheet('Workout saved',
    h('h3', { style: 'margin:0' }, w.title),
    h('div', { class: 'summary-big' },
      h('div', {}, h('div', { class: 'v' }, mins(w.duration_min)), h('div', { class: 'k' }, 'Time')),
      h('div', {}, h('div', { class: 'v' }, `${w.volume_kg.toLocaleString()} kg`), h('div', { class: 'k' }, 'Volume')),
      h('div', {}, h('div', { class: 'v' }, String(w.set_count)), h('div', { class: 'k' }, 'Sets'))),
    w.prs.length ? h('div', { class: 'pr-list' }, h('b', {}, `🏆 ${w.prs.length} new record${w.prs.length > 1 ? 's' : ''}`),
      w.prs.map((p) => h('div', { class: 'pr-item' }, h('b', {}, p.exercise), `${p.record}: ${prValue(p.key, p.value)} (was ${prValue(p.key, p.previous)})`)))
      : h('p', { class: 'hint' }, 'No new records this time. Consistency is what counts.'),
    h('p', { class: 'hint' }, w.yotei === 'ticked' ? '✓ Ticked off in Yotei.' : w.yotei === 'failed' ? 'Couldn\'t reach Yotei to tick it off. Tick it there by hand.' : ''),
    h('button', { class: 'primary', onclick: closeSheet }, 'Done'));
}
function prValue(key, v) {
  if (key === 'most_reps') return `${v} reps`;
  if (key === 'longest') return dur(v);
  if (key === 'farthest') return `${kg(v)} km`;
  return `${kg(v)} kg`;
}

// ---------- Calendar ----------

let calMonth = null;
async function calendarCard() {
  const box = h('div', { class: 'card cal-card' }, h('p', { class: 'hint' }, 'Loading calendar…'));
  const draw = async () => {
    const now = new Date();
    calMonth = calMonth || `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
    let d;
    try { d = await api(`/api/calendar?month=${calMonth}`); } catch (e) { fill(box, h('p', { class: 'hint' }, e.message)); return; }
    const [y, m] = calMonth.split('-').map(Number);
    const first = new Date(y, m - 1, 1), daysIn = new Date(y, m, 0).getDate();
    const lead = (first.getDay() + 6) % 7;  // Monday first
    const today = localISO().slice(0, 10);
    const move = (by) => { const t = new Date(y, m - 1 + by, 1); calMonth = `${t.getFullYear()}-${String(t.getMonth() + 1).padStart(2, '0')}`; draw(); };
    const cells = [];
    for (let i = 0; i < lead; i++) cells.push(h('span', { class: 'cal-day empty' }));
    for (let day = 1; day <= daysIn; day++) {
      const iso = `${calMonth}-${String(day).padStart(2, '0')}`;
      const ws = d.days[iso] || [];
      cells.push(h('button', { class: `cal-day${ws.length ? ' has' : ''}${iso === today ? ' today' : ''}`, disabled: !ws.length,
        'aria-label': `${day} ${MONTHS[m - 1]}${ws.length ? `: ${ws.map((w) => w.title).join(', ')}` : ''}`,
        onclick: () => (ws.length === 1 ? showWorkout(ws[0].id) : openSheet(niceDate(iso),
          ws.map((w) => h('button', { class: 'secondary', onclick: () => showWorkout(w.id) }, `${w.time} · ${w.title}`)))) },
      String(day), ws.length > 1 ? h('span', { class: 'cal-n' }, String(ws.length)) : null));
    }
    const isNow = calMonth === `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}`;
    fill(box,
      h('div', { class: 'row between' },
        h('button', { class: 'icon-btn', 'aria-label': 'Previous month', onclick: () => move(-1) }, '‹'),
        h('div', { style: 'text-align:center' }, h('b', {}, `${['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'][m - 1]} ${y}`),
          h('div', { class: 'small muted' }, `${d.workouts} workout${d.workouts === 1 ? '' : 's'}`)),
        h('button', { class: 'icon-btn', 'aria-label': 'Next month', disabled: isNow, onclick: () => move(1) }, '›')),
      h('div', { class: 'cal' }, ['M', 'T', 'W', 'T', 'F', 'S', 'S'].map((x) => h('span', { class: 'cal-head' }, x)), cells));
  };
  draw();
  return box;
}

// ---------- History ----------

async function renderHistory(more = false) {
  if (!more) {
    fill(view, h('p', { class: 'empty' }, 'Loading…'));
    try {
      const r = await api('/api/workouts?limit=20');
      state.history = r.workouts; state.historyTotal = r.total;
    } catch (e) { fill(view, h('p', { class: 'empty' }, e.message)); return; }
  }
  if (state.tab !== 'history') return;
  if (!state.history.length) {
    fill(view, h('p', { class: 'empty' }, 'No workouts yet. Finish one, or bring your Hevy history in from Settings.'),
      h('button', { class: 'secondary', onclick: openSettings }, 'Import from Hevy'));
    return;
  }
  const parts = [await calendarCard()];
  let month = '';
  for (const w of state.history) {
    const m = `${MONTHS[+w.started_at.slice(5, 7) - 1]} ${w.started_at.slice(0, 4)}`;
    if (m !== month) { month = m; parts.push(h('div', { class: 'month' }, m)); }
    parts.push(h('button', { class: 'workout', style: 'margin-bottom:8px', onclick: () => showWorkout(w.id) },
      h('div', { class: 'row between' }, h('h3', {}, w.title), h('span', { class: 'row', style: 'gap:4px' },
        w.prs ? h('span', { class: 'pill pr' }, `🏆 ${w.prs}`) : null,
        w.likes ? h('span', { class: 'pill' }, `♥ ${w.likes}`) : null, w.comment_count ? h('span', { class: 'pill' }, `💬 ${w.comment_count}`) : null)),
      h('div', { class: 'meta' }, h('span', {}, niceDate(w.started_at)), h('span', {}, mins(w.duration_min)),
        w.volume_kg ? h('span', {}, `${w.volume_kg.toLocaleString()} kg`) : null, h('span', {}, `${w.set_count} sets`)),
      h('ul', {}, w.exercises.slice(0, 5).map((e) => h('li', {}, `${e.sets.filter((x) => x.set_type !== 'warmup').length} × ${e.name}`)),
        w.exercises.length > 5 ? h('li', { class: 'muted' }, `+ ${w.exercises.length - 5} more`) : null)));
  }
  if (state.history.length < state.historyTotal) {
    parts.push(h('button', { class: 'secondary', onclick: async (ev) => {
      ev.target.disabled = true;
      const last = state.history[state.history.length - 1].started_at;
      const r = await run(() => api(`/api/workouts?limit=20&before=${encodeURIComponent(last)}`));
      if (r) { state.history.push(...r.workouts); renderHistory(true); }
    } }, `Show more (${state.historyTotal - state.history.length} left)`));
  }
  fill(view, ...parts);
}

async function showWorkout(id) {
  const w = await run(() => api(`/api/workouts/${id}`));
  if (!w) return;
  const prBy = {};
  for (const p of w.prs) (prBy[p.exercise] = prBy[p.exercise] || []).push(p);
  openSheet(w.mine ? w.title : `${w.user_name}: ${w.title}`,
    h('div', { class: 'meta muted small' }, `${niceDate(w.started_at)} at ${w.started_at.slice(11, 16)} · ${mins(w.duration_min)} · ${w.volume_kg.toLocaleString()} kg · ${w.set_count} sets${w.source === 'hevy' ? ' · from Hevy' : ''}`),
    w.notes ? h('p', { style: 'margin:0' }, w.notes) : null,
    w.exercises.map((e) => {
      let n = 0;
      return h('div', { class: 'detail-ex' },
        h('h4', {}, h('button', { class: 'link', style: 'padding:0;min-height:0;font-size:15px', onclick: () => showExercise(e.exercise_id) }, e.name)),
        e.superset ? h('span', { class: 'ss-tag', style: `--ss:${ssColour(e.superset)}` }, `Superset ${e.superset}`) : null,
        e.notes ? h('p', { class: 'hint', style: 'margin-bottom:4px' }, e.notes) : null,
        e.sets.map((x) => {
          if (x.set_type !== 'warmup') n++;
          return h('div', { class: 'set-line' }, h('span', { class: 'no' }, SET_LABEL[x.set_type] || String(n)), h('span', {}, setText(x)),
            h('span', { class: 'muted small' }, e.kind === 'weight' && x.reps && x.reps <= 12 && x.weight_kg ? `~${kg(Math.round(x.weight_kg * (1 + x.reps / 30)))} 1RM` : ''));
        }),
        (prBy[e.name] || []).map((p) => h('span', { class: 'pill pr', style: 'margin:4px 4px 0 0' }, `🏆 ${p.record}`)));
    }),
    socialBlock(w),
    h('button', { class: 'primary', onclick: () => repeatWorkout(w) }, w.mine ? 'Do this workout again' : 'Do this workout'),
    h('div', { class: w.mine ? 'btn-row' : '' },
      w.mine ? h('button', { class: 'secondary', onclick: () => editWorkout(w) }, 'Edit') : null,
      h('button', { class: 'secondary', onclick: async () => {
        const name = prompt('Name for the new routine', w.title);
        if (!name) return;
        if (await run(() => api(`/api/workouts/${w.id}/routine`, { method: 'POST', body: { name } }), 'Saved to your routines.')) closeSheet();
      } }, w.mine ? 'Save as routine' : 'Save as my routine')),
    w.mine ? h('button', { class: 'danger', onclick: async () => {
      if (!confirm('Delete this workout for good?')) return;
      if (await run(() => api(`/api/workouts/${w.id}`, { method: 'DELETE' }), 'Workout deleted.') !== undefined) { closeSheet(); renderHistory(); }
    } }, 'Delete workout') : null);
}

// Likes and comments under a workout.
function socialBlock(w) {
  const box = h('div', { class: 'stack', style: 'border-top:1px solid var(--line);padding-top:10px' });
  const draw = () => {
    const likeBtn = h('button', { class: 'secondary', 'aria-pressed': String(w.liked), style: w.liked ? 'background:var(--accent-soft);color:var(--accent-text);border-color:transparent' : null,
      onclick: async () => {
        const r = await run(() => api(`/api/workouts/${w.id}/like`, { method: w.liked ? 'DELETE' : 'PUT' }));
        if (!r) return;
        w.liked = r.liked; w.likes = r.likes;
        w.liked_by = r.liked ? [...new Set([...(w.liked_by || []), state.me.display_name])] : (w.liked_by || []).filter((n) => n !== state.me.display_name);
        draw();
      } }, `${w.liked ? '♥' : '♡'} ${w.liked ? 'Liked' : 'Like'}${w.likes ? ` · ${w.likes}` : ''}`);
    const input = h('input', { class: 'search', type: 'text', placeholder: 'Add a comment', maxlength: 500, 'aria-label': 'Comment' });
    const send = async () => {
      if (!input.value.trim()) return;
      const r = await run(() => api(`/api/workouts/${w.id}/comments`, { method: 'POST', body: { text: input.value } }));
      if (r) { w.comments = r.comments; w.comment_count = r.comment_count; draw(); }
    };
    input.addEventListener('keydown', (ev) => { if (ev.key === 'Enter') send(); });
    fill(box, likeBtn,
      w.liked_by && w.liked_by.length ? h('div', { class: 'small muted' }, `Liked by ${w.liked_by.join(', ')}`) : null,
      (w.comments || []).map((c) => h('div', { class: 'comment' }, h('b', {}, c.user_name), c.text,
        c.can_delete ? h('button', { class: 'del', 'aria-label': 'Delete comment', onclick: async () => {
          if (await run(() => api(`/api/comments/${c.id}`, { method: 'DELETE' })) !== undefined) { w.comments = w.comments.filter((x) => x !== c); draw(); }
        } }, '✕') : null)),
      h('div', { class: 'copy-box' }, input, h('button', { class: 'primary', onclick: send }, 'Send')));
  };
  draw();
  return box;
}

async function repeatWorkout(w) {
  if (state.draft && !confirm('You have a workout going. Throw it away and start this one?')) return;
  let prev = {};
  try { prev = await api(`/api/previous?ids=${w.exercises.map((e) => e.exercise_id).join(',')}`); } catch { /* */ }
  setDraft({ title: w.title, routine_id: w.routine_id, started_at: localISO(), notes: '',
    exercises: w.exercises.map((e) => {
      const ex = exById(e.exercise_id) || {};
      return { exercise_id: e.exercise_id, name: e.name, kind: e.kind, muscle: e.muscle, rest_sec: ex.rest_sec ?? 90, target_reps: null, notes: e.notes || '', superset: e.superset,
        previous: prev[e.exercise_id] || [], sets: e.sets.map((x) => blankSet(x.set_type)) };
    }) });
  closeSheet(); setTab('train');
}
function editWorkout(w) {
  if (state.draft && !confirm('You have a workout going. Throw it away to edit this one?')) return;
  setDraft({ editing_id: w.id, title: w.title, routine_id: w.routine_id, started_at: w.started_at, duration_min: w.duration_min, notes: w.notes || '',
    exercises: w.exercises.map((e) => ({ exercise_id: e.exercise_id, name: e.name, kind: e.kind, muscle: e.muscle, rest_sec: 0, target_reps: null, superset: e.superset,
      notes: e.notes || '', previous: [], sets: e.sets.map((x) => ({ ...x, done: true })) })) });
  closeSheet(); setTab('train');
}

// ---------- Exercises ----------

function renderExercises() {
  const q = h('input', { class: 'search', type: 'search', placeholder: 'Search exercises', value: state.exFilter.q, 'aria-label': 'Search exercises' });
  const chips = h('div', { class: 'chips' });
  const list = h('div', { class: 'ex-list' });
  const drawChips = () => fill(chips, ...['All', 'Done before', ...state.muscles].map((m) =>
    h('button', { class: 'chip', 'aria-pressed': String(m === state.exFilter.muscle), onclick: () => { state.exFilter.muscle = m; drawChips(); draw(); } }, m)));
  const draw = () => {
    const term = state.exFilter.q.trim().toLowerCase(), m = state.exFilter.muscle;
    const found = state.exercises.filter((e) => (m === 'All' || (m === 'Done before' ? e.times > 0 : e.muscle === m)) && (!term || e.name.toLowerCase().includes(term)));
    fill(list, ...found.map((e) => h('button', { class: 'ex-row', onclick: () => showExercise(e.id) },
      thumb(e.name),
      h('span', { class: 'txt' }, h('div', { class: 'name' }, e.name),
        h('div', { class: 'sub' }, `${e.muscle} · ${e.equipment}${e.times ? ` · ${e.times} workout${e.times > 1 ? 's' : ''}, last ${niceDate(e.last_done)}` : ''}`)))));
    if (!found.length) list.append(h('div', { class: 'empty' }, 'Nothing matches.'));
  };
  q.addEventListener('input', () => { state.exFilter.q = q.value; draw(); });
  drawChips(); draw();
  fill(view, q, h('div', { style: 'height:8px' }), chips, list,
    h('button', { class: 'secondary', style: 'margin-top:12px', onclick: () => newExercise(() => { closeSheet(); renderExercises(); }) }, '+ New exercise'));
}

function lineChart(points, opts = {}) {
  // points: [{x: 'YYYY-MM-DD', y: number}]
  const W = 340, H = 170, L = 38, R = 10, T = 12, B = 24;
  const svg = s('svg', { class: 'chart', viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': opts.label || 'Progress chart' });
  const byDay = new Map();  // two sessions on one day: keep the better one
  for (const p of points) if (!byDay.has(p.x) || p.y > byDay.get(p.x).y) byDay.set(p.x, p);
  points = [...byDay.values()];
  if (points.length < 2) {
    svg.append(s('text', { class: 'lbl', x: W / 2, y: H / 2, 'text-anchor': 'middle' }, points.length ? 'One session so far. The graph fills in as you go.' : 'Nothing to show yet.'));
    return svg;
  }
  const xs = points.map((p) => new Date(`${p.x}T12:00:00`).getTime());
  const ys = points.map((p) => p.y);
  let lo = Math.min(...ys), hi = Math.max(...ys);
  if (lo === hi) { lo -= 1; hi += 1; }
  const padY = (hi - lo) * 0.1; lo = Math.max(0, lo - padY); hi += padY;
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  const X = (t) => L + ((t - x0) / (x1 - x0 || 1)) * (W - L - R);
  const Y = (v) => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
  for (let i = 0; i <= 3; i++) {
    const v = lo + ((hi - lo) * i) / 3;
    svg.append(s('line', { class: 'grid', x1: L, x2: W - R, y1: Y(v), y2: Y(v) }),
      s('text', { class: 'lbl', x: L - 6, y: Y(v) + 4, 'text-anchor': 'end' }, opts.fmt ? opts.fmt(v) : String(Math.round(v))));
  }
  const pts = points.map((p, i) => [X(xs[i]), Y(p.y)]);
  svg.append(s('path', { class: 'area', d: `M${pts[0][0]},${H - B} ${pts.map((p) => `L${p[0]},${p[1]}`).join(' ')} L${pts[pts.length - 1][0]},${H - B}Z` }),
    s('path', { class: 'line', d: `M${pts.map((p) => p.join(',')).join(' L')}` }));
  if (points.length <= 40) for (const p of pts) svg.append(s('circle', { class: 'dot', cx: p[0], cy: p[1], r: 3 }));
  const lab = (t) => { const d = new Date(t); return `${d.getDate()} ${MONTHS[d.getMonth()]}${new Date(x0).getFullYear() !== new Date(x1).getFullYear() ? ` ${String(d.getFullYear()).slice(2)}` : ''}`; };
  svg.append(s('text', { class: 'lbl', x: L, y: H - 6 }, lab(x0)), s('text', { class: 'lbl', x: W - R, y: H - 6, 'text-anchor': 'end' }, lab(x1)));
  return svg;
}

async function showExercise(id) {
  const d = await run(() => api(`/api/exercises/${id}/history`));
  if (!d) return;
  const ex = d.exercise;
  const metrics = ex.kind === 'weight' ? [['e1rm', 'Best 1RM'], ['heaviest', 'Heaviest'], ['volume', 'Volume'], ['total_reps', 'Reps']]
    : ex.kind === 'duration' ? [['longest', 'Longest']] : ex.kind === 'distance' ? [['farthest', 'Distance']]
      : [['most_reps', 'Most reps'], ['total_reps', 'Total reps'], ['heaviest', 'Added kg']];
  let metric = metrics[0][0], range = 'all';
  const chartBox = h('div');
  const seg = h('div', { class: 'seg' });
  const rangeSeg = h('div', { class: 'seg' });
  const fmtFor = (k) => (k === 'longest' ? (v) => dur(v) : (v) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : `${Math.round(v)}`));
  const draw = () => {
    fill(seg, ...metrics.map(([k, l]) => h('button', { 'aria-pressed': String(k === metric), onclick: () => { metric = k; draw(); } }, l)));
    fill(rangeSeg, ...[['3m', '3 months'], ['1y', 'Year'], ['all', 'All time']].map(([k, l]) => h('button', { 'aria-pressed': String(k === range), onclick: () => { range = k; draw(); } }, l)));
    const cut = range === 'all' ? '' : new Date(Date.now() - (range === '3m' ? 91 : 365) * 864e5).toISOString().slice(0, 10);
    const pts = d.sessions.filter((x) => x.date >= cut && x[metric] != null && x[metric] !== 0).map((x) => ({ x: x.date, y: x[metric] }));
    fill(chartBox, lineChart(pts, { fmt: fmtFor(metric), label: `${ex.name} progress` }));
  };
  draw();
  const recs = Object.entries(d.records);
  const form = exerciseForm(ex);
  const m = media[ex.name];
  let howto = null;
  if (m) {
    // The two photos are the start and end of the movement, so swap between them like a slow animation.
    const img = h('img', { src: `/exercises/${m.images[0]}`, alt: `${ex.name}, start and end positions` });
    let i = 0;
    const flip = m.images.length > 1 ? setInterval(() => {
      if (!document.body.contains(img)) { clearInterval(flip); return; }
      i = 1 - i; img.src = `/exercises/${m.images[i]}`;
    }, 1200) : null;
    howto = h('div', { class: 'howto' }, h('div', { class: 'howto-img' }, img),
      h('details', { open: d.sessions.length ? null : true }, h('summary', {}, 'How to do it'),
        h('ol', {}, m.steps.map((t) => h('li', {}, t))),
        m.also.length ? h('p', { class: 'hint' }, `Also works: ${m.also.join(', ')}.`) : null,
        h('p', { class: 'hint small' }, 'Photos and steps: free-exercise-db (public domain).')));
  }
  openSheet(ex.name,
    h('div', { class: 'small muted' }, `${ex.muscle} · ${ex.equipment} · ${d.sessions.length} workout${d.sessions.length === 1 ? '' : 's'}`),
    howto,
    d.sessions.length ? [seg, h('div', { class: 'card', style: 'padding:10px' }, chartBox), rangeSeg] : h('p', { class: 'empty' }, 'Not done yet. Records and graphs show up after your first workout with it.'),
    recs.length ? [h('div', { class: 'section-title' }, 'Records'),
      h('div', { class: 'records' }, recs.map(([k, r]) => h('div', { class: 'record' }, h('div', { class: 'k' }, r.name), h('div', { class: 'v' }, prValue(k, r.value)), h('div', { class: 'd' }, niceDate(r.date)))))] : null,
    d.rep_records.length ? [h('div', { class: 'section-title' }, 'Best weight for each rep count'),
      h('table', { class: 'mini' }, h('thead', {}, h('tr', {}, h('th', {}, 'Reps'), h('th', {}, 'Weight'), h('th', {}, 'Date'))),
        h('tbody', {}, d.rep_records.map((r) => h('tr', {}, h('td', {}, String(r.reps)), h('td', {}, `${kg(r.weight_kg)} kg`), h('td', { class: 'muted' }, niceDate(r.date))))))] : null,
    d.sessions.length ? [h('div', { class: 'section-title' }, 'Recent'),
      d.sessions.slice(-8).reverse().map((x) => h('div', { class: 'measure-row' }, h('span', {}, niceDate(x.date)),
        h('span', { class: 'muted', style: 'text-align:right' }, x.sets.filter((y) => y.set_type !== 'warmup').map(setText).join(', '))))] : null,
    h('div', { class: 'section-title' }, 'Details'), ...form.els,
    h('button', { class: 'primary', onclick: async () => {
      if (await run(() => api(`/api/exercises/${ex.id}`, { method: 'PUT', body: form.values() }), 'Saved.')) { await loadExercises(); if (state.tab === 'exercises') renderExercises(); }
    } }, 'Save details'),
    !d.sessions.length ? h('button', { class: 'danger', onclick: async () => {
      if (!confirm(`Delete ${ex.name}?`)) return;
      if (await run(() => api(`/api/exercises/${ex.id}`, { method: 'DELETE' }), 'Deleted.') !== undefined) { await loadExercises(); closeSheet(); render(); }
    } }, 'Delete exercise') : null);
}

// ---------- Body ----------

const MEASURE_LABELS = { weight_kg: ['Body weight', 'kg'], body_fat: ['Body fat', '%'], waist_cm: ['Waist', 'cm'], chest_cm: ['Chest', 'cm'],
  arm_cm: ['Arm', 'cm'], thigh_cm: ['Thigh', 'cm'], neck_cm: ['Neck', 'cm'], hips_cm: ['Hips', 'cm'] };

async function renderBody() {
  let ms, photos;
  try { [ms, photos] = await Promise.all([api('/api/measurements'), api('/api/photos')]); } catch (e) { fill(view, h('p', { class: 'empty' }, e.message)); return; }
  if (state.tab !== 'body') return;
  const have = Object.keys(MEASURE_LABELS).filter((k) => ms.some((m) => m[k] != null));
  let metric = have[0] || 'weight_kg';
  const chartBox = h('div'), seg = h('div', { class: 'chips' });
  const draw = () => {
    fill(seg, ...have.map((k) => h('button', { class: 'chip', 'aria-pressed': String(k === metric), onclick: () => { metric = k; draw(); } }, MEASURE_LABELS[k][0])));
    const pts = ms.filter((m) => m[metric] != null).map((m) => ({ x: m.date, y: m[metric] })).reverse();
    fill(chartBox, lineChart(pts, { fmt: (v) => v.toFixed(v < 100 ? 1 : 0), label: MEASURE_LABELS[metric][0] }));
  };
  draw();
  const latest = (k) => ms.find((m) => m[k] != null);
  const w = latest('weight_kg');
  const older = w ? ms.find((m) => m.weight_kg != null && m.date <= new Date(new Date(w.date).getTime() - 28 * 864e5).toISOString().slice(0, 10)) : null;

  const selected = [];
  const grid = h('div', { class: 'photos' });
  const compareBtn = h('button', { class: 'secondary', disabled: true, onclick: () => {
    const [a, b] = selected.map((id) => photos.find((p) => p.id === id)).sort((x, y) => x.date.localeCompare(y.date));
    openSheet('Compare', h('div', { class: 'compare' },
      [a, b].map((p) => h('figure', {}, h('img', { src: `/api/photos/${p.id}/image`, alt: `${p.pose} photo, ${niceDate(p.date)}` }), h('figcaption', {}, `${niceDate(p.date)} · ${p.pose}`)))),
    h('p', { class: 'hint', style: 'text-align:center' }, `${Math.round((new Date(b.date) - new Date(a.date)) / 864e5)} days apart`));
  } }, 'Pick two photos to compare');
  const drawPhotos = () => fill(grid, ...photos.map((p) => h('button', { class: `photo${selected.includes(p.id) ? ' sel' : ''}`, 'aria-label': `${p.pose} photo, ${niceDate(p.date)}`, onclick: () => {
    if (selected.includes(p.id)) selected.splice(selected.indexOf(p.id), 1);
    else { selected.push(p.id); if (selected.length > 2) selected.shift(); }
    compareBtn.disabled = selected.length !== 2;
    compareBtn.textContent = selected.length === 2 ? 'Compare these two' : 'Pick two photos to compare';
    drawPhotos();
  }, ondblclick: () => photoSheet(p) }, h('img', { src: `/api/photos/${p.id}/image`, alt: '', loading: 'lazy' }), h('span', { class: 'cap' }, `${niceDate(p.date)} · ${p.pose}`))));
  drawPhotos();

  const fileInp = h('input', { type: 'file', accept: 'image/*', multiple: true, hidden: true });
  fileInp.addEventListener('change', () => uploadPhotos([...fileInp.files]));

  fill(view, 
    h('div', { class: 'stats-row' },
      h('div', { class: 'stat' }, h('div', { class: 'k' }, 'Weight'), h('div', { class: 'v' }, w ? `${kg(w.weight_kg)} kg` : '—')),
      h('div', { class: 'stat' }, h('div', { class: 'k' }, '4 weeks'), h('div', { class: 'v' }, w && older ? `${w.weight_kg - older.weight_kg >= 0 ? '+' : ''}${(w.weight_kg - older.weight_kg).toFixed(1)}` : '—')),
      h('div', { class: 'stat' }, h('div', { class: 'k' }, 'Body fat'), h('div', { class: 'v' }, latest('body_fat') ? `${kg(latest('body_fat').body_fat)}%` : '—'))),
    h('button', { class: 'primary', style: 'margin-top:10px', onclick: () => measureSheet(null, ms[0]) }, '+ Log measurements'),
    have.length ? [h('div', { class: 'section-title' }, 'Progress'), seg, h('div', { class: 'card', style: 'padding:10px' }, chartBox)] : null,
    h('div', { class: 'row between', style: 'margin:22px 2px 8px' }, h('div', { class: 'section-title', style: 'margin:0' }, 'Photos'),
      h('button', { class: 'link', onclick: () => fileInp.click() }, '+ Add photos')), fileInp,
    photos.length ? [grid, h('p', { class: 'hint', style: 'margin:8px 2px' }, 'Tap two to compare. Double-tap one to change or delete it. Photos stay on your server, with location data removed.'), compareBtn]
      : h('p', { class: 'empty' }, 'No photos yet. Same spot, same light, every few weeks works best.'),
    ms.length ? [h('div', { class: 'section-title' }, 'Log'),
      h('div', { class: 'card' }, ms.slice(0, 30).map((m) => h('button', { class: 'measure-row', style: 'width:100%;border-left:0;border-right:0;border-bottom:0;background:none;text-align:left', onclick: () => measureSheet(m) },
        h('b', {}, niceDate(m.date)),
        h('span', { class: 'muted', style: 'text-align:right' }, Object.keys(MEASURE_LABELS).filter((k) => m[k] != null).map((k) => `${MEASURE_LABELS[k][0]} ${kg(m[k])}${MEASURE_LABELS[k][1] === '%' ? '%' : ` ${MEASURE_LABELS[k][1]}`}`).join(' · ')))))] : null);
}

function measureSheet(m, last) {
  const today = localISO().slice(0, 10);
  const date = h('input', { type: 'date', value: m ? m.date : today });
  const inputs = {};
  for (const k of Object.keys(MEASURE_LABELS)) inputs[k] = h('input', { type: 'number', inputmode: 'decimal', step: '0.1', value: m ? m[k] ?? '' : '', placeholder: !m && last && last[k] != null ? kg(last[k]) : '' });
  openSheet(m ? 'Edit measurements' : 'Log measurements', field('Date', date),
    h('div', { class: 'grid2' }, Object.entries(MEASURE_LABELS).map(([k, [l, u]]) => field(`${l} (${u})`, inputs[k]))),
    h('p', { class: 'hint' }, 'Fill in whatever you measured. Greyed numbers are last time\'s.'),
    h('button', { class: 'primary', onclick: async () => {
      const payload = { date: date.value };
      for (const k of Object.keys(inputs)) payload[k] = inputs[k].value === '' ? null : inputs[k].value;
      if (await run(() => api(m ? `/api/measurements/${m.id}` : '/api/measurements', { method: m ? 'PUT' : 'POST', body: payload }), 'Saved.')) { closeSheet(); renderBody(); }
    } }, 'Save'),
    m ? h('button', { class: 'danger', onclick: async () => {
      if (!confirm('Delete this entry?')) return;
      if (await run(() => api(`/api/measurements/${m.id}`, { method: 'DELETE' }), 'Deleted.') !== undefined) { closeSheet(); renderBody(); }
    } }, 'Delete entry') : null);
}

async function uploadPhotos(files) {
  if (!files.length) return;
  const pose = select(['Front', 'Side', 'Back', 'Other'], 'Front');
  const date = h('input', { type: 'date', value: localISO().slice(0, 10) });
  openSheet(`Add ${files.length} photo${files.length > 1 ? 's' : ''}`, h('div', { class: 'grid2' }, field('Date', date), field('Pose', pose)),
    h('button', { class: 'primary', onclick: async (ev) => {
      ev.target.disabled = true; ev.target.textContent = 'Uploading…';
      let ok = 0;
      for (const f of files) {
        const form = new FormData();
        form.append('photo', f); form.append('date', date.value); form.append('pose', pose.value);
        if (await run(() => api('/api/photos', { method: 'POST', form }))) ok++;
      }
      toast(`${ok} photo${ok === 1 ? '' : 's'} added.`);
      closeSheet(); renderBody();
    } }, 'Upload'));
}
function photoSheet(p) {
  openSheet(`${niceDate(p.date)} · ${p.pose}`, h('img', { src: `/api/photos/${p.id}/image`, alt: `${p.pose} photo`, style: 'width:100%;border-radius:12px' }),
    h('button', { class: 'danger', onclick: async () => {
      if (!confirm('Delete this photo for good?')) return;
      if (await run(() => api(`/api/photos/${p.id}`, { method: 'DELETE' }), 'Photo deleted.') !== undefined) { closeSheet(); renderBody(); }
    } }, 'Delete photo'));
}


// ---------- Social ----------

function ago(iso) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 60) return mins <= 1 ? 'just now' : `${mins} min ago`;
  if (mins < 24 * 60) return `${Math.round(mins / 60)}h ago`;
  if (mins < 7 * 24 * 60) return `${Math.round(mins / 1440)}d ago`;
  return niceDate(iso);
}
const avatar = (name) => h('span', { class: 'avatar', 'aria-hidden': 'true' }, (name || '?').trim().charAt(0).toUpperCase());

function postCard(w) {
  const best = w.exercises.slice(0, 4).map((e) => {
    const top = [...e.sets].filter((x) => x.set_type !== 'warmup').sort((a, b) => (b.weight_kg || 0) - (a.weight_kg || 0))[0] || e.sets[0];
    return h('li', {}, `${e.sets.filter((x) => x.set_type !== 'warmup').length} × ${e.name.replace(/ \(.*\)/, '')}`, h('span', { class: 'muted' }, ` · ${setText(top)}`));
  });
  const likeBtn = h('button', { 'aria-pressed': String(w.liked), onclick: async () => {
    const r = await run(() => api(`/api/workouts/${w.id}/like`, { method: w.liked ? 'DELETE' : 'PUT' }));
    if (!r) return;
    w.liked = r.liked; w.likes = r.likes;
    likeBtn.setAttribute('aria-pressed', String(w.liked));
    likeBtn.textContent = `${w.liked ? '♥' : '♡'} ${w.likes || 'Like'}`;
  } }, `${w.liked ? '♥' : '♡'} ${w.likes || 'Like'}`);
  return h('article', { class: 'post' },
    h('div', { class: 'post-head' }, avatar(w.user_name),
      h('div', {}, h('div', { class: 'who' }, w.mine ? `${w.user_name} (you)` : w.user_name), h('div', { class: 'when' }, ago(w.ended_at)))),
    h('button', { class: 'open', onclick: () => showWorkout(w.id) },
      h('h3', {}, w.title),
      h('div', { class: 'meta muted small', style: 'display:flex;gap:12px;flex-wrap:wrap' }, h('span', {}, mins(w.duration_min)),
        w.volume_kg ? h('span', {}, `${w.volume_kg.toLocaleString()} kg`) : null, h('span', {}, `${w.set_count} sets`)),
      h('ul', { style: 'margin:0;padding:0;list-style:none;font-size:14px;display:flex;flex-direction:column;gap:2px' }, best,
        w.exercises.length > 4 ? h('li', { class: 'muted' }, `+ ${w.exercises.length - 4} more`) : null),
      w.prs.length ? h('div', { class: 'row', style: 'flex-wrap:wrap;gap:4px' },
        w.prs.slice(0, 3).map((p) => h('span', { class: 'pill pr' }, `🏆 ${p.exercise.replace(/ \(.*\)/, '')}: ${prValue(p.key, p.value)}`))) : null),
    w.comments.length ? h('div', { class: 'stack', style: 'gap:4px' }, w.comments.map((c) => h('div', { class: 'comment' }, h('b', {}, c.user_name), c.text))) : null,
    h('div', { class: 'post-actions' }, likeBtn,
      h('button', { onclick: () => showWorkout(w.id) }, `💬 ${w.comment_count || 'Comment'}`)));
}

async function renderSocial(more = false) {
  const seg = h('div', { class: 'seg', style: 'margin-bottom:12px' },
    [['feed', 'Feed'], ['people', 'People']].map(([k, l]) => h('button', { 'aria-pressed': String(state.socialView === k),
      onclick: () => { state.socialView = k; renderSocial(); } }, l)));
  if (state.socialView === 'people') {
    fill(view, seg, h('p', { class: 'empty' }, 'Loading…'));
    let ppl;
    try { ppl = await api('/api/people'); } catch (e) { fill(view, seg, h('p', { class: 'empty' }, e.message)); return; }
    if (state.tab !== 'social') return;
    fill(view, seg, h('div', { class: 'ex-list' }, ppl.map((u) => h('button', { class: 'person', onclick: () => showPerson(u.id) }, avatar(u.display_name),
      h('span', { class: 'txt' }, h('div', { class: 'name', style: 'font-weight:700' }, u.me ? `${u.display_name} (you)` : u.display_name),
        h('div', { class: 'small muted' }, `${u.this_week} this week · ${u.workouts} in total${u.last_workout ? ` · last ${ago(u.last_workout)}` : ''}`))))),
    ppl.length < 2 ? h('p', { class: 'hint', style: 'margin:12px 2px' }, state.me && state.me.is_admin
      ? 'Just you so far. Invite mates from Settings › People; they need to be on your Tailscale.'
      : 'Just you so far.') : null);
    return;
  }
  if (!more) {
    fill(view, seg, h('p', { class: 'empty' }, 'Loading…'));
    try { state.feed = (await api('/api/feed?limit=15')).workouts; } catch (e) { fill(view, seg, h('p', { class: 'empty' }, e.message)); return; }
  }
  if (state.tab !== 'social') return;
  if (!state.feed.length) { fill(view, seg, h('p', { class: 'empty' }, 'No workouts yet. Finished workouts from you and your mates show up here.')); return; }
  fill(view, seg, state.feed.map(postCard),
    state.feed.length % 15 === 0 ? h('button', { class: 'secondary', onclick: async (ev) => {
      ev.target.disabled = true;
      const r = await run(() => api(`/api/feed?limit=15&before=${encodeURIComponent(state.feed[state.feed.length - 1].started_at)}`));
      if (r) { state.feed.push(...r.workouts); renderSocial(true); }
    } }, 'Show more') : null);
}

async function showPerson(uid) {
  const u = await run(() => api(`/api/people/${uid}`));
  if (!u) return;
  openSheet(u.me ? `${u.display_name} (you)` : u.display_name,
    h('div', { class: 'small muted' }, `@${u.username} · ${u.workouts} workout${u.workouts === 1 ? '' : 's'} · joined ${niceDate(u.created_at)}`),
    h('div', { class: 'section-title' }, 'Routines'),
    u.routines.length ? u.routines.map((r) => h('div', { class: 'routine', style: 'background:var(--soft)' },
      h('h3', {}, r.name),
      h('p', {}, r.exercises.map((e) => `${e.sets} × ${e.name.replace(/ \(.*\)/, '')}`).join(', ') || 'Empty'),
      u.me ? null : h('button', { class: 'secondary', onclick: async () => {
        if (await run(() => api(`/api/routines/${r.id}/copy`, { method: 'POST', body: {} }), `Copied "${r.name}" to your routines.`)) { closeSheet(); if (state.tab === 'train') render(); }
      } }, 'Copy to my routines'))) : h('p', { class: 'hint' }, 'No routines yet.'),
    h('div', { class: 'section-title' }, 'Recent workouts'),
    u.recent.length ? u.recent.map((w) => h('button', { class: 'workout', style: 'background:var(--soft)', onclick: () => showWorkout(w.id) },
      h('h3', {}, w.title), h('div', { class: 'meta' }, h('span', {}, niceDate(w.started_at)), h('span', {}, mins(w.duration_min)),
        w.volume_kg ? h('span', {}, `${w.volume_kg.toLocaleString()} kg`) : null, w.prs.length ? h('span', {}, `🏆 ${w.prs.length}`) : null))) : h('p', { class: 'hint' }, 'No workouts yet.'),
    h('p', { class: 'hint' }, 'Body measurements and photos are private, so they never show here.'));
}

// ---------- Muscle heatmap ----------
// A simple front and back figure. Each muscle group is coloured by how many working sets hit it.

const BODY_FRONT = {
  Shoulders: ['M38 52 q-12 2 -14 16 l10 4 q2 -12 10 -16z', 'M82 52 q12 2 14 16 l-10 4 q-2 -12 -10 -16z'],
  Chest: ['M44 56 h15 v20 q-10 2 -17 -4 q-2 -10 2 -16z', 'M61 56 h15 q4 6 2 16 q-7 6 -17 4z'],
  Biceps: ['M24 72 l10 4 l-2 20 l-9 -2z', 'M96 72 l-10 4 l2 20 l9 -2z'],
  Forearms: ['M22 96 l9 2 l-3 22 l-8 -2z', 'M98 96 l-9 2 l3 22 l8 -2z'],
  Abs: ['M48 80 h24 l-2 34 h-20z'],
  Adductors: ['M55 120 h10 l-2 20 h-6z'],
  Quads: ['M44 118 l11 2 l-1 40 l-11 -2z', 'M76 118 l-11 2 l1 40 l11 -2z'],
  Calves: ['M44 164 l9 0 l-1 30 l-7 0z', 'M76 164 l-9 0 l1 30 l7 0z'],
};
const BODY_BACK = {
  Traps: ['M48 44 h24 l6 12 h-36z'],
  Shoulders: ['M38 52 q-12 2 -14 16 l10 4 q2 -12 10 -16z', 'M82 52 q12 2 14 16 l-10 4 q-2 -12 -10 -16z'],
  Back: ['M43 58 h34 q2 22 -6 40 h-22 q-8 -18 -6 -40z'],
  Triceps: ['M24 72 l10 4 l-2 20 l-9 -2z', 'M96 72 l-10 4 l2 20 l9 -2z'],
  Forearms: ['M22 96 l9 2 l-3 22 l-8 -2z', 'M98 96 l-9 2 l3 22 l8 -2z'],
  Glutes: ['M46 100 h28 q4 12 -2 20 h-24 q-6 -8 -2 -20z'],
  Hamstrings: ['M44 122 l11 0 l-1 38 l-11 -2z', 'M76 122 l-11 0 l1 38 l11 -2z'],
  Calves: ['M44 164 l9 0 l-1 30 l-7 0z', 'M76 164 l-9 0 l1 30 l7 0z'],
};
function heatColour(sets) {
  if (!sets) return 'var(--soft)';
  if (sets < 4) return '#FDBA74';
  if (sets < 8) return '#FB923C';
  if (sets < 13) return '#EA580C';
  return '#9A3412';
}
function figure(map, sets, label) {
  const svg = s('svg', { viewBox: '0 0 120 200', role: 'img', 'aria-label': `${label} view` });
  svg.append(s('circle', { cx: 60, cy: 30, r: 12, fill: 'var(--soft)' }), s('rect', { x: 52, y: 40, width: 16, height: 8, fill: 'var(--soft)' }));
  for (const [muscle, paths] of Object.entries(map)) {
    for (const d of paths) {
      const p = s('path', { d, fill: heatColour(sets[muscle] || 0), stroke: 'var(--bg)', 'stroke-width': 1.5 });
      p.append(s('title', {}, `${muscle}: ${sets[muscle] || 0} sets`));
      svg.append(p);
    }
  }
  return h('div', {}, svg, h('div', { class: 'label' }, label));
}
function heatmap(rows) {
  const sets = {};
  for (const r of rows || []) sets[r.muscle] = r.sets;
  const top = (rows || []).slice(0, 4).map((r) => `${r.muscle} ${r.sets}`).join(' · ');
  return h('div', { class: 'card' },
    h('div', { class: 'heat' }, figure(BODY_FRONT, sets, 'Front'), figure(BODY_BACK, sets, 'Back')),
    h('div', { class: 'heat-key' }, 'Sets:', ...[[1, '1-3'], [5, '4-7'], [9, '8-12'], [14, '13+']].map(([n, l]) => [h('span', { class: 'sw', style: `background:${heatColour(n)}` }), l])),
    h('p', { class: 'hint', style: 'text-align:center;margin-top:6px' }, top || 'Nothing trained in the last 7 days.'));
}

// The little figure at the top of a workout: what you've trained so far this session (ticked sets, not warm-ups).
function sessionMuscles(d) {
  const sets = {};
  for (const e of d.exercises) for (const x of e.sets) if (x.done && x.set_type !== 'warmup' && e.muscle) sets[e.muscle] = (sets[e.muscle] || 0) + 1;
  return sets;
}
function miniBody(sets) {
  const one = (map) => {
    const svg = s('svg', { viewBox: '14 14 92 184', 'aria-hidden': 'true' });
    svg.append(s('circle', { cx: 60, cy: 30, r: 12, fill: 'var(--soft)' }), s('rect', { x: 52, y: 40, width: 16, height: 8, fill: 'var(--soft)' }));
    for (const [muscle, paths] of Object.entries(map)) for (const d of paths) svg.append(s('path', { d, fill: heatColour(sets[muscle] || 0), stroke: 'var(--bg)', 'stroke-width': 1.5 }));
    return svg;
  };
  return [one(BODY_FRONT), one(BODY_BACK)];
}
function showSessionMuscles(d) {
  const sets = sessionMuscles(d);
  const rows = Object.entries(sets).sort((a, b) => b[1] - a[1]).map(([muscle, n]) => ({ muscle, sets: n }));
  const card = heatmap(rows);
  const hint = card.querySelector('p.hint');
  if (hint) hint.textContent = rows.length ? rows.map((r) => `${r.muscle} ${r.sets}`).join(' · ') : 'Tick a set and the muscles it works light up here.';
  openSheet('This workout', card, h('p', { class: 'hint' }, 'Working sets you\'ve ticked so far. Warm-ups don\'t count.'));
}

// ---------- Yearly recap ----------

async function showRecap(year, firstYear) {
  const r = await run(() => api(`/api/recap?year=${year}`));
  if (!r) return;
  const years = [];
  for (let y = new Date().getFullYear(); y >= (firstYear || year); y--) years.push(y);
  const pick = select(years.map((y) => [y, String(y)]), String(year));
  pick.addEventListener('change', () => showRecap(+pick.value, firstYear));
  if (!r.workouts) { openSheet(`${year} in Kintore`, field('Year', pick), h('p', { class: 'empty' }, 'No workouts that year.')); return; }
  const tonnes = r.volume_kg / 1000;
  const card = (v, k) => h('div', { class: 'recap-card' }, h('div', { class: 'v' }, v), h('div', { class: 'k' }, k));
  const hr = r.favourite_hour, hourTxt = hr === 0 ? 'midnight' : hr < 12 ? `${hr}am` : hr === 12 ? 'noon' : `${hr - 12}pm`;
  openSheet(`${year} in Kintore`, years.length > 1 ? field('Year', pick) : null,
    h('div', { class: 'recap' },
      h('div', { class: 'recap-hero' }, h('div', { class: 'big' }, String(r.workouts)), h('p', {}, `workouts since ${niceDate(r.first)}`),
        h('p', {}, `${Math.round(r.minutes / 60)} hours under the bar, across ${r.weeks_trained} weeks.`)),
      h('div', { class: 'recap-grid' },
        card(`${tonnes.toFixed(1)} t`, `lifted in total, about ${Math.max(1, Math.round(tonnes / 12))} double-decker bus${Math.round(tonnes / 12) === 1 ? '' : 'es'}`),
        card(String(r.prs), 'personal records broken'),
        card(`${r.week_streak} wk`, 'longest streak of weeks in a row'),
        card(r.sets.toLocaleString(), 'working sets')),
      h('div', { class: 'recap-card' }, h('div', { class: 'k' }, 'Workouts each month'),
        barChart(r.by_month, ['J', 'F', 'M', 'A', 'M', 'J', 'J', 'A', 'S', 'O', 'N', 'D'], { showValues: true, height: 120, label: 'Workouts per month' })),
      h('div', { class: 'recap-card' }, h('div', { class: 'k' }, 'Your habits'),
        h('p', { style: 'margin:4px 0 0' }, `You trained most on ${r.favourite_day}, usually around ${hourTxt}.`)),
      r.gains.length ? h('div', { class: 'recap-card' }, h('div', { class: 'k' }, 'Biggest gains (estimated 1RM)'),
        r.gains.map((g0) => h('div', { class: 'measure-row' }, h('b', {}, g0.exercise.replace(/ \(.*\)/, '')), h('span', {}, `${kg(g0.from)} → ${kg(g0.to)} kg (+${g0.pct}%)`)))) : null,
      h('div', { class: 'recap-card' }, h('div', { class: 'k' }, 'Most done'),
        r.top_exercises.map((x, i) => h('div', { class: 'measure-row' }, h('span', {}, `${i + 1}. ${x.name}`), h('b', {}, `${x.times}×`)))),
      h('div', { class: 'recap-card' }, h('div', { class: 'k' }, 'Sets by muscle'), heatmap(r.muscles))));
}

// ---------- Settings ----------

async function openSettings() {
  const st = await run(() => api('/api/settings'));
  if (!st) return;
  state.settings = st;
  const file = h('input', { type: 'file', accept: '.csv,text/csv', hidden: true });
  const importOut = h('div');
  file.addEventListener('change', async () => {
    if (!file.files[0]) return;
    fill(importOut, h('p', { class: 'hint' }, 'Importing…'));
    const form = new FormData(); form.append('file', file.files[0]);
    const r = await run(() => api('/api/import/hevy', { method: 'POST', form }));
    file.value = '';
    if (!r) { fill(importOut); return; }
    await loadExercises();
    fill(importOut, h('div', { class: 'card' },
      h('b', {}, `Imported ${r.workouts} workout${r.workouts === 1 ? '' : 's'} (${r.sets} sets)`),
      r.first ? h('p', { class: 'hint' }, `From ${niceDate(r.first)} to ${niceDate(r.last)}.`) : null,
      r.skipped ? h('p', { class: 'hint' }, `${r.skipped} were already here, so they were skipped.`) : null,
      r.new_exercises.length ? h('p', { class: 'hint' }, `New exercises added: ${r.new_exercises.join(', ')}. Check their muscle groups in Exercises.`) : null,
      h('p', { class: 'hint' }, 'Tip: open a past workout in History and use "Save as routine" to rebuild your Hevy routines.')));
  });
  const peopleBox = h('div', { class: 'stack' });
  const drawPeople = async () => {
    const d = await run(() => api('/api/admin/users'));
    if (!d) return;
    const base = location.origin;
    fill(peopleBox,
      d.users.map((u) => {
        const reset = (d.resets || []).find((r) => r.user_id === u.id);
        const row = h('div', { class: 'measure-row' }, h('span', {}, h('b', {}, u.display_name), h('span', { class: 'muted' }, ` @${u.username} · ${u.workouts} workouts`)),
          u.is_admin ? h('span', { class: 'muted small' }, 'you') : h('span', { style: 'display:flex;gap:14px' },
            h('button', { class: 'link', style: 'padding:0;min-height:0', title: 'For when they forget their username or password', onclick: async () => {
              if (await run(() => api(`/api/admin/users/${u.id}/reset`, { method: 'POST' }))) drawPeople();
            } }, reset ? 'New link' : 'New password link'),
            h('button', { class: 'link', style: 'color:var(--danger);padding:0;min-height:0', onclick: async () => {
              if (!confirm(`Remove ${u.display_name}? Their workouts, routines, body log and photos are deleted for good.`)) return;
              if (await run(() => api(`/api/admin/users/${u.id}`, { method: 'DELETE' }), 'Removed.') !== undefined) drawPeople();
            } }, 'Remove')));
        if (!reset) return row;
        const link = `${base}/reset?code=${reset.code}`;
        const box = h('input', { type: 'text', readonly: true, value: link, 'aria-label': `New password link for ${u.display_name}` });
        return h('div', { class: 'stack', style: 'gap:4px' }, row,
          h('div', { class: 'small muted' }, `Send this to ${u.display_name}. It shows their username and lets them pick a new password. Works once, until ${niceDate(reset.expires_at.slice(0, 10))}:`),
          h('div', { class: 'copy-box' }, box,
            h('button', { class: 'primary', onclick: async () => {
              if (navigator.share) { try { await navigator.share({ title: 'Your Kintore login', url: link }); return; } catch { /* fall back to copying */ } }
              if (await copyText(link)) toast('Link copied.'); else { box.select(); toast('Press and hold the link to copy it.'); }
            } }, navigator.share ? 'Share' : 'Copy'),
            h('button', { class: 'secondary', 'aria-label': 'Cancel this link', onclick: async () => { await run(() => api(`/api/admin/resets/${reset.code}`, { method: 'DELETE' })); drawPeople(); } }, '✕')));
      }),
      d.invites.map((i) => {
        const link = `${base}/join?code=${i.code}`;
        const box = h('input', { type: 'text', readonly: true, value: link, 'aria-label': 'Invite link' });
        return h('div', { class: 'stack', style: 'gap:4px' }, h('div', { class: 'small muted' }, `Invite link, works once, until ${niceDate(i.expires_at)}:`),
          h('div', { class: 'copy-box' }, box,
            h('button', { class: 'primary', onclick: async () => {
              if (navigator.share) { try { await navigator.share({ title: 'Join me on Kintore', url: link }); return; } catch { /* fall back to copying */ } }
              if (await copyText(link)) toast('Link copied.'); else { box.select(); toast('Press and hold the link to copy it.'); }
            } }, navigator.share ? 'Share' : 'Copy'),
            h('button', { class: 'secondary', 'aria-label': 'Cancel invite', onclick: async () => { await run(() => api(`/api/admin/invites/${i.code}`, { method: 'DELETE' })); drawPeople(); } }, '✕')));
      }),
      h('button', { class: 'secondary', onclick: async () => { if (await run(() => api('/api/admin/invites', { method: 'POST' }))) drawPeople(); } }, '+ Make an invite link'),
      h('p', { class: 'hint' }, 'Mates need to be on your Tailscale to open the link (share your machine with them from the Tailscale admin console). They get their own login and history. Their body log and photos are private to them, like yours.'));
  };
  const youPage = () => {
    const dn = h('input', { type: 'text', value: state.me.display_name, maxlength: 30 });
    const un = h('input', { type: 'text', value: state.me.username, maxlength: 24, autocapitalize: 'none' });
    const pw = h('input', { type: 'password', autocomplete: 'new-password', placeholder: 'Leave empty to keep it' });
    return [h('div', { class: 'grid2' }, field('Name mates see', dn), field('Username', un)),
      st.is_admin ? h('p', { class: 'hint' }, 'You log in with your Yotei password; the username box can stay empty.') : field('New password', pw),
      h('button', { class: 'primary', onclick: async () => {
        const r = await run(() => api('/api/me', { method: 'PUT', body: { display_name: dn.value, username: un.value, ...(pw.value ? { password: pw.value } : {}) } }), 'Saved.');
        if (r) { state.me = r; pw.value = ''; }
      } }, 'Save')];
  };
  const gymPage = () => {
    const bar = h('input', { type: 'number', inputmode: 'decimal', step: '0.5', value: st.bar_kg });
    const plates = h('input', { type: 'text', value: st.plates });
    const rest = h('input', { type: 'number', inputmode: 'numeric', value: st.default_rest });
    return [h('div', { class: 'grid2' }, field('Bar weight (kg)', bar), field('Default rest (seconds)', rest)),
      field('Plates you have (kg, comma separated)', plates),
      h('button', { class: 'primary', onclick: async () => {
        const r = await run(() => api('/api/settings', { method: 'PUT', body: { bar_kg: bar.value, plates: plates.value, default_rest: rest.value } }), 'Saved.');
        if (r) state.settings = Object.assign(st, r);
      } }, 'Save')];
  };
  const yoteiPage = () => {
    const yotei = h('input', { type: 'url', value: st.yotei_url, placeholder: `http://${location.hostname}:5050` });
    return [h('p', { class: 'hint' }, st.yotei_linked ? '✓ Linked: finishing a workout ticks that day\'s gym session in Yotei.' : 'Not linked yet. Running Kintore\'s setup on the server links them.'),
      field('Yotei address', yotei),
      h('button', { class: 'primary', onclick: async () => {
        const r = await run(() => api('/api/settings', { method: 'PUT', body: { yotei_url: yotei.value } }), 'Saved.');
        if (r) state.settings = Object.assign(st, r);
      } }, 'Save')];
  };
  openSheet('Settings', Suite.settings([
    'You',
    { id: 'you', title: 'You', icon: 'you', summary: `${state.me.display_name} · @${state.me.username}`, body: youPage },
    { id: 'gym', title: 'Gym', icon: 'gym', summary: `${st.bar_kg} kg bar · ${st.default_rest}s rest`, body: gymPage },
    { id: 'notify', title: 'Notifications', icon: 'bell', summary: () => (pushOn() ? 'Rest timer: on for this phone' : 'Rest timer: off'), body: notifyPage },
    'Mates and data',
    st.is_admin ? { id: 'people', title: 'People', icon: 'people', summary: 'Invite mates and manage logins', body: () => { drawPeople(); return peopleBox; } } : null,
    { id: 'data', title: 'Hevy and your data', icon: 'data', summary: 'Bring in Hevy history, download everything',
      body: () => [h('div', { class: 'section-title' }, 'Bring in Hevy history'),
        h('p', { class: 'hint' }, 'In Hevy: Profile › Settings › Export & Import Data › Export Workouts. Save the file, then pick it here. Running it again only adds new workouts.'),
        h('button', { class: 'primary', onclick: () => file.click() }, 'Choose Hevy CSV'), file, importOut,
        h('div', { class: 'section-title' }, 'Download'),
        h('a', { class: 'secondary', href: '/api/export.csv', style: 'display:flex;align-items:center;justify-content:center;text-decoration:none;color:var(--ink)' }, 'Download everything (Hevy-style CSV)')] },
    'App',
    st.is_admin ? { id: 'yotei', title: 'Yotei link', icon: 'link', summary: st.yotei_linked ? 'Linked: workouts tick your gym sessions' : 'Not linked yet', body: yoteiPage } : null,
    Suite.appearance(),
    st.is_admin ? Suite.update({ what: 'Kintore' }) : null,
  ], {
    footer: Suite.footer({
      version: st.version, credits: 'Exercise pictures: free-exercise-db (public domain).',
      onLogout: async () => {
        await api('/api/logout', { method: 'POST' });
        try { for (const k of await caches.keys()) if (k.endsWith('-data')) await caches.delete(k); } catch { /* */ }
        location.href = '/login';
      },
    }),
  }));
}
document.getElementById('settings-btn').addEventListener('click', openSettings);

// Owner only: update the server (Kintore, Yotei, the hub and Sekai) and reload when the new version is running.

// Top right: the apps menu (every app for the owner; Kintore and their own Sekai for a mate).
function drawApps() {
  document.getElementById('apps-spot').replaceChildren(Suite.appsButton(() => ({ current: 'kintore', owner: !!(state.me && state.me.is_admin), sekai: state.me && state.me.sekai_url })));
}

// ---------- Start up ----------

window.addEventListener('scroll', () => document.getElementById('top').classList.toggle('scrolled', window.scrollY > 4), { passive: true });

async function boot() {
  loadMedia().then(() => { if (state.tab === 'exercises') render(); });
  if ('serviceWorker' in navigator && window.isSecureContext) {
    navigator.serviceWorker.register('/sw.js').catch(() => {});
    // The first time, the page loaded before the offline helper was running, so fetch the basics
    // again through it so they're saved for the gym.
    if (!navigator.serviceWorker.controller) navigator.serviceWorker.addEventListener('controllerchange', warmCache, { once: true });
    refreshPush();
  }
  drawOffline();
  await syncOutbox();
  try {
    const [st, server, who] = await Promise.all([api('/api/settings'), api('/api/draft'), api('/api/me'), loadExercises()]);
    state.settings = st; state.me = who;
    let local = null;
    try { local = JSON.parse(localStorage.getItem('kintore:draft') || 'null'); } catch { /* */ }
    // Carry on with whichever copy of the workout in progress is newer (this phone's or the server's).
    let cleared = 0;
    try { cleared = +localStorage.getItem('kintore:draft-cleared') || 0; } catch { /* */ }
    const srv = server && (server.saved_at || 0) > cleared ? server : null;  // not one already finished or thrown away here
    state.draft = local && (!srv || (local.saved_at || 0) >= (srv.saved_at || 0)) ? local : srv;
    if (state.draft && srv !== state.draft) persist(true);
  } catch (e) { toast(e.message); }
  Suite.theme.adopt('kintore:theme');
  drawApps();
  setTab('train');
}
boot();
