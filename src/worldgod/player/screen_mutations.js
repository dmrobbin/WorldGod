/* Mutations: a player's monster has this where a human has equipment. The body is a figure (the paper doll's way: a creature outline in the middle, a box for each body slot round it,
   a line from each box to its body point). A box holds the part grown in that slot, its tier and what it does; a click opens the slot's card on the right: the part, what it grows into,
   and the other parts that slot can take at this stage. Under the figure: what the parts add up to, the grafts (parts that opened a slot of their own) and any part with no slot.
   Everything comes from /api/player/mutations (monster_player.mutations_view). The Main screen's card (WG.screens.mutations.mainCard) is the same data in two lines.
   WG.bodyFigure draws the figure for both this window and the evolve screens (screen_depths.js), from slot rows of the same shape. A human character never sees this window. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let data = null;
  let sel = '';   // the slot whose card is open

  // ---- The figure's geometry: a 600-wide stage, a box 176 x 88 for each slot, the outline drawn behind ---------------------------------------------------------------------------
  // A box is [left, top, anchorX, anchorY]: the box's corner, and the point on the outline its line goes to. Boxes keep to the two columns (x 12 and x 412) so the outline has the middle.
  // Only the categories drawn here have an outline: a beast, a humanoid (the brood and the undead), an ooze and a dragon. Any other category, and any slot an outline has no box for
  // (a second head from a graft, a slot of another category), is placed without one: the other slots go in two columns round a plain frame, and a spare slot gets a row under the figure.
  const BW = 176, BH = 88, SW = 600, BASE_H = 400, ROW = 96, COLS = [12, 212, 412];
  const OUTLINES = {
    beast: {
      art: '<path d="M205 190 L120 140 L135 215 Z"/><ellipse cx="300" cy="225" rx="112" ry="78"/><path d="M228 205 C260 170 330 175 350 215 C320 245 260 250 228 205 Z"/>' +
        '<circle cx="392" cy="128" r="44"/><path d="M430 116 L478 132 L430 146 Z"/><path d="M282 300 L272 360 M318 300 L330 360 M258 362 L286 362 M318 362 L346 362" fill="none"/>' +
        '<circle class="bf-eye" cx="402" cy="118" r="4"/>',
      boxes: {tail: [12, 40, 150, 178], forelimbs: [12, 236, 262, 212], head: [412, 8, 410, 112], torso: [412, 188, 365, 230], hindlimbs: [412, 300, 326, 345], trait: [12, 312, 300, 222]},
      alias: {body: 'torso', arms: 'forelimbs', legs: 'hindlimbs'}
    },
    humanoid: {
      art: '<ellipse cx="300" cy="200" rx="108" ry="190" stroke-dasharray="5 4" fill="none" opacity=".5"/><circle cx="300" cy="64" r="34"/><path d="M262 108 H338 L346 250 H254 Z"/>' +
        '<path d="M254 112 L212 120 L204 232 L228 236 L246 150 Z"/><path d="M346 112 L388 120 L396 232 L372 236 L354 150 Z"/><circle cx="217" cy="248" r="14"/><circle cx="383" cy="248" r="14"/>' +
        '<path d="M262 252 H298 L294 360 H266 Z"/><path d="M302 252 H338 L334 360 H306 Z"/>',
      boxes: {head: [12, 8, 274, 60], arms: [12, 108, 226, 160], left_hand: [12, 208, 217, 248], legs: [12, 308, 282, 330], torso: [412, 8, 336, 140], right_hand: [412, 108, 383, 248],
        aura: [412, 208, 404, 200], trait: [412, 308, 300, 200]},
      alias: {body: 'torso'}
    },
    ooze: {
      art: '<ellipse cx="290" cy="232" rx="122" ry="104" stroke-dasharray="5 4" fill="none" opacity=".5"/>' +
        '<path d="M190 240 C186 170 238 138 290 138 C344 138 392 172 390 240 C388 292 346 322 290 324 C236 326 192 292 190 240 Z"/><circle cx="290" cy="232" r="32"/>' +
        '<path d="M214 296 C170 304 140 326 128 352 C168 354 206 344 236 322 Z"/><path d="M378 280 L408 300 L384 318 Z"/>',
      boxes: {membrane: [12, 20, 194, 200], pseudopod: [12, 150, 140, 346], trait: [12, 280, 250, 262], core: [412, 20, 306, 222], aura: [412, 150, 368, 152], limbs: [412, 280, 392, 300]},
      alias: {}
    },
    dragon: {
      art: '<path d="M246 176 L200 52 L262 96 L290 40 L320 100 L344 176 Z"/><ellipse cx="290" cy="220" rx="100" ry="54"/><path d="M350 190 C372 160 364 140 360 120" fill="none"/>' +
        '<circle cx="360" cy="92" r="30"/><path d="M384 86 L404 92 L384 102 Z"/><path d="M250 262 L244 330 M330 262 L338 330 M228 332 H260 M322 332 H354" fill="none"/>' +
        '<path d="M204 225 C194 270 200 310 230 332" fill="none"/><circle class="bf-eye" cx="368" cy="84" r="4"/>',
      boxes: {wings: [12, 20, 224, 100], trait: [12, 150, 262, 215], tail: [12, 280, 204, 290], head: [412, 8, 376, 90], body: [412, 140, 380, 210], claws: [412, 290, 332, 330]},
      alias: {torso: 'body'}
    }
  };
  const OUTLINE_OF = {beast: 'beast', monstrosity: 'humanoid', undead: 'humanoid', ooze: 'ooze', dragon: 'dragon'};
  const kindOf = key => key.replace(/_\d+$/, '');

  // Where each slot's box goes: {H (the stage's height), art (the outline), at: {slot: {x, y, ax, ay, side}}}. side: L, R (the line leaves that edge of the box) or B (the top of a spare row).
  function layout(category, slots) {
    const t = OUTLINES[OUTLINE_OF[category]] || null, at = {};
    if (!t) {
      const rows = Math.ceil(slots.length / 2), H = Math.max(300, 8 + rows * ROW - (ROW - BH) + 8);
      slots.forEach((s, i) => {
        const right = i % 2 === 1, y = 8 + Math.floor(i / 2) * ROW;
        at[s.slot] = {x: right ? COLS[2] : COLS[0], y: y, ax: right ? 374 : 226, ay: Math.min(H - 24, Math.max(24, y + BH / 2)), side: right ? 'R' : 'L'};
      });
      return {H: H, art: '<rect x="226" y="12" width="148" height="' + (H - 24) + '" rx="14" stroke-dasharray="4 3"/>', at: at};
    }
    const kinds = slots.map(s => s.kind), used = {}, spare = [];
    slots.forEach(s => {
      const alias = t.alias[s.kind];
      const k = t.boxes[s.kind] && !used[s.kind] ? s.kind : alias && t.boxes[alias] && !used[alias] && kinds.indexOf(alias) < 0 ? alias : null;
      if (k) { used[k] = true; const b = t.boxes[k]; at[s.slot] = {x: b[0], y: b[1], ax: b[2], ay: b[3], side: b[0] < 300 ? 'L' : 'R'}; } else spare.push(s);
    });
    let H = BASE_H;
    spare.forEach((s, i) => {
      const home = t.boxes[s.kind] || t.boxes[t.alias[s.kind] || ''] || [0, 0, 300, 220];
      at[s.slot] = {x: COLS[i % 3], y: BASE_H + 8 + Math.floor(i / 3) * ROW, ax: home[2], ay: home[3], side: 'B'};
      H = BASE_H + 8 + (Math.floor(i / 3) + 1) * ROW;
    });
    return {H: H, art: t.art, at: at};
  }

  const pct = v => v.toFixed(3) + '%';
  function leader(p) {
    const x1 = p.side === 'L' ? p.x + BW : p.side === 'R' ? p.x : p.x + BW / 2;
    const y1 = p.side === 'B' ? p.y : p.y + BH / 2;
    return 'M' + x1 + ' ' + y1 + ' L' + p.ax + ' ' + p.ay;
  }

  // The state of a slot box on an evolve screen, from the slot row of the plan (monster_player.body_view): what it holds now, and the pick that lands in it.
  // new: an open slot filled (green, "+ Part"); up: the part improved (blue, "Improved"); swap: the part taken out (red, "Replaced", struck through, the new one under it).
  function planState(s) {
    const pick = s.pick, held = s.part;
    if (!pick) return {cls: s.opened ? 'is-new' : '', flag: s.opened ? 'New slot' : '', name: held ? held.label : 'Empty', tier: held ? held.tier : 0, next: '', empty: !held, aria: s.label + ': ' + (held ? held.label : 'empty') + (s.opened ? ', a new slot' : '')};
    if (pick.kind === 'swap') return {cls: 'is-swap', flag: 'Replaced', name: held ? held.label : '', struck: true, tier: pick.tier, next: '\u2192 ' + pick.label, aria: s.label + ': ' + (held ? held.label : '') + ' is replaced by ' + pick.label};
    if (pick.kind === 'up') return {cls: 'is-up', flag: 'Improved', name: held ? held.label : '', tier: pick.tier, next: '\u2192 ' + pick.label, aria: s.label + ': ' + (held ? held.label : '') + ' improves to ' + pick.label};
    return {cls: 'is-new', flag: 'New', name: '+ ' + pick.label, tier: pick.tier, next: '', aria: s.label + ': grows ' + pick.label};
  }

  function boxHtml(s, p, H, o) {
    const style = 'left:' + pct(p.x / SW * 100) + ';top:' + pct(p.y / H * 100) + ';width:' + pct(BW / SW * 100) + ';height:' + pct(BH / H * 100);
    if (o.plan) {
      const st = planState(s);
      return '<div class="eq-slot pd-box bf-box bf-plan-box ' + st.cls + (st.empty ? ' eq-empty' : '') + '" style="' + style + '" role="group" aria-label="' + esc(st.aria) + '" title="' + esc(st.aria) + '">' +
        '<span class="eq-top"><span class="lab">' + esc(s.label) + '</span>' + (st.flag ? '<span class="bf-flag">' + esc(st.flag) + '</span>' : '') + (st.tier ? '<span class="bf-tier">T' + esc(st.tier) + '</span>' : '') + '</span>' +
        '<b' + (st.struck ? ' class="bf-struck"' : '') + '>' + esc(st.name || '') + '</b>' + (st.next ? '<small class="bf-next">' + esc(st.next) + '</small>' : '') + '</div>';
    }
    const part = s.part, on = s.slot === o.sel;
    return '<button type="button" class="eq-slot pd-box bf-box' + (part ? '' : ' eq-empty') + '" style="' + style + '" data-bf-slot="' + esc(s.slot) + '" data-fkey="bf-' + esc(s.slot) +
      '" aria-pressed="' + (on ? 'true' : 'false') + '" aria-label="' + esc(s.label + ': ' + (part ? part.label + ', tier ' + part.tier + (part.text ? ', ' + part.text : '') : 'empty')) +
      '" title="' + esc(s.label + ': ' + (part ? part.label + (part.text ? ', ' + part.text : '') : 'empty')) + '">' +
      '<span class="eq-top"><span class="lab">' + esc(s.label) + '</span>' + (part ? '<span class="bf-tier">T' + esc(part.tier) + '</span>' : '') + '</span>' +
      (part ? '<b>' + esc(part.label) + '</b>' + (part.text ? '<small class="bf-fx" title="' + esc(part.text) + '">' + esc(part.text) + '</small>' : '') : '<small>Empty</small>') + '</button>';
  }

  // The figure: {category, slots: [slot rows], plan: true on an evolve screen, sel: the slot picked, label: what a screen reader calls it}. Returns the stage's html.
  WG.bodyFigure = function (o) {
    const slots = (o.slots || []).map(s => ({...s, kind: s.kind || kindOf(s.slot)}));
    const lay = layout(o.category || '', slots);
    const lines = slots.map(s => {
      const p = lay.at[s.slot];
      const on = o.plan ? (s.pick ? 'is-' + s.pick.kind : '') : s.slot === o.sel ? 'is-sel' : '';
      return '<path class="pd-lead bf-lead ' + on + '" d="' + leader(p) + '"/><circle class="pd-dot bf-dot ' + on + '" cx="' + p.ax + '" cy="' + p.ay + '" r="3.5"/>';
    }).join('');
    return '<div class="pd-stage bf-stage" style="aspect-ratio: ' + SW + ' / ' + lay.H + '" role="group" aria-label="' + esc(o.label || 'Your body') + '">' +
      '<svg class="pd-art bf-art" viewBox="0 0 ' + SW + ' ' + lay.H + '" aria-hidden="true" focusable="false"><g class="bf-fig" stroke-linejoin="round">' + lay.art + '</g>' + lines + '</svg>' +
      slots.map(s => boxHtml(s, lay.at[s.slot], lay.H, o)).join('') + '</div>';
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
      '<div class="window-body bf-wrap"><div class="bf-main">' + WG.bodyFigure({category: d.category, slots: d.slots, sel: sel, label: 'Your body: ' + (d.category_label || d.stage_label)}) +
      '<div class="bf-totals"><span class="lab">From your parts</span>' + (d.totals && d.totals.length ? d.totals.map(t => '<span class="bf-chip">' + esc(t) + '</span>').join('') : '<span class="muted">No parts grown yet.</span>') + '</div>' +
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
