/* Mutations: a player's monster has this where a human has equipment. The body is a frame (no creature drawing: every line of a body type would share one): a column of slot boxes on each
   side of a plate. A box holds the slot, the part grown in it with its tier, and what it does; the slots run in body order (head, body, organs, limbs, tail, aura, temperament), the first half
   in the left column and the rest in the right. The plate between the columns says what the body is (its type, the stage's rank, the creature) and what the parts add up to. A click on a box opens
   the slot's card on the right: the part, what it grows into, and the other parts that slot can take at this stage. Under the frame: the grafts (parts that opened a slot of their own) and any
   part with no slot. Everything comes from /api/player/mutations (monster_player.mutations_view). The Main screen's card (WG.screens.mutations.mainCard) is the same data in two lines.
   WG.bodyFigure draws the frame for both this window and the evolve screens (screen_depths.js), from slot rows of the same shape. A human character never sees this window. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let data = null;
  let sel = '';   // the slot whose card is open

  const kindOf = key => key.replace(/_\d+$/, '');
  // Body order, top to bottom: what a slot is decides where it stands, so a second head (from a graft) sits with the head and an organ with the body. A kind that is not listed goes before the aura.
  const BODY_ORDER = ['head', 'eyes', 'core', 'membrane', 'torso', 'body', 'organ', 'wings', 'arms', 'forelimbs', 'left_hand', 'right_hand', 'claws', 'pseudopod', 'tendrils', 'limbs', 'legs', 'hindlimbs', 'tail', 'aura', 'trait'];
  const AFTER = BODY_ORDER.indexOf('aura') - 0.5;
  const rankOf = kind => { const i = BODY_ORDER.indexOf(kind); return i < 0 ? AFTER : i; };
  const inBodyOrder = slots => slots.map((s, i) => ({s: s, i: i, r: rankOf(s.kind)})).sort((a, b) => a.r - b.r || a.i - b.i).map(x => x.s);

  // The state of a slot box on an evolve screen, from the slot row of the plan (monster_player.body_view): what it holds now, and the pick that lands in it.
  // new: an open slot filled (green, "New"); up: the part improved (blue, "Improved"); swap: the part taken out (red, "Replaced", the lost part struck out under the new one).
  function planState(s) {
    const pick = s.pick, held = s.part;
    if (!pick) return {cls: s.opened ? 'is-new' : '', flag: s.opened ? 'New slot' : '', name: held ? held.label : '', tier: held ? held.tier : 0, text: held ? held.text : '', empty: !held, aria: s.label + ': ' + (held ? held.label : 'empty') + (s.opened ? ', a new slot' : '')};
    if (pick.kind === 'swap') return {cls: 'is-swap', flag: 'Replaced', name: pick.label, tier: pick.tier, text: pick.text, lost: held ? held.label : '', aria: s.label + ': ' + (held ? held.label : '') + ' is replaced by ' + pick.label};
    if (pick.kind === 'up') return {cls: 'is-up', flag: 'Improved', name: pick.label, tier: pick.tier, text: pick.text, was: held ? held.label : '', aria: s.label + ': ' + (held ? held.label : '') + ' improves to ' + pick.label};
    return {cls: 'is-new', flag: 'New', name: pick.label, tier: pick.tier, text: pick.text, aria: s.label + ': grows ' + pick.label};
  }

  function boxHtml(s, o) {
    if (o.plan) {
      const st = planState(s);
      return '<div class="eq-slot bf-box bf-plan-box ' + st.cls + (st.empty ? ' eq-empty' : '') + '" role="group" aria-label="' + esc(st.aria) + '" title="' + esc(st.aria) + '">' +
        '<span class="eq-top"><span class="lab">' + esc(s.label) + '</span>' + (st.flag ? '<span class="bf-flag">' + esc(st.flag) + '</span>' : '') + '</span>' +
        (st.empty ? '<small class="bf-empty">Empty</small>' :
          '<span class="bf-pn"><b>' + esc(st.name) + '</b>' + (st.tier ? '<span class="bf-tier">T' + esc(st.tier) + '</span>' : '') + '</span>' +
          (st.lost ? '<small class="bf-old">' + esc(st.lost) + '</small>' : '') + (st.was ? '<small class="bf-was">was ' + esc(st.was) + '</small>' : '') +
          (st.text ? '<small class="bf-fx">' + esc(st.text) + '</small>' : '')) + '</div>';
    }
    const part = s.part, on = s.slot === o.sel;
    return '<button type="button" class="eq-slot bf-box' + (part ? '' : ' eq-empty') + '" data-bf-slot="' + esc(s.slot) + '" data-fkey="bf-' + esc(s.slot) +
      '" aria-pressed="' + (on ? 'true' : 'false') + '" aria-label="' + esc(s.label + ': ' + (part ? part.label + ', tier ' + part.tier + (part.text ? ', ' + part.text : '') : 'empty')) +
      '" title="' + esc(s.label + ': ' + (part ? part.label + (part.text ? ', ' + part.text : '') : 'empty')) + '">' +
      '<span class="eq-top"><span class="lab">' + esc(s.label) + '</span></span>' +
      (part ? '<span class="bf-pn"><b>' + esc(part.label) + '</b><span class="bf-tier">T' + esc(part.tier) + '</span></span>' + (part.text ? '<small class="bf-fx">' + esc(part.text) + '</small>' : '') : '<small class="bf-empty">Empty</small>') + '</button>';
  }

  // The plate between the columns: the body type, the stage's rank, the creature and what its parts add up to.
  function plateHtml(o) {
    const totals = o.totals || [];
    return '<div class="bf-plate">' + (o.kindLabel ? '<span class="bf-kind">' + esc(o.kindLabel) + '</span>' : '') + (o.rank ? '<span class="bf-rank" aria-label="Rank ' + esc(o.rank) + '">' + esc(o.rank) + '</span>' : '') +
      (o.name ? '<span class="bf-name">' + esc(o.name) + '</span>' : '') +
      '<span class="lab bf-from">From your parts</span>' + (totals.length ? '<span class="bf-chips">' + totals.map(t => '<span class="bf-chip">' + esc(t) + '</span>').join('') + '</span>' : '<span class="muted">Nothing yet</span>') + '</div>';
  }

  // The frame: {category, kindLabel, rank, name, totals, slots: [slot rows], plan: true on an evolve screen, sel: the slot picked, label: what a screen reader calls it}. Returns the frame's html.
  // The first half of the slots (in body order) is the left column and the rest the right, so the keyboard goes down the left column and then the right.
  WG.bodyFigure = function (o) {
    const slots = inBodyOrder((o.slots || []).map(s => ({...s, kind: s.kind || kindOf(s.slot)})));
    const half = Math.ceil(slots.length / 2);
    const col = (side, list) => '<div class="bf-col ' + side + '">' + list.map(s => boxHtml(s, o)).join('') + '</div>';
    return '<div class="bf-fwrap"><div class="bf-frame" role="group" aria-label="' + esc(o.label || 'Your body') + '">' + col('is-l', slots.slice(0, half)) + plateHtml(o) + col('is-r', slots.slice(half)) + '</div></div>';
  };

  // ---- The window ------------------------------------------------------------------------------------------------------------------------------------------------------------
  function partHtml(p) {
    return '<span class="mu-part"><b>' + esc(p.label) + '</b>' + (p.exclusive ? ' ' + WG.tag('Only this stage', 'goal') : '') +
      ' <small class="muted">tier ' + esc(p.tier) + '</small></span>' + (p.text ? '<small class="mu-text">' + esc(p.text) + '</small>' : '');
  }
  function graftHtml(g) {
    return '<li class="mu-slot is-graft"><span class="lab">' + esc(g.label) + '</span>' + partHtml(g.part) + '</li>';
  }
  function partRow(o, note, ink) {
    return '<li class="bf-row"><span class="bf-row-t"><b>' + esc(o.label) + '</b> <span class="bf-tier">T' + esc(o.tier) + '</span>' + (o.exclusive ? ' ' + WG.tag('Only this stage', 'goal') : '') +
      (o.text ? '<small>' + esc(o.text) + '</small>' : '') + '</span><span class="bf-note ' + (ink || '') + '">' + esc(note) + '</span></li>';
  }

  function cardHtml(s) {
    const part = s.part;
    const others = s.options || [], grows = s.grows || [];
    return '<section class="bf-card" aria-label="Slot details: ' + esc(s.label) + '"><h3 class="bf-card-h"><span class="lab">// ' + esc(s.label) + '</span></h3><div class="bf-card-b">' +
      (part ? '<div class="bf-now"><div class="bf-now-t"><b>' + esc(part.label) + '</b> <span class="bf-tier">T' + esc(part.tier) + '</span>' + (part.exclusive ? ' ' + WG.tag('Only this stage', 'goal') : '') + '</div>' +
          (part.text ? '<p>' + esc(part.text) + '</p>' : '') + '</div>'
        : '<p class="muted">Nothing grown here. A part can grow in this slot at your next evolution.</p>') +
      (grows.length ? '<h4 class="cmd-group-t">Grows into</h4><ul class="bf-rows">' + grows.map(o => partRow(o, 'Improves ' + (part ? part.label : ''), 'is-up')).join('') + '</ul>' : '') +
      '<h4 class="cmd-group-t">' + (part ? 'Other parts this slot can grow' : 'Parts this slot can grow') + '</h4>' +
      (others.length ? '<ul class="bf-rows">' + others.map(o => partRow(o, o.graft ? 'Opens ' + (o.opens || 'a slot').toLowerCase() : part ? 'Would replace ' + part.label : 'Fills this slot', o.graft ? 'is-up' : part ? 'is-swap' : 'is-new')).join('') + '</ul>'
        : '<p class="muted">No other part fits here at this stage.</p>') +
      '<p class="hint">Parts change only when you evolve. You choose each one then.</p></div></section>';
  }

  function draw() {
    const box = $('mutations');
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    const d = data;
    const total = d.slots.length;
    if (!d.slots.some(s => s.slot === sel)) sel = (d.slots.find(s => !s.empty) || d.slots[0] || {}).slot || '';
    const cur = d.slots.find(s => s.slot === sel);
    box.innerHTML =
      '<div class="window-body bf-head"><p><strong>' + esc(d.name) + '</strong>, ' + esc(d.stage_label) + ': ' + esc(d.grown) + ' ' + (d.grown === 1 ? 'part' : 'parts') + ' grown, ' + esc(d.open) + ' of ' + esc(total) + ' body slots open.</p>' +
      '<p class="hint">' + (d.note ? esc(d.note) + ' ' : '') + 'Each evolution grows ' + esc(d.per_evolution) + ' parts, and this stage can grow parts up to tier ' + esc(d.tier_cap) + '.</p></div>' +
      '<div class="window-body bf-wrap"><div class="bf-main">' + WG.bodyFigure({category: d.category, kindLabel: d.category_label, rank: d.rating, name: d.stage_label, totals: d.totals, slots: d.slots, sel: sel, label: 'Your body: ' + (d.category_label || d.stage_label)}) +
      '<div class="bf-grafts"><span class="lab">Grafts</span>' + (d.grafts.length ? '<ul class="mu-grid" aria-label="Grafts">' + d.grafts.map(graftHtml).join('') + '</ul>' :
        '<span class="muted">None yet. A graft such as Twin head opens a slot of its own beside the body.</span>') + '</div>' +
      ((d.strays || []).length ? '<div class="bf-grafts"><span class="lab">Parts with no slot</span><p class="hint">Your body changed when you took another path, and these parts have no slot in it now. They still work in a fight.</p><ul class="mu-grid" aria-label="Parts with no slot">' +
        d.strays.map(x => '<li class="mu-slot is-empty"><span class="lab">Was ' + esc(x.slot) + '</span><span class="mu-part"><b>' + esc(x.part) + '</b></span></li>').join('') + '</ul></div>' : '') +
      '</div>' + (cur ? cardHtml(cur) : '') + '</div>';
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

  WG.windowHooks['win-mutations'] = {open: function () { data = null; sel = ''; draw(); return load(); }};
  WG.screens.mutations = {
    mainCard: mainCard,
    onState: function (state) {
      if (!state || !state.character || state.character.kind !== 'monster') { data = null; return; }
      return load();   // small, and a part may have grown: the window and the Main card read again with each state
    },
  };
  $('mutations').addEventListener('click', e => {
    const b = e.target.closest('[data-bf-slot]');
    if (!b || !data) return;
    sel = b.dataset.bfSlot;
    WG.keepFocus($('mutations'), draw);
  });
  $('view-home').addEventListener('click', e => {
    const b = e.target.closest('[data-mutations-open]');
    if (b) WG.open('win-mutations', b);
  });
})();
