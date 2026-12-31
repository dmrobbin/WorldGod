/* The town and the place. Where the character is; the places grouped by purpose, open ones first; a search over places, services and
   people; "Where can I...?" quick links; and, inside a place, "What you can do here": every action that belongs to this place, with its
   cost and time. Instant actions (commissions, collecting) resolve at once with no time passing; timed ones run through the one loop below.
   A refusal says what is missing and offers the next step as a button. Everything comes from the state's "location" block and the menu
   (playerview: menu time, cost, missing, next_step; exits.places[].services with the provider's own price and time). */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  const CAP = 8;
  // The rows that open a card first: a lesson (the class), signing on at the guild (the preview), a commission (its picker).
  const CARDED = ['reclass', 'learn_class', 'sign_on_guild', 'commission_enchant', 'commission_enhance', 'hunt_wild', 'buy_gear', 'buy_gear_workshop', 'buy_gear_market', 'commission_gear', 'commission_gear_workshop', 'trade_market', 'trade_smithy', 'trade_workshop', 'trade_guild', 'trade_healer', 'recruit', 'quest_board', 'workbench'];                       // a long list shows this many, and a button shows the rest
  const showAll = {places: false};
  let query = '';                      // the search, typed in the box above the view
  let nextSteps = [];                  // the next-step buttons drawn last time; data-next is an index into this
  let nextShown = new Set();           // a step that several refusals share is offered once, under the first of them
  let cardPicks = [];                  // the rows that open a card first (a lesson, signing on, a commission); data-card indexes this
  // Groups by purpose. A place kind not listed here falls into Civic (the group with no list).
  const GROUPS = [
    ['Craft and trade', ['smithy', 'workshop', 'market']],
    ['Work', ['guild_hall', 'barracks', 'gate']],
    ['Rest', ['inn']],
    ['Civic', null],
  ];
  // The "Where can I...?" links. Each names the service ids that answer it; the place that offers one is the link.
  const QUICK = [
    {id: 'gear', label: 'Improve gear', services: ['enhance_gear', 'enchant_gear']},
    {id: 'coin', label: 'Earn coin', services: [], note: 'odd jobs at a place that hires'},
    {id: 'sleep', label: 'Sleep', services: ['sleep_at_inn']},
    {id: 'train', label: 'Learn a class', services: ['reclass']},
    {id: 'heal', label: 'Heal', services: ['treat_wounds', 'buy_potion']},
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
  // A menu entry belongs to a place by its `where` (the engine's kind of place, "here" for a person or work at this place, "anywhere"
  // for a thing the character carries). Sleeping and logging off are intents: they belong to an inn, or to a home for sleeping at home.
  function belongsHere(e) {
    const p = WG.state && WG.state.location && WG.state.location.place;
    if (!p) return false;
    if (e.intent && e.intent.kind === 'log_off') return p.kind === 'inn' || !!p.home;
    if (e.where === 'here' || e.where === p.kind) return true;
    return e.where === 'home' && !!p.home;
  }
  // The menu entries the place screen (and the Actions window, in World mode) does not show: the place's own and the anywhere ones.
  WG.inPlace = function (e) { return e.where === 'anywhere' || belongsHere(e); };
  // The busy line, in the engine's words for what the character is held at ("Learning pikeman at the guild desk", "Resting at The Inn").
  WG.busyText = function (loc) {
    const sh = loc && loc.shift;
    return sh ? (sh.label || 'Busy') + ' until ' + sh.until : '';
  };
  // While held (a shift, a lesson, a rest or treatment) the character cannot move or sleep. The reason is the same wherever it shows.
  function shiftReason(loc) { return loc && loc.shift ? WG.busyText(loc) : ''; }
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
    return '<div class="window-body"><p class="lab">' + WG.icon('bag') + ' ' + esc(sh.label || 'Busy') + '</p><p>Until ' + esc(sh.until) +
      '. About ' + esc(WG.minutesText(sh.beats_left)) + ' to go.</p></div>';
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
      return '<li data-for="' + esc(p.id) + '"><button type="button" class="row-btn no-icon" data-fkey="p-' + esc(p.id) + '" data-enter="' + esc(p.id) + '">' +
        '<span class="t"><b>' + esc(p.name) + '</b><small>' + esc(WG.pretty(p.kind)) + ', ' + esc(WG.minutesText(p.beats)) + ' away</small></span>' +
        '<span class="go"><span class="txt">Enter · ' + esc(WG.minutesText(p.beats)) + '</span>' + WG.icon('next') + '</span></button></li>';
    }
    const why = shiftReason(loc) || (p.opens_in != null ? 'Opens ' + hourOf(p) : 'Closed at this hour');
    const wait = shiftReason(loc) || p.opens_in == null ? '' :
      '<div class="row-line"><button type="button" class="btn sm" data-fkey="w-' + esc(p.id) + '" data-wait-beats="' + esc(p.opens_in) + '">Wait until ' +
      esc(hourOf(p)) + ' · ' + esc(WG.minutesText(p.opens_in)) + '</button></div>';
    return '<li class="shut-row" data-for="' + esc(p.id) + '"><div class="row-btn no-icon" aria-disabled="true"><span class="t"><b>' + esc(p.name) + '</b><small>' +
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

  // ---- What you carry: the materials the market or the guild pays for, what each fetches here and the total (numbers.pack) ---------------
  function carriedHtml(loc) {
    const kind = loc.place && loc.place.kind;
    const pack = ((WG.state && WG.state.numbers && WG.state.numbers.pack) || []);
    if (!pack.length || (kind !== 'market' && kind !== 'guild_hall')) return '';
    const rows = pack.map(x => '<li class="row-plain"><span class="t"><b>' + esc(x.label) + '</b><small>' + esc(WG.trimNumber(x.count)) + ' carried · ' +
      esc(x.unit) + ' coin each</small></span><span class="go"><span class="txt">' + esc(WG.coin(x.value)) + ' coin</span></span></li>').join('');
    return '<ul class="rows">' + rows + '</ul>';
  }
  WG.trimNumber = function (n) { return String(Math.round(Number(n) * 100) / 100); };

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
        esc(pick.place.name) + (priceOf(pick.s) ? ' · ' + esc(priceOf(pick.s)) : '') + '</span><small class="reason">Opens ' + esc(hourOf(pick.place)) + '</small></button>';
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
  function packItem(id) { return ((WG.state && WG.state.numbers && WG.state.numbers.pack) || []).find(x => x.id === id) || null; }
  function verbName(e) {
    const item = e.target ? packItem(e.target) : null;          // a material in the pack: its label and how many are carried
    const who = item ? item.label : e.target ? WG.personName(e.target) : '';   // a person, or a thing (its name comes from the engine)
    const cls = e.preview ? e.preview.label : 'a class';    // a lesson names the class it teaches
    const text = e.verb || e.label;
    const base = text.replace('{class}', cls).replace('{target}', who || 'someone')
      .replace('{qty}', item ? String(Math.round(item.count * 100) / 100) : '');
    return e.provider && base.indexOf(e.provider) < 0 ? base + ' from ' + e.provider : base;
  }
  function reasonOf(e) {
    const why = (e.missing || []).map(m => m.label).filter(Boolean);
    return why.length ? why.join('. ') : (e.reason || 'not now');
  }
  // The menu's help line, shown under the verb when the engine gives one (no line when it does not). A class on the guild desk's list says what the class
  // is instead (its own description): the desk says what a lesson does once, in the list's intro.
  function helpLine(e) {
    const text = e.help;
    return text ? '<small class="muted help">' + esc(text) + '</small>' : '';
  }
  // The cost and time a row shows under its verb ("from 12 coin · 40 min"); the station on the map says the same.
  function verbBits(e) {
    const found = servicesNamed(e.action, e.target);
    const time = (e.time && e.time.label) || (found.s && found.s.time && found.s.time.label) || '';
    const cost = (e.cost && e.cost.label) || (found.s && found.s.price && found.s.price.label) || '';
    return [cost, time].filter(Boolean).join(' · ');
  }
  function verbRow(e) {
    const bits = verbBits(e);
    const key = 'v-' + e.action + '-' + (e.target || '');
    if (e.eligible) {
      const instant = e.time && e.time.kind === 'instant';
      let attr = instant ? ' data-interact="' + esc(e.action) + '"' : ' data-verb="' + esc(e.action) + '" data-label="' + esc(verbName(e)) + '"';
      let how = instant ? 'Do it now' : 'Choose';
      if (e.intent && e.intent.kind === 'sleep') { attr = ' data-sleep-at="' + esc(e.intent.at) + '"'; how = 'Go to bed'; }
      else if (e.intent && e.intent.kind === 'log_off') { attr = ' data-log-off="1"'; how = 'Do it now'; }
      else if (CARDED.indexOf(e.action) >= 0) { cardPicks.push(e); attr = ' data-card="' + (cardPicks.length - 1) + '"'; how = e.shop ? 'Browse' : e.action === 'reclass' || e.action === 'recruit' || e.action === 'quest_board' || e.action === 'workbench' || e.window || e.action.indexOf('trade_') === 0 ? 'Open' : 'Review'; }
      else if (e.action === 'sell_at_market' || e.action === 'sell_at_guild') { how = 'Sell'; }
      return '<li><button type="button" class="row-btn no-icon" data-fkey="' + esc(key) + '"' + attr + ' data-target="' + esc(e.target || '') + '">' +
        '<span class="t"><b>' + esc(verbName(e)) + '</b><small>' + esc(bits) + '</small>' + helpLine(e) + '</span>' +
        '<span class="go"><span class="txt">' + esc(how) + '</span>' + WG.icon('next') + '</span></button></li>';
    }
    let step = '';
    const n = e.next_step;
    const stepKey = n ? JSON.stringify([n.kind, n.action || null, n.target || null, n.to || null, n.beats == null ? null : n.beats]) : '';
    if (n && n.kind === 'info' && n.label && reasonOf(e).indexOf(n.label) < 0) {   // words only: what to do next, said under the reason (no button)
      step = '<div class="row-line"><small class="muted">' + esc(n.label) + '</small></div>';
    } else if (n && n.kind !== 'info' && !nextShown.has(stepKey)) {
      nextShown.add(stepKey);
      nextSteps.push(n);
      step = '<div class="row-line"><button type="button" class="btn primary sm" data-fkey="n-' + esc(key) + '" data-next="' + (nextSteps.length - 1) + '">' +
        esc(n.label) + '</button></div>';
    }
    return '<li class="shut-row"><div class="row-btn no-icon" aria-disabled="true"><span class="t"><b>' + esc(verbName(e)) + '</b><small>' + esc(bits) +
      '</small>' + helpLine(e) + '<small class="reason">' + esc(reasonOf(e)) + '</small></span><span class="go"><span class="txt">Not yet</span>' + WG.icon('lock') + '</span></div>' +
      step + '</li>';
  }
  // The menu can list the same action for the same person more than once (one entry per service); one row shows it, an eligible one first.
  // The guild desk: the menu has a row for every class on its list (learn_class), or one row saying why the desk is shut. All of them become one "Reclass" row, in the place of the first,
  // that opens the Reclass window (screen_reclass.js). It is open when the desk is (a class row exists); else it is the desk's own refusal, with its reason and its next step.
  function deskRow(list) {
    const desk = list.filter(e => e.action === 'learn_class');
    if (!desk.length) return list;
    const classes = desk.filter(e => e.target != null), open = classes.filter(e => e.eligible).length;
    const base = classes.find(e => e.eligible) || classes[0] || desk[0];
    const row = Object.assign({}, base, {action: 'reclass', label: 'Reclass', verb: 'Reclass', target: null, class: undefined, preview: undefined, time: undefined, cost: undefined,
      eligible: classes.length > 0,
      help: classes.length ? (open ? open + (open === 1 ? ' class is' : ' classes are') + ' open to you. Every other class is listed too, with what it needs.' : 'No class is open to you yet. See what each one needs.') : base.help});
    if (!classes.length) { row.reason = base.reason; row.missing = base.missing; row.next_step = base.next_step; }
    const out = [];
    list.forEach(e => { if (e.action !== 'learn_class') out.push(e); else if (e === desk[0]) out.push(row); });
    return out;
  }
  // When several people offer the same action (two healers selling potions), each row names its person.
  // which: "place" (the verbs of this place), "anywhere" (the pack and the road), or all of both.
  function verbList(q, which) {
    const keep = which === 'place' ? belongsHere : which === 'anywhere' ? (e => e.where === 'anywhere') : WG.inPlace;
    const atHallsDoor = !!(WG.state && WG.state.halls && WG.state.halls.entrance && WG.state.halls.entrance.here);   // the Halls' door has no one to hire you: no odd jobs row
    // the menu marks what the Equipment screen does (put on, take off) `unlisted`: the engine keeps the rows, the lists do not show them
    const menu = ((WG.state && WG.state.menu) || []).filter(e => keep(e) && !e.unlisted && !(atHallsDoor && e.action === 'work'));
    const byKey = new Map();
    menu.slice().sort((a, b) => (a.eligible === b.eligible ? 0 : a.eligible ? -1 : 1)).forEach(e => {
      const k = e.action + '|' + (e.target == null ? '' : e.target);
      if (!byKey.has(k)) byKey.set(k, e);
    });
    // the hunts are one block, where the first of them is, in the order near, mid, far (the engine's order), not by name
    const BAND = {near: 0, mid: 1, far: 2}, all = Array.from(byKey.values());
    const hunts = all.filter(e => e.action === 'hunt_wild').sort((a, b) => (BAND[a.target] || 0) - (BAND[b.target] || 0));
    const unique = [];
    all.forEach(e => { if (e.action !== 'hunt_wild') unique.push(e); else if (e === all.find(x => x.action === 'hunt_wild')) unique.push.apply(unique, hunts); });
    const people = {};
    const desk = deskRow(unique);   // the guild desk's classes are one row, "Reclass", which opens the list
    unique.forEach(e => { people[e.action] = (people[e.action] || 0) + 1; });
    return desk.map(e => (people[e.action] > 1 && e.target && e.action !== 'hunt_wild' && e.action !== 'learn_class' ? Object.assign({}, e, {provider: WG.personName(e.target)}) : e))
      .filter(e => !q || (verbName(e) + ' ' + (e.label || '')).toLowerCase().indexOf(q) >= 0);
  }
  function verbsHtml(q, which) {
    const list = verbList(q, which);
    if (!list.length) return which === 'anywhere' ? '' : '<p class="hint">Nothing to do here' + (q ? ' that matches' : '') + ' right now.</p>';
    // eligible rows first; the hunts stay one block in their band order (near, mid, far), a refused one among them rather than after them
    const top = e => e.eligible || e.action === 'hunt_wild';
    return '<ul class="rows">' + list.filter(top).map(verbRow).join('') + list.filter(e => !top(e)).map(verbRow).join('') + '</ul>';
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
    return section('Wait', '<div class="acts"><button type="button" class="btn" data-open-wait="1">' + WG.icon('clock') + 'Wait</button>' +
      '<button type="button" class="btn" data-open-rest="1">' + WG.icon('heart') + 'Rest</button></div>');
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
      const anywhere = verbsHtml('', 'anywhere');
      const carried = carriedHtml(loc);
      const body = quickHtml(loc) +
        (loc.place ? section('What you can do here', verbsHtml('', 'place'), 'placeVerbs') : '') +
        (carried ? section('What you carry to sell', carried, 'carriedList') : '') +
        (anywhere ? section('Anywhere', anywhere, 'anywhereVerbs') : '') +
        section('Places', placesHtml(loc)) +
        section('People here', peopleHtml(loc)) +
        waitRows(loc) + waysOut(loc);
      box.innerHTML = (loc.shift ? shiftLine(loc.shift) : '') +
        '<div class="window-body loc-head"><p class="lab">' + esc(header(loc, s)) + '</p>' + placeHere(loc) + '</div>' + body;
    });
  }

  // Messages go to the Main screen's line and the place window's line, whichever is on screen.
  function say(text, kind) {
    ['locMsg', 'placeMsg', 'waitMsg'].forEach(id => { const el = $(id); if (el) { el.textContent = text; el.className = 'msg ' + (kind || ''); } });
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
    if (l.shift) return l.shift.label || 'Busy';
    if (l.asleep) return 'Sleeping';
    if (l.trip) return 'Walking to ' + (l.trip.dest && l.trip.dest.name ? l.trip.dest.name : 'your destination');
    return 'Working';
  }
  function clockNow(d) { const p = WG.clockParts(d.cycle); return p.hh + ':' + p.mm; }
  // Runs one timed choice to its end. `choose` is the choice (or null for a bare wait); `wait` is {beats} or {hour} for a wait.
  // Resolves with the last answer, so the caller can say what happened in its own place.
  // The engine's detail for a trip that ended without arriving (travel.py, encounters.py): "could not go on", "flees", "beaten".
  WG.NEEDS_YOU = {offer: 'An offer is waiting', hungry: 'You are going hungry', levy: 'Your levy came in', party: 'Your party changed', level: 'You reached a new level', goal: 'Something new to do', fall: 'Your character has fallen'};
  WG.endedShort = detail => /could not go on|flees|beaten|fled/i.test(detail || '');
  WG.runTimed = async function (choose, wait, label) {
    if (WG.skipBusy) { say('Something is already under way. Stop it first.', 'bad'); return {ok: false, error: 'busy'}; }
    const run = {stop: false, progress: ''};
    const hunting = !!((choose && choose.action === 'hunt_wild') || /^(Hunting|Exploring)/.test(label || '') || (WG.state && WG.state.location && WG.state.location.shift && WG.state.location.shift.kind === 'hunt'));
    WG.skipBusy = run;
    WG.skipEvents = [];
    let remaining = null, last = {ok: true}, runEnded = null;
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
        if (last.run_summary) runEnded = last.run_summary;
        if (!last.ok) { say(last.error, 'bad'); break; }
        WG.skipEvents = WG.skipEvents.concat(last.events || []);
        if (remaining != null) remaining -= (last.beats || chunk);
        // "done" ends one leg of a walk as well as the walk: a journey still under way (more legs to go) carries on here
        if (last.stopped_because === 'done' && remaining == null && !run.stop) {
          await WG.refresh();
          if (underWay(WG.state || {})) continue;
        }
        if (last.stopped_because === 'seat') { await WG.refresh(); break; }   // a fight (a hunt's, a road meeting's) waits on the player: the fight screen takes over, nothing is wrong
        if ((last.stopped_because === 'met' || last.stopped_because === 'hurt') && hunting) {   // a hunt is not broken off by a name it passes or a blow in its fight: said plainly, and the search goes on
          await WG.refresh();
          const sh = (WG.state && WG.state.location && WG.state.location.shift) || null;
          if (sh && sh.kind === 'hunt' && !run.stop) { say(last.detail || 'Something happened.', ''); continue; }
          if (!sh) { say(last.detail || 'Something happened.', ''); break; }   // the search is over: a fight that follows takes the turns
        }
        if (last.stopped_because !== 'elapsed') {
          if (WG.NEEDS_YOU[last.stopped_because]) {   // not a problem: something that needs an answer, or changes what you can do (the engine's reasons: session.skip)
            say(last.detail || 'Stopped.', '');
            WG.toast(WG.NEEDS_YOU[last.stopped_because], last.detail || '');
          } else if (last.stopped_because === 'done' && WG.endedShort(last.detail)) {
            // a trip that did not arrive (could not go on, fled, beaten): said as a problem, never as a normal arrival
            say(last.detail, 'bad'); WG.toast('The trip ended short', last.detail, 'err');
          } else if (last.stopped_because === 'done') say(last.detail || (last.run_summary ? 'You are out of the dungeon.' : 'Done.'), 'good');
          else { say(last.detail || 'Stopped.', 'bad'); WG.toast('Stopped', last.detail || last.stopped_because); }
          break;
        }
        await WG.refresh();                       // the page takes the new state, and the goal bar its progress
        d = WG.state || {};
        const past = (label || 'Done').replace(/^Waiting/, 'Waited');   // "Waiting 1 hour" ends as "Waited 1 hour. Now 12:00."
        if (remaining != null && remaining <= 0) { say(past + '. Now ' + clockNow(d) + '.', 'good'); break; }
        if (remaining == null && !underWay(d)) { say(past + '. Now ' + clockNow(d) + '.', 'good'); break; }
        // a walk, shift or sleep names what is under way; a plain wait keeps its own label and its end time
        const under = underWay(d);
        run.progress = (under ? activityOf(d) : (label || 'Working')) + '… ' + clockNow(d) +
          (under ? (endClock(d) ? ' of ' + endClock(d) : '') : (target ? ' of ' + target.hh + ':' + target.mm : ''));
        WG.renderGoal();
        if (run.stop) { say('Stopped at ' + clockNow(d) + '.' + (underWay(d) ? ' It is still under way.' : ''), ''); break; }
      }
      if (runEnded && WG.showRunCard) WG.showRunCard(runEnded);
      return last;
    } finally {
      WG.skipBusy = null;
      WG.renderGoal();
      await WG.refresh();
    }
  };
  WG.stopTimed = function () { if (WG.skipBusy) WG.skipBusy.stop = true; if (WG.restLoop) WG.restLoop.stop = true; };

  // A timed action (odd jobs, a lesson, a craft) runs through the same loop as a walk.
  async function act(action, target, label) {
    return WG.runTimed({action: action, target: target == null ? null : target}, null, label);
  }
  WG.actTimed = act;
  // Sleeping and waking are intents: the engine's menu names them, and they are queued at /api/player/sleep. The time then runs through
  // the one loop. A run can end early on the first beat of sleep (the engine reports done there), with the character still asleep: the loop
  // then runs again, until the character is awake.
  WG.sleepAt = async function (at, extra) {
    const label = at === 'wake' ? 'Waking' : extra && extra.evolve ? 'Evolving' : extra && extra.rest_until ? 'Resting' : 'Sleeping';
    const j0 = await WG.post('/api/player/sleep', Object.assign({player: WG.PLAYER, at: at}, extra || {}));
    if (!j0.ok) { say(j0.error, 'bad'); return j0; }
    let j = j0;
    for (let tries = 0; tries < 4; tries++) {
      j = await WG.runTimed(null, null, label);
      await WG.refresh();
      const loc = (WG.state && WG.state.location) || {};
      if (!j.ok || at === 'wake' || !loc.asleep) break;
    }
    return j;
  };
  // Stopping playing here is an intent too (/api/player/logoff): instant, and refused with what is missing when not at an inn or home.
  WG.logOff = async function () {
    const j = await WG.post('/api/player/logoff', {player: WG.PLAYER});
    await WG.refresh();  // redraw first, so the message is not wiped by the redraw
    const line = j.ok && j.events && j.events[0] ? j.events[0].text : 'You have stopped playing here.';
    say(j.ok ? line : j.error, j.ok ? 'good' : 'bad');
    return j;
  };
  // An instant action (a commission, a collection) resolves now: no beat passes and the answer carries the events it made.
  WG.interactNow = function (action, target, choices) { return interact(action, target, choices); };
  // Resolves with {ok, text | error} so a caller on another screen can say what happened in its own place.
  async function interact(action, target, choices) {
    const j = await WG.post('/api/player/interact', {player: WG.PLAYER, action: action, target: target == null ? null : target, choices: choices || {}});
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
    if (n.kind === 'action' && n.action === 'sign_on_guild') {   // signing on is shown as its card first, the guild's price and gives
      const e = ((WG.state && WG.state.menu) || []).find(x => x.action === 'sign_on_guild' && x.eligible);
      if (e) { WG.reviewSignOn(e); return {ok: true}; }
    }
    if (n.kind === 'action') {
      const menu = (WG.state && WG.state.menu) || [];
      const line = menu.find(x => x.action === n.action && x.trade);   // a buy or a sell is done in the counter's Trade window: a step that names one opens it
      const row = line && menu.find(x => x.action === line.trade && x.eligible);
      if (row) { WG.openTrade(row); return {ok: true}; }
      if (n.action === 'quest_board') {   // the board is a window, not an action to do: a step that names it opens it
        const boardRow = menu.find(x => x.action === 'quest_board' && x.eligible);
        if (boardRow) { WG.openQuests(boardRow); return {ok: true}; }
      }
      if (n.action === 'ask_along') {   // asking someone along is done in the Recruit window: a step that names it opens that
        const recruitRow = menu.find(x => x.action === 'recruit' && x.eligible);
        if (recruitRow) { WG.openRecruit(recruitRow); return {ok: true}; }
      }
      const target = n.target == null ? null : n.target;
      return n.time && n.time.kind === 'instant' ? interact(n.action, target) : act(n.action, target);
    }
    if (n.kind === 'move') return moveTo(n.to);
    if (n.kind === 'wait') return waitFor(n.beats);
    if (n.kind === 'party') return WG.sendForParty(n.companions || []);
    if (n.kind === 'enter') return WG.enterDungeon(n.dungeon, n.companions || []);
    if (n.kind === 'depths') return WG.depthsGo(n.what);   // a monster of the Depths: down into the floor, to the warden, or to bed (screen_depths.js)
    if (n.kind === 'create') return WG.openCreate();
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
    if (verb && verb.getAttribute('aria-disabled') !== 'true') { act(verb.dataset.verb, verb.dataset.target || null, verb.dataset.label || null); return; }
    const sleep = t.closest('button[data-sleep-at]');
    if (sleep && sleep.getAttribute('aria-disabled') !== 'true') { WG.sleepAt(sleep.dataset.sleepAt); return; }
    const logoff = t.closest('button[data-log-off]');
    if (logoff && logoff.getAttribute('aria-disabled') !== 'true') { WG.logOff(); return; }
    const card = t.closest('button[data-card]');
    if (card && card.getAttribute('aria-disabled') !== 'true') { WG.openCard(cardPicks[Number(card.dataset.card)], card); return; }
    const next = t.closest('button[data-next]');
    if (next) { runNext(next.dataset.next); return; }
    const q = t.closest('button[data-quick]');
    if (q) { enter(q.dataset.quick); return; }
    if (t.closest('button[data-quick-here]')) { const v = $('placeVerbs'); if (v) v.scrollIntoView({block: 'start'}); return; }
    if (t.closest('button[data-open-wait]')) { WG.open('win-wait', t.closest('button')); return; }
    if (t.closest('button[data-open-rest]')) { WG.open('win-rest', t.closest('button')); return; }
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
    verbName: verbName,
    verbBits: verbBits,
    reasonOf: reasonOf,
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
    cardPicks = [];
    drawPlace();
    if (WG.drawMain) WG.drawMain();
  };
  WG.screens.location = {onState: function () { WG.drawLocation(); }};
})();
