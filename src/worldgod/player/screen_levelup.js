/* The Level Up screen. The server works out what the character was and what they are (levelup.py, sent as the state's `level_up`); this page
   only lays it out, nothing is subtracted here. It is a native <dialog>, so focus stays inside it and Esc or Continue both mean "read it".
   It waits its turn: never over a fight (its playback and recap), a dungeon's run card, or another card. A player's party is paid after each
   fight of a run (X1), so a level can come between rooms: the fight, its recap, then this over the next room's question (never over a fight). */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const ARROW = ' → ';
  let shown = null;      // the record on screen (so a second state read does not redraw it under the player's eyes)
  let closing = false;

  function num(v) { return String(Math.round(Number(v) * 10) / 10); }
  function signed(v) { const n = Math.round(Number(v) * 10) / 10; return (n > 0 ? '+' : n < 0 ? '−' : '±') + Math.abs(n); }
  function change(c) { return num(c.from) + ARROW + num(c.to) + ' (' + signed(c.change) + ')'; }

  function statRow(s) {
    const cls = !s.changed ? 'same' : s.notable ? 'up' : 'quiet';
    return '<li class="lv-row ' + cls + '"><span class="lv-k" title="' + esc(s.name) + '">' + esc(s.id) + '</span><span class="lv-n">' + esc(s.name) + ' ' + WG.growthTag(s) + '</span>' +
      '<span class="lv-v">' + esc(num(s.from)) + ARROW + '<b>' + esc(num(s.to)) + '</b> <span class="lv-d">(' + esc(signed(s.change)) + ')</span></span></li>';
  }
  function vitalRow(label, c) {
    return '<li class="lv-row ' + (c.changed ? 'up' : 'same') + '"><span class="lv-k">' + label + '</span><span class="lv-n">' + (label === 'HP' ? 'Hit points' : 'Mana') + '</span>' +
      '<span class="lv-v">' + esc(num(c.from)) + ARROW + '<b>' + esc(num(c.to)) + '</b> <span class="lv-d">(' + esc(signed(c.change)) + ')</span></span></li>';
  }
  function kindTag(k) { return '<span class="tag dim">' + (k === 'active' ? 'Active' : 'Passive') + '</span>'; }

  function html(r) {
    const fresh = r.skills.filter(s => s.new), rest = r.skills.filter(s => !s.new);
    const range = 'Level ' + r.level_from + ARROW + r.level_to;   // for several levels at once too: the total change
    return '<div class="lv-head">' +
      '<p class="lab lv-sys">System</p>' +
      '<h2 id="levelTitle" class="lv-title" tabindex="-1">Level up!</h2>' +
      '<p class="lv-who"><b>' + esc(r.name) + '</b> · ' + esc(r.class_label) + '</p>' +
      '<p class="lv-range" aria-label="' + esc(range) + '">' + esc(range) + '</p>' +
      (r.levels > 1 ? '<p class="hint">' + esc(r.levels) + ' levels at once. The changes below are the total.</p>' : '') +
    '</div>' +
    '<h3 class="lab">Vitals</h3><ul class="lv-list" aria-label="Hit points and mana">' + vitalRow('HP', r.hp) + vitalRow('MP', r.mp) + '</ul>' +
    '<h3 class="lab">Stats</h3><ul class="lv-list" aria-label="Stats">' + r.stats.map(statRow).join('') + '</ul>' +
    (fresh.length ? '<h3 class="lab lv-new-h">New ' + (fresh.length === 1 ? 'skill' : 'skills') + '</h3><ul class="lv-new" aria-label="New skills">' +
      fresh.map(s => '<li><p class="lv-new-t"><span class="tag done">New</span> <b>' + esc(s.label) + '</b> ' + kindTag(s.kind) + '</p>' +
        (s.description ? '<p>' + esc(s.description) + '</p>' : '') + '</li>').join('') + '</ul>' : '') +
    '<h3 class="lab">All skills <span class="muted">(' + r.skills.length + ')</span></h3>' +
    (r.skills.length ? '<ul class="lv-skills" aria-label="All skills">' +
      r.skills.map(s => '<li class="' + (s.new ? 'is-new' : '') + '"><b>' + esc(s.label) + '</b>' + (s.new ? ' <span class="tag done">New</span>' : '') +
        (!s.new && s.description ? '<small>' + esc(s.description) + '</small>' : '') + '</li>').join('') + '</ul>' : '<p class="muted">No skills yet.</p>');
  }

  // Whether something else has the player's attention: a fight or a room question (and its recap), a card, a skip under way.
  function blocked() {
    const betweenRooms = WG.combatView && WG.combatView.kind === 'room';   // a room's question is up: no fight is playing and no recap is open
    if ((WG.combatActive || WG.skipBusy) && !betweenRooms) return true;   // (a run is a skip under way, and waits for the player at each question)
    if (WG.pendingRunCard || (WG.state && WG.state.fall)) return true;   // a fall waiting on its answer comes first (screen_fall.js)
    return ['runDialog', 'classDialog', 'loadDialog', 'fallDialog'].some(id => { const d = $(id); return d && d.open; });
  }
  WG.tryLevelUp = function () {
    const r = WG.state && WG.state.level_up;
    const dlg = $('levelDialog');
    if (!r || !dlg || dlg.open || closing || blocked() || WG.mode() !== 'play') return;
    shown = r;
    $('levelBody').innerHTML = html(r);
    $('levelBody').scrollTop = 0;
    dlg.showModal();
    $('levelContinue').focus();
  };
  async function done() {
    if (!shown || closing) return;
    closing = true;
    const j = await WG.post('/api/player/level_up', {player: WG.PLAYER});
    shown = null; closing = false;
    if (j && j.ok) { await WG.refresh(); WG.tryLevelUp(); }   // read: gone for good (a new level since then is a new screen)
    else WG.toast('Could not mark it read', (j && j.error) || '');
  }
  $('levelContinue').addEventListener('click', () => $('levelDialog').close());
  $('levelDialog').addEventListener('close', done);   // Continue and Esc alike
  // The cards that may hold it back hand over when they close; the timer covers the rest (a fight ending, a skip finishing).
  ['runDialog', 'classDialog', 'loadDialog'].forEach(id => { const d = $(id); if (d) d.addEventListener('close', () => setTimeout(WG.tryLevelUp, 0)); });
  setInterval(WG.tryLevelUp, 700);

  WG.screens.levelup = {onState: function () { WG.tryLevelUp(); }};
})();
