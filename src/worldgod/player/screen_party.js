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
  // A ten-cell bar, the same one the recruit window draws (screen_recruit.js).
  function bar(now, most) {
    const full = most > 0 ? Math.max(0, Math.min(10, Math.round(now / most * 10))) : 0;
    let cells = '';
    for (let i = 0; i < 10; i++) cells += i < full ? '<i class="on"></i>' : '<i></i>';
    return '<span class="rq-bar" aria-hidden="true">' + cells + '</span>';
  }
  function factsOf(m) {
    return (m.caste_label ? m.caste_label + ' \u00b7 ' : '') + 'Level ' + m.level + ' \u00b7 ' + m.cls_label + ' \u00b7 Rank ' + m.rank + (m.label ? ' \u00b7 ' + m.label : '');
  }
  function gearLine(m) {
    return m.slots && m.slots.length
      ? m.slots.map(s => s.name + ' ' + s.grade).join(' \u00b7 ')
      : 'Nothing worn';
  }
  function statLine(m, stats) {
    return stats.map(s => s.label + ' ' + WG.trimNumber(m.stats[s.key]) + s.unit).join(' \u00b7 ');
  }
  function memberRow(m, stats) {
    const step = m.step;
    const button = step
      ? '<button type="button" class="btn sm" data-action="' + esc(step.action || 'part_ways') + '" data-target="' + esc(m.id) +
        '" data-fkey="pm-' + esc(m.id) + '" title="' + esc(step.label || '') + '" aria-label="' + esc((step.label || 'Part ways') + ' ' + m.name) + '">Part ways</button>'
      : '';
    const hp = m.condition && typeof m.condition === 'object' ? m.condition : null;
    const hpLine = hp
      ? '<div class="rq-vit"><span class="k">HP</span>' + bar(hp.hp, hp.max) +
        '<span class="n">' + Math.round(hp.hp) + ' / ' + Math.round(hp.max) + '</span></div>'
      : '';
    const mpLine = m.max_mp > 0
      ? '<div class="rq-vit"><span class="k">MP</span>' + bar(m.mp, m.max_mp) +
        '<span class="n">' + Math.round(m.mp) + ' / ' + Math.round(m.max_mp) + '</span></div>'
      : '';
    // Long names and facts are cut with an ellipsis; the full text stays in the title tooltip.
    const facts = factsOf(m);
    return '<li class="row-plain stack party-member"><span class="t"><b class="pm-name" title="' + esc(m.name) + '">' + esc(m.name) + '</b>' +
      '<span class="rq-facts pm-trunc" title="' + esc(facts) + '">' + esc(facts) + '</span>' + hpLine + mpLine +
      '<span class="rq-gear">' + esc(gearLine(m)) + '</span>' +
      (stats.length ? '<span class="rq-stats">' + esc(statLine(m, stats)) + '</span>' : '') + '</span>' +
      (button ? '<div class="row-line">' + button + '</div>' : '') + '</li>';
  }
  function candidateRow(c) {
    const step = c.step;
    const button = step
      ? '<button type="button" class="btn sm primary" data-action="' + esc(step.action || 'ask_along') + '" data-target="' + esc(c.id) +
        '" data-fkey="pc-' + esc(c.id) + '" title="' + esc(step.label || '') + '" aria-label="' + esc('Ask along ' + c.name) + '">Ask along</button>'
      : '';
    return '<li class="row-plain stack"><span class="t"><b>' + esc(c.name) + '</b>' + (c.caste_label ? '<small>' + esc(c.caste_label + ' \u00b7 ' + (c.cls || '').replace(/_/g, ' ')) + '</small>' : '') +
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
    $('partyCount').textContent = 'Party \u00b7 ' + size + ' of ' + max + (j.over ? ' \u00b7 over its limit' : j.full ? ' \u00b7 full' : ' \u00b7 room for ' + j.room + ' more');
    $('partyWhy').textContent = 'Limit ' + max + ': ' + j.base + ' + leadership ' + j.leadership + '.' + (j.why ? ' ' + j.why : '');
    WG.keepFocus($('win-party'), () => {
      $('partyMembers').innerHTML = j.members && j.members.length
        ? '<ul class="rows">' + j.members.map(m => memberRow(m, j.stats || [])).join('') + '</ul>'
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
    $('partyCount').textContent = ''; $('partyWhy').textContent = '';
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
