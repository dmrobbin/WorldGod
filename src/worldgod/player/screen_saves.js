/* Save and load: three save slots the player writes, and two autosaves the game writes (before a dungeon, at bedtime). A card says what the save
   is: when, who, where, how big, and what is wrong with it. Saving writes a slot; loading replaces the whole world, so the engine asks for
   confirmation first (its own warning text, shown in a dialog), then the page reloads every window's state. Everything comes from /api/player/saves. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let data = null;          // the last good answer
  let failure = null;       // the last failure's text
  let pendingSlot = null;   // the slot a load is waiting on the dialog for

  function kb(bytes) {
    if (typeof bytes !== 'number') return '';
    return bytes < 1024 * 1024 ? Math.max(1, Math.round(bytes / 1024)) + ' KB' : (Math.round(bytes / 1024 / 1024 * 10) / 10) + ' MB';
  }
  // Problems and warnings come as a list, or a single line; the load warning is not a problem of the save, so it is left out.
  function problemsOf(c) {
    const list = [].concat(c.problems || [], c.problem ? [c.problem] : [], c.warnings || [], c.same_build === false ? ['Saved by another version of the game. It may not load.'] : []);
    return list.filter(Boolean);
  }
  // noSave: the start screen lists saves to load only; there is no session yet to save.
  function card(c, auto, noSave) {
    const title = esc(c.label || c.slot) + (auto ? ' <span class="muted">· automatic</span>' : '');
    if (c.empty) {
      return '<section class="window cool save-card" aria-labelledby="sv-' + esc(c.slot) + '"><div class="in">' +
        '<h3 class="window-head" id="sv-' + esc(c.slot) + '">' + title + '</h3><div class="window-body">' +
        '<p class="hint">Empty.</p>' + (!auto && !noSave ? saveButton(c) : '') + '</div></div></section>';
    }
    const who = c.character ? [c.character.name, WG.pretty(c.character.cls || ''), c.character.level ? 'level ' + c.character.level : '', c.character.rank ? 'rank ' + c.character.rank : ''].filter(Boolean).join(', ') : '';
    const problems = problemsOf(c);
    const loadable = c.ok !== false && data && data.can_load;
    const loadWhy = c.ok === false ? (c.problem || 'This save cannot be loaded.') : (data && data.why_not_load) || '';
    return '<section class="window cool save-card" aria-labelledby="sv-' + esc(c.slot) + '"><div class="in">' +
      '<h3 class="window-head" id="sv-' + esc(c.slot) + '">' + title + '</h3><div class="window-body">' +
      '<dl class="facts"><dt>Saved</dt><dd>' + esc(c.saved_at || '') + '</dd>' +
      '<dt>In the game</dt><dd>' + esc(c.when || '') + '</dd>' +
      '<dt>Character</dt><dd>' + esc(who) + '</dd>' +
      '<dt>Where</dt><dd>' + esc(c.where || '') + '</dd>' +
      '<dt>Size</dt><dd>' + esc(kb(c.bytes)) + '</dd></dl>' +
      (c.reason ? '<p class="hint">' + esc(c.reason) + '</p>' : '') +
      (problems.length ? '<ul class="rows">' + problems.map(p => '<li class="row-plain"><span class="t"><small class="reason">' + esc(p) + '</small></span></li>').join('') + '</ul>' : '') +
      '<div class="cmp-acts">' +
      ((auto || noSave) ? '' : saveButton(c)) +
      (loadable
        ? '<button type="button" class="btn" data-load="' + esc(c.slot) + '" data-fkey="ld-' + esc(c.slot) + '">Load</button>'
        : '<button type="button" class="btn" data-load="' + esc(c.slot) + '" data-fkey="ld-' + esc(c.slot) + '" aria-disabled="true" aria-describedby="why-' + esc(c.slot) + '">Load</button>' +
          '<small class="reason" id="why-' + esc(c.slot) + '">' + esc(loadWhy || 'Cannot load this one now.') + '</small>') +
      '</div></div></div></section>';
  }
  // Saving is for the host seat; another seat sees the reason where the button would be.
  function saveButton(c) {
    if (!data) return '';
    if (data.can_save) return '<button type="button" class="btn primary" data-save="' + esc(c.slot) + '" data-fkey="sv-btn-' + esc(c.slot) + '">' + (c.empty ? 'Save here' : 'Save over this') + '</button>';
    return '<button type="button" class="btn" data-save="' + esc(c.slot) + '" data-fkey="sv-btn-' + esc(c.slot) + '" aria-disabled="true" aria-describedby="svwhy-' + esc(c.slot) + '">Save</button>' +
      '<small class="reason" id="svwhy-' + esc(c.slot) + '">' + esc(data.why_not_save || 'Only the host seat can save.') + '</small>';
  }

  function draw() {
    WG.keepFocus($('win-saves'), () => {
      if (failure && !data) {
        $('savesSlots').innerHTML = WG.empty('Saves could not be read', failure) + '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
        $('savesAuto').innerHTML = '';
        $('savesNot').innerHTML = '';
        return;
      }
      if (!data) return;
      $('savesNot').innerHTML = data.can_save && data.can_load ? '' :
        '<section class="alert err" role="alert"><div class="in"><div class="src">The System</div><p>' +
        esc(!data.can_save ? data.why_not_save : data.why_not_load) + '</p></div></section>';
      $('savesSlots').innerHTML = (data.slots || []).map(c => card(c, false)).join('') ||
        WG.empty('No save slots', data.empty || '');
      $('savesAuto').innerHTML = (data.auto || []).map(c => card(c, true)).join('');
      const a = data.autosave || {};
      $('autoNote').textContent = a.on
        ? 'Autosave is on. The game saves ' + (a.when || []).join(' and ') + '.'
        : 'Autosave is off.';
    });
  }

  // The start screen's list, when it is showing (see WG.saves below).
  let startBox = null;

  async function load() {
    const n = ++seq;
    if (startBox && !data) startBox.innerHTML = '<p class="hint">Looking for saved games...</p>';
    const j = await WG.getRetry('/api/player/saves?player=' + WG.PLAYER);
    if (n !== seq) return;
    if (!j || !j.ok) { failure = (j && j.error) || 'Try again in a moment.'; }
    else { data = j; failure = null; }
    draw();
    if (startBox) drawStart();
  }

  function drawStart() {
    WG.keepFocus(startBox, () => {
      if (failure && !data) {
        startBox.innerHTML = WG.empty('Saves could not be read', failure) + '<p><button type="button" class="btn sm" data-start-retry>Try again</button></p>';
        return;
      }
      if (!data) return;
      const manual = (data.slots || []).filter(c => !c.empty).map(c => card(c, false, true));
      const auto = (data.auto || []).filter(c => !c.empty).map(c => card(c, true, true));
      startBox.innerHTML = manual.concat(auto).join('') ||
        WG.empty('No saved games yet', 'Save during play from the Save and load window. Automatic saves are listed here too.');
    });
  }

  async function save(slot) {
    const r = await WG.post('/api/player/save', {player: WG.PLAYER, slot: slot});
    $('savesMsg').textContent = r.ok ? 'Saved to ' + ((r.card && r.card.label) || slot) + ' at ' + ((r.card && r.card.when) || 'this point') + '.' : r.error;
    $('savesMsg').className = 'msg ' + (r.ok ? 'good' : 'bad');
    if (r.ok) load();
  }

  // Loading asks the engine first: without confirm it answers 400 with its warning, which the dialog shows; then the page sends the confirm.
  // The warning is the engine's own, sent with each save card (the same text the load answers with when it is not confirmed). Asking
  // this way keeps the page to one request per load; the confirm is the only load the page sends.
  function askLoad(slot) {
    const c = (data.slots || []).concat(data.auto || []).find(x => x.slot === slot);
    pendingSlot = slot;
    $('loadWarning').textContent = (c && c.warning) || data.warning || 'Loading replaces the whole world with this save. Everything that has happened since it was made is lost.';
    $('loadDialog').showModal();
    $('loadYes').focus();
  }
  async function confirmLoad() {
    const slot = pendingSlot;
    pendingSlot = null;
    $('loadDialog').close();
    if (!slot) return;
    const r = await WG.post('/api/player/load', {player: WG.PLAYER, slot: slot, confirm: true});
    finishLoad(r);
  }
  async function finishLoad(r) {
    if (!r.ok) { $('savesMsg').textContent = r.error; $('savesMsg').className = 'msg bad'; return; }
    $('savesMsg').textContent = '';
    WG.closeAll();                 // the world changed under every window: start from the page
    if (WG.forgetRuns) WG.forgetRuns();   // and an old run in the loaded game is not a run that has just ended
    await WG.refresh();            // every screen reads the loaded world
    WG.toast('Save loaded', 'The world is back at ' + ((r.card && r.card.when) || 'that save') + '.');
  }

  $('startSavesList').addEventListener('click', e => {
    if (e.target.closest('button[data-start-retry]')) { load(); return; }
    const l = e.target.closest('button[data-load]');
    if (l && l.getAttribute('aria-disabled') !== 'true') askLoad(l.dataset.load);
  });
  $('savesSlots').addEventListener('click', onClick);
  $('savesAuto').addEventListener('click', onClick);
  function onClick(e) {
    if (e.target.closest('button[data-retry]')) { load(); return; }
    const s = e.target.closest('button[data-save]');
    if (s && s.getAttribute('aria-disabled') !== 'true') {
      const slot = s.dataset.save;
      const c = (data.slots || []).find(x => x.slot === slot);
      if (c && !c.empty) { WG.confirmInPlace(s, {question: 'Replace the save in ' + c.label + '?', yes: 'Replace it', onYes: () => save(slot)}); return; }
      save(slot);
      return;
    }
    const l = e.target.closest('button[data-load]');
    if (l && l.getAttribute('aria-disabled') !== 'true') askLoad(l.dataset.load);
  }
  $('loadYes').addEventListener('click', confirmLoad);
  $('loadNo').addEventListener('click', () => { pendingSlot = null; $('loadDialog').close(); });
  // Escape closes the dialog only, not the window under it.
  $('loadDialog').addEventListener('keydown', e => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); pendingSlot = null; $('loadDialog').close(); }
  });

  WG.windowHooks['win-saves'] = {open: function () { $('savesMsg').textContent = ''; load(); }};
  WG.screens.saves = {onState: function () { if (WG.top() && WG.top().id === 'win-saves') return load(); }};
  // The start screen shows the loadable saves next to "Start a new game". Loading from it uses the same dialog and finish path.
  WG.saves = {
    startList: function (box) { startBox = box; return load(); },
    startHide: function () { startBox = null; },
  };
})();
