/* The shell: header and goal line, vitals, the world clock controls, prompts, the log, the home list and the menu bar.
   It also decides which view is on screen (WG.layout) from the mode and the window stack. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  const WINDOW_VIEWS = ['win-sheet', 'win-menu', 'win-tree', 'win-dungeons', 'win-people', 'win-travel', 'win-book', 'win-place', 'win-map', 'win-lore'];
  const ALL_VIEWS = ['view-start', 'view-create', 'view-home', 'view-combat'].concat(WINDOW_VIEWS);

  // loading | nosession | create | play
  WG.mode = function () {
    const s = WG.state;
    if (!s) return 'loading';
    if (!s.started) return 'nosession';
    if (!s.character) return 'create';
    return 'play';
  };
  const pretty = s => String(s || '').replace(/[_-]+/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
  WG.pretty = pretty;

  // ---- Which view is on screen ------------------------------------------------------------------------------------
  WG.layout = function () {
    const mode = WG.mode();
    const top = WG.top();
    let show = 'view-start';
    if (mode === 'create') show = 'view-create';
    else if (mode === 'play') show = WG.combatActive ? 'view-combat' : (top ? top.id : 'view-home');
    ALL_VIEWS.forEach(id => { $(id).hidden = id !== show; });
    const inWindow = mode === 'play' && !WG.combatActive && !!top;
    $('backBar').hidden = !inWindow;
    $('windowTitle').textContent = inWindow ? $(top.id).getAttribute('data-window') : '';
    $('menubar').hidden = !(mode === 'play' && !WG.combatActive);
    $('turnStrip').hidden = !WG.combatActive || (WG.combatView && WG.combatView.kind === 'room');
    // Adventure mode (the default) is the player's: the world waits for them, so "The world" panel and auto-advance are hidden.
    // World mode (designers) shows the panel again. Both need a character.
    const worldOn = WG.worldMode();
    $('timeBox').hidden = mode !== 'play' || !worldOn;
    if ((mode !== 'play' || !worldOn) && $('auto').checked) { $('auto').checked = false; $('auto').dispatchEvent(new Event('change')); }
    $('worldMode').checked = worldOn;
    // The Main screen shows the status itself, so the vitals panel steps aside there; the other windows keep it.
    const onMain = mode === 'play' && !top && !WG.combatActive;
    $('vitals').hidden = mode !== 'play' || onMain;
    $('shell').classList.toggle('main-screen', onMain);
    $('shell').classList.toggle('with-world', !!worldOn && mode === 'play');
    $('vitals').classList.toggle('in-combat', !!WG.combatActive);
    $('logBox').hidden = mode !== 'play';
    renderMenubar();
  };

  // The state arrived: draw everything the shell owns, then pick the view.
  WG.layoutState = function () {
    renderHeader();
    renderVitals();
    renderHome();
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
    $('goalStop').hidden = !(WG.skipBusy && !WG.skipBusy.stop);
    // A held activity (a hunt, a lesson, a rest) with no run going on: it waits for the player to carry on, not on a reload.
    $('goalGo').hidden = !(mode === 'play' && s && s.location && s.location.shift && !WG.skipBusy && !WG.combatActive && !(s.prompts || []).length);
    const c = s && s.character;
    $('whoLine').textContent = c ? c.name + ' · ' + pretty(c.cls) + ' · level ' + c.level : 'WorldGod';
    const loc = s && s.location;
    const where = loc && (loc.place ? loc.place.name : loc.site ? loc.site.name : null);
    $('placeName').textContent = c ? (where || c.region_name || pretty(c.region)) : (mode === 'create' ? 'New character' : (mode === 'nosession' ? 'No session' : 'Loading'));
    if (s && s.started && typeof s.cycle === 'number') {
      const p = WG.clockParts(s.cycle);
      $('clockDay').textContent = 'Day ' + p.day;
      $('clockTime').textContent = p.hh + ':' + p.mm + ' · ' + p.part;
      $('clockBeat').textContent = 'beat ' + s.cycle;
      $('clockCell').title = WG.clockOf(s.cycle);
    } else {
      $('clockDay').textContent = 'Day';
      $('clockTime').textContent = '--:--';
      $('clockBeat').textContent = '';
    }
    // The goal line: until the journal exists it says the next sensible step, drawn from what the player has chosen.
    if (WG.goalOverride) { WG.setGoal('Now', WG.goalOverride); return; }
    if (mode === 'nosession') WG.setGoal('Next', 'Start a session in the studio');
    else if (mode === 'create') WG.setGoal('Next', s.fallen ? 'Your character has fallen. Create another to continue' : 'Create your character');
    else if (mode === 'play') {
      const loc = s.location;
      if ((s.prompts || []).length) WG.setGoal('Next', 'Answer the choice waiting for you');
      else if (WG.skipBusy && WG.skipBusy.progress) WG.setGoal('Now', WG.skipBusy.progress);
      else if (loc && loc.asleep) WG.setGoal('Now', 'Asleep until ' + loc.asleep.until + '. Nothing you choose happens until you wake');
      else if (loc && loc.trip) WG.setGoal('Now', 'On the road, about ' + WG.minutesText(loc.trip.beats_left) + ' to go');
      else if (loc && loc.shift) WG.setGoal('Now', WG.busyText(loc));
      else if (s.queued) WG.setGoal('Next', (WG.worldMode() ? 'Advance a beat: ' : '') + queuedLabel() + ' is chosen');
      else WG.setGoal('Next', 'Choose what to do next');
    } else WG.setGoal('Next', 'Loading the game...');
  }
  WG.renderGoal = renderHeader;
  // Stop lives in the goal bar, so it is there on every screen while a timed choice runs (walk, shift, sleep, wait).
  $('goalStop').addEventListener('click', () => { WG.stopTimed(); $('goalStop').hidden = true; $('goalText').textContent = 'Stopping after this stretch…'; });
  $('goalGo').addEventListener('click', () => { const sh = WG.state && WG.state.location && WG.state.location.shift; if (sh) WG.runTimed(null, null, sh.label); });
  // One beat is six in-game minutes, so a number of beats reads as hours and minutes.
  WG.minutesText = function (beats) {
    const mins = Math.round((beats || 0) * 6);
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
    // During a fight the fighter's own hit points are the live ones; otherwise the state's numbers are.
    const v = WG.combatVitals;
    const hp = v ? {now: v.hp, max: v.max} : n.hp;
    const xpSpan = n.xp.next == null ? 1 : n.xp.next - n.xp.level_start;
    body.innerHTML =
      WG.meter('HP', 'Hit points', 'hp', hp.now, hp.max, 'heart') +
      WG.meter('MP', 'Mana', 'mp', n.mp.now, n.mp.max, 'drop') +
      WG.meter('XP', 'Experience into this level', 'xp', n.xp.now - n.xp.level_start, xpSpan, 'diamond') +
      '<dl class="chips">' +
      '<div><dt>Class</dt><dd>' + esc(pretty(c.cls)) + '</dd></div>' +
      '<div><dt>Level</dt><dd class="num">' + esc(n.level) + '</dd></div>' +
      '<div><dt>Rank</dt><dd class="num">' + esc(n.rank) + '</dd></div>' +
      '<div><dt>Coin</dt><dd class="num">' + esc(n.coin) + '</dd></div>' +
      '<div><dt>Mana held</dt><dd class="num">' + esc(n.mp.reserved) + '</dd></div>' +
      '<div><dt>To next</dt><dd class="num">' + (n.xp.to_next == null ? 'top' : esc(Math.ceil(n.xp.to_next))) + '</dd></div></dl>';
  }
  WG.renderVitals = renderVitals;

  // ---- The home view: every window one step away -------------------------------------------------------------------
  function renderHome() {
    const q = queuedLabel();
    const rows = [
      ['win-sheet', 'user', 'Character', 'Your name, class and numbers'],
      ['win-menu', 'sword', 'Actions', WG.state && WG.state.queued ? 'Chosen for the next beat: ' + q : 'Choose what your character does next'],
      ['win-tree', 'book', 'Skills', 'Your skill tree, and what you can learn'],
      ['win-dungeons', 'skull', 'Dungeons', 'Choose a dungeon and who goes with you'],
      ['win-people', 'users', 'People', 'Take someone up, log off, or give your character back'],
      ['win-travel', 'map', 'Travel', 'Where to go, and where to sleep'],
      ['win-lore', 'scroll', 'Lore', 'The foes you know, and what you carry to read'],
      ['win-book', 'scroll', 'Skill book', 'Every class and skill in the realm'],
    ];
    $('homeList').innerHTML = rows.map(r =>
      '<li><button type="button" class="row-btn" data-open="' + r[0] + '">' + WG.icon(r[1]) +
      '<span class="t"><b>' + esc(r[2]) + '</b><small>' + esc(r[3]) + '</small></span>' +
      '<span class="go"><span class="txt">Open</span>' + WG.icon('next') + '</span></button></li>').join('');
  }
  $('homeList').addEventListener('click', e => {
    const b = e.target.closest('button[data-open]');
    if (b) WG.open(b.dataset.open, b);
  });

  // ---- The menu bar. Windows with no screen yet are disabled, and say so. ---------------------------------------
  const MENUS = [
    {label: 'Main', icon: 'pin', main: true},
    {label: 'Status', icon: 'user', win: 'win-sheet'},
    {label: 'Pack', icon: 'bag', soon: true},
    {label: 'Skills', icon: 'book', win: 'win-tree'},
    {label: 'Lore', icon: 'scroll', win: 'win-lore'},
    {label: 'Map', icon: 'map', win: 'win-map'},
  ];
  function renderMenubar() {
    const top = WG.top();
    const list = $('menubarList');
    if (!list.children.length) {   // drawn once; after that only the current item changes, so a focused button is never replaced
      list.innerHTML = MENUS.map((m, i) =>
        '<li><button type="button" data-menu="' + i + '"' + (m.soon ? ' aria-disabled="true" aria-label="' + m.label + ', coming soon"' : '') + '>' +
        WG.icon(m.icon) + '<span>' + m.label + '</span>' + (m.soon ? '<span class="soon" aria-hidden="true">Soon</span>' : '') + '</button></li>').join('');
    }
    MENUS.forEach((m, i) => {
      const b = list.children[i].firstChild;
      const here = m.main ? !top : !!(!m.soon && top && top.id === m.win);
      if (here) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
    });
  }
  $('menubarList').addEventListener('click', e => {
    const b = e.target.closest('button[data-menu]');
    if (!b) return;
    const m = MENUS[Number(b.dataset.menu)];
    if (m.soon) { WG.toast(m.label + ' is coming soon', 'There is nothing to open here yet.'); return; }
    if (m.main) { WG.stack.length = 0; WG.layout(); return; }   // back to the Main screen
    if (WG.top() && WG.top().id === m.win) return;
    WG.stack.length = 0;   // a menu is a place to go, not a step deeper
    WG.open(m.win, b);
  });

  // ---- Back ------------------------------------------------------------------------------------------------------
  $('backBtn').addEventListener('click', () => WG.back());

  // ---- Prompts: the System asks, and the next beat waits ------------------------------------------------------------
  function renderPrompts(prompts) {
    const box = $('prompts');
    if (!prompts.length) { box.innerHTML = ''; return; }
    box.innerHTML = '<div class="alert window hot"><div class="in"><p class="src lab">' + WG.icon('alert') + 'System</p><h3>Choose</h3>' +
      '<p class="hint">The next beat waits until you answer.</p>' +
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

  // ---- The log: what happened to the character in the last beat ------------------------------------------------------
  function renderLast(lc) {
    const box = $('lastCycle');
    if (!lc || lc.cycle == null) {
      box.innerHTML = '<div class="window-body">' + WG.empty('Nothing has happened yet', WG.worldMode() ? 'Advance a beat and what happens to your character appears here.' : 'Choose something to do and what happens to your character appears here.') + '</div>';
      return;
    }
    // A timed choice that ran over several beats shows every beat's events (they include the last beat's own).
    const over = WG.skipEvents || [];
    const shown = over.length ? over : lc.events;
    const lines = shown.length
      ? shown.map(e => '<li><span>' + esc(e.text) + '</span></li>').join('')
      : '<li class="muted">Nothing happened to your character in this beat: ' + esc(lc.cycle) + '.</li>';
    box.innerHTML = '<p class="log-title">' + esc(WG.clockOf(lc.cycle)) + ': for your character</p><ul class="log-list">' + lines + '</ul>';
  }

  // ---- The world clock: advance a beat, or let it advance itself ---------------------------------------------------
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
    setCycleMsg(WG.clockOf(j.to_cycle) + '. That beat took ' + j.last_seconds.toFixed(2) + ' s.', 'good');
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
