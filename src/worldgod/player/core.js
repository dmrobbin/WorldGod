/* WorldGod player page: the shared script.
   Fetch helpers, the one clock, the window stack, toasts, tabs, confirm-in-place and keyboard handling.
   Every other script registers on window.WG. No build step: plain scripts, loaded in order by index.html. */
(function () {
  'use strict';
  const WG = window.WG = {
    PLAYER: 'p1',
    state: null,          // the last /api/player/state answer
    screens: {},          // each screen script registers { onState(state) } here
    stack: [],            // the open windows: { id, opener }
    combatActive: false,  // a fight or a room question is waiting on the player
    goalOverride: null,   // while a fight waits, the goal line says whose turn it is
    goalOverrideTag: null, // the tag the goal line shows with it (Next, Watch, Done; Now when unset)
  };

  const $ = WG.$ = id => document.getElementById(id);
  WG.esc = s => String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'})[c]);
  const esc = WG.esc;
  WG.icon = (name, cls) => '<svg class="i' + (cls ? ' ' + cls : '') + '" aria-hidden="true"><use href="#i-' + name + '"/></svg>';
  // Coin is shown in whole numbers (the engine keeps tenths): a sum paid or costed rounds, a purse rounds down so it never promises more than there is, and a sliver is "<1".
  WG.coin = v => { const n = Number(v) || 0, r = Math.round(n); return n > 0 && r < 1 ? '<1' : String(r); };
  WG.purse = v => String(Math.floor((Number(v) || 0) + 1e-6));
  WG.cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;

  // ---- Talking to the game ----------------------------------------------------------------------------------------
  // get() returns the parsed answer; post() always returns { ok, error, ... } so a caller shows one message either way.
  const NO_ANSWER = 'The game did not answer. Is the studio still running?';
  // The god's view (the studio run with --god): an answer then carries a `god` block with the numbers the character would not know.
  // They are kept by endpoint and shown in one drawer; with the switch off no answer has the key and the drawer stays hidden.
  const godBlocks = {};
  WG.godSeen = function (path, block) {
    godBlocks[path.split('?')[0]] = block;
    $('godOut').textContent = JSON.stringify(godBlocks, null, 1);
    $('godDrawer').hidden = false;
  };
  WG.get = async function (path) {
    const r = await fetch(path);
    const j = await r.json();
    if (j && j.god) WG.godSeen(path, j.god);
    return j;
  };
  WG.post = async function (path, body) {
    try {
      const r = await fetch(path, {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify(body || {})});
      const j = await r.json();
      if (j && j.combat && j.combat.god) WG.godSeen('/api/combat/state', j.combat.god);
      return j;
    } catch (error) {
      return {ok: false, error: NO_ANSWER};
    }
  };
  // A read that fails is tried once more: the engine may be mid-change when the page asks (a beat is passing, a save is written).
  WG.getRetry = async function (path) {
    let j = null;
    for (let tries = 0; tries < 2; tries++) {
      try { j = await WG.get(path); } catch (error) { j = {ok: false, error: NO_ANSWER}; }
      if (j && j.ok) return j;
      if (tries === 0) await new Promise(r => setTimeout(r, 400));
    }
    return j;
  };
  // The button word for a next step; its full wording is the button's title and the step's label.
  const VERBS = {move: 'Walk', wait: 'Wait', party: 'Ask along', enter: 'Enter', create: 'Create', depths: 'Go'};
  WG.stepVerb = function (step) {
    if (!step) return '';
    if (VERBS[step.kind]) return VERBS[step.kind];
    const a = step.action || '';
    if (/^sell/.test(a)) return 'Sell';
    if (/collect/.test(a)) return 'Collect';
    if (/drink/.test(a)) return 'Drink';
    if (/read/.test(a)) return 'Read';
    return 'Do it';
  };
  // A next step as a button (action, walk or wait); a note (info) has no button. The step's own wording is the title and accessible name.
  WG.stepButton = function (step, key) {
    if (!step || ['action', 'move', 'wait', 'party', 'enter', 'create', 'depths'].indexOf(step.kind) < 0) return '';
    const verb = WG.stepVerb(step);
    return '<button type="button" class="btn sm primary" data-fkey="' + WG.esc(key) + '" data-step="' + WG.esc(JSON.stringify(step)) +
      '" title="' + WG.esc(step.label) + '" aria-label="' + WG.esc(verb + ': ' + step.label) + '">' + WG.esc(verb) + '</button>';
  };

  // A player's monster has a species where a human has a class, and mutations where a human has equipment (docs/LABYRINTHS.md).
  WG.isMonster = function () { const c = WG.state && WG.state.character; return !!(c && c.kind === 'monster'); };
  WG.kindText = function (c) { return c && c.species ? c.species.stage_label : WG.pretty(c ? c.cls : ''); };   // "Drone" for a monster, "Fighter" for a human
  WG.kindWord = function () { return WG.isMonster() ? 'Species' : 'Class'; };
  // A stat's growth grade (F to A: how fast it grows a level, playerview.growth_grades) as a small chip; the exact rate is in the tooltip and the spoken label.
  WG.growthTag = function (s) {
    if (!s || !s.grade) return '';
    const said = 'growth grade ' + s.grade + ', about ' + s.rate + ' a level';
    return '<span class="tag dim grow-' + WG.esc(s.grade) + '" title="Grows about ' + WG.esc(s.rate) + ' a level" aria-label="' + WG.esc(said) + '">' + WG.esc(s.grade) + '</span>';
  };
  // Every stat's growth grade in one line ("STR B  DEX C  ..."), for a card or a picker: a class, a monster stage, another character. With `before`
  // (the grades now), a stat whose grade would change shows both ("CON C → B") and is marked, so the eye goes to what a choice changes.
  WG.STAT_KEYS = ['STR', 'DEX', 'CON', 'INT', 'WIS', 'CHA'];
  WG.growthStrip = function (g, before) {
    if (!g) return '';
    const items = WG.STAT_KEYS.filter(k => g[k]).map(k => {
      const was = before && before[k] && before[k].grade !== g[k].grade ? before[k] : null;
      return '<span class="gs' + (was ? ' is-changed' : '') + '"><span class="gs-k">' + k + '</span>' + (was ? WG.growthTag(was) + '<span class="gs-to" aria-label="becomes">→</span>' : '') + WG.growthTag(g[k]) + '</span>';
    });
    return items.length ? '<span class="grow-strip">' + items.join('') + '</span>' : '';
  };
  // A player's monster is underground until it has beaten the last warden (state.depths, depths.view); the Depths view stays up until the emergence screen has been read.
  WG.isBelow = function () { const d = WG.state && WG.state.depths; return !!(d && !d.emerged); };
  // A player's adventurer is on a climb of the Proving Halls (state.halls.run, halls.view): the Halls' rest area is its Main screen until the climb ends.
  WG.inHalls = function () { const h = WG.state && WG.state.halls; return !!(h && h.run); };
  WG.inDepths = function () { const d = WG.state && WG.state.depths; return !!(d && (!d.emerged || !d.told)); };

  // A fallen character's note (the engine's fallen_note, or the "fallen" note of the log and the journal): who fell, where, when, how, and what
  // the engine summed up. `actions` is the buttons the caller offers (a new game, a new character), or nothing.
  WG.fallenCard = function (n, actions) {
    if (!n || !n.name) return '';
    const facts = [['Where', n.where], ['When', n.when], ['Cause', n.cause]].filter(r => r[1])
      .map(r => '<dt>' + WG.esc(r[0]) + '</dt><dd>' + WG.esc(r[1]) + '</dd>').join('');
    return '<section class="window hot fallen-card" aria-labelledby="fallenTitle"><div class="in">' +
      '<p class="src lab">' + WG.icon('alert') + ' System</p>' +
      '<div class="window-body">' +
      '<h3 class="window-head" id="fallenTitle">' + WG.esc(n.name) + ' has fallen</h3>' +
      '<p class="muted">' + WG.esc(WG.pretty(n.cls || '')) + (n.level ? ', level ' + WG.esc(n.level) : '') + '</p>' +
      (facts ? '<dl class="facts">' + facts + '</dl>' : '') +
      (n.summary ? '<p>' + WG.esc(n.summary) + '</p>' : '') +
      (actions ? '<div class="cmp-acts">' + actions + '</div>' : '') +
      '</div></div></section>';
  };
  // A companion's fit with the character's level, as the engine names it ("suits you", "far beyond you"). Far beyond is flagged in the warning colour.
  WG.fitLine = function (c) {
    return c && c.fit_label ? '<small class="fit' + (c.fit === 'far_beyond' ? ' fit-far' : '') + '">' + WG.esc(c.fit_label) + '</small>' : '';
  };

  // One clock for the whole page: the in-game day and time, and nothing else (no beats, no real seconds). How long a day is comes from the server
  // (state.clock, from the world's own config), so the page never holds its own copy; until the first state arrives it assumes the shipped 240 and 6.
  WG.clock = {perDay: 240, minutes: 6};
  WG.setClock = function (c) {
    if (c && c.beats_per_day > 0 && c.minutes_per_beat > 0) WG.clock = {perDay: c.beats_per_day, minutes: c.minutes_per_beat};
  };
  WG.clockOf = function (beat) {
    if (typeof beat !== 'number' || !isFinite(beat)) return 'Day --, --:--';   // the state has no clock before a character exists
    const p = WG.clockParts(beat);
    return 'Day ' + p.day + ', ' + p.hh + ':' + p.mm;
  };
  WG.clockParts = function (beat) {
    const day = Math.floor(beat / WG.clock.perDay) + 1;
    const mins = Math.floor((beat % WG.clock.perDay) * WG.clock.minutes);
    const hour = Math.floor(mins / 60);
    const part = hour < 5 ? 'Night' : hour < 8 ? 'Dawn' : hour < 12 ? 'Morning' : hour < 17 ? 'Afternoon' : hour < 21 ? 'Evening' : 'Night';   // (the header uses the server's phase when it has one)
    return {day: day, hh: String(hour).padStart(2, '0'), mm: String(mins % 60).padStart(2, '0'), part: part};
  };

  // ---- Components built from strings ------------------------------------------------------------------------------
  // A segmented meter with its number beside it. value may be null: the meter is drawn empty and the number is a dash.
  WG.meter = function (short, label, kind, value, max, iconName) {
    const known = typeof value === 'number' && isFinite(value);
    const pct = known && max > 0 ? Math.max(0, Math.min(100, value / max * 100)) : 0;
    const nums = known ? Math.max(0, Math.round(value)) + '<small> /' + Math.round(max) + '</small>' : '<small>not shown</small>';
    const aria = known ? ' role="meter" aria-label="' + esc(label) + '" aria-valuemin="0" aria-valuemax="' + Math.round(max) + '" aria-valuenow="' + Math.round(value) + '"'
                       : ' role="img" aria-label="' + esc(label) + ': not shown yet"';
    return '<div class="meter-row"><span class="lab">' + WG.icon(iconName) + esc(short) + '</span>' +
      '<div class="seg ' + kind + '"' + aria + '><span style="--v:' + pct + '%"></span></div><span class="num">' + nums + '</span></div>';
  };
  // The character's numbers as the page should show them now. While a fight is playing back, HP and MP follow the event on screen (WG.combatVitals, set by
  // screen_combat.js from each played event), because the server writes them to the person only when the fight ends. Otherwise they are the state's own.
  WG.liveNumbers = function (n) {
    const v = WG.combatVitals;
    if (!v || !n) return n;
    return Object.assign({}, n, {hp: {now: v.hp, max: v.max}, mp: Object.assign({}, n.mp, {now: typeof v.mp === 'number' ? v.mp : n.mp.now})});
  };
  WG.tag = (text, kind) => '<span class="tag' + (kind ? ' ' + kind : '') + '">' + esc(text) + '</span>';
  // a monster's picture (the server's `art` address, "" when none is drawn): 64 x 64 pixel art, shown at a whole multiple so it stays crisp. The name is always beside it, so it is decorative
  WG.art = (url, size, cls) => url ? '<img class="mon-art' + (cls ? ' ' + cls : '') + '" src="' + esc(url) + '" width="' + (size || 64) + '" height="' + (size || 64) + '" alt="" decoding="async">' : '';
  WG.empty = (title, hint) => '<div class="empty"><b>' + esc(title) + '</b>' + (hint ? '<span>' + esc(hint) + '</span>' : '') + '</div>';

  // Redraw a list without losing the keyboard's place: the focused control inside `box` is found again by its data-fkey.
  WG.keepFocus = function (box, draw) {
    const a = document.activeElement;
    const key = a && box.contains(a) ? a.getAttribute('data-fkey') : null;
    draw();
    if (key == null) return;
    const again = Array.from(box.querySelectorAll('[data-fkey]')).find(x => x.getAttribute('data-fkey') === key);
    if (again) again.focus({preventScroll: true});
  };

  // ---- Notices: toasts (the System speaking, gone after a while) -------------------------------------------------
  // kind 'err' draws the red variant and is announced at once. A toast stays while the pointer or focus is on it.
  // The notices sit just under the top bar, so the goal line and its button are never covered; they pass clicks through to whatever they
  // float over, except their own close control.
  function placeToasts() {
    const bar = $('topbar');
    const under = bar ? Math.max(0, bar.getBoundingClientRect().bottom) : 0;
    $('toasts').style.top = (under + 8) + 'px';
  }
  window.addEventListener('resize', placeToasts);
  window.addEventListener('scroll', placeToasts, {passive: true});
  // opts: {stay: true} keeps the notice until it is closed; {button: {label, onClick}} adds a button to it; {key} replaces an earlier notice with the same key.
  WG.toast = function (title, text, kind, opts) {
    opts = opts || {};
    placeToasts();
    const box = $('toasts');
    const el = document.createElement('div');
    el.className = 'alert window ' + (kind === 'err' ? 'err' : 'hot');
    el.setAttribute('role', kind === 'err' ? 'alert' : 'status');
    el.innerHTML = '<div class="in"><button type="button" class="x" aria-label="Dismiss notice">' + WG.icon('close') + '</button>' +
      '<p class="src lab">' + WG.icon('alert') + (kind === 'err' ? 'Problem' : 'System') + '</p><h3>' + esc(title) + '</h3>' +
      (text ? '<p>' + esc(text) + '</p>' : '') + '</div>';
    if (opts.key) { el.dataset.key = opts.key; box.querySelectorAll('[data-key]').forEach(x => { if (x.dataset.key === opts.key) x.remove(); }); }
    if (opts.button) {
      const b = document.createElement('button'); b.type = 'button'; b.className = 'btn sm sys'; b.textContent = opts.button.label;
      b.addEventListener('click', () => { el.remove(); opts.button.onClick(); });
      el.querySelector('.in').appendChild(b);
    }
    box.appendChild(el);
    let timer = null;
    const close = () => { clearTimeout(timer); el.remove(); };
    const arm = () => { clearTimeout(timer); if (!opts.stay) timer = setTimeout(close, kind === 'err' ? 12000 : 6000); };
    el.querySelector('.x').addEventListener('click', close);
    el.addEventListener('mouseenter', () => clearTimeout(timer));
    el.addEventListener('focusin', () => clearTimeout(timer));
    el.addEventListener('mouseleave', arm);
    el.addEventListener('focusout', arm);
    arm();
    while (box.children.length > 3) box.firstElementChild.remove();
    return el;
  };

  // ---- Confirm in place: the button becomes its own question ------------------------------------------------------
  // WG.confirmInPlace(button, { question, yes, onYes }) swaps the button for a question with two answers. Esc or "Keep"
  // puts the button back and returns focus to it.
  WG.confirmInPlace = function (button, opts) {
    const slot = button.parentNode;
    const box = document.createElement('div');
    box.className = 'confirm';
    box.setAttribute('role', 'group');
    box.setAttribute('aria-label', 'Confirm');
    box.innerHTML = '<p>' + esc(opts.question) + '</p><div class="row"><button type="button" class="btn danger fill" data-yes>' + esc(opts.yes) +
      '</button><button type="button" class="btn quiet" data-no>' + esc(opts.no || 'Keep') + ' <kbd>Esc</kbd></button></div>';
    slot.replaceChild(box, button);
    const undo = refocus => { if (box.parentNode) slot.replaceChild(button, box); if (refocus) button.focus(); };
    box.querySelector('[data-no]').addEventListener('click', () => undo(true));
    box.querySelector('[data-yes]').addEventListener('click', () => { undo(false); opts.onYes(); });
    box.addEventListener('keydown', e => { if (e.key === 'Escape') { e.stopPropagation(); e.preventDefault(); undo(true); } });
    box.querySelector('[data-no]').focus();
  };

  // ---- Tabs: arrow keys, Home and End move between them -----------------------------------------------------------
  WG.tabs = function (list) {
    const tabs = Array.from(list.querySelectorAll('[role=tab]'));
    function select(tab, focus) {
      tabs.forEach(t => {
        const on = t === tab;
        t.setAttribute('aria-selected', on ? 'true' : 'false');
        t.tabIndex = on ? 0 : -1;
        const panel = $(t.getAttribute('aria-controls'));
        if (panel) panel.hidden = !on;
      });
      if (focus) tab.focus();
    }
    tabs.forEach((t, i) => {
      t.addEventListener('click', () => select(t, false));
      t.addEventListener('keydown', e => {
        const to = e.key === 'ArrowRight' ? (i + 1) % tabs.length : e.key === 'ArrowLeft' ? (i + tabs.length - 1) % tabs.length
          : e.key === 'Home' ? 0 : e.key === 'End' ? tabs.length - 1 : -1;
        if (to < 0) return;
        e.preventDefault();
        select(tabs[to], true);
      });
    });
    return {select: i => select(tabs[i], false)};
  };

  // ---- Windows: a stack, one on screen, Back and Esc close the top one ---------------------------------------------
  // A window is a <section data-window="Title">. Screens may set WG.windowHooks[id] = { open(), back() }: back() returns
  // true when it handled Back itself (the skill book steps out of its path first).
  WG.windowHooks = {};
  WG.top = () => WG.stack.length ? WG.stack[WG.stack.length - 1] : null;
  WG.open = function (id, opener) {
    WG.stack.push({id: id, opener: opener || document.activeElement});
    const hook = WG.windowHooks[id];
    if (hook && hook.open) hook.open();
    WG.layout();   // the window is a panel over the Main screen: the page is not scrolled, the panel starts at its own top
    const heading = $('windowTitle');   // the panel's title is the heading focus goes to (the window's own heading is hidden in the panel)
    if (heading) heading.focus({preventScroll: true});
  };
  WG.back = function () {
    const top = WG.top();
    if (!top) return false;
    const hook = WG.windowHooks[top.id];
    if (hook && hook.back && hook.back()) return true;
    WG.stack.pop();
    WG.layout();
    // The opener may have been redrawn while the window was open (the card's rows are rebuilt): find its successor by data-fkey.
    let o = top.opener;
    if (o && !document.body.contains(o) && o.dataset && o.dataset.fkey) o = document.querySelector('[data-fkey="' + CSS.escape(o.dataset.fkey) + '"]');
    if (o && document.body.contains(o) && o.offsetParent !== null) o.focus();
    else { const t = $('homeTitle'); if (t && !t.closest('[hidden]')) t.focus({preventScroll: true}); }
    return true;
  };
  // Closes every window (the X, a click on the dimmed Main screen, the rail button again). With `focus`, focus goes back to the button the first window was opened from.
  WG.closeAll = function (focus) {
    const o = WG.stack.length ? WG.stack[0].opener : null;
    WG.stack.length = 0;
    WG.layout();
    if (!focus) return;
    if (o && document.body.contains(o) && o.getClientRects().length) o.focus({preventScroll: true});
    else { const h = $('homeTitle').closest('[hidden]') ? $('depthsTitle') : $('homeTitle'); if (h && !h.closest('[hidden]')) h.focus({preventScroll: true}); }
  };

  // Esc closes the top thing, one step per press: a dialog, then the More sheet (shell.js), then the top window (a window with its own inner step,
  // the skill book's path or a help topic, steps out of that first). On Main with nothing open it does nothing: it never walks the character.
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape' || e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey) return;
    const t = e.target;
    if (t && t.tagName === 'SELECT') return;
    // An open dialog is the top layer: Esc closes it (the browser's own cancel) and nothing under it. One step, not two.
    if (document.querySelector('dialog[open]')) return;
    if (WG.combatActive) { if (WG.screens.combat && WG.screens.combat.escape && WG.screens.combat.escape()) e.preventDefault(); return; }
    if (WG.back()) e.preventDefault();
  });

  // ---- Keep one refresh in flight at a time; a late answer never overwrites a later one -----------------------------
  let refreshToken = 0;
  WG.refresh = async function () {
    const token = ++refreshToken;
    let state = null;
    for (let tries = 0; tries < 3 && !state; tries++) {   // the engine may be mid-beat when the page asks: a read that fails is tried again, not shown as a dead game
      try {
        state = await WG.get('/api/player/state?player=' + WG.PLAYER);
      } catch (error) {
        if (tries < 2) await new Promise(r => setTimeout(r, 300 * (tries + 1)));
      }
    }
    if (!state) {
      if (token === refreshToken) WG.screens.start.fail(NO_ANSWER);
      return null;
    }
    if (token !== refreshToken) return null;
    WG.state = state;
    WG.setClock(state && state.clock);
    WG.layoutState();
    for (const name of Object.keys(WG.screens)) {
      const s = WG.screens[name];
      if (s.onState) { try { await s.onState(state); } catch (error) { console.error(name, error); } }
      if (token !== refreshToken) return null;
    }
    return state;
  };
})();
