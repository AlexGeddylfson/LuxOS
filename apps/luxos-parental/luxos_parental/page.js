// Parental controls, the whole of it: on a phone or another PC (from the PC's page, over HTTPS), and in
// the Parental controls app at the PC (the same page, talking to the daemon through the app).
// The parent's password once, then each child's account: Today, Schedule, Calendar, Apps, Web and AI,
// Activity; and This PC. Every change is kept at once. Text from the PC is always put in as text,
// never as HTML.
'use strict';

const $ = (id) => document.getElementById(id);
const DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];
const DAY_NAME = { mon: 'Monday', tue: 'Tuesday', wed: 'Wednesday', thu: 'Thursday', fri: 'Friday', sat: 'Saturday', sun: 'Sunday' };
const SHORT = { mon: 'Mon', tue: 'Tue', wed: 'Wed', thu: 'Thu', fri: 'Fri', sat: 'Sat', sun: 'Sun' };
const MINUTES = [null, 0, 15, 30, 45, 60, 90, 120, 150, 180, 240, 300, 360, 480];
const TABS = [['today', 'Today'], ['schedule', 'Schedule'], ['calendar', 'Calendar'], ['apps', 'Apps and games'],
              ['web', 'Web and AI'], ['activity', 'Activity']];

let token = sessionStorage.getItem('luxos-parental') || '';
let status = null;
let current = null;            // a child's user name, 'pc', or 'add'
let tab = 'today';
let month = firstOfMonth(new Date());
let chosen = null;             // the date open in the calendar, 'YYYY-MM-DD'
let busy = false;              // painting or typing: the page isn't redrawn under the hand
let search = '';

// ---- talking to the PC: fetch on the web, the app's bridge in the app

const bridge = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.parental;
const elsewhere = location.search === '?remote';     // the app, showing another LuxOS PC
const waiting = new Map();
let nextId = 1;
window.parentalReply = (id, reply) => {
  const done = waiting.get(id);
  waiting.delete(id);
  if (done) done(reply);
};

async function ask(op, body = {}) {
  if (bridge) {
    return new Promise((resolve) => {
      const id = nextId++;
      waiting.set(id, resolve);
      bridge.postMessage(JSON.stringify({ id, op, body: { ...body, token } }));
    });
  }
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = 'Bearer ' + token;
  const response = await fetch('api/' + op, { method: 'POST', headers, body: JSON.stringify(body) });
  if (!response.ok) throw new Error('The PC said ' + response.status);
  return response.json();
}

async function act(op, body = {}, redraw = true) {
  try {
    const reply = await ask(op, body);
    if (!reply.ok) {
      if (/password/.test(reply.error || '') && op !== 'login') return signedOut();
      error(reply.error || 'That did not work.');
      return null;
    }
    error('');
    if (reply.children) status = reply;
    if (reply.token) setToken(reply.token);
    flash('Saved');
    if (redraw) draw();
    else drawPeople();
    return reply;
  } catch (problem) {
    error('The PC did not answer: ' + problem.message);
    return null;
  }
}

function save(user, settings) {
  return act('set', { user, ...settings });
}

function setToken(value) {
  token = value;
  if (value) sessionStorage.setItem('luxos-parental', value);
  else sessionStorage.removeItem('luxos-parental');
}

let flashTimer = null;
function flash(text) {
  $('saved').textContent = text;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { $('saved').textContent = ''; }, 1800);
}

function error(text) {
  $('error').textContent = text || '';
}

// ---- small helpers

function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'class') el.className = value;
    else if (key === 'text') el.textContent = value;
    else if (key === 'style') el.style.cssText = value;     // the page's CSP allows no style attributes
    else if (key.startsWith('on')) el.addEventListener(key.slice(2), value);
    else if (['checked', 'value', 'disabled', 'selected', 'hidden', 'open'].includes(key)) el[key] = value;
    else el.setAttribute(key, value === true ? '' : value);
  }
  for (const kid of kids.flat()) {
    if (kid === null || kid === undefined || kid === false) continue;
    el.append(kid instanceof Node ? kid : String(kid));
  }
  return el;
}

function span(mins) {
  if (mins === null || mins === undefined) return 'no limit';
  mins = Math.round(mins);
  if (mins < 60) return mins + ' min';
  return Math.floor(mins / 60) + ' h' + (mins % 60 ? ' ' + String(mins % 60).padStart(2, '0') + ' min' : '');
}

function minuteChoice(value, onChange, noneText = 'No limit') {
  const select = h('select', { onchange: () => onChange(select.value === '' ? null : Number(select.value)) });
  const choices = MINUTES.includes(value) ? MINUTES : [...MINUTES, value].sort((a, b) => (a ?? -1) - (b ?? -1));
  for (const mins of choices) {
    select.append(h('option', { value: mins === null ? '' : String(mins), selected: mins === value },
      mins === null ? noneText : mins === 0 ? 'None' : span(mins)));
  }
  return select;
}

function iso(date) {
  return date.getFullYear() + '-' + String(date.getMonth() + 1).padStart(2, '0') + '-' + String(date.getDate()).padStart(2, '0');
}
function firstOfMonth(date) { return new Date(date.getFullYear(), date.getMonth(), 1); }
function weekday(date) { return DAYS[(date.getDay() + 6) % 7]; }
function fromIso(text) { const [y, m, d] = text.split('-').map(Number); return new Date(y, m - 1, d); }
function longDate(text) {
  return fromIso(text).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' });
}
function toMin(text) { const [hh, mm] = text.split(':').map(Number); return hh * 60 + mm; }
function hhmm(mins) { return String(Math.floor(mins / 60)).padStart(2, '0') + ':' + String(mins % 60).padStart(2, '0'); }
function rangesText(ranges) {
  if (ranges === null || ranges === undefined) return 'any time';
  if (!ranges.length) return 'not at all';
  return ranges.map(([a, b]) => a + '–' + (b === '00:00' ? '24:00' : b)).join(', ');
}

