/* Mutations: a player's monster has this where a human has equipment. The body's slots, each with the part grown in it and what that part does; the grafts (parts that opened
   a slot of their own); how many parts are grown and how high a tier the stage allows. Everything comes from /api/player/mutations (monster_player.mutations_view). The Main
   screen's card (WG.screens.mutations.mainCard) is the same data in two lines. A human character never sees this window. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let data = null;

  function partHtml(p) {
    return '<span class="mu-part"><b>' + esc(p.label) + '</b>' + (p.exclusive ? ' ' + WG.tag('Only this stage', 'goal') : '') +
      ' <small class="muted">tier ' + esc(p.tier) + '</small></span>' + (p.text ? '<small class="mu-text">' + esc(p.text) + '</small>' : '');
  }
  function slotHtml(s) {
    return '<li class="mu-slot' + (s.empty ? ' is-empty' : '') + '"><span class="lab">' + esc(s.label) + '</span>' +
      (s.empty ? '<span class="mu-none">Nothing grown here yet</span>' : partHtml(s.part)) + '</li>';
  }
  function graftHtml(g) {
    return '<li class="mu-slot is-graft"><span class="lab">' + esc(g.label) + '</span>' + partHtml(g.part) + '</li>';
  }

  function draw() {
    const box = $('mutations');
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    const d = data;
    const total = d.slots.length;
    box.innerHTML =
      '<div class="window-body"><p><strong>' + esc(d.name) + '</strong>, ' + esc(d.stage_label) + ': ' + esc(d.grown) + ' ' + (d.grown === 1 ? 'part' : 'parts') + ' grown, ' + esc(d.open) + ' of ' + esc(total) + ' body slots open.</p>' +
      '<p class="hint">' + (d.note ? esc(d.note) + ' ' : '') + 'Each evolution grows ' + esc(d.per_evolution) + ' parts, and this stage can grow parts up to tier ' + esc(d.tier_cap) + '.</p></div>' +
      '<div class="window-body"><h3 class="cmd-group-t">Body</h3><ul class="mu-grid" aria-label="Body slots">' + d.slots.map(slotHtml).join('') + '</ul></div>' +
      ((d.strays || []).length ? '<div class="window-body"><h3 class="cmd-group-t">Parts with no slot</h3><p class="hint">Your body changed when you took another path, and these parts have no slot in it now. They still work in a fight.</p><ul class="mu-grid" aria-label="Parts with no slot">' +
        d.strays.map(x => '<li class="mu-slot is-empty"><span class="lab">Was ' + esc(x.slot) + '</span><span class="mu-part"><b>' + esc(x.part) + '</b></span></li>').join('') + '</ul></div>' : '') +
      (d.grafts.length ? '<div class="window-body"><h3 class="cmd-group-t">Grafts</h3><p class="hint">A graft takes no body slot. It opens one of its own.</p><ul class="mu-grid" aria-label="Grafts">' + d.grafts.map(graftHtml).join('') + '</ul></div>' : '');
  }

  async function load() {
    if (!WG.isMonster()) return;
    const mine = ++seq;
    let j;
    try { j = await WG.get('/api/player/mutations?player=' + WG.PLAYER); } catch (error) { j = {error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (j.error) { $('mutations').innerHTML = '<div class="window-body">' + WG.empty('Your mutations could not be read', j.error) + '</div>'; return; }
    data = j;
    WG.keepFocus($('mutations'), draw);
    if (WG.drawMainEquip) WG.drawMainEquip();
    if (WG.drawDepths) WG.drawDepths();
  }

  // The card on the Main screen where a human's gear is: what is grown, and the way into the window.
  function mainCard() {
    if (!data) return '<p class="hint">Reading your body...</p>';
    const grown = data.slots.filter(s => !s.empty).map(s => s.part.label).concat(data.grafts.map(g => g.part.label));
    return '<p class="hint">' + esc(data.grown) + ' ' + (data.grown === 1 ? 'part' : 'parts') + ' grown, ' + esc(data.open) + ' of ' + esc(data.slots.length) + ' body slots open.' +
      (grown.length ? ' ' + esc(grown.join(', ')) + '.' : ' Parts grow when you evolve.') + '</p>' +
      '<div class="acts"><button type="button" class="btn" data-fkey="me-open" data-mutations-open="">Open Mutations</button></div>';
  }

  WG.windowHooks['win-mutations'] = {open: function () { data = null; draw(); return load(); }};
  WG.screens.mutations = {
    mainCard: mainCard,
    onState: function (state) {
      if (!state || !state.character || state.character.kind !== 'monster') { data = null; return; }
      return load();   // small, and a part may have grown: the window and the Main card read again with each state
    },
  };
  $('view-home').addEventListener('click', e => {
    const b = e.target.closest('[data-mutations-open]');
    if (b) WG.open('win-mutations', b);
  });
})();
