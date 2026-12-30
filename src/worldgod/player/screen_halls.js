/* The Proving Halls: a player's adventurer on a climb (docs/PROVING_HALLS.md). Two places draw from state.halls (halls.view): the Main screen's door card (the floors this week, the
   entry, and the way in), and the climb's own screen (view-halls): the rest area between two floors, with the way on, the gate where the climb may be left, Explore, and what the
   climb has found so far. Everything is the engine's words and numbers; this file draws them and sends the choices (POST /api/player/halls, then the one timed loop every run
   goes through, WG.runTimed). The card of a result and of a climb that has ended are read with Go on (POST /api/player/halls/told). */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  function msg(text, kind) { const m = $('hallsMsg'); if (m) { m.textContent = text || ''; m.className = 'msg' + (kind ? ' ' + kind : ''); } }
  function doorMsg(text, kind) { const m = $('hallsDoorMsg'); if (m) { m.textContent = text || ''; m.className = 'msg' + (kind ? ' ' + kind : ''); } }
  const cap1 = t => t ? t.charAt(0).toUpperCase() + t.slice(1) : '';
  const stop = t => t && !/[.!?]$/.test(t) ? t + '.' : t;

  function button(label, attrs, disabled, why, primary) {
    return '<button type="button" class="btn' + (primary ? ' primary' : '') + '" ' + attrs + (disabled ? ' aria-disabled="true"' : '') + (why ? ' title="' + esc(why) + '"' : '') + '>' + esc(label) + '</button>';
  }
  const items = list => (list || []).map(i => '<li>' + esc(i.label) + (i.prize ? ' ' + WG.tag('Prize', 'goal') : '') + (i.grade ? ' <small class="muted">grade ' + esc(i.grade) + '</small>' : '') + '</li>').join('');
  const share = f => f >= 0.999 ? 'in full' : Math.round(f * 100) + ' percent';

  // --- the floors: all twelve, two to a rank, with this week's theme, the level, how often it has been cleared and what it pays now ---------------------------------

  function floorList(h, at) {
    return '<ol class="hl-floors" aria-label="The twelve floors">' + h.floors.map(f => {
      const state = at == null ? '' : f.k < at ? ' is-cleared' : f.k === at ? ' is-next' : '';
      const mark = at == null ? '' : f.k < at ? WG.tag('Cleared', 'done') : f.k === at ? WG.tag('Next', 'goal') : '';
      return '<li class="hl-floor' + state + (f.gate ? ' is-gate' : '') + '"' + (f.k === at ? ' aria-current="step"' : '') + '><span class="hl-no">' + esc(f.number) + '</span>' +
        '<span class="hl-body"><span class="hl-title"><b>' + esc(f.label) + '</b> <span class="tag dim">rank ' + esc(f.rank) + '</span> ' + mark + '</span>' +
        '<small>Level ' + esc(f.level) + ' foes · boss: ' + esc(f.boss) + '</small>' +
        '<small>' + (f.clears ? 'Cleared ' + esc(f.clears) + (f.clears === 1 ? ' time' : ' times') + ' this week' : 'Not cleared this week') + ' · pays ' + esc(share(f.share)) + (f.gate ? ' · gate after it' : '') + '</small></span></li>';
    }).join('') + '</ol>';
  }

  // --- the Main screen's card: the door -----------------------------------------------------------------------------------------------------------------------

  function companionsHere() {
    const d = WG.dungeonData;
    return d && d.followers ? d.followers.filter(f => f.here) : [];
  }

  function drawDoor(h) {
    const box = $('mainHalls'), win = $('mainHallsWin');
    if (!box || !win) return;
    const last = h && h.last && !h.last.told ? h.last : null;
    const atDoor = !!(h && h.entrance && h.entrance.here);
    win.hidden = !h || !!h.run || !(atDoor || last);
    if (win.hidden) return;
    // at the door the Halls are what the place is for: the panel leads the centre column. Anywhere else (the last climb's result) it stays in the side column.
    const centre = document.querySelector('#view-home .main-centre'), side = document.querySelector('#view-home .main-side');
    if (centre && side) {
      if (atDoor && win.parentNode !== centre) centre.insertBefore(win, centre.firstChild);
      else if (!atDoor && win.parentNode !== side) side.insertBefore(win, side.querySelector('.main-far'));
    }
    const e = h.entrance, mates = companionsHere();
    const lastWhy = {left: 'You left at a gate.', complete: 'You cleared the Halls.', fell: 'You fell.', wiped: 'You fell.'};
    const god = WG.state && WG.state.god;
    WG.keepFocus(win, () => {
      box.innerHTML =
        (last ? '<div class="dp-result" role="status"><p class="src lab">Your last climb</p><p>' + esc(lastWhy[last.why] || 'It ended.') + ' You reached floor ' + esc(Math.max(1, last.reached)) + '.</p>' +
          '<dl class="facts"><dt>Experience</dt><dd>+' + esc(WG.trimNumber(last.earned.xp || 0)) + '</dd><dt>Coin</dt><dd>+' + esc(WG.trimNumber(last.earned.coin || 0)) + '</dd>' +
          ((last.earned.items || []).length ? '<dt>Found</dt><dd><ul class="hl-items">' + items(last.earned.items) + '</ul></dd>' : '') + '</dl>' +
          '<div class="acts"><button type="button" class="btn" data-hl-last="1">Go on</button></div></div>' : '') +
        '<p>Twelve floors, two to a rank from F to A, with a rest area between every two. Each floor ends with a boss and its prize chest.</p>' +
        '<p class="hint">You can only leave at a gate, after the second floor of a rank. A fall or a retreat sends you back to the first floor.</p>' +
        '<dl class="facts"><dt>Entries today</dt><dd>' + esc(h.entries.today) + (h.entries.limit ? ' of ' + esc(h.entries.limit) : ' (no limit)') + '</dd>' +
        '<dt>Coin this week</dt><dd>' + esc(WG.trimNumber(h.coin.cap - h.coin.left)) + ' of ' + esc(WG.trimNumber(h.coin.cap)) + '</dd>' +
        '<dt>Your party</dt><dd>' + (mates.length ? esc(mates.map(m => m.name).join(', ')) + ' go in with you' : 'You go in alone') + '</dd></dl>' +
        (god ? '<label class="field hl-god"><span>Start at floor (god view)</span><select id="hlStartAt">' + h.floors.map(f => '<option value="' + esc(f.k) + '">' + esc(f.number) + ' · rank ' + esc(f.rank) + '</option>').join('') + '</select></label>' : '') +
        '<div class="acts">' + button('Go in', 'data-hl-start="1"', !e.can, e.why, true) + '</div>' +
        (!e.can && e.why ? '<p class="reason">' + esc(cap1(stop(e.why))) + '</p>' : '') +
        '<p id="hallsDoorMsg" class="msg" role="status" aria-live="polite"></p>' +
        '<details class="hl-more"><summary>The floors this week</summary>' + floorList(h, null) + '</details>';
    });
  }

  // --- the climb's own screen ---------------------------------------------------------------------------------------------------------------------------------

  function drawWhere(h, r) {
    const chips = h.floors.map(f => {
      const state = f.k < r.next ? 'cleared' : f.k === r.next ? 'next' : 'ahead';
      const word = state === 'cleared' ? 'cleared' : state === 'next' ? 'next' : '';
      return '<li class="dp-floor hl-chip is-' + state + (f.gate ? ' is-gate' : '') + '"' + (state === 'next' ? ' aria-current="step"' : '') + ' title="' + esc(f.label + ', rank ' + f.rank) + '"><b>' + esc(f.number) + '</b><small>' + esc(f.rank) + (word ? ' · ' + word : '') + '</small></li>';
    }).join('');
    $('hallsWhere').innerHTML = '<span class="where-facts"><b>The Proving Halls</b> · between floors ' + esc(r.next) + ' and ' + esc(r.next + 1) + '</span><ol class="dp-floors" aria-label="The floors of the Proving Halls">' + chips + '</ol>';
  }

  function drawStatus(s, h, r) {
    const n = WG.liveNumbers(s.numbers);   // (hit points, mana and coin are in the top bar)
    const toNext = n.xp.to_next == null ? 'Top level' : Math.round(n.xp.to_next * 10) / 10 + ' xp to level ' + (n.level + 1);
    const hp = '<p class="status-foot"><span class="muted">' + esc(toNext) + '</span></p>';
    const mates = (r.party || []).length ? '<p class="hint">With you: ' + esc(r.party.map(m => m.name).join(', ')) + '.</p>' : '';
    const fx = (r.effects || []).length ? '<div class="dp-fx" aria-label="What you carry">' + r.effects.map(e => '<p class="dp-fx-row"><span class="tag done">' + esc(e.label || 'Effect') + '</span> <small>' + esc((h.text && h.text.effects) || 'Carried into the next floor') + '</small></p>').join('') + '</div>' : '';
    $('hallsStatus').innerHTML = hp + mates + fx +
      '<dl class="facts"><dt>Entries today</dt><dd>' + esc(h.entries.today) + (h.entries.limit ? ' of ' + esc(h.entries.limit) : '') + '</dd><dt>Coin this week</dt><dd>' + esc(WG.trimNumber(h.coin.cap - h.coin.left)) + ' of ' + esc(WG.trimNumber(h.coin.cap)) + '</dd></dl>';
  }

  function drawLoot(r) {
    const e = r.earned || {};
    $('hallsLoot').innerHTML = '<dl class="facts"><dt>Experience</dt><dd>+' + esc(WG.trimNumber(e.xp || 0)) + '</dd><dt>Coin</dt><dd>+' + esc(WG.trimNumber(e.coin || 0)) + '</dd></dl>' +
      ((e.items || []).length ? '<ul class="hl-items">' + items(e.items) + '</ul>' : '<p class="hint">Nothing found yet. A floor\u2019s boss guards a chest, and Explore may turn something up.</p>');
  }

  function drawRest(h, r) {
    const nextFloor = r.floor, cleared = r.cleared;
    const can = r.can, why = r.why;
    // the floor just cleared is announced here; a change of rank is named as its own line
    const banner = (cleared && !r.done)
      ? '<div class="hl-banner" role="status"><p class="src lab">' + WG.icon('alert') + ' Floor ' + esc(cleared.number) + ' cleared</p>' +
        (cleared.rank !== nextFloor.rank ? '<p><b>Rank ' + esc(nextFloor.rank) + ' begins</b> on floor ' + esc(nextFloor.number) + '.</p>' : '') + '</div>'
      : '';
    const nextText = r.done ? '' : '<p class="hl-next"><span class="lab">Next</span> <b>Floor ' + esc(nextFloor.number) + ': ' + esc(nextFloor.label) + '</b> <span class="tag dim">rank ' + esc(nextFloor.rank) + '</span>' +
      '<small>Foes at level ' + esc(nextFloor.level) + ' · the boss is ' + esc(nextFloor.boss) + ' · pays ' + esc(share(nextFloor.share)) + '</small></p>';
    const gate = r.gate
      ? '<div class="dp-sys dp-card hl-gate" role="group" aria-label="The gate"><p class="src lab">' + WG.icon('alert') + ' System</p><p><b>A gate</b></p><p>' + esc(h.text.gate) + '</p>' +
        '<dl class="facts"><dt>Experience so far</dt><dd>+' + esc(WG.trimNumber(r.earned.xp || 0)) + '</dd><dt>Coin so far</dt><dd>+' + esc(WG.trimNumber(r.earned.coin || 0)) + '</dd>' +
        ((r.earned.items || []).length ? '<dt>Found so far</dt><dd><ul class="hl-items">' + items(r.earned.items) + '</ul></dd>' : '') + '</dl>' +
        '<div class="acts">' + button('Go on to floor ' + nextFloor.number, 'data-hl-go="go"', !can.go, why.go, true) + button('Leave the Halls', 'data-hl-go="leave"', !can.leave, why.leave, false) + '</div></div>'
      : '<p class="hint hl-held">' + esc(h.text.held) + '</p>';
    $('hallsRest').innerHTML = banner + '<p>' + esc(r.rest_text) + '</p>' + nextText + gate +
      '<div class="acts hl-acts">' + (r.gate ? '' : button('Go on to floor ' + nextFloor.number, 'data-hl-go="go"', !can.go, why.go, true)) +
      button('Rest an hour', 'data-hl-rest="1"', !can.rest, why.rest, false) + button('Rest until healed', 'data-hl-rest="healed"', !can.rest, why.rest, false) + '</div>' +
      (!can.rest && why.rest ? '<p class="reason">' + esc(cap1(stop(why.rest))) + '</p>' : '') +
      '<p class="hint">An hour in the rest area gives back a quarter of your hit points and mana.</p>';
  }

  function drawCard(c) {
    return '<div class="dp-sys dp-card" role="group" aria-label="' + esc(c.title) + '"><p class="src lab">' + WG.icon('alert') + ' System</p><p><b>' + esc(c.title) + '</b></p><p>' + esc(c.text) + '</p>' +
      ((c.data && c.data.fight) ? '<ul class="dp-foes"><li><b>' + esc(c.data.fight.label) + '</b> <span class="tag dim">rank ' + esc(c.data.fight.rank) + '</span> <span class="tag dim">level ' + esc(c.data.fight.level) + '</span>' +
        (c.data.fight.hp < 1 ? ' <span class="tag foe">wounded</span>' : '') + '</li></ul>' : '') +
      '<ul class="dp-choices">' + c.choices.map(ch => '<li class="dp-choice">' + button(ch.label, 'data-hl-choose="' + esc(ch.id) + '"', false, ch.hint, true) + (ch.hint ? '<small>' + esc(ch.hint) + '</small>' : '') + '</li>').join('') + '</ul></div>';
  }

  function drawResult(x) {
    if (!x || x.told) return '';
    return '<div class="dp-result" role="status"><p class="src lab">' + esc(x.title || 'Result') + '</p>' + (x.text ? '<p>' + esc(x.text) + '</p>' : '') +
      (x.lines || []).filter(Boolean).map(l => '<p class="hint">' + esc(l) + '</p>').join('') +
      '<div class="acts"><button type="button" class="btn" data-hl-read="1">Go on</button></div></div>';
  }

  function drawExplore(r) {
    const x = r.explore;
    $('hallsExplore').innerHTML = (r.card ? drawCard(r.card) : '') + drawResult(r.result) +
      (r.card ? '' : (x.text ? '<p>' + esc(x.text) + '</p>' : '') + '<p class="hint">' + esc(x.left) + (x.left === 1 ? ' search' : ' searches') + ' left from this rest area. A search takes about ' + esc(x.search) + '.</p>' +
        '<div class="acts">' + button('Explore', 'data-hl-go="explore"', !r.can.explore, r.why.explore, false) + '</div>' +
        (!r.can.explore && r.why.explore ? '<p class="reason">' + esc(cap1(stop(r.why.explore))) + '</p>' : ''));
  }

  WG.drawHalls = function () {
    const s = WG.state, h = s && s.halls;
    drawDoor(h);
    if (!h || !h.run || !s.character || !$('view-halls')) return;
    const r = h.run;
    WG.keepFocus($('view-halls'), () => { drawWhere(h, r); drawStatus(s, h, r); drawLoot(r); drawRest(h, r); drawExplore(r); $('hallsFloors').innerHTML = floorList(h, r.next); });
  };

  // --- going ------------------------------------------------------------------------------------------------------------------------------------------------------

  const LABEL = {start: 'Going in', go: 'Going on', rest: 'Resting', explore: 'Searching', choose: 'Searching', leave: 'Leaving'};

  WG.hallsGo = async function (what, extra) {
    const j = await WG.post('/api/player/halls', Object.assign({player: WG.PLAYER, what: what}, extra || {}));
    if (!j.ok) { msg(j.error, 'bad'); doorMsg(j.error, 'bad'); return j; }
    msg('', '');
    return WG.runTimed(null, null, LABEL[what] || 'Going');
  };

  async function click(e) {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.getAttribute('aria-disabled') === 'true') { const why = b.getAttribute('title'); if (why) { msg(why, 'bad'); doorMsg(why, 'bad'); } return; }
    b.setAttribute('aria-busy', 'true');
    try {
      if (b.dataset.hlStart) {
        const at = $('hlStartAt');
        return await WG.hallsGo('start', Object.assign({companions: companionsHere().map(m => m.id)}, at ? {floor: Number(at.value)} : {}));
      }
      if (b.dataset.hlGo) return await WG.hallsGo(b.dataset.hlGo);
      if (b.dataset.hlRest) return await WG.hallsGo('rest', {hours: b.dataset.hlRest});
      if (b.dataset.hlChoose) return await WG.hallsGo('choose', {to: b.dataset.hlChoose});
      if (b.dataset.hlRead) { await WG.post('/api/player/halls/told', {player: WG.PLAYER, what: 'result'}); await WG.refresh(); return; }
      if (b.dataset.hlLast) { await WG.post('/api/player/halls/told', {player: WG.PLAYER, what: 'last'}); await WG.refresh(); return; }
    } finally { b.removeAttribute('aria-busy'); }
  }

  $('view-halls').addEventListener('click', click);
  $('mainHallsWin').addEventListener('click', click);

  WG.screens.halls = {onState: function () { if (WG.drawHalls) WG.drawHalls(); }};
})();
