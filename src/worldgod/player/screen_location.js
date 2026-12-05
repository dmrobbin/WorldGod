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
  // read_notice_board (guild hall) and ask_rumours (inn) are how a new character hears of a dungeon, so they are listed there too.
  // The land's lore sits beside them: ask_about (someone here), buy_map (market), buy_field_guide (guild hall), read_lore (what you carry).
  const PLACE_BOUND = ['work', 'collect_gear', 'commission_enhance', 'commission_enchant', 'train_with', 'enhance_gear', 'enchant_gear', 'teach_class',
    'read_notice_board', 'ask_rumours', 'ask_about', 'buy_map', 'buy_field_guide', 'read_lore'];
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
    if (p) return p.name;
    const m = ((WG.state && WG.state.menu) || []).find(x => x.target === id && x.target_name);   // the engine names every target; the id is never shown
    return m ? m.target_name : id;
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
        '<span class="go"><span class="txt">Enter · ' + esc(WG.minutesText(p.beats)) + '</span>' + WG.icon('next') + '</span></button></li>';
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
  // The button's words: the engine's imperative verb when it has one (menu `verb`); otherwise the label, with the person filled in.
  function verbName(e) {
    const who = e.target ? WG.personName(e.target) : '';   // a person, or a thing in the pack (its name comes from the engine)
    const base = e.verb ? e.verb.replace('{target}', who) : (e.label.indexOf('{target}') >= 0 ? e.label.replace('{target}', who) : e.label);
    return e.provider && base.indexOf(e.provider) < 0 ? base + ' from ' + e.provider : base;
  }
  function reasonOf(e) {
    const why = (e.missing || []).map(m => m.label).filter(Boolean);
    return why.length ? why.join('. ') : (e.reason || 'not now');
  }
  function verbRow(e) {
    const found = servicesNamed(e.action, e.target);
    const time = (e.time && e.time.label) || (found.s && found.s.time && found.s.time.label) || '';
    const cost = (e.cost && e.cost.label) || (found.s && found.s.price && found.s.price.label) || '';
    const bits = [cost, time].filter(Boolean).join(' · ');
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
  // The menu can list the same action for the same person more than once (one entry per service); one row shows it, an eligible one first.
  // When several people offer the same action (two healers selling potions), each row names its person.
  function verbList(q) {
    const menu = ((WG.state && WG.state.menu) || []).filter(WG.inPlace);
    const byKey = new Map();
    menu.slice().sort((a, b) => (a.eligible === b.eligible ? 0 : a.eligible ? -1 : 1)).forEach(e => {
      const k = e.action + '|' + (e.target == null ? '' : e.target);
      if (!byKey.has(k)) byKey.set(k, e);
    });
    const unique = Array.from(byKey.values());
    const people = {};
    unique.forEach(e => { people[e.action] = (people[e.action] || 0) + 1; });
    return unique.map(e => (people[e.action] > 1 && e.target ? Object.assign({}, e, {provider: WG.personName(e.target)}) : e))
      .filter(e => !q || (verbName(e) + ' ' + (e.label || '')).toLowerCase().indexOf(q) >= 0);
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
      return '<li class="row-plain"><span><b>' + esc(p.name) + '</b> <small class="muted">' + esc(p.role) + (p.look ? ' · ' + esc(p.look) : '') + (offers ? ' · ' + esc(offers) : '') + '</small></span></li>';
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
    if (people.length) html += section('People', '<ul class="rows">' + people.map(p => '<li class="row-plain"><span><b>' + esc(p.name) + '</b> <small class="muted">' + esc(p.role) + (p.look ? ' · ' + esc(p.look) : '') + '</small></span></li>').join('') + '</ul>');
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

  // The place screen: the whole of the place, with the quick links. The Main screen draws its own short version (screen_main).
  function drawPlace() {
    const s = WG.state, box = $('locView');
    const loc = s && s.location;
    if (!s || !s.character || !loc) { box.innerHTML = ''; return; }
    nextShown = new Set();
    WG.keepFocus(box, () => {
      const body = quickHtml(loc) +
        (loc.place ? section('What you can do here', verbsHtml(''), 'placeVerbs') : '') +
        section('Places', placesHtml(loc)) +
        section('People here', peopleHtml(loc)) +
        waitRows(loc) + waysOut(loc);
      box.innerHTML = (loc.shift ? shiftLine(loc.shift) : '') +
        '<div class="window-body loc-head"><p class="lab">' + esc(header(loc, s)) + '</p>' + placeHere(loc) + '</div>' + body;
    });
  }

  // Messages go to the Main screen's line and the place window's line, whichever is on screen.
  function say(text, kind) {
    ['locMsg', 'placeMsg'].forEach(id => { const el = $(id); if (el) { el.textContent = text; el.className = 'msg ' + (kind || ''); } });
  }
  // ---- Timed choices: one loop for every walk, shift, sleep, wait and timed action ------------------------------------
  // A timed choice goes through skip (POST /api/player/skip). The world runs in chunks of CHUNK beats, so the page stays live:
  // the goal bar shows the progress, Stop ends the loop after the current chunk, and any other stop is said out loud.
  const CHUNK = 40;
  function underWay(d) {
    const l = d && d.location;
    return !!(l && (l.shift || l.trip || l.asleep));
  }
  function endClock(d) {
    const l = d.location || {};
    if (l.shift) return l.shift.until;
    if (l.asleep) return l.asleep.until;
    if (l.trip) { const p = WG.clockParts(d.cycle + l.trip.beats_left); return p.hh + ':' + p.mm; }
    return '';
  }
  function activityOf(d) {
    const l = d.location || {};
    if (l.shift) return 'Working at ' + (l.place ? l.place.name : 'your post');
    if (l.asleep) return 'Sleeping';
    if (l.trip) return 'Walking to ' + (l.trip.dest && l.trip.dest.name ? l.trip.dest.name : 'your destination');
    return 'Working';
  }
  function clockNow(d) { const p = WG.clockParts(d.cycle); return p.hh + ':' + p.mm; }
  // Runs one timed choice to its end. `choose` is the choice (or null for a bare wait); `wait` is {beats} or {hour} for a wait.
  // Resolves with the last answer, so the caller can say what happened in its own place.
  // The engine's detail for a trip that ended without arriving (travel.py, encounters.py): "could not go on", "flees", "beaten".
  WG.endedShort = detail => /could not go on|flees|beaten|fled/i.test(detail || '');
  WG.runTimed = async function (choose, wait, label) {
    if (WG.skipBusy) { say('Something is already under way. Stop it first.', 'bad'); return {ok: false, error: 'busy'}; }
    const run = {stop: false, progress: ''};
    WG.skipBusy = run;
    WG.skipEvents = [];
    let remaining = null, last = {ok: true};
    try {
      let d = WG.state || {};
      if (wait && wait.hour != null) {
        const now = d.time ? d.time.hour * 60 + d.time.minute : 0;
        remaining = Math.max(1, Math.round((((Number(wait.hour) * 60) - now + 1440) % 1440) / 6));
      } else if (wait && wait.beats != null) {
        remaining = Math.max(1, Number(wait.beats));
      }
      const target = remaining != null && d.cycle != null ? WG.clockParts(d.cycle + remaining) : null;
      run.progress = (label || 'Working') + '… ' + clockNow(d) + (target ? ' of ' + target.hh + ':' + target.mm : '');
      WG.renderGoal();
      WG.drawLocation();
      for (let guard = 0; guard < 400; guard++) {
        const chunk = remaining != null ? Math.min(CHUNK, remaining) : CHUNK;
        const body = {player: WG.PLAYER, until: {beats: chunk}};
        if (guard === 0 && choose) body.choose = choose;
        last = await WG.post('/api/player/skip', body);
        if (!last.ok) { say(last.error, 'bad'); break; }
        WG.skipEvents = WG.skipEvents.concat(last.events || []);
        if (remaining != null) remaining -= (last.beats || chunk);
        // "done" ends one leg of a walk as well as the walk: a journey still under way (more legs to go) carries on here
        if (last.stopped_because === 'done' && remaining == null && !run.stop) {
          await WG.refresh();
          if (underWay(WG.state || {})) continue;
        }
        if (last.stopped_because !== 'elapsed') {
          if (last.stopped_because === 'done' && WG.endedShort(last.detail)) {
            // a trip that did not arrive (could not go on, fled, beaten): said as a problem, never as a normal arrival
            say(last.detail, 'bad'); WG.toast('The trip ended short', last.detail, 'err');
          } else if (last.stopped_because === 'done') say(last.detail || 'Done.', 'good');
          else { say(last.detail || 'Stopped.', 'bad'); WG.toast('Stopped', last.detail || last.stopped_because); }
          break;
        }
        await WG.refresh();                       // the page takes the new state, and the goal bar its progress
        d = WG.state || {};
        if (remaining != null && remaining <= 0) { say((label || 'Done') + ' ' + clockNow(d) + '.', 'good'); break; }
        if (remaining == null && !underWay(d)) { say((label || 'Done') + '. Now ' + clockNow(d) + '.', 'good'); break; }
        // a walk, shift or sleep names what is under way; a plain wait keeps its own label and its end time
        const under = underWay(d);
        run.progress = (under ? activityOf(d) : (label || 'Working')) + '… ' + clockNow(d) +
          (under ? (endClock(d) ? ' of ' + endClock(d) : '') : (target ? ' of ' + target.hh + ':' + target.mm : ''));
        WG.renderGoal();
        if (run.stop) { say('Stopped at ' + clockNow(d) + '.' + (underWay(d) ? ' It is still under way.' : ''), ''); break; }
      }
      return last;
    } finally {
      WG.skipBusy = null;
      WG.renderGoal();
      await WG.refresh();
    }
  };
  WG.stopTimed = function () { if (WG.skipBusy) WG.skipBusy.stop = true; };

  // A timed action (odd jobs, a lesson, a craft) runs through the same loop as a walk.
  async function act(action, target, label) {
    return WG.runTimed({action: action, target: target == null ? null : target}, null, label);
  }
  // An instant action (a commission, a collection) resolves now: no beat passes and the answer carries the events it made.
  WG.interactNow = function (action, target) { return interact(action, target); };
  // Resolves with {ok, text | error} so a caller on another screen can say what happened in its own place.
  async function interact(action, target) {
    const j = await WG.post('/api/player/interact', {player: WG.PLAYER, action: action, target: target == null ? null : target, choices: {}});
    if (!j.ok) { say(j.error, 'bad'); return {ok: false, error: j.error}; }
    const lines = (j.events || []).map(ev => ev.text || ev.line || '').filter(Boolean);
    const text = lines.length ? lines.join(' ') : 'Done.';
    say(text, 'good');
    await WG.refresh();
    return {ok: true, text: text};
  }
  async function moveTo(to, label) { return WG.runTimed({move: to}, null, label || 'Walking'); }
  WG.moveTo = moveTo;
  async function enter(place) {
    const name = (((WG.state && WG.state.location && WG.state.location.exits && WG.state.location.exits.places) || []).find(p => p.id === place) || {}).name;
    return moveTo({type: 'place', id: place}, 'Walking' + (name ? ' to ' + name : ''));
  }
  async function waitFor(beats) { return WG.runTimed(null, {beats: Number(beats)}, 'Waiting'); }
  // Any next step the engine offers (an action, a walk, a wait): the one way the page takes one, from any screen. Resolves with the answer.
  WG.doStep = async function (n) {
    if (!n) return {ok: false, error: 'Nothing to do.'};
    if (n.kind === 'action') {
      const target = n.target == null ? null : n.target;
      return n.time && n.time.kind === 'instant' ? interact(n.action, target) : act(n.action, target);
    }
    if (n.kind === 'move') return moveTo(n.to);
    if (n.kind === 'wait') return waitFor(n.beats);
    return {ok: false, error: 'That step is only a note.'};
  };
  function runNext(i) { return WG.doStep(nextSteps[Number(i)]); }

  WG.townClick = function (e) {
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
    if (m) { showAll[m.dataset.more] = !showAll[m.dataset.more]; WG.drawLocation(); return; }
    const op = t.closest('button[data-open-place]');
    if (op) { WG.open('win-place', op); return; }
    const go = t.closest('button[data-go-type]');
    if (go && go.getAttribute('aria-disabled') !== 'true') { moveTo({type: go.dataset.goType, id: go.dataset.goId}, 'Walking to ' + go.dataset.goName); return; }
    if (t.closest('button[data-open-travel]')) WG.open('win-travel', t.closest('button'));
  };

  // Search: the Main screen's box. An empty query shows the normal screen.
  WG.town = {
    verbRow: verbRow,
    verbList: verbList,
    placeRow: placeRow,
    groupedPlaces: groupedPlaces,
    results: resultsHtml,
    query: () => query,
    beginBox: () => { nextShown = new Set(); },
    search: q => { query = String(q || '').trim().toLowerCase(); WG.drawLocation(); },
  };
  // A full redraw: the next-step buttons are numbered afresh, then every container that shows the place is drawn.
  WG.drawLocation = function () {
    nextSteps = [];
    drawPlace();
    if (WG.drawMain) WG.drawMain();
  };
  WG.screens.location = {onState: function () { WG.drawLocation(); }};
})();
