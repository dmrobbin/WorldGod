/* The shell: the top bar (who you are, the three meters, the clock) and the goal line, the world clock controls, prompts, the log, and the left rail.
   It also decides which view is on screen (WG.layout) from the mode and the window stack. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  const WINDOW_VIEWS = ['win-sheet', 'win-equip', 'win-class', 'win-reclass', 'win-trade', 'win-craft', 'win-make', 'win-recruit', 'win-quests', 'win-species', 'win-mutations', 'win-mpack', 'win-party', 'win-menu', 'win-tree', 'win-dungeons', 'win-settings', 'win-travel', 'win-book', 'win-place', 'win-map', 'win-lore',
    'win-journal-now', 'win-journal-heard', 'win-journal-quests', 'win-log', 'win-pack-carried', 'win-pack-orders', 'win-met', 'win-rest', 'win-wait', 'win-help', 'win-saves'];
  const ALL_VIEWS = ['view-start', 'view-create', 'view-home', 'view-depths', 'view-halls', 'view-combat'].concat(WINDOW_VIEWS);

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
    else if (mode === 'play') show = WG.combatActive ? 'view-combat' : (WG.inDepths() ? 'view-depths' : WG.inHalls() ? 'view-halls' : 'view-home');   // a monster underground has the Depths for its Main screen. A rail window does not replace it: it is a panel over it.
    const panelId = mode === 'play' && !WG.combatActive && top ? top.id : null;
    ALL_VIEWS.forEach(id => { $(id).hidden = id !== show && id !== panelId; });
    if (show !== WG.shown) { WG.shown = show; window.scrollTo(0, 0); }   // another view is another page: it starts at the top, not where the last one was scrolled to
    drawPanel(top, panelId);
    // The rail is for the Main screen and the windows; a fight has the page to itself (the top bar stays).
    const railOn = mode === 'play' && !WG.combatActive;
    $('rail').hidden = !railOn;
    $('shell').classList.toggle('no-rail', !railOn);
    if (!railOn) closeMore(false);
    // Adventure mode (the default) is the player's: the world waits for them, so "The world" panel and auto-advance are hidden.
    // World mode (designers) shows the panel again. Both need a character. The switch itself is in Settings.
    const worldOn = WG.worldMode();
    $('timeBox').hidden = mode !== 'play' || !worldOn;
    adminSync(mode === 'play' && worldOn);
    if ((mode !== 'play' || !worldOn) && $('auto').checked) { $('auto').checked = false; $('auto').dispatchEvent(new Event('change')); }
    $('worldMode').checked = worldOn;
    // The Actions window is for World mode (the designers' view): adventure mode keeps it out of More.
    $('moreWorldItem').hidden = !worldOn;
    if (!worldOn && WG.top() && WG.top().id === 'win-menu') WG.stack.length = 0;
    const onMain = mode === 'play' && !WG.combatActive;   // the Main screen is on screen, under a panel when a window is open
    $('shell').classList.toggle('main-screen', onMain);
    $('shell').classList.toggle('with-world', !!worldOn && mode === 'play');
    // The recent lines under the page are for the Main screen; the Log window already holds all of them.
    $('logBox').hidden = mode !== 'play' || onMain || WG.combatActive || !!(WG.top() && WG.top().id === 'win-log');   // (the Main screen has its own, under the map; a fight has its own log, one button from the field)
    renderRail();
    measureBar();
  };

  // ---- The panel: a rail window drops down beside the rail, over the Main screen ------------------------------------------------
  // The Main screen stays drawn under it (not scrolled, not redrawn), inert and dimmed by the scrim; the top bar, the goal line and the rail stay in reach.
  // Width by window: a list-like window is narrow; the big ones (a figure, a tree, a map, the dungeons, travel) take the area right of the rail, less a strip of dimmed Main to click on.
  const PANEL_SIZE = {'win-sheet': 'narrow', 'win-menu': 'narrow', 'win-settings': 'narrow', 'win-rest': 'narrow', 'win-wait': 'narrow', 'win-help': 'narrow', 'win-saves': 'narrow',
    'win-journal-now': 'narrow', 'win-journal-heard': 'narrow', 'win-journal-quests': 'narrow', 'win-log': 'narrow', 'win-pack-carried': 'narrow', 'win-pack-orders': 'narrow', 'win-party': 'narrow', 'win-met': 'narrow', 'win-mpack': 'narrow',
    'win-book': 'mid', 'win-place': 'mid', 'win-lore': 'mid', 'win-reclass': 'mid',
    'win-equip': 'wide', 'win-trade': 'wide', 'win-craft': 'wide', 'win-make': 'wide', 'win-recruit': 'wide', 'win-quests': 'wide', 'win-mutations': 'wide', 'win-tree': 'wide', 'win-class': 'wide', 'win-species': 'wide', 'win-map': 'wide', 'win-dungeons': 'wide', 'win-travel': 'wide'};
  const PANEL_W = {narrow: 520, mid: 700};
  function placePanel() {
    const p = $('panel'); if (p.hidden) return;
    const bar = $('topbar').getBoundingClientRect(), area = document.querySelector('.col-main').getBoundingClientRect(), rail = $('rail').getBoundingClientRect();
    const top = Math.max(0, Math.round(bar.bottom)) + 8, left = Math.round(area.left), full = Math.max(320, Math.round(area.width));
    const want = p.dataset.size === 'wide' ? Math.min(1000, full - 56) : (PANEL_W[p.dataset.size] || 520);
    p.style.left = left + 'px'; p.style.top = top + 'px'; p.style.width = Math.max(280, Math.min(want, full, window.innerWidth - left - 8)) + 'px';
    const s = $('panelScrim'); s.style.left = Math.round(rail.right) + 'px'; s.style.top = Math.max(0, Math.round(bar.bottom)) + 'px';
  }
  function drawPanel(top, panelId) {
    const p = $('panel');
    p.hidden = !panelId; $('panelScrim').hidden = !panelId;
    ['view-home', 'view-depths', 'view-halls'].forEach(id => { $(id).inert = !!panelId; });   // the Main screen under the panel cannot take focus or clicks
    if (!panelId) { WG.panelShown = null; return; }
    p.dataset.size = PANEL_SIZE[panelId] || 'mid';
    $('windowTitle').textContent = $(panelId).getAttribute('data-window');
    const hook = WG.windowHooks[panelId];
    $('backBtn').hidden = !(WG.stack.length > 1 || (hook && hook.back));   // a step back is for a window opened from a window, or a window with a path of its own (the skill book)
    if (WG.panelShown !== panelId) { WG.panelShown = panelId; $('panelBody').scrollTop = 0; }
    placePanel();
  }
  // How the last input came (a key or a pointer): the panel's title takes focus when a window opens, and it only shows a ring when the open came from the keyboard.
  document.addEventListener('pointerdown', () => { document.documentElement.dataset.input = 'pointer'; }, true);
  document.addEventListener('keydown', () => { document.documentElement.dataset.input = 'key'; }, true);
  window.addEventListener('resize', placePanel);
  window.addEventListener('scroll', placePanel, {passive: true});
  if (window.ResizeObserver) new ResizeObserver(placePanel).observe($('topbar'));
  $('panelClose').addEventListener('click', () => WG.closeAll(true));
  $('panelScrim').addEventListener('click', () => WG.closeAll(true));
  // Tab off either end of the panel closes it and goes back to the button that opened it, rather than wandering off behind it.
  $('panel').addEventListener('keydown', e => {
    if (e.key !== 'Tab') return;
    const f = [...$('panel').querySelectorAll('button, a[href], input, select, textarea, summary, [tabindex]')].filter(x => !x.disabled && x.tabIndex >= 0 && x.getClientRects().length && !x.closest('dialog:not([open])'));
    if (!f.length) return;
    if ((!e.shiftKey && document.activeElement === f[f.length - 1]) || (e.shiftKey && (document.activeElement === f[0] || document.activeElement === $('panel')))) { e.preventDefault(); WG.closeAll(true); }
  });

  // The top bar sticks to the top and the rail sits under it: the bar's height is a page variable, so the rail and a scrolled-to heading clear it.
  function measureBar() {
    const bar = $('topbar');
    if (!bar) return;
    const h = Math.round(bar.getBoundingClientRect().height);
    if (h > 0 && h !== WG.barHeight) { WG.barHeight = h; document.documentElement.style.setProperty('--bar-h', h + 'px'); }
  }
  window.addEventListener('resize', measureBar);
  if (window.ResizeObserver) new ResizeObserver(measureBar).observe($('topbar'));

  // The state arrived: draw everything the shell owns, then pick the view.
  WG.layoutState = function () {
    renderHeader();
    renderHud();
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
    const loc = s && s.location;
    const where = loc && (loc.place ? loc.place.name : loc.site ? loc.site.name : null);
    const region = c ? (c.region_name || pretty(c.region)) : '';
    // Where the character is, as the Main screen's heading says it (a small line over the name). The top bar does not carry the place; a fight's own heading does.
    const scene = c && s.instance ? {lab: 'In a dungeon', name: 'Inside ' + s.instance.label + (s.instance.room ? (s.instance.map ? ' · ' + s.instance.room + ' of ' + s.instance.rooms + ' explored' : ' · room ' + s.instance.room + ' of ' + s.instance.rooms) : ' · away')}
      : c && WG.isBelow() ? {lab: 'The Depths', name: s.depths.rest.name}
      : c && WG.inHalls() ? {lab: 'The Proving Halls', name: 'Rest area'}
      : c ? {lab: where ? region : '', name: where || region}
      : {lab: '', name: mode === 'create' ? 'New character' : (mode === 'nosession' ? 'No session' : 'Loading')};
    $('homeWhere').textContent = scene.lab; $('homeName').textContent = scene.name || 'Main';
    $('depthsWhereLab').textContent = scene.lab; $('depthsName').textContent = scene.name || 'The Depths';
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
      else if (s.goal) { WG.setGoal(s.goal.tag === 'System' ? 'System' : 'Next', s.goal.text); goalStep = s.goal.step || null; }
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

  // ---- The top bar's character: name, species or class, level, rank (a human's coin), and the three meters ----------------
  // Hit points and mana follow the event on screen during a fight (WG.liveNumbers), so the bar is the one place that is right in a fight too.
  const SEGS = 14;
  function segs(now, max) {
    const on = !(max > 0) || !(now > 0) ? 0 : Math.min(SEGS, Math.max(1, Math.round(now / max * SEGS)));   // a sliver of life still lights one segment
    let out = '';
    for (let i = 0; i < SEGS; i++) out += '<i' + (i < on ? ' class="on"' : '') + '></i>';
    return out;
  }
  function meterHtml(kind, short, label, now, max, extra) {
    const n = Math.max(0, Math.round(now)), m = Math.round(max);
    const said = n + ' of ' + m + (extra ? ', ' + extra : '');
    const fill = max > 0 ? Math.max(0, Math.min(1, now / max)) : 0;   // drives the darkening ramp in player.css
    return '<div class="hm ' + kind + '" role="meter" aria-label="' + esc(label) + '" aria-valuemin="0" aria-valuemax="' + m + '" aria-valuenow="' + n + '" aria-valuetext="' + esc(said) + '" title="' + esc(label + ': ' + said) + '">' +
      '<div class="hm-top"><span class="lab">' + esc(short) + '</span><span class="num">' + n + '<small> / ' + m + '</small></span></div>' +
      '<div class="hm-bar" style="--f:' + fill + '" aria-hidden="true">' + segs(now, max) + '</div></div>';
  }
  // A monster's bio-mass, against the cost of its next evolution. Past that cost it overfills: each full cost brightens the bar (ov1 to ov3).
  function bioHtml(sp) {
    const have = Math.max(0, Number(sp.biomass) || 0), need = Number(sp.need) > 0 ? Number(sp.need) : 0;
    const label = 'Bio-mass', said = Math.round(have) + (need ? ' of ' + Math.round(need) : ', top stage');
    const over = need && have > need ? Math.min(3, Math.floor(have / need)) : 0;   // the tier, 0 when not over
    const cls = 'hm bio' + (over ? ' ov' + over : '');
    const fill = need ? Math.min(1, have / need) : 1;
    const bar = need ? segs(have, need) : segs(1, 1);
    const num = Math.round(have) + (need ? '<small> / ' + Math.round(need) + '</small>' : '<small> top stage</small>');
    return '<div class="' + cls + '" role="meter" aria-label="' + label + '" aria-valuemin="0" aria-valuemax="' + Math.round(need || have) + '" aria-valuenow="' + Math.round(have) + '" aria-valuetext="' + esc(said) + '" title="' + esc(label + ': ' + said) + '">' +
      '<div class="hm-top"><span class="lab">Bio-mass</span><span class="num">' + num + '</span></div>' +
      '<div class="hm-bar" style="--f:' + fill + '" aria-hidden="true">' + bar + '</div></div>';
  }
  let hudDrawn = '';
  function renderHud() {
    const s = WG.state, c = s && s.character, n = s && s.numbers;
    const meters = $('hudMeters');
    if (!c || !n) {
      $('hudName').textContent = 'WorldGod';
      $('hudSub').textContent = WG.mode() === 'create' ? 'New character' : (WG.mode() === 'nosession' ? 'No session' : 'Loading');
      meters.hidden = true; meters.innerHTML = ''; hudDrawn = '';
      return;
    }
    // During a fight the fighter's own hit points and mana are the live ones, as far as the event on screen; otherwise the state's numbers are.
    const live = WG.liveNumbers(n);
    const xpSpan = n.xp.next == null ? 1 : n.xp.next - n.xp.level_start;
    const xpNow = n.xp.next == null ? 1 : n.xp.now - n.xp.level_start;
    const monster = WG.isMonster();
    $('hudName').textContent = c.name;
    $('hudSub').textContent = WG.kindText(c) + ' · Lv ' + n.level + ' · Rank ' + n.rank + (monster ? '' : ' · ' + WG.purse(n.coin) + ' coin');
    let html = meterHtml('hp', 'HP', 'Hit points', live.hp.now, live.hp.max) +
      meterHtml('mp', 'MP', 'Mana', live.mp.now, live.mp.max, n.mp.reserved ? Math.round(n.mp.reserved) + ' held back by passives' : '') +
      (n.xp.next == null ? meterHtml('xp', 'XP', 'Experience', 1, 1, 'top level') : meterHtml('xp', 'XP', 'Experience into this level', xpNow, xpSpan, Math.ceil(n.xp.to_next) + ' to level ' + (n.level + 1)));
    if (monster) html += bioHtml(c.species || {});
    meters.hidden = false;
    if (html !== hudDrawn) { meters.innerHTML = html; hudDrawn = html; }
  }
  WG.renderVitals = renderHud;

  // ---- The rail: one button per window, with its key ----------------------------------------------------------------------
  // A rail button is a place to go. Its tabs are windows: choosing a tab replaces the window on top, so Back returns to the Main screen.
  // Pressing the button (or its key) again while its window is open returns to Main. A window may belong to two buttons (a human's Class and
  // Skills both show the skill tree); the button it was opened from decides which tab is marked.
  const JOURNAL = {id: 'journal', label: 'Journal', key: 'j', icon: 'book', tabs: [
    {label: 'Now', win: 'win-journal-now'},
    {label: 'Heard', win: 'win-journal-heard'},
    {label: 'Quests', win: 'win-journal-quests'},
    {label: 'Foes and Reading', win: 'win-lore'},
    {label: 'Dungeons', win: 'win-dungeons'},
    {label: 'Log', win: 'win-log'}]};
  const MAP = {id: 'map', label: 'Map', key: 'm', icon: 'map', belowHides: true, tabs: [{label: 'Map', win: 'win-map'}]};   // a monster in the Depths has no map of the world to read
  const CHARACTER = {id: 'character', label: 'Character', key: 'c', icon: 'user', tabs: [{label: 'Character', win: 'win-sheet'}]};
  const HUMAN_RAIL = [
    CHARACTER,
    {id: 'class', label: 'Class', key: 'v', icon: 'tree', badge: 'offers', tabs: [{label: 'Class', win: 'win-class'}]},
    {id: 'skills', label: 'Skills', key: 'k', icon: 'bolt', tabs: [{label: 'Skills', win: 'win-tree'}, {label: 'Skill book', win: 'win-book'}]},
    {id: 'equipment', label: 'Equipment', key: 'e', icon: 'shield', tabs: [{label: 'Equipment', win: 'win-equip'}]},
    {id: 'party', label: 'Party', key: 'p', icon: 'users', tabs: [{label: 'Party', win: 'win-party'}, {label: 'People met', win: 'win-met'}]},
    {id: 'bag', label: 'Bag', key: 'i', icon: 'bag', badge: 'orders', tabs: [{label: 'Carried', win: 'win-pack-carried'}, {label: 'Orders', win: 'win-pack-orders'}]},
    JOURNAL, MAP];
  // A monster has a species where a human has a class, mutations where a human has equipment, and a pack of creatures where a human has a party.
  const MONSTER_RAIL = [
    CHARACTER,
    {id: 'species', label: 'Species', key: 'v', icon: 'tree', tabs: [{label: 'Species', win: 'win-species'}]},
    {id: 'skills', label: 'Skills', key: 'k', icon: 'bolt', tabs: [{label: 'Skills', win: 'win-tree'}]},
    {id: 'mutations', label: 'Mutations', key: 'u', icon: 'dna', tabs: [{label: 'Mutations', win: 'win-mutations'}]},
    {id: 'pack', label: 'Pack', key: 'p', icon: 'users', tabs: [{label: 'Pack', win: 'win-mpack'}]},
    {id: 'bag', label: 'Bag', key: 'i', icon: 'bag', tabs: [{label: 'Carried', win: 'win-pack-carried'}]},
    JOURNAL, MAP];
  const railItems = () => WG.isMonster() ? MONSTER_RAIL : HUMAN_RAIL;
  // The More sheet's own slots (its Journal and Party rows are for a narrow screen); they open as the rail's would.
  const SHEET_SLOTS = {journal: 'journal', party: 'party'};

  // Which button and tab a window belongs to, for the entry on top of the stack.
  function slotFor(entry) {
    const with_ = railItems().filter(s => s.tabs.some(t => t.win === entry.id));
    if (!with_.length) return null;
    const slot = with_.find(s => s.id === entry.slot) || with_[0];
    let index = entry.tab != null && slot.tabs[entry.tab] && slot.tabs[entry.tab].win === entry.id ? entry.tab : -1;
    if (index < 0) index = slot.tabs.findIndex(t => t.win === entry.id);
    return {slot: slot, index: index};
  }
  const moreButton = () => $('railMore');
  const railButton = id => $('railList').querySelector('button[data-slot="' + id + '"]');

  function renderRail() {
    const list = $('railList');
    const top = WG.top();
    const here = top ? slotFor(top) : null;
    const items = railItems();
    const kind = WG.isMonster() ? 'monster' : 'human';
    if (list.dataset.kind !== kind) {   // drawn again only when the kind of character changes (a new game), so a focused button is never replaced
      list.dataset.kind = kind;
      list.innerHTML = items.map(s =>
        '<li><button type="button" class="rail-btn" data-slot="' + s.id + '" aria-keyshortcuts="' + s.key.toUpperCase() + '">' + WG.icon(s.icon) +
        '<span class="rail-label">' + s.label + '</span><kbd class="rail-key" aria-hidden="true">' + s.key.toUpperCase() + '</kbd></button></li>').join('');
    }
    const waiting = !!(WG.state && WG.state.offers && WG.state.offers.length);
    const ready = !!(WG.journal && (WG.journal.orders || []).some(o => o.state === 'ready to collect'));
    document.querySelectorAll('#moreSheet [data-human-only]').forEach(x => { x.hidden = kind === 'monster'; });
    items.forEach((s, i) => {
      const li = list.children[i], b = li.firstChild;
      li.hidden = !!(s.belowHides && (WG.isBelow() || WG.inHalls()));
      const current = !!(here && here.slot.id === s.id);
      if (current) b.setAttribute('aria-current', 'page'); else b.removeAttribute('aria-current');
      // A badge says something is waiting on a button: a class offered by the realm on Class, an order ready to collect on Bag.
      const word = s.badge === 'offers' && waiting ? 'Waiting' : s.badge === 'orders' && ready ? 'Ready' : '';
      const badge = b.querySelector('.badge');
      if (word && !badge) b.insertAdjacentHTML('beforeend', '<span class="badge">' + word + '</span>');
      else if (word && badge.textContent !== word) badge.textContent = word;
      else if (!word && badge) badge.remove();
    });
    renderSlotTabs(here);
  }
  WG.renderMenubar = renderRail;   // the journal's read calls it when the Bag badge may have changed
  WG.renderRail = renderRail;

  // The tabs of the button the window on top belongs to; a button with one window has no strip. Rebuilt only when the slot changes, so focus stays put.
  function renderSlotTabs(here) {
    const strip = $('slotTabs');
    if (!here || here.slot.tabs.length < 2 || WG.combatActive || WG.mode() !== 'play') { strip.hidden = true; strip.innerHTML = ''; strip.dataset.slot = ''; return; }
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

  // Opens a slot's first tab from the rail, a key, or the More sheet. The slot is recorded on the entry.
  function openSlot(s, opener) {
    WG.stack.length = 0;
    WG.open(s.tabs[0].win, opener);
    const t = WG.top();
    t.slot = s.id;
    t.tab = 0;
    WG.layout();
  }
  // The same button again: its window is already open, so this goes back to the Main screen.
  function toMain(focus) { WG.closeAll(focus); }
  function toggleSlot(s, opener, viaKey) {
    const top = WG.top();
    const here = top ? slotFor(top) : null;
    if (here && here.slot.id === s.id) { toMain(viaKey); return; }
    openSlot(s, opener);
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
    const h = $('windowTitle');
    if (focus && h) h.focus({preventScroll: true});
  }

  $('railList').addEventListener('click', e => {
    const b = e.target.closest('button[data-slot]');
    if (!b) return;
    closeMore(false);
    toggleSlot(railItems().find(x => x.id === b.dataset.slot), b, false);
  });
  $('railMore').addEventListener('click', () => { if ($('moreSheet').hidden) openMore(); else closeMore(true); });
  // The letter on a button opens its window, from anywhere that is not a place to type. Not in a fight (the rail is away), not under a dialog.
  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.key.length !== 1) return;
    if (WG.mode() !== 'play' || WG.combatActive || $('rail').hidden || document.querySelector('dialog[open]')) return;
    const t = e.target;
    if (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable)) return;
    const s = railItems().find(x => x.key === e.key.toLowerCase() && !(x.belowHides && (WG.isBelow() || WG.inHalls())));
    if (!s) return;
    e.preventDefault();
    closeMore(false);
    toggleSlot(s, railButton(s.id), true);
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
  // It floats beside the rail, its foot level with the foot of the page.
  function setMoreExpanded(on) { const b = moreButton(); if (b) b.setAttribute('aria-expanded', on ? 'true' : 'false'); }
  function placeMore() {
    const r = $('rail').getBoundingClientRect(), sheet = $('moreSheet');
    sheet.style.left = Math.round(r.right + 8) + 'px';
    sheet.style.bottom = '12px';
  }
  function openMore() {
    placeMore();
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
  window.addEventListener('resize', () => { if (!$('moreSheet').hidden) placeMore(); });
  $('moreSheet').addEventListener('click', e => {
    const b = e.target.closest('button[data-more-slot], button[data-more-win]');
    if (!b) return;
    closeMore(false);
    if (b.dataset.moreSlot) { const s = railItems().find(x => x.id === SHEET_SLOTS[b.dataset.moreSlot]); if (s) openSlot(s, moreButton()); return; }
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
    if (!$('moreSheet').hidden && !e.target.closest('#moreSheet, #railMore')) closeMore(false);
  });

  // ---- Back ------------------------------------------------------------------------------------------------------
  $('backBtn').addEventListener('click', () => WG.back());

  // ---- Prompts: the System asks, and time waits ------------------------------------------------------------
  // A prompt that arrives while a panel is open would sit under the scrim, so it is announced in a notice (which draws above the panel) with a Show button: that closes the panel
  // and moves focus to the prompt. The panel is not closed on its own: the player may be reading. A prompt already waiting when a panel opens raises nothing (the notice came when it arrived).
  let promptIds = new Set();
  function announcePrompts(prompts) {
    const now = new Set(prompts.map(p => p.id));
    prompts.forEach(p => {
      if (promptIds.has(p.id) || !WG.top() || WG.combatActive) return;
      const label = String(p.label || 'Something needs an answer');
      WG.toast('Waiting for you', label.length > 90 ? label.slice(0, 87) + '...' : label, 'ok', {stay: true, key: 'prompt-' + p.id, button: {label: 'Show', onClick: () => {
        WG.closeAll(false);
        const b = $('prompts').querySelector('button[data-prompt]');
        if (b) { b.scrollIntoView({block: 'center'}); b.focus({preventScroll: true}); }
      }}});
    });
    promptIds.forEach(id => { if (!now.has(id)) document.querySelectorAll('#toasts [data-key="prompt-' + id + '"]').forEach(x => x.remove()); });   // answered: its notice goes
    promptIds = now;
  }
  function renderPrompts(prompts) {
    const box = $('prompts');
    announcePrompts(prompts);
    if (!prompts.length) { box.innerHTML = ''; return; }
    // Several picks of one kind waiting at once (a book that gives two spells) are numbered, so they do not read as the same question twice.
    const same = {};
    prompts.forEach(p => { same[p.label] = (same[p.label] || 0) + 1; });
    const seen = {};
    box.innerHTML = '<div class="alert window hot"><div class="in"><p class="src lab">' + WG.icon('alert') + 'System</p><h3>Choose</h3>' +
      '<p class="hint">Time waits until you answer.</p>' +
      prompts.map(p => {
        seen[p.label] = (seen[p.label] || 0) + 1;
        const q = esc(p.label) + (same[p.label] > 1 ? ' <span class="muted">(' + seen[p.label] + ' of ' + same[p.label] + ')</span>' : '');
        if (p.choices) {   // a pick: each option is its name and what it does
          return '<div><p class="prompt-q">' + q + '</p><div class="prompt-choices">' + p.choices.map(c =>
            '<button type="button" class="prompt-choice" data-prompt="' + esc(p.id) + '" data-option="' + esc(c.id) + '"><b>' + esc(c.label) + '</b>' +
            (c.note ? '<span>' + esc(c.note) + '</span>' : '') + '</button>').join('') + '</div></div>';
        }
        return '<div><p class="prompt-q">' + q + '</p><div class="acts">' +
          p.options.map(o => '<button type="button" class="btn sys fill" data-prompt="' + esc(p.id) + '" data-option="' + esc(o) + '">' + esc(o) + '</button>').join('') +
          '</div></div>';
      }).join('') + '</div></div>';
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
  // ---- Admin (World mode only): put a blessed weapon in the character's pack, to try the quest that follows it ------------------------------------------
  // The list is the content's relics (GET /api/admin/relics), read once the panel is shown; the giving is POST /api/admin/relic, which says why when it cannot.
  // The Holy Champion offer follows at the next beat (the System's sweep gives it): the panel says so, and "Advance a beat" is right above.
  let adminRelics = null, adminLoading = false;
  function adminSync(shown) {
    const box = $('adminBox');
    const name = WG.state && WG.state.character && WG.state.character.name;
    box.hidden = !shown || !name;   // (hidden outright in adventure mode, and with no character to give to)
    if (box.hidden) return;
    $('adminGive').textContent = 'Give to ' + name;
    if (adminRelics || adminLoading) return;
    adminLoading = true;
    WG.get('/api/admin/relics').then(j => {
      adminLoading = false;
      if (!j.ok) { $('adminMsg').textContent = j.error; $('adminMsg').className = 'msg bad'; return; }
      adminRelics = j.relics;
      const keep = $('adminRelic').value;
      // one group for each goddess, labelled with her name (the groups, and the weapons in each, are in name order)
      const byGoddess = {};
      adminRelics.forEach(r => { (byGoddess[r.goddess] = byGoddess[r.goddess] || []).push(r); });
      $('adminRelic').innerHTML = Object.keys(byGoddess).sort().map(g => '<optgroup label="' + esc(g) + '">'
        + byGoddess[g].map(r => '<option value="' + esc(r.id) + '">' + esc(r.name + ' \u2014 ' + r.type) + '</option>').join('') + '</optgroup>').join('');
      if (keep) $('adminRelic').value = keep;
      $('adminGive').disabled = !adminRelics.length;
      if (!adminRelics.length) { $('adminMsg').textContent = 'This content has no blessed weapons.'; $('adminMsg').className = 'msg'; }
    }).catch(() => { adminLoading = false; });
  }
  $('adminGive').addEventListener('click', async () => {
    const id = $('adminRelic').value, relic = (adminRelics || []).find(r => r.id === id);
    if (!relic) return;
    $('adminGive').disabled = true;
    const j = await WG.post('/api/admin/relic', {player: WG.PLAYER, relic: id});
    $('adminGive').disabled = false;
    if (!j.ok) { $('adminMsg').textContent = j.error; $('adminMsg').className = 'msg bad'; WG.toast('Not given', j.error, 'err'); return; }
    $('adminMsg').textContent = relic.name + ' is in the pack. The Holy Champion offer comes at the next beat.';
    $('adminMsg').className = 'msg good';
    WG.toast(relic.name + ' put in your pack', 'The Holy Champion offer comes at the next beat: advance one.');
    adminRelics = null;   // (the list says which are in the world: read it again)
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
