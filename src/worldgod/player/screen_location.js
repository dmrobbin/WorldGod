/* The town and the place. Where the character is; the places grouped by purpose, open ones first; a search over places, services and
   people; "Where can I...?" quick links; and, inside a place, "What you can do here": every action that belongs to this place, with its
   cost and time. Instant actions (commissions, collecting) resolve at once with no beat passing; timed ones are chosen for the next beat.
   A refusal says what is missing and offers the next step as a button. Everything comes from the state's "location" block and the menu
   (playerview: menu time, cost, missing, next_step; exits.places[].services with the provider's own price and time). */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  const CAP = 8;                       // a long list shows this many, and a button shows the rest
  const showAll = {places: false};
  let query = '';                      // the search, typed in the box above the view
  let nextSteps = [];                  // the next-step buttons drawn last time; data-next is an index into this
  let nextShown = new Set();           // a step that several refusals share is offered once, under the first of them
  // Actions that happen in a place, with the person or the place they need. They are listed in the place, not in the Actions window.
  const PLACE_BOUND = ['work', 'collect_gear', 'commission_enhance', 'commission_enchant', 'train_with', 'enhance_gear', 'enchant_gear', 'teach_class'];
  const FALLBACK_LABEL = {work: 'Take odd jobs', collect_gear: 'Collect your work', commission_enhance: 'Improve gear',
    commission_enchant: 'Enchant gear', train_with: 'Train', enhance_gear: 'Improve gear', enchant_gear: 'Enchant gear', teach_class: 'Learn'};
  // Groups by purpose. A place kind not listed here falls into Civic (the group with no list).
  const GROUPS = [
    ['Craft and trade', ['smithy', 'workshop', 'market']],
    ['Work', ['guild_hall', 'barracks', 'gate']],
    ['Learn', ['trainer_hall']],
    ['Rest', ['inn']],
    ['Civic', null],
  ];
  // The "Where can I...?" links. Each names the service ids that answer it; the place that offers one is the link.
  const QUICK = [
    {id: 'gear', label: 'Improve gear', services: ['enhance_gear', 'enchant_gear']},
    {id: 'coin', label: 'Earn coin', services: [], note: 'odd jobs at a place that hires'},
    {id: 'sleep', label: 'Sleep', services: ['sleep_at_inn']},
    {id: 'train', label: 'Train', services: ['teach_class']},
    {id: 'heal', label: 'Heal', services: []},
  ];

  function capped(list, key) {
    if (showAll[key] || list.length <= CAP) return list;
    return list.slice(0, CAP);
  }
  function more(list, key) {
    if (list.length <= CAP) return '';
    return '<div class="acts"><button type="button" class="btn sm" data-more="' + key + '">' +
      (showAll[key] ? 'Show fewer' : 'Show all ' + list.length) + '</button></div>';
  }
  function section(title, inner, id) {
    return '<section' + (id ? ' id="' + id + '"' : '') + ' class="group"><h3 class="cmd-group-t">' + esc(title) + '</h3><div class="window-body">' + inner + '</div></section>';
  }
  function hereIds() {
    const here = (WG.state && WG.state.location && WG.state.location.here) || [];
    return new Set(here.map(p => p.id));
  }
  // A menu entry that happens in a place: it needs a person here, or a place it names, or it is one of the place actions.
  WG.inPlace = function (e) {
    if (PLACE_BOUND.indexOf(e.action) >= 0) return true;
    if ((e.missing || []).some(m => m.what === 'here')) return true;
    return e.target != null && hereIds().has(e.target);
  };
  // While on an odd-jobs shift the character cannot move or sleep (playerview: shift). The reason is the same wherever it shows.
  function shiftReason(loc) { return loc && loc.shift ? 'On a shift until ' + loc.shift.until : ''; }
  WG.shiftReason = shiftReason;
  // A menu target is a person id; show the name when the person is in view here (work targets always are).
  WG.personName = function (id) {
    const here = (WG.state && WG.state.location && WG.state.location.here) || [];
    const p = here.find(x => x.id === id);
    return p ? p.name : id;
  };
  function hourOf(p) { return String(p.opens).padStart(2, '0') + ':00'; }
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

  // ---- Places -------------------------------------------------------------------------------------------------------
  function placeRow(p, loc) {
    const shut = !p.open;
    if (!shut) {
      return '<li><button type="button" class="row-btn no-icon" data-fkey="p-' + esc(p.id) + '" data-enter="' + esc(p.id) + '">' +
        '<span class="t"><b>' + esc(p.name) + '</b><small>' + esc(WG.pretty(p.kind)) + ', ' + esc(WG.minutesText(p.beats)) + ' away</small></span>' +
        '<span class="go"><span class="txt">Enter</span>' + WG.icon('next') + '</span></button></li>';
    }
    const why = shiftReason(loc) || (p.opens_in != null ? 'Opens ' + hourOf(p) : 'Closed at this hour');
    const wait = shiftReason(loc) || p.opens_in == null ? '' :
      '<div class="row-line"><button type="button" class="btn sm" data-fkey="w-' + esc(p.id) + '" data-wait-beats="' + esc(p.opens_in) + '">Wait until ' +
      esc(hourOf(p)) + ' · ' + esc(WG.minutesText(p.opens_in)) + '</button></div>';
    return '<li class="shut-row"><div class="row-btn no-icon" aria-disabled="true"><span class="t"><b>' + esc(p.name) + '</b><small>' +
      esc(WG.pretty(p.kind)) + ', ' + esc(WG.minutesText(p.beats)) + ' away</small><small class="reason">' + esc(why) + '</small></span>' +
      '<span class="go"><span class="txt">Closed</span>' + WG.icon('lock') + '</span></div>' + wait + '</li>';
  }
  function groupedPlaces(loc) {
    const places = (loc.exits && loc.exits.places) || [];
    const named = new Set([].concat(...GROUPS.filter(g => g[1]).map(g => g[1])));
    const byOpen = (a, b) => (a.open === b.open ? 0 : a.open ? -1 : 1);     // open first; the order within each is the engine's
    return GROUPS.map(g => {
      const inGroup = p => (g[1] ? g[1].indexOf(p.kind) >= 0 : !named.has(p.kind));
      return {title: g[0], list: places.filter(inGroup).slice().sort(byOpen)};
    }).filter(g => g.list.length);
  }
  function placesHtml(loc) {
    const groups = groupedPlaces(loc);
    if (!groups.length) return WG.empty('No other places here', 'Other places in this settlement appear here.');
    const all = groups.reduce((n, g) => n + g.list.length, 0);
    let shown = 0;
    return groups.map(g => {
      const take = showAll.places ? g.list : g.list.slice(0, Math.max(0, CAP - shown));
      shown += take.length;
      if (!take.length) return '';
      return section(g.title + ' · ' + take.length, '<ul class="rows indexed">' + take.map(p => placeRow(p, loc)).join('') + '</ul>');
    }).join('') + (all > CAP ? '<div class="acts"><button type="button" class="btn sm" data-more="places">' +
      (showAll.places ? 'Show fewer' : 'Show all ' + all) + '</button></div>' : '');
  }

  // ---- Services in the town -----------------------------------------------------------------------------------------
  // Every known place's services, each with the place it is in. The price and time are the provider's own.
  function townServices(loc) {
    const out = [];
    ((loc.exits && loc.exits.places) || []).forEach(p => (p.services || []).forEach(s => out.push({s: s, place: p})));
    return out;
  }
  function priceOf(s) { return (s.price && s.price.label) || ''; }
  function providerOf(s) { return s.provider ? s.provider.name : ''; }

  // ---- Quick links --------------------------------------------------------------------------------------------------
  function quickHtml(loc) {
    const all = townServices(loc);
    const chips = QUICK.map(q => {
      const hits = q.services.length ? all.filter(x => q.services.indexOf(x.s.id) >= 0) : [];
      const here = loc.place && hits.some(x => x.place.id === loc.place.id);
      const pick = hits.slice().sort((a, b) => (a.place.open === b.place.open ? 0 : a.place.open ? -1 : 1))[0];
      if (here) return '<button type="button" class="chip" data-fkey="q-' + q.id + '" data-quick-here="1"><b>' + esc(q.label) + '</b><span>' + esc(loc.place.name) + ', here</span><small>See what you can do here</small></button>';
      if (!pick) return '<button type="button" class="chip shut" aria-disabled="true" data-fkey="q-' + q.id + '"><b>' + esc(q.label) + '</b><span>' +
        (q.note ? esc(q.note) : 'Not known in this town yet') + '</span></button>';
      if (!pick.place.open) return '<button type="button" class="chip shut" aria-disabled="true" data-fkey="q-' + q.id + '"><b>' + esc(q.label) + '</b><span>' +
        esc(pick.place.name) + ' · ' + esc(priceOf(pick.s)) + '</span><small class="reason">Opens ' + esc(hourOf(pick.place)) + '</small></button>';
      return '<button type="button" class="chip" data-fkey="q-' + q.id + '" data-quick="' + esc(pick.place.id) + '"><b>' + esc(q.label) + '</b><span>' +
        esc(pick.place.name) + (priceOf(pick.s) ? ' · ' + esc(priceOf(pick.s)) : '') + '</span><small>' + esc(WG.minutesText(pick.place.beats)) +
        ' away · open</small></button>';
    }).join('');
    return section('Where can I…?', '<div class="chips">' + chips + '</div>');
  }

  // ---- What you can do here -----------------------------------------------------------------------------------------
  function servicesNamed(action, target) {
    const here = (WG.state && WG.state.location && WG.state.location.here) || [];
    for (const p of here) {
      if (target != null && p.id !== target) continue;
      const s = (p.services || []).find(x => x.action === action);
      if (s) return {s: s, person: p};
    }
    return {s: null, person: null};
  }
  function verbName(e) {
    const found = servicesNamed(e.action, e.target);
    if (found.s) return found.s.label;
    return FALLBACK_LABEL[e.action] || e.label.replace('{target}', '').trim();
  }
  function reasonOf(e) {
    const why = (e.missing || []).map(m => m.label).filter(Boolean);
    return why.length ? why.join('. ') : (e.reason || 'not now');
  }
  function verbRow(e) {
    const found = servicesNamed(e.action, e.target);
    const name = e.target ? WG.personName(e.target) : (found.person ? found.person.name : '');
    const time = (e.time && e.time.label) || (found.s && found.s.time && found.s.time.label) || '';
    const cost = (e.cost && e.cost.label) || (found.s && found.s.price && found.s.price.label) || '';
    const bits = [name, cost, time].filter(Boolean).join(' · ');
    const key = 'v-' + e.action + '-' + (e.target || '');
    if (e.eligible) {
      const instant = e.time && e.time.kind === 'instant';
      return '<li><button type="button" class="row-btn no-icon" data-fkey="' + esc(key) + '"' +
        (instant ? ' data-interact="' + esc(e.action) + '"' : ' data-verb="' + esc(e.action) + '"') + ' data-target="' + esc(e.target || '') + '">' +
        '<span class="t"><b>' + esc(verbName(e)) + '</b><small>' + esc(bits) + '</small></span>' +
        '<span class="go"><span class="txt">' + (instant ? 'Do it now' : 'Choose') + '</span>' + WG.icon('next') + '</span></button></li>';
    }
    let step = '';
    const n = e.next_step;
    const stepKey = n ? JSON.stringify([n.kind, n.action || null, n.target || null, n.to || null, n.beats == null ? null : n.beats]) : '';
    if (n && n.kind !== 'info' && !nextShown.has(stepKey)) {
      nextShown.add(stepKey);
      nextSteps.push(n);
      step = '<div class="row-line"><button type="button" class="btn primary sm" data-fkey="n-' + esc(key) + '" data-next="' + (nextSteps.length - 1) + '">' +
        esc(n.label) + '</button></div>';
    }
    return '<li class="shut-row"><div class="row-btn no-icon" aria-disabled="true"><span class="t"><b>' + esc(verbName(e)) + '</b><small>' + esc(bits) +
      '</small><small class="reason">' + esc(reasonOf(e)) + '</small></span><span class="go"><span class="txt">Not yet</span>' + WG.icon('lock') + '</span></div>' +
      step + '</li>';
  }
  function verbList(q) {
    const menu = (WG.state && WG.state.menu) || [];
    return menu.filter(WG.inPlace).filter(e => !q || (verbName(e) + ' ' + (e.label || '')).toLowerCase().indexOf(q) >= 0);
  }
  function verbsHtml(q) {
    const list = verbList(q);
    if (!list.length) return '<p class="hint">Nothing to do here' + (q ? ' that matches' : '') + ' right now.</p>';
    return '<ul class="rows">' + list.filter(e => e.eligible).map(verbRow).join('') + list.filter(e => !e.eligible).map(verbRow).join('') + '</ul>';
  }

  // ---- People -------------------------------------------------------------------------------------------------------
  function peopleHtml(loc) {
    const people = loc.here || [];
    let html = '';
    if (!people.length) html += '<p class="muted">No one you know is here.</p>';
    else html += '<ul class="rows">' + people.map(p => {
      const offers = p.services && p.services.length ? p.services.map(s => s.label).join(', ') : '';
      return '<li class="row-plain"><span><b>' + esc(p.name) + '</b> <small class="muted">' + esc(p.role) + (offers ? ' · ' + esc(offers) : '') + '</small></span></li>';
    }).join('') + '</ul>';
    if (loc.crowd) html += '<p class="hint">A crowd of about ' + esc(loc.crowd) + ' more, who are not known to you.</p>';
    return html;
  }

  // ---- Search -------------------------------------------------------------------------------------------------------
  function serviceRow(x, loc) {
    const s = x.s, p = x.place;
    const here = loc.place && loc.place.id === p.id;
    const who = providerOf(s);
    const bits = [who, p.name, WG.minutesText(p.beats) + ' away', priceOf(s), s.time && s.time.label].filter(Boolean).join(' · ');
    let go;
    if (here) go = '<button type="button" class="btn sm" data-fkey="sv-' + esc(s.id) + '" data-quick-here="1">Here: see it</button>';
    else if (!p.open) go = '<div class="row-line"><span class="reason">Opens ' + esc(hourOf(p)) + '</span></div>';
    else go = '<button type="button" class="btn sm" data-fkey="sv-' + esc(s.id) + '" data-quick="' + esc(p.id) + '">Go to ' + esc(p.name) + '</button>';
    return '<li><div class="row-btn no-icon"' + (!here && !p.open ? ' aria-disabled="true"' : '') + '><span class="t"><b>' + esc(s.label) + '</b><small>' + esc(bits) +
      '</small>' + (s.present === false ? '<small class="reason">Not in yet</small>' : '') + '</span></div>' +
      '<div class="row-line">' + go + '</div></li>';
  }
  function resultsHtml(loc) {
    const q = query;
    const hit = (text) => (text || '').toLowerCase().indexOf(q) >= 0;
    const places = ((loc.exits && loc.exits.places) || []).filter(p => hit(p.name + ' ' + WG.pretty(p.kind)));
    const services = townServices(loc).filter(x => hit(x.s.label + ' ' + providerOf(x.s) + ' ' + x.place.name));
    const people = (loc.here || []).filter(p => hit(p.name + ' ' + p.role));
    const verbs = verbList(q);
    if (!places.length && !services.length && !people.length && !verbs.length) {
      return WG.empty('Nothing matches "' + esc(query) + '"', 'Try a service or a name, such as improve, sleep or Carys.');
    }
    let html = '';
    if (verbs.length) html += section('What you can do here', verbsHtml(q));
    if (services.length) html += section('Services in town', '<ul class="rows">' + services.map(x => serviceRow(x, loc)).join('') + '</ul>');
    if (places.length) html += section('Places', '<ul class="rows indexed">' + places.map(p => placeRow(p, loc)).join('') + '</ul>');
    if (people.length) html += section('People', '<ul class="rows">' + people.map(p => '<li class="row-plain"><span><b>' + esc(p.name) + '</b> <small class="muted">' + esc(p.role) + '</small></span></li>').join('') + '</ul>');
    return html;
  }

  // ---- Waiting and ways out -----------------------------------------------------------------------------------------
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
    nextSteps = [];
    nextShown = new Set();
    WG.keepFocus(box, () => {
      let body;
      if (query) {
        body = resultsHtml(loc);
      } else {
        body = quickHtml(loc) +
          (loc.place ? section('What you can do here', verbsHtml(''), 'placeVerbs') : '') +
          section('Places', placesHtml(loc)) +
          section('People here', peopleHtml(loc)) +
          waitRows(loc) + waysOut(loc);
      }
      box.innerHTML = (loc.shift ? shiftLine(loc.shift) : '') +
        '<div class="window-body loc-head"><p class="lab">' + esc(header(loc, s)) + '</p>' + placeHere(loc) + '</div>' + body;
    });
  }

  function say(text, kind) { $('locMsg').textContent = text; $('locMsg').className = 'msg ' + (kind || ''); }
  async function act(action, target) {
    const j = await WG.post('/api/player/action', {player: WG.PLAYER, action: action, target: target == null ? null : target});
    say(j.ok ? 'Chosen for the next beat.' : j.error, j.ok ? 'good' : 'bad');
    if (j.ok) await WG.refresh();
  }
  // An instant action (a commission, a collection) resolves now: no beat passes and the answer carries the events it made.
  async function interact(action, target) {
    const j = await WG.post('/api/player/interact', {player: WG.PLAYER, action: action, target: target == null ? null : target, choices: {}});
    if (!j.ok) { say(j.error, 'bad'); return; }
    const lines = (j.events || []).map(ev => ev.text || ev.line || '').filter(Boolean);
    say(lines.length ? lines.join(' ') : 'Done.', 'good');
    await WG.refresh();
  }
  async function moveTo(to) {
    const j = await WG.post('/api/player/move', {player: WG.PLAYER, to: to});
    say(j.ok ? 'Chosen: you go in next beat.' : j.error, j.ok ? 'good' : 'bad');
    if (j.ok) await WG.refresh();
  }
  async function enter(place) { return moveTo({type: 'place', id: place}); }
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
  async function runNext(i) {
    const n = nextSteps[Number(i)];
    if (!n) return;
    if (n.kind === 'action') {
      const target = n.target == null ? null : n.target;
      return n.time && n.time.kind === 'instant' ? interact(n.action, target) : act(n.action, target);
    }
    if (n.kind === 'move') return moveTo(n.to);
    if (n.kind === 'wait') return waitFor(n.beats);
  }

  $('locView').addEventListener('click', e => {
    const t = e.target;
    const en = t.closest('button[data-enter]');
    if (en && en.getAttribute('aria-disabled') !== 'true') { enter(en.dataset.enter); return; }
    const ia = t.closest('button[data-interact]');
    if (ia && ia.getAttribute('aria-disabled') !== 'true') { interact(ia.dataset.interact, ia.dataset.target || null); return; }
    const verb = t.closest('button[data-verb]');
    if (verb && verb.getAttribute('aria-disabled') !== 'true') { act(verb.dataset.verb, verb.dataset.target || null); return; }
    const next = t.closest('button[data-next]');
    if (next) { runNext(next.dataset.next); return; }
    const q = t.closest('button[data-quick]');
    if (q) { enter(q.dataset.quick); return; }
    if (t.closest('button[data-quick-here]')) { const v = $('placeVerbs'); if (v) v.scrollIntoView({block: 'start'}); return; }
    const wb = t.closest('button[data-wait-beats]');
    if (wb) { waitFor(wb.dataset.waitBeats); return; }
    const w = t.closest('button[data-wait]');
    if (w) { waitFor(w.dataset.wait); return; }
    const m = t.closest('button[data-more]');
    if (m) { showAll[m.dataset.more] = !showAll[m.dataset.more]; draw(); return; }
    if (t.closest('button[data-open-travel]')) WG.open('win-travel', t.closest('button'));
  });
  $('townSearch').addEventListener('input', () => { query = $('townSearch').value.trim().toLowerCase(); draw(); });

  WG.screens.location = {onState: function () { draw(); }};
  WG.drawLocation = draw;
})();