function switchRow(title, note, checked, onChange) {
  const box = h('input', { type: 'checkbox', checked, role: 'switch', 'aria-label': title, onchange: () => onChange(box.checked) });
  return h('div', { class: 'card switch' }, h('div', {}, h('h3', { text: title }), h('p', { class: 'dim small', text: note })), box);
}

// ---- the week: half hours (or hours) painted on or off

function toSlots(ranges, step) {
  const count = 24 * 60 / step;
  if (ranges === null || ranges === undefined) return new Array(count).fill(true);
  const slots = new Array(count).fill(false);
  for (const [from, to] of ranges) {
    const start = toMin(from), end = to === '00:00' || toMin(to) <= start ? 24 * 60 : toMin(to);
    for (let i = Math.floor(start / step); i < Math.ceil(end / step) && i < count; i++) slots[i] = true;
  }
  return slots;
}

function fromSlots(slots, step) {
  const ranges = [];
  let start = null;
  slots.forEach((on, i) => {
    if (on && start === null) start = i;
    if (!on && start !== null) { ranges.push([hhmm(start * step), hhmm(i * step)]); start = null; }
  });
  if (start !== null) ranges.push([hhmm(start * step), '24:00']);
  return ranges;
}

// A grid of the week: week is {day: ranges} or null (any time). onChange gets the new week after each stroke.
function weekGrid(week, step, onChange) {
  const grid = {};
  for (const day of DAYS) grid[day] = toSlots(week === null ? null : (week[day] || []), step);
  const count = 24 * 60 / step;
  const root = h('div', { class: 'week' });
  const head = h('div', { class: 'week-row week-head' + (step === 60 ? ' hours' : '') }, h('span', { style: 'grid-column: span 1' }));
  for (let hour = 0; hour < 24; hour += 2) head.append(h('span', { text: String(hour).padStart(2, '0') }));
  root.append(head);
  let painting = null;
  const cells = [];
  for (const day of DAYS) {
    const row = h('div', { class: 'week-row' + (step === 60 ? ' hours' : '') }, h('span', { class: 'week-day', text: SHORT[day] }));
    for (let i = 0; i < count; i++) {
      const cell = h('div', { class: 'slot' + (grid[day][i] ? ' on' : ''), title: SHORT[day] + ' ' + hhmm(i * step) + '–' + hhmm((i + 1) * step) });
      cell.dataset.day = day;
      cell.dataset.i = i;
      cells.push(cell);
      row.append(cell);
    }
    root.append(row);
  }
  const paint = (cell) => {
    if (!cell || !cell.dataset || cell.dataset.i === undefined || painting === null) return;
    grid[cell.dataset.day][cell.dataset.i] = painting;
    cell.classList.toggle('on', painting);
  };
  root.addEventListener('pointerdown', (event) => {
    const cell = event.target.closest('.slot');
    if (!cell) return;
    busy = true;
    painting = !grid[cell.dataset.day][cell.dataset.i];
    paint(cell);
    event.preventDefault();
  });
  root.addEventListener('pointermove', (event) => {
    if (painting !== null) paint(document.elementFromPoint(event.clientX, event.clientY));
  });
  const end = () => {
    if (painting === null) return;
    painting = null;
    busy = false;
    const out = {};
    for (const day of DAYS) out[day] = fromSlots(grid[day], step);
    const always = DAYS.every((day) => grid[day].every(Boolean));
    onChange(always ? null : out);
  };
  window.addEventListener('pointerup', end);
  window.addEventListener('pointercancel', end);
  return root;
}

// ---- drawing

function child() {
  return status && status.children.find((c) => c.user === current);
}

function appName(app) {
  const found = status.apps.find((a) => a.app === app);
  return found ? found.name : app.replace(/\.desktop$/, '');
}

function groupName(group) {
  const found = status.groups.find((g) => g.group === group);
  return found ? found.name : group;
}

function drawPeople() {
  const place = $('people');
  place.replaceChildren();
  for (const kid of status.children) {
    const locked = kid.state.lock !== null;
    const asked = (kid.settings.requests || []).length;
    place.append(h('button', { class: 'person' + (current === kid.user ? ' on' : ''), onclick: () => { current = kid.user; draw(); } },
      h('span', {}, kid.name, h('span', { class: 'sub', text: (asked ? '✋ asked for time · ' : '') + kid.words })),
      h('span', { class: 'dot' + (locked ? ' locked' : kid.logged_in ? '' : ' away'), title: locked ? 'Locked' : kid.logged_in ? 'Signed in' : 'Not signed in' })));
  }
  const end = h('div', { class: 'people-end' });
  end.append(h('button', { class: 'person' + (current === 'add' ? ' on' : ''), onclick: () => { current = 'add'; draw(); } }, '+ Add a child'));
  end.append(h('button', { class: 'person' + (current === 'pc' ? ' on' : ''), onclick: () => { current = 'pc'; draw(); } }, 'This PC'));
  if (bridge) end.append(h('button', { class: 'person' + (current === 'others' ? ' on' : ''), onclick: () => { current = 'others'; draw(); } }, 'Other PCs'));
  place.append(end);
}

function draw() {
  if (!status) return;
  $('pc').textContent = status.name || '';
  if (!current || (!['pc', 'add', 'others'].includes(current) && !child())) {
    current = status.children.length ? status.children[0].user : 'add';
  }
  drawPeople();
  const view = $('view');
  const keep = window.scrollY;
  view.replaceChildren();
  if (current === 'pc') view.append(...pcPage());
  else if (current === 'add') view.append(...addPage());
  else if (current === 'others') view.append(...othersPage());
  else view.append(...childPage(child()));
  window.scrollTo(0, keep);
}

