/* The location: where the character is, the places and people here, the services a person offers, work ready to collect, the
   ways out and the waiting offers. Everything comes from the state's "location" block (playerview.location) and the menu. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  const CAP = 8;          // a long list shows this many, and a button shows the rest
  let selected = null;    // the id of the person whose services are open
  const showAll = {places: false, people: false};
  function capped(list, key, draw) {
    if (showAll[key] || list.length <= CAP) return list;
    return list.slice(0, CAP);
  }
  function more(list, key) {
    if (list.length <= CAP) return '';
    return '<div class="acts"><button type="button" class="btn sm" data-more="' + key + '">' +
      (showAll[key] ? 'Show fewer' : 'Show all ' + list.length) + '</button></div>';
  }
  function section(title, inner) {
    return '<h3 class="cmd-group-t">' + esc(title) + '</h3><div class="window-body">' + inner + '</div>';
  }

  function menuFor(action, target) {
    const menu = (WG.state && WG.state.menu) || [];
    return menu.find(e => e.action === action && (target == null ? e.target == null : e.target === target)) || null;
  }
  // While on an odd-jobs shift the character cannot move or sleep (playerview: shift). The reason is the same wherever it shows.
  function shiftReason(loc) { return loc && loc.shift ? 'On a shift until ' + loc.shift.until : ''; }
  WG.shiftReason = shiftReason;
  // A menu target is a person id; show the name when the person is in view here (work targets always are).
  WG.personName = function (id) {
    const here = (WG.state && WG.state.location && WG.state.location.here) || [];
    const p = here.find(x => x.id === id);
    return p ? p.name : id;
  };
  function shiftLine(sh) {
    return '<div class="window-body"><p class="lab">' + WG.icon('bag') + ' On a shift</p><p>Working for ' + esc(sh.employer.name) +
      ', until ' + esc(sh.until) + '. About ' + esc(WG.minutesText(sh.beats_left)) + ' to go.</p></div>';
  }
  function header(loc, s) {
    const t = loc.time || {};
    const parts = [loc.site ? loc.site.name : null, loc.place ? loc.place.name : null, (t.clock || '') + (t.phase ? ' · ' + WG.pretty(t.phase) : '')];
    return parts.filter(Boolean).join(' · ');
  }
  function placeHere(loc) {
    const p = loc.place;
    if (!p) return '<p class="hint">You are out in the open country.</p>';
    const hours = p.home ? '' : ' Open ' + String(p.opens).padStart(2, '0') + ':00 to ' + String(p.closes).padStart(2, '0') + ':00.';
    return '<p><strong>' + esc(p.name) + '</strong>, ' + esc(p.label || WG.pretty(p.kind)) + (p.home ? ' (a home)' : '') + '.' +
      (p.description ? ' <span class="muted">' + esc(p.description) + '</span>' : '') + esc(hours) + '</p>';
  }
  function placesRows(loc) {
    const places = (loc.exits && loc.exits.places) || [];
    if (!places.length) return WG.empty('No other places here', 'Other places in this settlement appear here.');
    return '<ul class="rows indexed">' + capped(places, 'places').map(p => {
      const why = shiftReason(loc) || (p.open ? '' : (p.opens_in != null ? 'Opens in ' + WG.minutesText(p.opens_in) : 'Closed at this hour'));
      return '<li><button type="button" class="row-btn no-icon"' + (why ? ' aria-disabled="true" aria-describedby="pw-' + esc(p.id) + '"' : '') +
        ' data-enter="' + esc(p.id) + '"><span class="t"><b>' + esc(p.name) + '</b><small>' + esc(WG.pretty(p.kind)) + ', ' +
        esc(WG.minutesText(p.beats)) + ' away</small>' + (why ? '<small class="reason" id="pw-' + esc(p.id) + '">' + esc(why) + '</small>' : '') +
        '</span><span class="go"><span class="txt">' + (why ? (shiftReason(loc) ? 'Not now' : 'Closed') : 'Enter') + '</span>' + WG.icon(why ? 'lock' : 'next') + '</span></button></li>';
    }).join('') + '</ul>' + more(places, 'places');
  }
  function peopleRows(loc) {
    const people = loc.here || [];
    let html = '';
    if (!people.length) html += '<p class="muted">No one you know is here.</p>';
    else html += '<ul class="rows indexed">' + capped(people, 'people').map(p => {
      const open = selected === p.id;
      const offers = p.services && p.services.length ? p.services.map(s => s.label).join(', ') : 'No services';
      return '<li><button type="button" class="row-btn no-icon' + (open ? ' chosen' : '') + '" aria-expanded="' + open + '" data-person="' + esc(p.id) + '">' +
        '<span class="t"><b>' + esc(p.name) + '</b><small>' + esc(p.role) + (p.services && p.services.length ? ' · ' + esc(offers) : '') + '</small></span>' +
        '<span class="go"><span class="txt">' + (open ? 'Close' : (p.services && p.services.length ? 'Services' : 'Talk')) + '</span>' + WG.icon('next') + '</span></button>' +
        (open ? servicesOf(p) : '') + '</li>';
    }).join('') + '</ul>' + more(people, 'people');
    if (loc.crowd) html += '<p class="hint">A crowd of about ' + esc(loc.crowd) + ' more, who are not known to you.</p>';
    return html;
  }
  function servicesOf(p) {
    if (!p.services || !p.services.length) return '<div class="window-body"><p class="hint">Nothing to offer here.</p></div>';
    return '<div class="window-body">' + p.services.map(s => {
      // a service names the menu action that runs it (playerview: action); none means an intent with no button here
      if (!s.action) return '<p class="hint">' + esc(s.label) + ': not run from this page.</p>';
      const entry = menuFor(s.action, p.id);
      if (!entry) return '<p class="hint">' + esc(s.label) + ': not on the menu here yet. Use the Actions window.</p>';
      if (entry.eligible) return '<div class="acts"><button type="button" class="btn primary" data-service-action="' + esc(s.action) +
        '" data-target="' + esc(p.id) + '">' + esc(s.label) + '</button></div>';
      return '<p class="reason">' + esc(s.label) + ': ' + esc(entry.reason || 'not now') + '</p>';
    }).join('') + '</div>';
  }
  function workRows() {
    const ready = ((WG.state && WG.state.menu) || []).filter(e => e.action === 'collect_gear' && e.eligible);
    if (!ready.length) return '';
    return section('Ready to collect', '<ul class="rows indexed">' + ready.map(e =>
      '<li><button type="button" class="row-btn no-icon" data-collect="' + esc(e.target || '') + '"><span class="t"><b>' +
      esc(e.label.replace('{target}', e.target ? WG.personName(e.target) : 'your work')) + '</b></span><span class="go"><span class="txt">Collect</span>' +
      WG.icon('next') + '</span></button></li>').join('') + '</ul>');
  }
  function waitRows(loc) {
    const until = (loc.actions && loc.actions.wait && loc.actions.wait.until) || [];
    if (!until.length) return '';
    return section('Wait', '<div class="acts">' + until.map(w =>
      '<button type="button" class="btn" data-wait="' + esc(w.beats) + '">Wait ' + esc(w.label) + ' (' + esc(WG.minutesText(w.beats)) + ')</button>').join('') +
      '</div>');
  }
  function waysOut(loc) {
    const x = loc.exits || {};
    const n = (x.zones || []).length, sites = (x.sites || []).length, homes = (x.homes || []).length;
    return section('Ways out', '<p class="hint">' + esc(n) + ' open-country route' + (n === 1 ? '' : 's') + ', ' +
      esc(sites) + ' site' + (sites === 1 ? '' : 's') + ' you know' + (homes ? ', ' + esc(homes) + ' home' + (homes === 1 ? '' : 's') + ' to visit' : '') + '.</p>' +
      '<div class="acts"><button type="button" class="btn" data-open-travel="1">Travel and sleep</button></div>');
  }

  function draw() {
    const s = WG.state, box = $('locView');
    const loc = s && s.location;
    if (!s || !s.character || !loc) { box.innerHTML = ''; return; }
    WG.keepFocus(box, () => {
      box.innerHTML =
        (loc.shift ? shiftLine(loc.shift) : '') +
        '<div class="window-body loc-head"><p class="lab">' + esc(header(loc, s)) + '</p>' + placeHere(loc) + '</div>' +
        section('Places here', placesRows(loc)) +
        section('People here', peopleRows(loc)) +
        workRows() + waitRows(loc) + waysOut(loc);
    });
  }

  function say(text, kind) { $('locMsg').textContent = text; $('locMsg').className = 'msg ' + (kind || ''); }
  async function act(action, target) {
    const j = await WG.post('/api/player/action', {player: WG.PLAYER, action: action, target: target == null ? null : target});
    say(j.ok ? 'Chosen for the next beat.' : j.error, j.ok ? 'good' : 'bad');
    if (j.ok) await WG.refresh();
  }
  async function enter(place) {
    const j = await WG.post('/api/player/move', {player: WG.PLAYER, to: {type: 'place', id: place}});
    say(j.ok ? 'Chosen: you go in next beat.' : j.error, j.ok ? 'good' : 'bad');
    if (j.ok) await WG.refresh();
  }
  async function waitFor(beats) {
    say('Waiting...', '');
    // The goal line says what the wait is for, until the call answers.
    const now = WG.state && WG.state.cycle;
    if (typeof now === 'number') { const p = WG.clockParts(now + Number(beats)); WG.waitingUntil = p.hh + ':' + p.mm; }
    WG.renderGoal();
    try {
      const j = await WG.post('/api/session/advance', {cycles: Number(beats)});
      if (j.waiting) { say('A choice is needed before time can pass.', 'bad'); return; }
      if (!j.ok) { say(j.error, 'bad'); return; }
      say('Waited ' + WG.minutesText(Number(beats)) + '.', 'good');
      await WG.refresh();
    } finally {
      WG.waitingUntil = null;
      WG.renderGoal();
    }
  }

  $('locView').addEventListener('click', e => {
    const t = e.target;
    const person = t.closest('button[data-person]');
    if (person) { selected = selected === person.dataset.person ? null : person.dataset.person; draw(); return; }
    const svc = t.closest('button[data-service-action]');
    if (svc) { act(svc.dataset.serviceAction, svc.dataset.target); return; }
    const col = t.closest('button[data-collect]');
    if (col) { act('collect_gear', col.dataset.collect || null); return; }
    const en = t.closest('button[data-enter]');
    if (en && en.getAttribute('aria-disabled') !== 'true') { enter(en.dataset.enter); return; }
    const w = t.closest('button[data-wait]');
    if (w) { waitFor(w.dataset.wait); return; }
    const m = t.closest('button[data-more]');
    if (m) { showAll[m.dataset.more] = !showAll[m.dataset.more]; draw(); return; }
    if (t.closest('button[data-open-travel]')) WG.open('win-travel', t.closest('button'));
  });

  WG.screens.location = {onState: function () { draw(); }};
  WG.drawLocation = draw;
})();
