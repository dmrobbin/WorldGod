/* Party: who goes into a dungeon with the character. The members (each with Part ways), the people at a guild hall or inn who can be asked
   along (Ask along), and the next step when the character is not at one of those places. Everything comes from /api/player/party; each
   button is an instant action taken with the target's id (WG.interactNow). */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;

  // A condition is {hp, max, label} for a member, or a plain word for a candidate.
  function conditionText(c) {
    if (!c) return '';
    if (typeof c === 'string') return c;
    const hp = typeof c.hp === 'number' && typeof c.max === 'number' ? Math.round(c.hp) + ' / ' + Math.round(c.max) + ' hit points' : '';
    return [c.label, hp].filter(Boolean).join(' · ');
  }
  function memberRow(m) {
    const step = m.step;
    const button = step
      ? '<button type="button" class="btn sm" data-action="' + esc(step.action || 'part_ways') + '" data-target="' + esc(m.id) +
        '" data-fkey="pm-' + esc(m.id) + '" title="' + esc(step.label || '') + '" aria-label="' + esc((step.label || 'Part ways') + ' ' + m.name) + '">Part ways</button>'
      : '';
    return '<li class="row-plain stack"><span class="t"><b>' + esc(m.name) + '</b>' +
      (m.label ? '<small>' + esc(m.label) + '</small>' : '') +
      (conditionText(m.condition) ? '<small>' + esc(conditionText(m.condition)) + '</small>' : '') + '</span>' +
      (button ? '<div class="row-line">' + button + '</div>' : '') + '</li>';
  }
  function candidateRow(c) {
    const step = c.step;
    const button = step
      ? '<button type="button" class="btn sm primary" data-action="' + esc(step.action || 'ask_along') + '" data-target="' + esc(c.id) +
        '" data-fkey="pc-' + esc(c.id) + '" title="' + esc(step.label || '') + '" aria-label="' + esc('Ask along ' + c.name) + '">Ask along</button>'
      : '';
    return '<li class="row-plain stack"><span class="t"><b>' + esc(c.name) + '</b>' +
      (c.look ? '<small>' + esc(c.look) + '</small>' : '') + WG.fitLine(c) +
      (conditionText(c.condition) ? '<small>' + esc(conditionText(c.condition)) + '</small>' : '') + '</span>' +
      (button ? '<div class="row-line">' + button + '</div>' : '') + '</li>';
  }
  function errorHtml(message) {
    return WG.empty('The party could not be read', message || 'Try again in a moment.') +
      '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
  }

  function draw(j) {
    const size = j.size, min = j.min, max = j.max;
    $('partyCount').textContent = 'Party of ' + size + ' (a dungeon takes ' + min + ' to ' + max + ')' +
      (j.room > 0 ? '. Room for ' + j.room + ' more.' : '.');
    WG.keepFocus($('win-party'), () => {
      $('partyMembers').innerHTML = j.members && j.members.length
        ? '<ul class="rows">' + j.members.map(memberRow).join('') + '</ul>'
        : WG.empty('You go alone', (j.empty && j.empty.members) || 'A dungeon takes at least ' + min + '.');
      const a = j.asking || {};
      let html = '';
      if (a.here) {
        html = a.candidates && a.candidates.length
          ? '<ul class="rows scroll">' + a.candidates.map(candidateRow).join('') + '</ul>'
          : WG.empty('Nobody to ask here', (j.empty && j.empty.candidates) || 'Nobody here will come along right now.');
      } else {
        html = '<p class="hint">Companions are asked at the ' + esc(a.where || 'guild hall or inn') + '.</p>' +
          (a.next_step ? '<div class="row-line">' + WG.stepButton(a.next_step, 'party-next') + '<small>' + esc(a.next_step.label) + '</small></div>' : '');
      }
      $('partyAsk').innerHTML = html;
    });
  }
  function drawError(message) {
    $('partyMembers').innerHTML = errorHtml(message);
    $('partyAsk').innerHTML = '';
    $('partyCount').textContent = '';
  }

  async function load() {
    const n = ++seq;
    const j = await WG.getRetry('/api/player/party?player=' + WG.PLAYER);
    if (n !== seq) return;
    if (!j || !j.ok) { drawError(j && j.error); return; }
    draw(j);
  }

  // Part ways and Ask along are instant: the engine answers now and the page redraws with the new state.
  async function takeAction(b) {
    b.setAttribute('aria-busy', 'true');
    const r = await WG.interactNow(b.dataset.action, b.dataset.target);
    b.removeAttribute('aria-busy');
    $('partyMsg').textContent = r.ok ? r.text : r.error;
    $('partyMsg').className = 'msg ' + (r.ok ? 'good' : 'bad');
    if (r.ok) load();
  }
  $('win-party').addEventListener('click', e => {
    if (e.target.closest('button[data-retry]')) { load(); return; }
    const b = e.target.closest('button[data-action]');
    if (b && b.getAttribute('aria-busy') !== 'true') takeAction(b);
    const step = e.target.closest('button[data-step]');
    if (step) WG.doStep(JSON.parse(step.dataset.step));
  });

  WG.windowHooks['win-party'] = {open: function () { $('partyMsg').textContent = ''; load(); }};
  WG.screens.party = {onState: function () { if (WG.top() && WG.top().id === 'win-party') return load(); }};
})();