function childPage(kid) {
  const locked = kid.state.lock !== null;
  const head = h('div', {},
    h('div', { class: 'row' }, h('h2', { text: kid.name }), h('span', { class: 'state' + (locked ? ' locked' : ''), text: locked ? 'Locked' : kid.logged_in ? 'Signed in' : 'Not signed in' })),
    h('p', { class: 'dim', text: kid.words }));
  const tabs = h('div', { class: 'tabs', role: 'tablist' });
  for (const [key, title] of TABS) {
    tabs.append(h('button', { class: 'tab' + (tab === key ? ' on' : ''), role: 'tab', 'aria-selected': String(tab === key), onclick: () => { tab = key; draw(); } }, title));
  }
  const parts = { today: todayTab, schedule: scheduleTab, calendar: calendarTab, apps: appsTab, web: webTab, activity: activityTab };
  return [head, tabs, ...parts[tab](kid)];
}

// ---- Today

function todayTab(kid) {
  const s = kid.settings;
  const locked = kid.state.lock !== null;
  const out = [];
  const rules = todayRules(s);
  const limit = rules.daily;
  const big = locked ? { parent: 'Locked by a parent', hours: 'Not allowed now', time: 'No time left today' }[kid.state.lock]
    : kid.state.left === null ? 'No limit today' : span(kid.state.left) + ' left';
  const now = h('div', { class: 'card' },
    h('h3', { text: 'Now' }), h('div', { class: 'big', text: big }),
    h('p', { class: 'dim', text: 'Used today: ' + span(kid.used) + (limit !== null && limit !== undefined ? ' of ' + span(limit) : '') }),
    limit ? h('div', { class: 'meter' }, h('div', { style: 'width:' + Math.min(100, 100 * kid.used / limit) + '%' })) : null,
    h('p', { class: 'dim small', text: 'Today: ' + (rules.label ? rules.label + ', ' : '') + rangesText(rules.allowed) + (limit !== null && limit !== undefined ? ', ' + span(limit) + ' of screen time' : '') + (s.limit_time ? '' : ' (screen time limits are off)') }));
  const message = h('input', { type: 'text', maxlength: '200', class: 'grow', placeholder: 'Message on the lock screen (optional)', 'aria-label': 'Message on the lock screen', value: s.message || '' });
  const controls = h('div', { class: 'card' }, h('h3', { text: locked ? 'Unlock' : 'Lock or give time' }),
    locked
      ? h('div', { class: 'row' },
        h('button', { class: 'primary', onclick: () => act('unlock', { user: kid.user }) }, 'Unlock'),
        ...[15, 30, 60, 120].map((m) => h('button', { class: 'quiet', onclick: () => act('unlock', { user: kid.user, minutes: m }) }, 'Unlock + ' + span(m))))
      : [h('div', { class: 'row' }, message, h('button', { class: 'danger', onclick: () => act('lock', { user: kid.user, message: message.value }) }, 'Lock now')),
        h('div', { class: 'row' }, h('span', { class: 'dim', text: 'Extra time today:' }),
          ...[15, 30, 60, 120].map((m) => h('button', { class: 'chip', onclick: () => act('extra', { user: kid.user, minutes: m }) }, '+' + span(m))))]);
  out.push(h('div', { class: 'cols' }, now, controls));
  for (const asked of s.requests || []) {
    out.push(h('div', { class: 'card ask' },
      h('h3', { text: kid.name + ' asked for ' + span(asked.minutes) + ' more' }),
      h('p', { class: 'dim', text: asked.at + (asked.why ? ' · “' + asked.why + '”' : '') }),
      h('div', { class: 'row' },
        h('button', { class: 'primary', onclick: () => act('answer', { user: kid.user, id: asked.id, minutes: asked.minutes }) }, 'Give ' + span(asked.minutes)),
        asked.minutes > 15 ? h('button', { class: 'quiet', onclick: () => act('answer', { user: kid.user, id: asked.id, minutes: 15 }) }, 'Give 15 min') : null,
        h('button', { class: 'danger', onclick: () => act('answer', { user: kid.user, id: asked.id, minutes: 0 }) }, 'No'))));
  }
  out.push(h('div', { class: 'card' }, h('h3', { text: 'Apps today' }), appBars(kid.used_apps)));
  return out;
}

function todayRules(s) {
  const date = iso(new Date());
  if (!s.limit_time) return { allowed: null, daily: null, label: '' };
  const own = (s.days || {})[date] || [...(s.periods || [])].reverse().find((p) => p.from <= date && date <= p.to);
  let day = weekday(new Date());
  if (own && !own.like) return { allowed: own.allowed, daily: own.daily, label: own.label };
  if (own) day = own.like;
  return { allowed: s.allowed === null ? null : (s.allowed[day] || []), daily: (s.daily || {})[day] ?? null, label: own ? own.label : '' };
}

function appBars(used) {
  const entries = Object.entries(used || {}).sort((a, b) => b[1] - a[1]).slice(0, 8);
  if (!entries.length) return h('p', { class: 'dim', text: 'Nothing yet.' });
  const most = entries[0][1] || 1;
  return h('div', { class: 'bars' }, entries.map(([app, mins]) => h('div', { class: 'line' },
    h('span', { text: appName(app) }), h('div', { class: 'track' }, h('div', { style: 'width:' + (100 * mins / most) + '%' })), h('span', { class: 'dim', text: span(mins) }))));
}

// ---- Schedule

