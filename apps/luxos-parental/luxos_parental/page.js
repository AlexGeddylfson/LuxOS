// The phone page: the parent's password once, then each child's PC account with Lock, Unlock and
// extra time. The token lives in this tab only (sessionStorage); text from the PC is put in with
// textContent, never as HTML.
'use strict';

const $ = (id) => document.getElementById(id);
let token = sessionStorage.getItem('luxos-parental') || '';
let timer = null;

async function ask(op, body = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = 'Bearer ' + token;
  const response = await fetch('/api/' + op, { method: 'POST', headers, body: JSON.stringify(body) });
  if (!response.ok) throw new Error('The PC said ' + response.status);
  return response.json();
}

function show(which) {
  $('login').hidden = which !== 'login';
  $('not-ready').hidden = which !== 'not-ready';
  $('children').hidden = which !== 'children';
  $('refresh').hidden = $('logout').hidden = which !== 'children';
}

function error(text) {
  $('error').textContent = text || '';
}

function render(status) {
  $('pc').textContent = status.name || '';
  const place = $('children');
  place.replaceChildren();
  if (!status.children.length) {
    const none = document.createElement('p');
    none.textContent = 'No child accounts yet. Add one at the PC, in the Parental controls app.';
    place.append(none);
  }
  for (const child of status.children) {
    const card = $('child').content.firstElementChild.cloneNode(true);
    const locked = child.state.lock !== null;
    card.querySelector('.name').textContent = child.name;
    const badge = card.querySelector('.badge');
    badge.textContent = locked ? 'Locked' : child.logged_in ? 'Using it' : 'Not logged in';
    badge.classList.toggle('locked', locked);
    card.querySelector('.words').textContent = child.words;
    card.querySelector('.used').textContent = 'Used today: ' + span(child.used);
    card.querySelector('.lock-row').hidden = child.state.lock === 'parent';
    card.querySelector('.unlock').hidden = !locked;
    card.querySelector('.lock').addEventListener('click', () =>
      act('lock', { user: child.user, message: card.querySelector('.message').value }));
    card.querySelector('.unlock').addEventListener('click', () => act('unlock', { user: child.user }));
    for (const button of card.querySelectorAll('.extra')) {
      button.addEventListener('click', () =>
        act(child.state.lock === 'parent' ? 'unlock' : 'extra',
            { user: child.user, minutes: Number(button.dataset.minutes) }));
    }
    place.append(card);
  }
}

function span(minutes) {
  return minutes < 60 ? minutes + ' min' : Math.floor(minutes / 60) + ' h ' + String(minutes % 60).padStart(2, '0') + ' min';
}

async function act(op, body) {
  error('');
  try {
    const reply = await ask(op, body);
    if (!reply.ok) return expired(reply);
    render(reply);
  } catch (problem) {
    error(problem.message);
  }
}

function expired(reply) {
  if (/password/.test(reply.error || '')) {
    token = '';
    sessionStorage.removeItem('luxos-parental');
    show('login');
  }
  error(reply.error);
}

async function refresh() {
  error('');
  try {
    const reply = await ask('status');
    if (!reply.ok) return expired(reply);
    show('children');
    render(reply);
  } catch (problem) {
    error(problem.message);
  }
}

async function start() {
  try {
    const hello = await ask('hello');
    $('pc').textContent = hello.name || '';
    if (!hello.ready) return show('not-ready');
  } catch (problem) {
    return error(problem.message);
  }
  if (token) {
    await refresh();
  } else {
    show('login');
  }
  clearInterval(timer);
  timer = setInterval(() => { if (token && !document.hidden) refresh(); }, 15000);
}

$('login').addEventListener('submit', async (event) => {
  event.preventDefault();
  $('login-error').textContent = '';
  try {
    const reply = await ask('login', { password: $('password').value });
    if (!reply.ok) {
      $('login-error').textContent = reply.error || "That isn't the parent's password.";
      return;
    }
    token = reply.token;
    sessionStorage.setItem('luxos-parental', token);
    $('password').value = '';
    await refresh();
  } catch (problem) {
    $('login-error').textContent = problem.message;
  }
});
$('refresh').addEventListener('click', refresh);
$('logout').addEventListener('click', () => {
  token = '';
  sessionStorage.removeItem('luxos-parental');
  show('login');
});
start();
