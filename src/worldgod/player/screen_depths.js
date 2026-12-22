/* The Depths: where a player's monster begins (docs/LABYRINTHS.md, L3). The Main screen of a monster underground: the floor it is on, the rest area's words, today's floor (how
   much is cleared and when it refills), the warden with its stage, level and rank shown before the monster commits, sleep and rest, and whether it is ready to evolve. Everything
   comes from state.depths (depths.view); this file draws it and sends the choices (POST /api/player/depths, then the one timed loop that every run goes through). When the
   monster has beaten the last warden the same view shows the emergence screen, and Continue (POST /api/player/depths/told) lets it out. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let sure = false;   // the warden's confirmation is showing

  function msg(text, kind) { const m = $('depthsMsg'); if (m) { m.textContent = text || ''; m.className = 'msg' + (kind ? ' ' + kind : ''); } }

  function drawWhere(d) {
    const chips = d.floors.map(f => '<li class="dp-floor is-' + esc(f.state) + '"' + (f.state === 'here' ? ' aria-current="location"' : '') + '><b>' + esc(f.rank) + '</b>' +
      '<small>' + (f.state === 'beaten' ? 'warden beaten' : f.state === 'here' ? 'you are here' : 'deeper') + '</small></li>').join('');
    $('depthsWhere').innerHTML = '<span class="where-facts"><b>The Depths</b> · ' + esc(d.rest.name) + '</span><ol class="dp-floors" aria-label="The floors of the Depths">' + chips + '</ol>';
  }

  function drawStatus(s) {
    const c = s.character, n = WG.liveNumbers(s.numbers);
    const xpSpan = n.xp.next == null ? 1 : n.xp.next - n.xp.level_start;
    const toNext = n.xp.to_next == null ? 'Top level' : Math.round(n.xp.to_next * 10) / 10 + ' xp to level ' + (n.level + 1);
    const sp = c.species || {};
    $('depthsStatus').innerHTML =
      '<p class="status-name"><b>' + esc(c.name) + '</b> <span class="muted">' + esc(WG.kindText(c)) + ' · level ' + esc(n.level) + '</span></p>' +
      WG.meter('HP', 'Hit points', 'hp', n.hp.now, n.hp.max, 'heart') +
      WG.meter('MP', 'Mana', 'mp', n.mp.now, n.mp.max, 'drop') +
      WG.meter('XP', 'Experience into this level', 'xp', n.xp.now - n.xp.level_start, xpSpan, 'diamond') +
      '<p class="status-foot"><span><b class="num">' + esc(sp.biomass != null ? sp.biomass : 0) + '</b> bio-mass</span><span class="muted">' + esc(toNext) + '</span></p>';
  }

  function drawRest(d) {
    $('depthsRest').innerHTML =
      (d.wake ? '<div class="dp-sys"><p class="src lab">' + WG.icon('alert') + ' System</p><p>' + esc(d.wake) + '</p></div>' : '') +
      '<p>' + esc(d.rest.text) + '</p>';
  }

  function button(label, attrs, disabled, why, primary) {
    return '<button type="button" class="btn' + (primary ? ' primary' : '') + '" ' + attrs + (disabled ? ' aria-disabled="true"' : '') + (why ? ' title="' + esc(why) + '"' : '') + '>' + esc(label) + '</button>';
  }

  function drawFloor(d) {
    const t = d.today, a = d.actions.floor;
    $('depthsFloor').innerHTML =
      '<p><b>' + esc(t.theme) + '</b> <span class="muted">· foes at level ' + esc(t.foe_level) + '</span></p>' +
      '<dl class="facts"><dt>Cleared today</dt><dd>' + esc(t.cleared) + ' of ' + esc(t.rooms) + ' rooms</dd>' +
      '<dt>Refills</dt><dd>at ' + esc(t.refills) + ', with a new layout</dd>' +
      '<dt>A full run</dt><dd>about ' + esc(t.run) + '</dd></dl>' +
      '<p class="hint">Every foe you beat feeds you bio-mass and teaches you. You can go back to the rest area from any room that is not sealed, and the rooms you cleared stay clear until the floor refills.</p>' +
      '<div class="acts">' + button(t.cleared ? 'Go back down' : 'Go down into the floor', 'data-dp-go="floor"', !a.eligible, a.reason, true) + '</div>' +
      (!a.eligible && a.reason ? '<p class="reason">' + esc(a.reason) + '</p>' : '');
  }

  function drawWarden(d) {
    const w = d.warden, a = d.actions.warden;
    $('depthsWarden').innerHTML =
      '<p class="dp-warden"><b>' + esc(w.stage_label) + '</b> <span class="tag dim">rank ' + esc(w.rank) + '</span> <span class="tag dim">level ' + esc(w.level) + '</span></p>' +
      '<p class="hint">The warden keeps the way down. Beat it and ' + esc(w.leads_to.replace(/^The /, 'the ')) + ' opens. It fights alone, you cannot leave once the door shuts, and a loss is a fall: your fate goes to the wheel. You may try as often as you live to.</p>' +
      (sure
        ? '<div class="dp-sure" role="group" aria-label="Face the warden"><p><b>Face the ' + esc(w.stage_label) + '</b> (rank ' + esc(w.rank) + ', level ' + esc(w.level) + ')?</p><div class="acts">' +
          button('Face it', 'data-dp-go="warden"', !a.eligible, a.reason, true) + button('Not yet', 'data-dp-no="1"', false, '', false) + '</div></div>'
        : '<div class="acts">' + button('Face the warden', 'data-dp-sure="1"', !a.eligible, a.reason, false) + '</div>') +
      (!a.eligible && a.reason ? '<p class="reason">' + esc(a.reason) + '</p>' : '');
  }

  function drawSleep(s, d) {
    const menu = s.menu || [];
    const bed = menu.find(m => m.action === 'sleep_at_depths');
    const rest = menu.find(m => m.action === 'rest_open');
    $('depthsSleep').innerHTML =
      '<p class="hint">The rest area is safe. An hour here gives back a quarter of your hit points and mana. A night gives back everything, and the floors refill when the day turns.</p>' +
      '<div class="acts">' +
      button('Rest an hour', 'data-dp-rest="1"', !rest || !rest.eligible, rest && !rest.eligible ? rest.reason : '', false) +
      button(bed ? bed.verb : 'Sleep here', 'data-dp-sleep="1"', !bed || !bed.eligible, bed && !bed.eligible ? bed.reason : '', false) + '</div>' +
      (rest && !rest.eligible && rest.reason ? '<p class="reason">' + esc(rest.reason) + '</p>' : '');
  }

  function drawEvolve(d) {
    const e = d.evolve;
    $('depthsEvolve').innerHTML =
      '<p>' + (e.ready ? '<span class="tag done">Ready</span> ' : '') + esc(e.text) + '</p>' +
      '<div class="acts">' + button('Evolve', 'data-dp-evolve="1"', true, 'Evolving opens in the next build.', false) + '</div>' +
      '<p class="hint">Evolving takes a day, and you choose the parts you grow. The Species window lists what each path still needs.</p>';
  }

  function drawMutations() {
    const box = $('depthsMutations');
    if (box && WG.screens.mutations) box.innerHTML = WG.screens.mutations.mainCard();
  }

  function drawEmerge(d) {
    $('depthsGrid').hidden = true;
    $('depthsEmerge').hidden = false;
    $('depthsEmerge').innerHTML = '<div class="window hot"><div class="in"><p class="src lab">' + WG.icon('alert') + ' System</p><div class="window-body">' +
      '<h3 class="window-head" id="emergeTitle" tabindex="-1">' + esc(d.title) + '</h3><p>' + esc(d.text) + '</p>' +
      '<p class="hint">The surface is not built yet: this is where your life above the Depths will begin. The game has been saved.</p>' +
      '<div class="acts"><button type="button" class="btn primary" data-dp-told="1">Go on</button></div></div></div></div>';
    const h = $('emergeTitle'); if (h && !WG.combatActive) h.focus({preventScroll: true});
  }

  WG.drawDepths = function () {
    const s = WG.state, d = s && s.depths;
    if (!d || !s.character || !$('view-depths')) return;
    if (d.emerged) { WG.keepFocus($('view-depths'), () => drawEmerge(d)); return; }
    $('depthsGrid').hidden = false; $('depthsEmerge').hidden = true;
    WG.keepFocus($('view-depths'), () => { drawWhere(d); drawStatus(s); drawRest(d); drawFloor(d); drawWarden(d); drawSleep(s, d); drawEvolve(d); drawMutations(); });
  };

  // Going down: the engine queues the run, and the one timed loop plays it (the rooms, the fights and the result card are the dungeon's own).
  WG.depthsGo = async function (what) {
    if (what === 'sleep') return WG.sleepAt('depths');
    const j = await WG.post('/api/player/depths', {player: WG.PLAYER, what: what});
    if (!j.ok) { msg(j.error, 'bad'); return j; }
    sure = false;
    msg(what === 'warden' ? 'You go to face the warden.' : 'You go down into the floor.', 'good');
    return WG.runTimed(null, null, what === 'warden' ? 'Facing the warden' : 'Going down');
  };

  $('view-depths').addEventListener('click', async e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.getAttribute('aria-disabled') === 'true') { const why = b.getAttribute('title'); if (why) msg(why, 'bad'); return; }
    if (b.dataset.dpGo) { b.setAttribute('aria-busy', 'true'); await WG.depthsGo(b.dataset.dpGo); b.removeAttribute('aria-busy'); return; }
    if (b.dataset.dpSure) { sure = true; WG.drawDepths(); const f = document.querySelector('#depthsWarden [data-dp-go]'); if (f) f.focus(); return; }
    if (b.dataset.dpNo) { sure = false; WG.drawDepths(); return; }
    if (b.dataset.dpRest) { WG.actTimed('rest_open', null, 'Resting'); return; }
    if (b.dataset.dpSleep) { WG.sleepAt('depths'); return; }
    if (b.dataset.dpTold) {
      b.setAttribute('aria-busy', 'true');
      await WG.post('/api/player/depths/told', {player: WG.PLAYER});
      await WG.refresh();
      return;
    }
    if (b.dataset.mutationsOpen !== undefined) WG.open('win-mutations', b);
  });

  WG.screens.depths = {onState: function () { if (WG.drawDepths) WG.drawDepths(); }};
})();