function scheduleTab(kid) {
  const s = kid.settings;
  const out = [switchRow('Limit screen time', 'When the PC may be used, and how long each day. Off: only app rules and locking apply.',
    s.limit_time, (on) => save(kid.user, { limit_time: on }, true))];
  const body = h('div', { class: s.limit_time ? '' : 'disabled' });
  const week = h('div', { class: 'card' },
    h('h3', { text: 'When the PC may be used' }),
    h('p', { class: 'dim small', text: 'Click or drag to paint the half hours on (blue) or off. Outside them the PC locks itself, with a warning 10, 5 and 1 minutes before.' }),
    weekGrid(s.allowed, 30, (next) => save(kid.user, { allowed: next })),
    h('div', { class: 'row' },
      h('div', { class: 'legend' }, h('span', {}, h('span', { class: 'swatch', style: 'background:var(--accent)' }), 'Allowed'), h('span', {}, h('span', { class: 'swatch', style: 'background:var(--line)' }), 'Not allowed'))),
    h('div', { class: 'row' },
      h('button', { class: 'chip', onclick: () => save(kid.user, { allowed: null }, true) }, 'Any time'),
      h('button', { class: 'chip', onclick: () => save(kid.user, { allowed: copyDays(s.allowed, 'mon', ['tue', 'wed', 'thu', 'fri']) }, true) }, 'Monday → all weekdays'),
      h('button', { class: 'chip', onclick: () => save(kid.user, { allowed: copyDays(s.allowed, 'sat', ['sun']) }, true) }, 'Saturday → Sunday'),
      h('button', { class: 'chip', onclick: () => save(kid.user, { allowed: { mon: [['07:00', '08:00'], ['15:00', '20:00']], tue: [['07:00', '08:00'], ['15:00', '20:00']], wed: [['07:00', '08:00'], ['15:00', '20:00']], thu: [['07:00', '08:00'], ['15:00', '20:00']], fri: [['07:00', '08:00'], ['15:00', '21:00']], sat: [['08:00', '21:00']], sun: [['08:00', '20:00']] } }, true) }, 'School week'),
      h('button', { class: 'chip', onclick: () => save(kid.user, { allowed: {} }, true) }, 'Clear all')));
  const daily = h('div', { class: 'daily' });
  for (const day of DAYS) {
    daily.append(h('label', {}, DAY_NAME[day], minuteChoice((s.daily || {})[day] ?? null, (mins) => {
      const next = { ...(s.daily || {}) };
      if (mins === null) delete next[day]; else next[day] = mins;
      save(kid.user, { daily: Object.keys(next).length ? next : null }, true);
    })));
  }
  const minutes = h('div', { class: 'card' }, h('h3', { text: 'Screen time a day' }),
    h('p', { class: 'dim small', text: 'Counted while their desktop is on the screen and unlocked.' }), daily,
    h('div', { class: 'row' },
      h('button', { class: 'chip', onclick: () => { const m = (s.daily || {}).mon; save(kid.user, { daily: m === undefined || m === null ? null : Object.fromEntries(DAYS.map((d) => [d, m])) }, true); } }, 'Monday’s for every day'),
      h('button', { class: 'chip', onclick: () => { const m = (s.daily || {}).mon, w = (s.daily || {}).sat; const next = {}; for (const d of DAYS) { const v = ['sat', 'sun'].includes(d) ? w : m; if (v !== undefined && v !== null) next[d] = v; } save(kid.user, { daily: Object.keys(next).length ? next : null }, true); } }, 'Monday’s for weekdays, Saturday’s for the weekend')));
  body.append(week, minutes, h('p', { class: 'dim small', text: 'Holidays and special days: the Calendar tab.' }));
  out.push(body);
  return out;
}

function copyDays(week, from, to) {
  const next = {};
  for (const day of DAYS) next[day] = week === null ? [['00:00', '24:00']] : (week[day] || []);
  for (const day of to) next[day] = next[from].map((r) => [...r]);
  return next;
}

// ---- Calendar

function calendarTab(kid) {
  const s = kid.settings;
  const out = [];
  if (!s.limit_time) out.push(h('p', { class: 'card off-note', text: 'Screen time limits are off (Schedule), so the calendar has no effect until they are on.' }));
  const today = iso(new Date());
  const grid = h('div', { class: 'month' }, DAYS.map((d) => h('div', { class: 'wd', text: SHORT[d] })));
  const start = new Date(month);
  start.setDate(1 - ((month.getDay() + 6) % 7));
  for (let i = 0; i < 42; i++) {
    const date = new Date(start);
    date.setDate(start.getDate() + i);
    const key = iso(date);
    const own = (s.days || {})[key];
    const period = [...(s.periods || [])].reverse().find((p) => p.from <= key && key <= p.to);
    const rules = dayRules(s, date);
    grid.append(h('button', {
      class: 'date' + (date.getMonth() !== month.getMonth() ? ' out' : '') + (key === today ? ' today' : '') + (key === chosen ? ' chosen' : ''),
      onclick: () => { chosen = key; draw(); }, 'aria-label': longDate(key),
    },
    h('span', { class: 'n', text: date.getDate() }),
    own ? h('span', { class: 'tag own', text: own.label || 'Own rules' }) : null,
    period ? h('span', { class: 'tag period', text: period.label || 'Holidays' }) : null,
    h('span', { class: 'tag rule', text: shortRules(rules) })));
  }
  out.push(h('div', { class: 'card' },
    h('div', { class: 'month-head' },
      h('button', { class: 'quiet', onclick: () => { month = new Date(month.getFullYear(), month.getMonth() - 1, 1); draw(); } }, '‹'),
      h('h3', { text: month.toLocaleDateString(undefined, { month: 'long', year: 'numeric' }) }),
      h('button', { class: 'quiet', onclick: () => { month = new Date(month.getFullYear(), month.getMonth() + 1, 1); draw(); } }, '›')),
    grid,
    h('div', { class: 'row legend' },
      h('span', {}, h('span', { class: 'swatch', style: 'background:var(--special)' }), 'A day with its own rules'),
      h('span', {}, h('span', { class: 'swatch', style: 'background:var(--warn)' }), 'Holidays and other periods'),
      h('span', { text: 'Tap a date to change it.' }))));
  if (chosen) out.push(dateEditor(kid, chosen));
  out.push(periodsCard(kid));
  return out;
}

function dayRules(s, date) {
  const key = iso(date);
  const own = (s.days || {})[key] || [...(s.periods || [])].reverse().find((p) => p.from <= key && key <= p.to);
  let day = weekday(date);
  if (own && !own.like) return { allowed: own.allowed, daily: own.daily };
  if (own) day = own.like;
  return { allowed: s.allowed === null ? null : (s.allowed[day] || []), daily: (s.daily || {})[day] ?? null };
}

