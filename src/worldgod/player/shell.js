/* The shell: header and goal line, vitals, the world clock controls, prompts, the log, the home list and the menu bar.
   It also decides which view is on screen (WG.layout) from the mode and the window stack. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  const WINDOW_VIEWS = ['win-sheet', 'win-equip', 'win-species', 'win-mutations', 'win-mpack', 'win-party', 'win-menu', 'win-tree', 'win-dungeons', 'win-settings', 'win-travel', 'win-book', 'win-place', 'win-map', 'win-lore',
    'win-journal-now', 'win-journal-heard', 'win-log', 'win-pack-carried', 'win-pack-orders', 'win-met', 'win-rest', 'win-wait', 'win-help', 'win-saves'];
  const ALL_VIEWS = ['view-start', 'view-create', 'view-home', 'view-depths', 'view-combat'].concat(WINDOW_VIEWS);

  // loading | nosession | create | play
  WG.mode = function () {
    const s = WG.state;
    if (!s) return 'loading';
    if (!s.started) return 'nosession';
    if (!s.character) return 'create';
    return 'play';
  };
  // Title case as it is written in English: "warlord_of_blades" is "Warlord of Blades"; small words stay lower case except the first (the server's names.title_case does the same).
  const SMALL = {a: 1, an: 1, and: 1, as: 1, at: 1, but: 1, by: 1, for: 1, in: 1, nor: 1, of: 1, on: 1, or: 1, the: 1, to: 1, vs: 1};
  const pretty = s => String(s || '').replace(/[_-]+/g, ' ').split(' ').map((w, i) => (i && SMALL[w.toLowerCase()]) ? w.toLowerCase() : w.charAt(0).toUpperCase() + w.slice(1)).join(' ');
  WG.pretty = pretty;

  // ---- Which view is on screen ------------------------------------------------------------------------------------
  WG.layout = function () {
    const mode = WG.mode();
    const top = WG.top();
    let show = 'view-start';
    if (mode === 'create') show = 'view-create';
    else if (mode === 'play') show = WG.combatActive ? 'view-combat' : (top ? top.id : (WG.inDepths() ? 'view-depths' : 'view-home'));   // a monster underground has the Depths for its Main screen
    ALL_VIEWS.forEach(id => { $(id).hidden = id !== show; });
    const inWindow = mode === 'play' && !WG.combatActive && !!top;
    $('backBar').hidden = !inWindow;
    $('windowTitle').textContent = inWindow ? $(top.id).getAttribute('data-window') : '';
    $('barWrap').hidden = !(mode === 'play' && !WG.combatActive);
    if ($('barWrap').hidden) closeMore(false);
    // Adventure mode (the default) is the player's: the world waits for them, so "The world" panel and auto-advance are hidden.
    // World mode (designers) shows the panel again. Both need a character.
    const worldOn = WG.worldMode();
    $('timeBox').hidden = mode !== 'play' || !worldOn;
    if ((mode !== 'play' || !worldOn) && $('auto').checked) { $('auto').checked = false; $('auto').dispatchEvent(new Event('change')); }
    $('worldMode').checked = worldOn;
    // The Actions window is for World mode (the designers' view): adventure mode keeps it out of More.
    $('moreWorldItem').hidden = !worldOn;
    if (!worldOn && WG.top() && WG.top().id === 'win-menu') WG.stack.length = 0;
    // The Main screen shows the status itself, so the vitals panel steps aside there; the other windows keep it.
    const onMain = mode === 'play' && !top && !WG.combatActive;
    $('vitals').hidden = mode !== 'play' || onMain;
    $('shell').classList.toggle('main-screen', onMain);
    $('shell').classList.toggle('with-world', !!worldOn && mode === 'play');
    $('vitals').classList.toggle('in-combat', !!WG.combatActive);
    // The recent lines under the page are for the Main screen; the Log window already holds all of them.
    $('logBox').hidden = mode !== 'play' || onMain || !!(WG.top() && WG.top().id === 'win-log');   // (the Main screen has its own, under the map)
    renderMenubar();
  };

  // The state arrived: draw everything the shell owns, then pick the view.
  WG.layoutState = function () {
    renderHeader();
    renderVitals();
    renderPrompts(WG.state && WG.state.prompts || []);
    renderLast(WG.state && WG.state.last_cycle);
    const mode = WG.mode();
    if (mode !== 'play') WG.stack.length = 0;
    WG.layout();
  };

  // ---- Header, goal line, clock -----------------------------------------------------------------------------------
  // A target is a person or a place id; show the name the player knows (the same rule as the Actions window).
  function nameOfTarget(id) {
    if (id == null) return '';
    if (WG.personName) { const n = WG.personName(id); if (n !== id) return n; }
    const ex = (WG.state && WG.state.location && WG.state.location.exits) || {};
    const hit = (ex.places || []).concat(ex.sites || []).find(x => x.id === id);
    return hit ? hit.name : id;
  }
  function queuedLabel() {
    const s = WG.state;
    if (!s || !s.queued) return null;
    const e = (s.menu || []).find(m => m.action === s.queued.action && (m.target == null ? null : m.target) === (s.queued.target == null ? null : s.queued.target));
    return e ? e.label.replace('{target}', nameOfTarget(e.target)) : s.queued.action;
  }
  WG.setGoal = function (tag, text) {
    $('goalTag').textContent = tag;
    $('goalTag').className = 'tag ' + (tag === 'Now' ? 'now' : 'goal');
    $('goalText').textContent = text;
  };
  function renderHeader() {
    const s = WG.state, mode = WG.mode();
    let goalStep = null;   // the step the goal line offers, if it has a button
    $('goalStep').hidden = true;
    $('goalStop').hidden = !(WG.skipBusy && !WG.skipBusy.stop);
    // A held activity (a hunt, a lesson, a rest) with no run going on: it waits for the player to carry on, not on a reload.
    // A trip is held the same way: a stop (a name met, a goal changed, Stop, a reload, a save loaded) leaves it under way, and only the player moves it on.
    const idle = mode === 'play' && s && s.location && !WG.skipBusy && !WG.combatActive && !(s.prompts || []).length;
    $('goalGo').hidden = !(idle && (s.location.shift || s.instance || s.location.trip));
    $('goalCancel').hidden = !(idle && s.location.trip && !s.instance);   // stop where you stand: the engine ends the trip at the last place or zone reached
    const c = s && s.character;
    $('whoLine').textContent = c ? c.name + ' · ' + WG.kindText(c) + ' · level ' + c.level : 'WorldGod';
    const loc = s && s.location;
    const where = loc && (loc.place ? loc.place.name : loc.site ? loc.site.name : null);
    $('placeName').textContent = c && s.instance ? 'Inside ' + s.instance.label + (s.instance.room ? (s.instance.map ? ' · ' + s.instance.room + ' of ' + s.instance.rooms + ' explored' : ' · room ' + s.instance.room + ' of ' + s.instance.rooms) : ' · away')
      : c && WG.isBelow() ? 'The Depths · ' + s.depths.rest.name
      : c ? (where || c.region_name || pretty(c.region)) : (mode === 'create' ? 'New character' : (mode === 'nosession' ? 'No session' : 'Loading'));
    if (s && s.started && typeof s.cycle === 'number') {
      const p = WG.clockParts(s.cycle);
      const away = !!s.instance;   // the party is in a dungeon: the world goes on without them, so its clock is not theirs to read until they are out
      $('clockDay').textContent = away ? 'Away' : 'Day ' + p.day;
      $('clockTime').textContent = away ? 'in the dungeon' : p.hh + ':' + p.mm + ' · ' + (s.time && s.time.phase ? pretty(s.time.phase) : p.part);
      $('clockBeat').textContent = '';
      $('clockCell').title = away ? 'The world goes on without you while you are in the dungeon' : WG.clockOf(s.cycle);
      $('goalClock').textContent = away ? 'Away' : 'Day ' + p.day + ' · ' + p.hh + ':' + p.mm;   // the phone has no clock cell; the goal line carries the time
    } else {
      $('clockDay').textContent = 'Day';
      $('clockTime').textContent = '--:--';
      $('clockBeat').textContent = '';
      $('goalClock').textContent = '';
    }
    // The goal line: until the journal exists it says the next sensible step, drawn from what the player has chosen.
    if (WG.goalOverride) { WG.setGoal(WG.goalOverrideTag || 'Now', WG.goalOverride); return; }
    if (mode === 'nosession') WG.setGoal('Next', 'Start a session in the studio');
    else if (mode === 'create') WG.setGoal('Next', s.fallen ? 'Your character has fallen. Create another to continue' : 'Create your character');
    else if (mode === 'play') {
      const loc = s.location;
      if ((s.prompts || []).length) WG.setGoal('Next', 'Answer the choice waiting for you');
      else if (WG.skipBusy && WG.skipBusy.progress) WG.setGoal('Now', WG.skipBusy.progress);
      else if (s.instance) WG.setGoal('Now', 'Your party is inside ' + s.instance.label + '. Carry on to see how the run goes');
      else if (loc && loc.asleep) WG.setGoal('Now', 'Asleep until ' + loc.asleep.until + '. Nothing you choose happens until you wake');
      else if (loc && loc.trip) WG.setGoal('Now', 'On the road, about ' + WG.minutesText(loc.trip.beats_left) + ' to go. Carry on, or cancel the trip');
      else if (loc && loc.shift) WG.setGoal('Now', WG.busyText(loc));
      else if (s.queued) WG.setGoal('Next', (WG.worldMode() ? 'Advance a beat: ' : '') + queuedLabel() + ' is chosen');
      else if (s.goal) { WG.setGoal('Next', s.goal.text); goalStep = s.goal.step || null; }
      else WG.setGoal('Next', 'Choose what to do next');
    } else WG.setGoal('Next', 'Loading the game...');
    // An action, walk or wait the goal names is one button. A note (info) is only text: the player goes and does it.
    const verb = goalStep && WG.stepVerb(goalStep);
    if (verb) {
      const b = $('goalStep');
      // A goal that is somewhere else is one button, "Take me there": the walk the engine plans, with its time. It stops for anything that
      // needs the player (WG.runTimed's reasons), and on arrival the goal shows the thing to do.
      // A place that is shut is never walked to: the same button waits until it opens (the step carries the hour), and then it is a walk.
      const shut = goalStep.kind === 'move' && goalStep.open === false && goalStep.opens != null;
      const there = goalStep.kind === 'move' && !shut;
      const time = there && goalStep.beats ? WG.minutesText(goalStep.beats) : '';
      const opens = shut ? String(goalStep.opens % 24).padStart(2, '0') + ':00' : '';
      b.hidden = false;
      if (shut) b.textContent = 'Wait until ' + opens;
      else if (there) b.innerHTML = 'Take me there' + (time ? ' <span class="tm">' + WG.esc(time) + '</span>' : '');
      else b.textContent = verb;
      b.title = shut ? 'It is shut now. This waits until ' + opens + ' and stops for anything that needs you. ' + goalStep.label
        : there ? 'Walks you there' + (time ? ' (' + time + ')' : '') + ' and stops for anything that needs you. ' + goalStep.label : goalStep.label;
      b.setAttribute('aria-label', (shut ? 'Wait until ' + opens : there ? 'Take me there' : verb) + ': ' + goalStep.label);
    }
  }
  WG.renderGoal = renderHeader;
  // Stop lives in the goal bar, so it is there on every screen while a timed choice runs (walk, shift, sleep, wait).
  $('goalStop').addEventListener('click', () => { WG.stopTimed(); $('goalStop').hidden = true; $('goalText').textContent = 'Stopping after this stretch…'; });
  $('goalGo').addEventListener('click', () => { const sh = WG.state && WG.state.location && WG.state.location.shift; if (WG.state && WG.state.instance) WG.runTimed(null, null, 'Going on'); else if (sh) WG.runTimed(null, null, sh.label); else if (WG.state && WG.state.location && WG.state.location.trip) WG.runTimed(null, null, 'Walking'); });
  $('goalCancel').addEventListener('click', () => { if (WG.state && WG.state.location && WG.state.location.trip) WG.runTimed({move: {type: 'stop'}}, null, 'Stopping'); });
  // The goal's step runs the way any next step does (WG.doStep). Busy until the answer; the page redraws with the new state.
  $('goalStep').addEventListener('click', async () => {
    const g = WG.state && WG.state.goal;
    if (!g || !g.step) return;
    const b = $('goalStep');
    b.setAttribute('aria-busy', 'true');
    if (g.step.kind === 'move' && g.step.open === false && g.step.opens != null) await WG.runTimed(null, {hour: g.step.opens % 24}, 'Waiting');
    else await WG.doStep(g.step);
    b.removeAttribute('aria-busy');
  });
  // A number of beats reads as hours and minutes (the page never says "beats": WG.clock has the minutes in one).
  WG.minutesText = function (beats) {
    const mins = Math.round((beats || 0) * WG.clock.minutes);
    if (mins < 1) return 'no time';
    const h = Math.floor(mins / 60), m = mins % 60;
    return [h ? h + ' h' : '', m ? m + ' min' : ''].filter(Boolean).join(' ');
  };

  // ---- The vitals panel -------------------------------------------------------------------------------------------
  // Only what the state endpoint reports: level, power, coin. Hit points show while a fight is on (the fight reports
  // them). Mana and experience are drawn empty, with a note, until the character view reports them.
  function renderVitals() {
    const s = WG.state, c = s && s.character, n = s && s.numbers;
    const body = $('vitalsBody');
    $('vitalsTitle').textContent = c ? c.name : 'Character';
    if (!c || !n) { body.innerHTML = '<p class="muted">No character yet. Create one to see its numbers here.</p>'; return; }
    // During a fight the fighter's own hit points and mana are the live ones, as far as the event on screen; otherwise the state's numbers are.
    const live = WG.liveNumbers(n), hp = live.hp;
    const xpSpan = n.xp.next == null ? 1 : n.xp.next - n.xp.level_start;
    body.innerHTML =
      WG.meter('HP', 'Hit points', 'hp', hp.now, hp.max, 'heart') +
      WG.meter('MP', 'Mana', 'mp', live.mp.now, live.mp.max, 'drop') +
      WG.meter('XP', 'Experience into this level', 'xp', n.xp.now - n.xp.level_start, xpSpan, 'diamond') +
      '<dl class="chips">' +
      '<div><dt>' + WG.kindWord() + '</dt><dd>' + esc(WG.kindText(c)) + '</dd></div>' +
      '<div><dt>Level</dt><dd class="num">' + esc(n.level) + '</dd></div>' +
      '<div><dt>Rank</dt><dd class="num">' + esc(n.rank) + '</dd></div>' +
      '<div><dt>Coin</dt><dd class="num">' + esc(WG.purse(n.coin)) + '</dd></div>' +
      '<div><dt>Mana held</dt><dd class="num">' + esc(n.mp.reserved) + '</dd></div>' +
      '<div><dt>To next</dt><dd class="num">' + (n.xp.to_next == null ? 'top' : esc(Math.ceil(n.xp.to_next))) + '</dd></div></dl>';
  }
  WG.renderVitals = renderVitals;

  // ---- The menu bar: seven slots on desktop, five on a phone (Journal and Party move into More there) ----------------
  // A slot is a place to go. Its tabs are windows: choosing a tab replaces the window on top, so Back returns to the
  // Main screen. A window may belong to more than one slot (Dungeons is under Journal and under Party); the slot the
  // window was opened from decides which tab is marked.
  const MORE_SVG = '<svg class="i" aria-hidden="true" viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h16"/></svg>';
  const HUMAN_STATUS_TABS = [
    {label: 'Status', win: 'win-sheet'},
    {label: 'Equipment', win: 'win-equip'},
    {label: 'Skills', win: 'win-tree'},
    {label: 'Skill book', win: 'win-book'}];
  // A monster has the same Status slot with its own two windows where the class and the gear were: Species (the line, the stage, the evolution tree) and Mutations (the body's slots and parts).
  const MONSTER_STATUS_TABS = [
    {label: 'Status', win: 'win-sheet'},
    {label: 'Species', win: 'win-species'},
    {label: 'Mutations', win: 'win-mutations'},
    {label: 'Skills', win: 'win-tree'}];
  const STATUS_SLOT = {id: 'status', label: 'Status', icon: 'user', tabs: HUMAN_STATUS_TABS};
  const SLOTS = [
    {id: 'main', label: 'Main', icon: 'pin', main: true},
    STATUS_SLOT,
    {id: 'pack', label: 'Pack', icon: 'bag', tabs: [
      {label: 'Carried', win: 'win-pack-carried'},
      {label: 'Orders', win: 'win-pack-orders'}]},
    {id: 'crew', label: 'Pack', icon: 'users', tabs: [{label: 'Pack', win: 'win-mpack'}]},   // a monster's pack: the creatures that fight beside it (screen_mpack.js); a human has the Pack above
    {id: 'journal', label: 'Journal', icon: 'book', desk: false, tabs: [
      {label: 'Now', win: 'win-journal-now'},
      {label: 'Heard', win: 'win-journal-heard'},
      {label: 'Foes and Reading', win: 'win-lore'},
      {label: 'Dungeons', win: 'win-dungeons'},
      {label: 'Log', win: 'win-log'}]},
    {id: 'map', label: 'Map', icon: 'map', tabs: [{label: 'Map', win: 'win-map'}]},
    {id: 'party', label: 'Party', icon: 'users', desk: false, tabs: [
      {label: 'Party', win: 'win-party'},
      {label: 'People met', win: 'win-met'}]},
    {id: 'more', label: 'More', svg: MORE_SVG, more: true},
  ];
  const PHONE_ONLY_IN_MORE = ['journal', 'party'];   // on a phone these two are reached from More
  const HUMAN_ONLY_SLOTS = ['party', 'pack'];   // a monster carries nothing and asks no one along: its Pack is the creatures beside it
  const MONSTER_ONLY_SLOTS = ['crew'];
  const BELOW_HIDES_SLOTS = ['map'];   // a monster in the Depths has no map of the world to read   // a monster has no party to ask people into, and no guild, shop or road to walk (the More sheet's `data-human-only` entries are hidden too)

  // Which slot and tab a window belongs to, for the entry on top of the stack.
  function slotFor(entry) {
    STATUS_SLOT.tabs = WG.isMonster() ? MONSTER_STATUS_TABS : HUMAN_STATUS_TABS;   // read each time: the same character may be a monster after a new game
    const with_ = SLOTS.filter(s => s.tabs && s.tabs.some(t => t.win === entry.id));
    if (!with_.length) return null;
    const slot = with_.find(s => s.id === entry.slot) || with_[0];
    let index = entry.tab != null && slot.tabs[entry.tab] && slot.tabs[entry.tab].win === entry.id ? entry.tab : -1;
    if (index < 0) index = slot.tabs.findIndex(t => t.win === entry.id);
    return {slot: slot, index: index};
  }
  const moreButton = () => $('menubarList').querySelector('button[data-slot="more"]');

  function renderMenubar() {
    const list = $('menubarList');
    const top = WG.top();
    const here = top ? slotFor(top) : null;
    STATUS_SLOT.tabs = WG.isMonster() ? MONSTER_STATUS_TABS : HUMAN_STATUS_TABS;
    const waiting = !!(WG.state && WG.state.offers && WG.state.offers.length);
    const ready = !!(WG.journal && (WG.journal.orders || []).some(o => o.state === 'ready to collect'));
    if (!list.children.length) {   // drawn once; after that only the state changes, so a focused button is never replaced
      list.innerHTML = SLOTS.map(s =>
        '<li' + (PHONE_ONLY_IN_MORE.indexOf(s.id) >= 0 ? ' class="slot-desk"' : '') + '><button type="button" data-slot="' + s.id + '"' +
        (s.more ? ' aria-expanded="false" aria-controls="moreSheet"' : '') + '>' +
        (s.svg || WG.icon(s.icon)) + '<span class="slot-label">' + s.label + '</span></button></li>').join('');
    }
    const monster = WG.isMonster();
    document.querySelectorAll('#moreSheet [data-human-only]').forEach(x => { x.hidden = monster; });
    SLOTS.forEach((s, i) => {
      list.children[i].hidden = (monster && HUMAN_ONLY_SLOTS.indexOf(s.id) >= 0) || (!monster && MONSTER_ONLY_SLOTS.indexOf(s.id) >= 0) || (WG.isBelow() && BELOW_HIDES_SLOTS.indexOf(s.id) >= 0);
      const b = list.children[i].firstChild;
      const current = s.main ? !top : !!(here && here.slot.id === s.id);
      if (current) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
      // A badge says something is waiting on a slot: offers on Main, an order ready to collect on Pack.
      const word = s.main && waiting ? 'Waiting' : s.id === 'pack' && ready ? 'Ready' : '';
      const badge = b.querySelector('.badge');
      if (word && !badge) b.insertAdjacentHTML('beforeend', '<span class="badge">' + word + '</span>');
      else if (word && badge.textContent !== word) badge.textContent = word;
      else if (!word && badge) badge.remove();
    });
    renderSlotTabs(here);
  }
  WG.renderMenubar = renderMenubar;   // the journal's read calls it when the Pack badge may have changed

  // The tabs of the slot the window on top belongs to. Rebuilt only when the slot changes, so focus stays put.
  function renderSlotTabs(here) {
    const strip = $('slotTabs');
    if (!here || WG.combatActive || WG.mode() !== 'play') { strip.hidden = true; strip.innerHTML = ''; strip.dataset.slot = ''; return; }
    strip.hidden = false;
    if (strip.dataset.slot !== here.slot.id) {
      strip.dataset.slot = here.slot.id;
      strip.innerHTML = '<div class="tabs" role="tablist" aria-label="' + esc(here.slot.label) + ' tabs">' +
        here.slot.tabs.map((t, i) => '<button type="button" role="tab" class="tab" data-tab="' + i + '">' + esc(t.label) + '</button>').join('') + '</div>';
    }
    strip.querySelectorAll('[role=tab]').forEach((b, i) => {
      const on = i === here.index;
      b.setAttribute('aria-selected', on ? 'true' : 'false');
      b.tabIndex = on ? 0 : -1;
    });
  }

  // Opens a slot's first tab from the bar, or from the More sheet. The slot is recorded on the entry.
  function openSlot(s, opener) {
    const top = WG.top();
    const here = top ? slotFor(top) : null;
    if (here && here.slot.id === s.id) return;     // already in this slot: nothing to do
    WG.stack.length = 0;
    WG.open(s.tabs[0].win, opener);
    const t = WG.top();
    t.slot = s.id;
    t.tab = 0;
    WG.layout();
  }

  // Moves between the tabs of the slot on screen: the window on top is replaced, not stacked.
  function goTab(i, focus) {
    const top = WG.top();
    const here = top ? slotFor(top) : null;
    if (!here) return;
    const tab = here.slot.tabs[i];
    if (!tab || i === here.index) return;
    WG.stack[WG.stack.length - 1] = {id: tab.win, opener: top.opener, slot: here.slot.id, tab: i};
    const hook = WG.windowHooks[tab.win];
    if (hook && hook.open) hook.open();
    WG.layout();
    const h = document.querySelector('#' + tab.win + ' .window-head');
    if (focus && h) h.focus({preventScroll: true});
  }

  $('menubarList').addEventListener('click', e => {
    const b = e.target.closest('button[data-slot]');
    if (!b) return;
    const s = SLOTS.find(x => x.id === b.dataset.slot);
    if (s.more) { if ($('moreSheet').hidden) openMore(); else closeMore(true); return; }
    closeMore(false);
    if (s.main) { WG.stack.length = 0; WG.layout(); return; }
    openSlot(s, b);
  });
  $('slotTabs').addEventListener('click', e => {
    const b = e.target.closest('button[data-tab]');
    if (b) goTab(Number(b.dataset.tab), true);
  });
  $('slotTabs').addEventListener('keydown', e => {
    const top = WG.top();
    const here = top ? slotFor(top) : null;
    if (!here) return;
    const n = here.slot.tabs.length;
    const to = e.key === 'ArrowRight' ? (here.index + 1) % n : e.key === 'ArrowLeft' ? (here.index + n - 1) % n
      : e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : -1;
    if (to < 0) return;
    e.preventDefault();
    goTab(to, true);
    const b = $('slotTabs').querySelector('[data-tab="' + to + '"]');
    if (b) b.focus();
  });

  // ---- The More sheet: Escape closes it and returns focus to More ------------------------------------------------
  function setMoreExpanded(on) { const b = moreButton(); if (b) b.setAttribute('aria-expanded', on ? 'true' : 'false'); }
  function openMore() {
    $('moreSheet').hidden = false;
    setMoreExpanded(true);
    const first = Array.from($('moreSheet').querySelectorAll('.more-rows button')).find(b => b.offsetParent !== null);
    if (first) first.focus({preventScroll: true});
  }
  function closeMore(refocus) {
    const sheet = $('moreSheet');
    if (sheet.hidden) return;
    sheet.hidden = true;
    setMoreExpanded(false);
    if (refocus) { const b = moreButton(); if (b) b.focus(); }
  }
  WG.closeMore = closeMore;
  $('moreSheet').addEventListener('click', e => {
    const b = e.target.closest('button[data-more-slot], button[data-more-win]');
    if (!b) return;
    closeMore(false);
    if (b.dataset.moreSlot) { openSlot(SLOTS.find(x => x.id === b.dataset.moreSlot), moreButton()); return; }
    WG.stack.length = 0;
    WG.open(b.dataset.moreWin, moreButton());
  });
  // Capture phase, so Escape closes the sheet before the page's Escape closes a window underneath it.
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || $('moreSheet').hidden) return;
    e.preventDefault();
    e.stopPropagation();
    closeMore(true);
  }, true);
  document.addEventListener('pointerdown', e => {
    if (!$('moreSheet').hidden && !e.target.closest('#moreSheet, #menubarList')) closeMore(false);
  });

  // ---- Back ------------------------------------------------------------------------------------------------------
  $('backBtn').addEventListener('click', () => WG.back());

  // ---- Prompts: the System asks, and time waits ------------------------------------------------------------
  function renderPrompts(prompts) {
    const box = $('prompts');
    if (!prompts.length) { box.innerHTML = ''; return; }
    box.innerHTML = '<div class="alert window hot"><div class="in"><p class="src lab">' + WG.icon('alert') + 'System</p><h3>Choose</h3>' +
      '<p class="hint">Time waits until you answer.</p>' +
      prompts.map(p => '<div><p class="prompt-q">' + esc(p.label) + '</p><div class="acts">' +
        p.options.map(o => '<button type="button" class="btn sys fill" data-prompt="' + esc(p.id) + '" data-option="' + esc(o) + '">' + esc(o) + '</button>').join('') +
        '</div></div>').join('') + '</div></div>';
  }
  $('prompts').addEventListener('click', async e => {
    const b = e.target.closest('button[data-prompt]');
    if (!b) return;
    const j = await WG.post('/api/session/answer', {player: WG.PLAYER, prompt: b.dataset.prompt, option: b.dataset.option});
    if (!j.ok) { setCycleMsg(j.error, 'bad'); WG.toast('That answer was not taken', j.error, 'err'); return; }
    await WG.refresh();
  });

  // ---- The log: what happened to the character just now ------------------------------------------------------
  function renderLast(lc) {
    const box = $('lastCycle'), mainBox = $('mainLast');   // the Main screen draws the same lines under its map
    const put = html => { box.innerHTML = html; if (mainBox) mainBox.innerHTML = html; };
    if (!lc || lc.cycle == null) {
      put('<div class="window-body">' + WG.empty('Nothing has happened yet', WG.worldMode() ? 'Advance a beat and what happens to your character appears here.' : 'Choose something to do and what happens to your character appears here.') + '</div>');
      return;
    }
    // A timed choice that ran over several beats shows every beat's events (they include the last beat's own).
    const over = WG.skipEvents || [];
    const all = over.length ? over : lc.events;
    // The display preference: the last three lines only, or every line of the beat (screen_display.js).
    const shown = WG.prefs && WG.prefs().log === 'short' ? all.slice(-3) : all;
    const lines = shown.length
      ? shown.map(e => '<li><span>' + esc(e.text) + '</span></li>').join('')
      : '<li class="muted">Quiet.</li>';
    put('<p class="log-title">' + esc(WG.clockOf(lc.cycle)) + ': for your character</p><ul class="log-list">' + lines + '</ul>');
  }

  // ---- The world clock (World mode, for designers): advance a beat, or let it advance itself ---------------------------------------------------
  function setCycleMsg(text, kind) { $('cycleMsg').textContent = text; $('cycleMsg').className = 'msg ' + (kind || ''); }
  WG.setCycleMsg = setCycleMsg;
  $('next').addEventListener('click', async () => {
    $('next').disabled = true;
    setCycleMsg('The world is moving. If a fight needs you, it appears here.', '');
    WG.screens.combat.startWatch();
    const j = await WG.post('/api/session/advance', {cycles: 1});
    WG.screens.combat.stopWatch();
    $('next').disabled = false;
    // A refusal always says why, here and as a notice, since the panel may be out of sight.
    if (!j.ok) { setCycleMsg(j.error, 'bad'); WG.toast('Time did not pass', j.error, 'err'); return; }
    setCycleMsg(WG.clockOf(j.to_cycle) + '.', 'good');
    await WG.refresh();
  });
  // The designers' switch: adventure (the world waits for the player) or world (time runs on request, with the panel).
  WG.worldMode = function () { return !!(WG.state && WG.state.mode === 'world'); };
  $('worldMode').addEventListener('change', async () => {
    const want = $('worldMode').checked ? 'world' : 'adventure';
    const j = await WG.post('/api/session/mode', {mode: want});
    if (!j.ok) { $('worldMode').checked = !$('worldMode').checked; WG.toast('Mode not changed', j.error, 'err'); return; }
    WG.toast('World mode ' + (want === 'world' ? 'on' : 'off'), want === 'world' ? 'The world panel is back: time passes when you ask it to.' : 'The world waits for the player again.');
    await WG.refresh();
  });
  let autoTimer = null;
  $('auto').addEventListener('change', () => {
    if (autoTimer) clearInterval(autoTimer);
    autoTimer = null;
    if ($('auto').checked) {
      const sec = Math.max(1, Number($('cadence').value) || 5);
      autoTimer = setInterval(() => { if (!$('next').disabled) $('next').click(); }, sec * 1000);
    }
  });
})();