function shortRules(r) {
  if (r.allowed && !r.allowed.length) return 'No screen';
  const hours = r.allowed === null ? '' : r.allowed.map(([a, b]) => a.replace(':00', '') + '–' + (b === '00:00' ? '24' : b.replace(':00', ''))).join(' ');
  const mins = r.daily === null || r.daily === undefined ? '' : span(r.daily);
  return [hours, mins].filter(Boolean).join(' · ') || 'No limit';
}

// The choice for a day or a period: as usual, like another weekday, no limits, no screen, or rules of its own.
function dayChoice(day, allowLikeUsual) {
  const kind = !day ? 'usual' : day.like ? 'like' : day.allowed && !day.allowed.length ? 'none' : day.allowed === null && (day.daily === null || day.daily === undefined) ? 'free' : 'own';
  const state = { kind, like: (day && day.like) || 'sat', from: '09:00', to: '20:00', daily: day && day.daily !== undefined ? day.daily : 120, label: (day && day.label) || '' };
  if (day && day.allowed && day.allowed.length) { state.from = day.allowed[0][0]; state.to = day.allowed[0][1] === '00:00' ? '23:59' : day.allowed[0][1]; }
  const name = 'kind' + Math.random().toString(36).slice(2);
  const radio = (value, text, extra) => h('label', { class: 'inline' },
    h('input', { type: 'radio', name, value, checked: state.kind === value, onchange: () => { state.kind = value; } }), text, extra || null);
  const like = h('select', { onchange: () => { state.like = like.value; } }, DAYS.map((d) => h('option', { value: d, selected: d === state.like }, DAY_NAME[d])));
  const from = h('input', { type: 'time', value: state.from, onchange: () => { state.from = from.value; } });
  const to = h('input', { type: 'time', value: state.to, onchange: () => { state.to = to.value; } });
  const daily = minuteChoice(state.daily, (m) => { state.daily = m; });
  const label = h('input', { type: 'text', maxlength: '60', placeholder: 'A name (Birthday, Exams, Summer holidays)', value: state.label, class: 'grow', oninput: () => { state.label = label.value; } });
  const el = h('div', {},
    h('div', { class: 'row' }, label),
    allowLikeUsual ? radio('usual', 'As usual') : null,
    radio('like', 'Like a ', like),
    radio('free', 'No limits'),
    radio('none', 'No screen time at all'),
    radio('own', 'Rules of its own: from ', h('span', { class: 'row' }, from, 'to', to, 'and', daily)));
  const value = () => {
    const out = { label: state.label };
    if (state.kind === 'usual') return null;
    if (state.kind === 'like') out.like = state.like;
    else if (state.kind === 'free') Object.assign(out, { allowed: null, daily: null });
    else if (state.kind === 'none') Object.assign(out, { allowed: [], daily: null });
    else Object.assign(out, { allowed: [[state.from, state.to === '23:59' ? '24:00' : state.to]], daily: state.daily });
    return out;
  };
  return { el, value };
}

function dateEditor(kid, key) {
  const s = kid.settings;
  const own = (s.days || {})[key];
  const period = [...(s.periods || [])].reverse().find((p) => p.from <= key && key <= p.to);
  const choice = dayChoice(own, true);
  const usual = period ? 'As usual for it is ' + (period.label || 'the period') + '’s rules.' : 'As usual is ' + DAY_NAME[weekday(fromIso(key))] + '’s rules.';
  return h('div', { class: 'card editor' },
    h('h3', { text: longDate(key) }),
    h('p', { class: 'dim small', text: usual }),
    choice.el,
    h('div', { class: 'row' },
      h('button', { class: 'primary', onclick: () => {
        const days = { ...(s.days || {}) };
        const value = choice.value();
        if (value === null) delete days[key]; else days[key] = value;
        save(kid.user, { days }, true);
      } }, 'Keep'),
      h('button', { class: 'quiet', onclick: () => { chosen = null; draw(); } }, 'Close')));
}

function periodsCard(kid) {
  const s = kid.settings;
  const list = h('ul', { class: 'list' });
  (s.periods || []).forEach((p, index) => {
    list.append(h('li', {},
      h('span', {}, h('b', { text: p.label || 'Holidays' }), ' ', h('span', { class: 'dim', text: p.from + ' to ' + p.to + ' · ' + (p.like ? 'like a ' + DAY_NAME[p.like] : shortRules(p)) })),
      h('span', { class: 'row' },
        h('button', { class: 'chip', onclick: () => { month = firstOfMonth(fromIso(p.from)); chosen = null; draw(); } }, 'Show'),
        h('button', { class: 'chip', onclick: () => save(kid.user, { periods: s.periods.filter((_, i) => i !== index) }, true) }, 'Remove'))));
  });
  if (!(s.periods || []).length) list.append(h('li', { class: 'dim', text: 'None yet.' }));
  const choice = dayChoice({ like: 'sat', label: '' }, false);
  const from = h('input', { type: 'date', value: iso(new Date()) });
  const to = h('input', { type: 'date', value: iso(new Date(Date.now() + 7 * 864e5)) });
  return h('div', { class: 'card' },
    h('h3', { text: 'Holidays and other periods' }),
    h('p', { class: 'dim small', text: 'Dates from–to with rules of their own, such as school holidays like a Saturday. A date’s own rules come first.' }),
    list,
    h('details', {}, h('summary', {}, 'Add a period'),
      h('div', { class: 'row' }, 'From', from, 'to', to),
      choice.el,
      h('div', { class: 'row' }, h('button', { class: 'primary', onclick: () => {
        if (!from.value || !to.value) return error('Choose both dates.');
        const value = { ...choice.value(), from: from.value, to: to.value };
        save(kid.user, { periods: [...(s.periods || []), value] }, true);
      } }, 'Add'))));
}

// ---- Apps and games

function ruleControl(rule, isApp, groupRule, onChange) {
  // kind: follow (an app with no rule of its own), free, limit, blocked
  const kind = rule === undefined ? (isApp ? 'follow' : 'free') : rule.blocked ? 'blocked' : rule.allow ? 'free' : 'limit';
  const box = h('div', { class: 'rule-box' });
  const choices = [];
  if (isApp) choices.push(['follow', 'As its group' + (groupRule ? ' (' + describeRule(groupRule) + ')' : ' (no limit)')]);
  choices.push(['free', isApp ? 'Always allowed' : 'No limit'], ['limit', 'Limited'], ['blocked', 'Blocked']);
  const select = h('select', { 'aria-label': 'Rule', onchange: () => {
    if (select.value === 'follow') onChange(undefined);
    else if (select.value === 'free') onChange(isApp ? { allow: true } : undefined);
    else if (select.value === 'blocked') onChange({ blocked: true });
    else onChange({ minutes: 60 });
  } }, choices.map(([value, text]) => h('option', { value, selected: value === kind }, text)));
  box.append(select);
  let hours = null;
  if (kind === 'limit') {
    box.append(minuteChoice(rule.minutes ?? null, (m) => {
      const next = { ...rule };
      if (m === null) delete next.minutes; else next.minutes = m;
      onChange(next.minutes === undefined && !next.hours ? { allow: true } : next);
    }, 'Any minutes'), h('span', { class: 'dim small', text: 'a day' }));
    const timed = h('input', { type: 'checkbox', checked: !!rule.hours, onchange: () => {
      const next = { ...rule };
      if (timed.checked) next.hours = { mon: [['15:00', '20:00']], tue: [['15:00', '20:00']], wed: [['15:00', '20:00']], thu: [['15:00', '20:00']], fri: [['15:00', '21:00']], sat: [['09:00', '21:00']], sun: [['09:00', '20:00']] };
      else delete next.hours;
      onChange(next);
    } });
    box.append(h('label', { class: 'inline small' }, timed, 'only at set times'));
    if (rule.hours) {
      hours = h('div', { class: 'app-hours' }, h('p', { class: 'dim small', text: 'When it may be used (paint the hours):' }),
        weekGrid(rule.hours, 60, (next) => onChange({ ...rule, hours: next === null ? Object.fromEntries(DAYS.map((d) => [d, [['00:00', '24:00']]])) : next })));
    }
  }
  return { box, hours };
}

function describeRule(rule) {
  if (!rule) return 'no limit';
  if (rule.blocked) return 'blocked';
  if (rule.allow) return 'always allowed';
  return [rule.minutes !== undefined ? span(rule.minutes) + ' a day' : '', rule.hours ? 'set times' : ''].filter(Boolean).join(', ') || 'no limit';
}

function appsTab(kid) {
  const s = kid.settings;
  const out = [switchRow('Limit apps and games', 'Block apps, or give them minutes a day and times of their own, one by one or a whole group at once. Off: every app is allowed (time is still counted).',
    s.limit_apps, (on) => save(kid.user, { limit_apps: on }, true))];
  const body = h('div', { class: s.limit_apps ? '' : 'disabled' });
  const byGroup = {};
  for (const app of status.apps) (byGroup[app.group] = byGroup[app.group] || []).push(app);
  const groups = h('div', { class: 'card' }, h('h3', { text: 'Groups' }),
    h('p', { class: 'dim small', text: 'A group’s minutes are shared by its apps: “Games, 1 h a day” is one hour of games in all.' }));
  for (const g of status.groups) {
    if (!byGroup[g.group]) continue;
    const rule = (s.groups || {})[g.group];
    const used = (kid.used_groups || {})[g.group];
    const control = ruleControl(rule, false, null, (next) => {
      const all = { ...(s.groups || {}) };
      if (next === undefined) delete all[g.group]; else all[g.group] = next;
      save(kid.user, { groups: all }, true);
    });
    groups.append(h('div', { class: 'app-row' },
      h('div', { class: 'app-name' }, h('b', { text: g.name }), h('span', { class: 'used-today', text: byGroup[g.group].length + ' app' + (byGroup[g.group].length === 1 ? '' : 's') + (used ? ' · ' + span(used) + ' today' : '') })),
      control.box, control.hours));
  }
  const find = h('input', { type: 'search', placeholder: 'Find an app', class: 'grow', value: search, oninput: () => { search = find.value; drawApps(); } });
  const appsCard = h('div', { class: 'card' }, h('h3', { text: 'Each app' }), h('div', { class: 'row' }, find));
  const lists = h('div', {});
  const drawApps = () => {
    lists.replaceChildren();
    const term = search.trim().toLowerCase();
    for (const g of status.groups) {
      const apps = (byGroup[g.group] || []).filter((a) => !term || a.name.toLowerCase().includes(term));
      if (!apps.length) continue;
      const open = !!term || apps.some((a) => (s.apps || {})[a.app]);
      const section = h('details', { open }, h('summary', {}, g.name + ' (' + apps.length + ')'));
      for (const app of apps) {
        const control = ruleControl((s.apps || {})[app.app], true, (s.groups || {})[g.group], (next) => {
          const all = { ...(s.apps || {}) };
          if (next === undefined) delete all[app.app]; else all[app.app] = next;
          save(kid.user, { apps: all }, true);
        });
        const used = (kid.used_apps || {})[app.app];
        section.append(h('div', { class: 'app-row' },
          h('div', { class: 'app-name' }, h('span', { text: app.name }), used ? h('span', { class: 'used-today', text: span(used) + ' today' }) : null),
          control.box, control.hours));
      }
      lists.append(section);
    }
    if (!lists.children.length) lists.append(h('p', { class: 'dim', text: 'No app has that name.' }));
  };
  drawApps();
  appsCard.append(lists);
  body.append(groups, appsCard, h('p', { class: 'dim small', text: 'A blocked app, or one out of time or outside its times, is closed and can’t be started again until it’s allowed.' }));
  out.push(body);
  return out;
}

// ---- Web and AI

function webTab(kid) {
  const s = kid.settings;
  const pc = status.pc;
  const name = 'ai' + kid.user;
  const ai = h('div', { class: 'card' }, h('h3', { text: 'AI on this PC' }),
    h('label', { class: 'inline' }, h('input', { type: 'radio', name, checked: s.ai === 'off', onchange: () => save(kid.user, { ai: 'off' }, true) }), 'No AI'),
    h('label', { class: 'inline' }, h('input', { type: 'radio', name, checked: s.ai === 'family', disabled: !pc.family_model, onchange: () => save(kid.user, { ai: 'family' }, true) }),
      'The family model' + (pc.family_model ? ' (' + pc.family_model + ')' : ': choose one in This PC first')),
    h('p', { class: 'dim small', text: 'With the family model, ' + kid.name + '’s own Crane uses it, with family rules. Other AI on this PC stays closed to them.' }));
  const site = h('input', { type: 'text', placeholder: 'example.com', class: 'grow' });
  const sites = h('ul', { class: 'list' }, (pc.blocked_sites || []).map((one) => h('li', {}, h('span', { text: one }),
    h('button', { class: 'chip', onclick: () => act('set_pc', { blocked_sites: pc.blocked_sites.filter((x) => x !== one) }) }, 'Remove'))));
  if (!(pc.blocked_sites || []).length) sites.append(h('li', { class: 'dim', text: 'None of your own.' }));
  const web = h('div', { class: 'card' },
    h('div', { class: 'switch' }, h('div', {}, h('h3', { text: 'Website filter' }), h('p', { class: 'dim small', text: 'The family filter blocks adult sites on this whole PC while it has a child’s account; your own list is on top of it.' })),
      h('input', { type: 'checkbox', role: 'switch', checked: pc.web_filter, 'aria-label': 'Website filter', onchange: (e) => act('set_pc', { web_filter: e.target.checked }) })),
    h('h3', { text: 'Sites you block', style: 'margin-top:1rem' }), sites,
    h('div', { class: 'row' }, site, h('button', { class: 'quiet', onclick: () => {
      const value = site.value.trim().toLowerCase().replace(/^https?:\/\//, '').replace(/\/.*$/, '');
      if (!/^[a-z0-9.-]+\.[a-z]{2,}$/.test(value)) return error('That isn’t a site name, such as example.com.');
      act('set_pc', { blocked_sites: [...new Set([...(pc.blocked_sites || []), value])] });
    } }, 'Block')));
  return [ai, web];
}

// ---- Activity

function activityTab(kid) {
  const days = kid.history || [];
  const s = kid.settings;
  const most = Math.max(60, ...days.map((d) => d.minutes), ...days.map((d) => dayRules(s, fromIso(d.date)).daily || 0));
  const chart = h('div', { class: 'chart' });
  const labels = h('div', { class: 'chart-days' });
  for (const day of days) {
    const limit = dayRules(s, fromIso(day.date)).daily;
    chart.append(h('div', { class: 'col', title: longDate(day.date) + ': ' + span(day.minutes) + (limit !== null && limit !== undefined ? ' of ' + span(limit) : '') },
      h('div', { class: 'fill' + (limit !== null && limit !== undefined && day.minutes > limit ? ' over' : ''), style: 'height:' + (100 * day.minutes / most) + '%' })));
    labels.append(h('span', { text: SHORT[weekday(fromIso(day.date))].slice(0, 2) + ' ' + fromIso(day.date).getDate() }));
  }
  const week = days.slice(-7);
  const total = week.reduce((sum, d) => sum + d.minutes, 0);
  const apps = {};
  for (const day of week) for (const [app, mins] of Object.entries(day.apps || {})) apps[app] = (apps[app] || 0) + mins;
  return [
    h('div', { class: 'card' }, h('h3', { text: 'Screen time, the last 14 days' }), chart, labels,
      h('p', { class: 'dim small', text: 'Amber: more than that day’s limit (extra time given).' })),
    h('div', { class: 'cols' },
      h('div', { class: 'card' }, h('h3', { text: 'The last 7 days' }), h('div', { class: 'big', text: span(total) }),
        h('p', { class: 'dim', text: span(total / 7) + ' a day on average' })),
      h('div', { class: 'card' }, h('h3', { text: 'Most used apps, 7 days' }), appBars(apps))),
  ];
}

// ---- Add a child, This PC

function addPage() {
  const free = status.accounts.filter((a) => !a.admin && !status.children.some((c) => c.user === a.user));
  const admins = status.accounts.filter((a) => a.admin);
  return [h('h2', { text: 'Add a child' }),
    h('div', { class: 'card' }, h('h3', { text: 'An account on this PC' }),
      free.length ? h('ul', { class: 'list' }, free.map((a) => h('li', {}, h('span', { text: a.name + ' (' + a.user + ')' }),
        h('button', { class: 'primary', onclick: async () => { if (await act('add_child', { user: a.user }, false)) { await refresh(); current = a.user; tab = 'schedule'; draw(); } } }, 'Make it a child’s'))))
        : h('p', { class: 'dim', text: 'Every standard account is a child’s already.' }),
      admins.length ? h('p', { class: 'dim small', text: 'Administrators (' + admins.map((a) => a.name).join(', ') + ') can’t be children’s accounts: they could switch parental controls off.' }) : null),
    bridge && !elsewhere ? newAccountCard() : h('p', { class: 'dim small', text: 'A new account for a child is made at the PC, in the Parental controls app (it asks for the child’s password).' })];
}

function newAccountCard() {
  const user = h('input', { type: 'text', placeholder: 'User name (small letters, as sam)', autocomplete: 'off' });
  const name = h('input', { type: 'text', placeholder: 'Their name (as Sam)', autocomplete: 'off' });
  const first = h('input', { type: 'password', autocomplete: 'new-password', placeholder: 'Their password' });
  const again = h('input', { type: 'password', autocomplete: 'new-password', placeholder: 'Again' });
  name.addEventListener('input', () => { if (!user.dataset.typed) user.value = name.value.toLowerCase().replace(/[^a-z0-9]/g, '').slice(0, 32); });
  user.addEventListener('input', () => { user.dataset.typed = '1'; });
  return h('div', { class: 'card' }, h('h3', { text: 'A new account for a child' }),
    h('div', { class: 'row' }, name, user), h('div', { class: 'row' }, first, again),
    h('button', { class: 'primary', onclick: async () => {
      if (first.value !== again.value) return error('The two passwords are not the same.');
      if (await act('new_child', { user: user.value.trim(), name: name.value.trim(), password: first.value }, false)) {
        const made = user.value.trim();
        await refresh();
        current = made;
        tab = 'schedule';
        draw();
      }
    } }, 'Make the account'));
}

let others = null;
function othersPage() {
  const list = h('ul', { class: 'list' });
  const card = h('div', { class: 'card' }, h('h3', { text: 'LuxOS PCs on this network' }),
    h('p', { class: 'dim small', text: 'Open one with its own parent’s password to see and change its children’s accounts here.' }), list,
    h('div', { class: 'row' }, h('button', { class: 'quiet', onclick: () => { others = null; look(); } }, 'Look again'),
      elsewhere ? h('button', { class: 'primary', onclick: () => ask('this_pc') }, 'Back to this PC') : null));
  const fill = () => {
    list.replaceChildren();
    if (others === null) return list.append(h('li', { class: 'dim', text: 'Looking…' }));
    if (!others.length) list.append(h('li', { class: 'dim', text: 'None found. They need parental controls on, and to be on this network.' }));
    for (const pc of others) list.append(h('li', {}, h('span', { text: pc.name }), h('button', { class: 'quiet', onclick: () => ask('open_pc', { name: pc.name }) }, 'Open')));
  };
  const look = async () => { fill(); const reply = await ask('others'); others = reply.ok ? reply.pcs : []; fill(); };
  if (others === null) look(); else fill();
  return [h('h2', { text: 'Other PCs' }), card];
}

function pcPage() {
  const pc = status.pc;
  const first = h('input', { type: 'password', autocomplete: 'new-password', placeholder: 'New parent’s password' });
  const again = h('input', { type: 'password', autocomplete: 'new-password', placeholder: 'Again' });
  const model = h('input', { type: 'text', value: pc.family_model || '', placeholder: 'A model’s name (luxos-model list)', class: 'grow', list: 'models' });
  const known = h('datalist', { id: 'models' });
  if (bridge && !elsewhere) ask('models').then((reply) => { for (const m of (reply.models || [])) known.append(h('option', { value: m })); });
  return [h('h2', { text: 'This PC' }),
    h('div', { class: 'card' }, h('h3', { text: 'Children’s accounts' }),
      h('ul', { class: 'list' }, status.children.map((c) => h('li', {}, h('span', { text: c.name + ' (' + c.user + ')' }),
        h('button', { class: 'danger', onclick: () => { if (confirm('Parental controls stop for ' + c.name + '. The account itself stays. Go on?')) act('remove_child', { user: c.user }).then(refresh); } }, 'No longer a child’s'))))),
    h('div', { class: 'card' }, h('h3', { text: 'The family model' }),
      h('p', { class: 'dim small', text: 'The AI model children get, when you allow AI for them.' }),
      h('div', { class: 'row' }, model, known, h('button', { class: 'quiet', onclick: () => act('set_pc', { family_model: model.value.trim() || null }) }, 'Keep'))),
    h('div', { class: 'card' }, h('h3', { text: 'The parent’s password' }),
      h('div', { class: 'row' }, first, again, h('button', { class: 'quiet', onclick: () => {
        if (first.value !== again.value) return error('The two passwords are not the same.');
        act('password', { new: first.value });
      } }, 'Change'))),
    h('div', { class: 'card' }, h('h3', { text: 'On a phone' }),
      h('p', { class: 'dim', text: 'On the same Wi-Fi, open https://' + status.name + '.local:' + pc.port }),
      status.fingerprint ? h('p', { class: 'dim small', text: 'The browser warns about the certificate the first time. Its fingerprint should be: ' + status.fingerprint }) : null)];
}

// ---- signing in, and keeping up to date

function show(which) {
  $('login').hidden = which !== 'login';
  $('not-ready').hidden = which !== 'not-ready';
  $('app').hidden = which !== 'app';
  $('logout').hidden = which !== 'app';
}

function signedOut() {
  setToken('');
  status = null;
  show('login');
  $('password').focus();
}

async function refresh() {
  if (busy || document.activeElement && ['INPUT', 'SELECT', 'TEXTAREA'].includes(document.activeElement.tagName)) return;
  const reply = await ask('status', {}).catch(() => null);
  if (!reply) return;
  if (!reply.ok) return signedOut();
  status = reply;
  draw();
}

$('login').addEventListener('submit', async (event) => {
  event.preventDefault();
  $('login-error').textContent = '';
  const reply = await ask('login', { password: $('password').value }).catch((problem) => ({ ok: false, error: problem.message }));
  $('password').value = '';
  if (!reply.ok) { $('login-error').textContent = reply.error || 'That isn’t the parent’s password.'; return; }
  setToken(reply.token);
  show('app');
  await refresh();
});

$('logout').addEventListener('click', () => signedOut());

// #USER or #USER/TAB opens that child (and tab) first.
function fromAddress() {
  const [who, which] = decodeURIComponent(location.hash.slice(1)).split('/');
  if (who) current = who;
  if (which && TABS.some(([key]) => key === which)) tab = which;
}

async function start() {
  fromAddress();
  const hello = await ask('hello').catch(() => null);
  if (!hello) return error('The PC did not answer.');
  $('pc').textContent = hello.name || '';
  if (!hello.ready) return show('not-ready');
  if (token || hello.parent) {
    const reply = await ask('status', {}).catch(() => null);
    if (reply && reply.ok) { status = reply; show('app'); draw(); }
    else signedOut();
  } else {
    signedOut();
  }
  setInterval(() => { if (status && (tab === 'today' || tab === 'activity' || current === 'pc')) refresh(); }, 20000);
}

start();
