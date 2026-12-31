/* Equipment: what the character wears in each of the slots, what is stowed, and what a smith or an enchanter is holding. Choosing a stowed
   piece, or a slot, opens a compare card: what is worn now, what the piece would be, and the change it makes. Equip and Take off go through
   /api/player/interact; a refusal comes back as the engine's words. When the engine says gear cannot change here, the page says why and the
   actions wait. Everything comes from /api/player/equipment; the page works out nothing about the numbers itself. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let data = null;      // the last good answer
  let failure = null;   // the last failure's text
  let chosen = null;    // {kind: 'piece', id} or {kind: 'slot', slot}, or null
  let seq = 0;          // a slow answer for an old read is dropped

  // One line of what a piece adds (playerview.equipment's bonus).
  function bonusText(b) {
    if (!b) return '';
    const amt = Math.round(b.amount * 10) / 10;
    if (b.type === 'attack') return 'ATK ' + amt;
    if (b.type === 'armour') return 'ARM ' + amt;
    if (b.type === 'stat') return esc(b.stat || 'STAT') + ' +' + amt;
    return 'FOCUS +' + amt;
  }
  const nameOf = p => esc(p.name) + (p.enhancement ? ' +' + esc(p.enhancement) : '');
  const noteOf = p => [WG.pretty(p.material), 'grade ' + p.grade].join(' · ');
  // What kind of piece it is, for the compare card and the stowed list: its family ("Medium martial weapons"), the weight of armour, and two hands where it takes both.
  const kindOf = p => [p.family_label || (p.weight_label ? p.weight_label + ' armour' : ''), p.hands >= 2 ? 'Two-handed' : ''].filter(Boolean).join(' · ');
  // A blessed weapon also carries its goddess's edict, her charge to the bearer (equipment.py _relic_lines).
  const edictOf = p => p.relic && p.relic.edict ? '<small class="trait edict"><span class="lab">' + esc(String(p.relic.goddess || '').split(',')[0]) + '</span> ' + esc(p.relic.edict) + '</small>' : '';
  const madeOf = p => p.made_by ? '<small class="trait"><span class="lab">Made by</span> ' + esc(p.made_by) + '</small>' : '';
  const traitOf = p => (p.trait ? '<small class="trait"><span class="lab">Trait</span> ' + esc(p.trait) + '</small>' : '') + madeOf(p) + edictOf(p);

  // The Now / New / Change table of the mockup. The engine's rows come primary stat first; a unit of % means percentage points, so the
  // change reads in points. Green is a rise that is better, red a fall that is worse; the words sit in hidden text for screen readers.
  function changesTable(caption, rows) {
    if (!rows || !rows.length) return '';
    const val = (v, pct) => v == null ? '-' : (Math.round(v * 10) / 10) + (pct ? '%' : '');
    return '<table class="cmp"><caption class="vh">' + esc(caption) + '</caption>' +
      '<thead><tr><th scope="col">Stat</th><th scope="col" class="n">Now</th><th scope="col" class="n">New</th><th scope="col">Change</th></tr></thead><tbody>' +
      rows.map(r => {
        const pct = r.unit === '%';
        const d = Math.round((r.delta || 0) * 10) / 10;
        const cls = d === 0 ? 'same' : r.better ? 'up' : 'down';
        const word = d === 0 ? 'no change' : (d > 0 ? 'higher' : 'lower') + (r.better ? ', better' : ', worse');
        const shown = d === 0 ? '0' : (d > 0 ? '+' : '-') + Math.abs(d) + (pct ? ' pts' : '');
        return '<tr><th scope="row">' + esc(r.label) + '</th><td class="n">' + val(r.now, pct) + '</td><td class="n">' + val(r.new, pct) +
          '</td><td><span class="delta ' + cls + '">' + esc(shown) + '<span class="vh"> ' + esc(word) + '</span></span></td></tr>';
      }).join('') + '</tbody></table>';
  }

  function errorHtml() {
    return WG.empty('The equipment could not be read', failure || 'Try again in a moment.') +
      '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
  }
  // A button the engine may refuse: when it cannot be taken, it says why, and the reason is linked to it. Still a button to tab to.
  function act(label, cls, attrs, enabled, reason, key) {
    const id = 'why-' + key;
    if (enabled) return '<button type="button" class="' + cls + '" ' + attrs + ' data-fkey="' + key + '">' + label + '</button>';
    return '<button type="button" class="' + cls + '" ' + attrs + ' data-fkey="' + key + '" aria-disabled="true" aria-describedby="' + id + '">' + label + '</button>' +
      '<small class="reason" id="' + id + '">' + esc(reason) + '</small>';
  }

  // A ring or a bracelet fits more than one slot (the engine's `fits`): the player says which it goes in. A piece with one slot needs no choice.
  const fitsOf = p => (p && p.fits && p.fits.length ? p.fits : p ? [p.slot] : []);
  const wornIn = slot => { const s = data && data.slots.find(x => x.slot === slot); return s ? s.worn : null; };
  const stowedOf = c => (c && c.kind === 'piece' && data) ? data.stowed.find(x => x.id === c.id) : null;
  // The slot a chosen piece would go in: the one the player picked, else the one free slot it fits, else (both full) none yet.
  function targetOf(c) {
    const p = stowedOf(c);
    if (!p) return null;
    const fits = fitsOf(p);
    if (fits.length < 2) return p.slot;
    if (c.target && fits.includes(c.target)) return c.target;
    return fits.find(f => !wornIn(f)) || null;
  }
  function slotOf(c) {
    if (!c || !data) return null;
    if (c.kind === 'slot') return c.slot;
    const p = stowedOf(c);
    return p ? (targetOf(c) || p.slot) : null;
  }
  // The slot box that shows as chosen: none while the player still has to say which of two full slots the piece replaces.
  const pressedSlot = c => (c && c.kind === 'piece' && stowedOf(c) && !targetOf(c)) ? null : slotOf(c);

  // ---- The paper doll: a figure in the middle, the body slots round it with a leader line to each body point, the accessories in a
  // column on the right. Every position lives in BOX, in one place. The stage is a 740 x 600 space; the figure is drawn 160 x 360 at
  // (FIG_X, FIG_Y), scaled FIG_S. The boxes are placed in percent of the stage, so the boxes and the lines scale together.
  const ORDER = ['head', 'neck', 'cape', 'torso', 'arms', 'waist', 'legs', 'boots', 'right_hand', 'left_hand', 'amulet', 'earring', 'accessory_1', 'accessory_2'];
  const BODY = ORDER.slice(0, 10), ACCESSORY = ORDER.slice(10);
  // The page's own words. right_hand is the figure's right hand, on the viewer's left; left_hand is on the viewer's right.
  const LABEL = {head: 'Head', neck: 'Neck', cape: 'Cape', torso: 'Torso', arms: 'Arms', waist: 'Waist', legs: 'Legs', boots: 'Boots',
    right_hand: 'Weapon hand', left_hand: 'Off hand', amulet: 'Amulet', earring: 'Earring', accessory_1: 'Accessory 1', accessory_2: 'Accessory 2'};
  const LW = 740, LH = 600, BW = 140, BH = 72, BWA = 140;
  const FIG_X = 188, FIG_Y = 64, FIG_S = 1.4;
  const MINI = [180, 56, 240, 520];   // the phone window's figure: the part of the stage it shows
  // side: T above the head, L and R the body columns, A the accessory column (no leader line: an accessory has no body point).
  // left, top: the box corner; anchor: the body point on the figure, in figure units. The right column sits well clear of the hands,
  // and Neck and Torso have a clear row each, so their lines do not run into one another.
  const BOX = {
    head:        {side: 'T', left: 230, top: 8,   anchor: [80, 24]},
    cape:        {side: 'L', left: 0,   top: 140, anchor: [44, 80]},
    arms:        {side: 'L', left: 0,   top: 220, anchor: [22, 150]},
    right_hand:  {side: 'L', left: 0,   top: 300, anchor: [22, 200]},
    boots:       {side: 'L', left: 0,   top: 520, anchor: [66, 340]},
    neck:        {side: 'R', left: 450, top: 112, anchor: [88, 58]},
    torso:       {side: 'R', left: 450, top: 200, anchor: [104, 120]},
    left_hand:   {side: 'R', left: 450, top: 300, anchor: [138, 200]},
    waist:       {side: 'R', left: 450, top: 384, anchor: [100, 212]},
    legs:        {side: 'R', left: 450, top: 464, anchor: [92, 280]},
    amulet:      {side: 'A', left: 600, top: 112},
    earring:     {side: 'A', left: 600, top: 196},
    accessory_1: {side: 'A', left: 600, top: 280},
    accessory_2: {side: 'A', left: 600, top: 364}
  };
  const boxW = k => BOX[k].side === 'A' ? BWA : BW;
  const at = a => [FIG_X + a[0] * FIG_S, FIG_Y + a[1] * FIG_S];
  // A leader line runs from the box edge nearest the figure to the body point.
  function leadFrom(k) {
    const b = BOX[k], p = at(b.anchor);
    const x1 = b.side === 'L' ? b.left + boxW(k) : b.side === 'R' ? b.left : b.left + boxW(k) / 2;
    const y1 = b.side === 'T' ? b.top + BH : b.top + BH / 2;
    return 'M' + x1 + ' ' + y1 + ' L' + p[0].toFixed(1) + ' ' + p[1].toFixed(1);
  }
  function figure() {
    return '<g class="pd-fig" fill="none" stroke="currentColor" stroke-width="1.1" stroke-linejoin="miter" transform="translate(' + FIG_X + ' ' + FIG_Y + ') scale(' + FIG_S + ')">' +
      '<path d="M42 70 H118 L128 200 H32 Z" stroke-dasharray="4 3" opacity=".55"/>' +
      '<path d="M80 6 L100 16 L102 42 L80 52 L58 42 L60 16 Z"/>' +
      '<path d="M73 52 H87 V66 H73 Z"/>' +
      '<path d="M50 66 H110 L118 82 L116 196 L104 206 H56 L44 196 L42 82 Z"/>' +
      '<path d="M42 82 L26 86 L16 184 L26 190 L36 190 L46 98 Z"/>' +
      '<path d="M118 82 L134 86 L144 184 L134 190 L124 190 L114 98 Z"/>' +
      '<path d="M14 190 H30 V212 H14 Z"/>' +
      '<path d="M130 190 H146 V212 H130 Z"/>' +
      '<path d="M56 206 H104 V216 H56 Z"/>' +
      '<path d="M56 216 H79 L77 330 H58 Z"/>' +
      '<path d="M81 216 H104 L102 330 H83 Z"/>' +
      '<path d="M58 330 H77 L80 352 H52 Z"/>' +
      '<path d="M83 330 H102 L108 352 H80 Z"/>' +
      '</g>';
  }
  // The stage's art: the leader lines, the dots and the figure. Decoration only (aria-hidden); the boxes carry the words.
  function stageArt() {
    const leads = BODY.map(k => {
      const p = at(BOX[k].anchor);
      return '<path class="pd-lead" d="' + leadFrom(k) + '"/><circle class="pd-dot" cx="' + p[0].toFixed(1) + '" cy="' + p[1].toFixed(1) + '" r="2.5"/>';
    }).join('');
    return '<svg class="pd-art pd-art-d" viewBox="0 0 ' + LW + ' ' + LH + '" aria-hidden="true" focusable="false">' + leads + figure() + '</svg>' + miniArt('pd-art-m');
  }
  // The small figure on the Main screen: the same figure, cropped to its own box; the markers sit over it.
  function miniArt(cls) {
    return '<svg class="pd-art' + (cls ? ' ' + cls : '') + '" viewBox="' + MINI.join(' ') + '" aria-hidden="true" focusable="false">' + figure() + '</svg>';
  }
  const pct = v => v.toFixed(3) + '%';
  // Where a box goes on the stage: left, top, width and height in percent of the stage.
  function boxStyle(k) {
    const b = BOX[k];
    return 'left:' + pct(b.left / LW * 100) + ';top:' + pct(b.top / LH * 100) + ';width:' + pct(boxW(k) / LW * 100) + ';height:' + pct(BH / LH * 100);
  }
  const labelOf = s => LABEL[s.slot] || s.label;
  const plainName = p => p.name + (p.enhancement ? ' +' + p.enhancement : '');
  // What a screen reader says for a slot: "Head: Iron helm, grade C", or "Arms: empty, wanted by your class".
  function ariaSlot(s) {
    const w = s.worn;
    return labelOf(s) + ': ' + (w ? plainName(w) + ', grade ' + w.grade : 'empty' + (s.wanted ? ', wanted by your class' : ''));
  }
  const pieceName = p => nameOf(p);

  // A slot box: the name of what is worn, or Empty. Wanted shows only on an empty slot the class wants (the engine's flag).
  function slotButton(s) {
    const w = s.worn;
    const wanted = !w && s.wanted;
    return '<button type="button" class="eq-slot pd-box' + (w ? '' : ' eq-empty') + (wanted ? ' wanted' : '') + '" style="' + boxStyle(s.slot) +
      '" data-slot-key="' + esc(s.slot) + '" data-fkey="es-' + esc(s.slot) + '" aria-pressed="' + (pressedSlot(chosen) === s.slot ? 'true' : 'false') +
      '" aria-label="' + esc(ariaSlot(s)) + '">' +
      '<span class="eq-top"><span class="lab">' + esc(labelOf(s)) + '</span>' + (wanted ? WG.tag('Wanted') : '') + '</span>' +
      (w ? '<b>' + pieceName(w) + '</b>' : '<small>Empty</small>') + '</button>';
  }

  // ---- What the Main screen's card needs. The worn pieces come from the state (always current); which empty slots the class wants
  // comes from the equipment answer, once it has been read (wantedKnown is false until then).
  function slotsView() {
    const worn = {}, wanted = {};
    ((WG.state && WG.state.equipment) || []).forEach(p => { worn[p.slot] = p; });
    if (data) data.slots.forEach(s => { wanted[s.slot] = !!s.wanted; });
    return ORDER.map(k => ({slot: k, label: LABEL[k], worn: worn[k] || null, wanted: !!wanted[k]}));
  }
  function chipButton(s) {
    const w = s.worn;
    return '<button type="button" class="pd-chip' + (w ? '' : ' eq-empty') + '" data-equip-open="' + esc(s.slot) + '" data-fkey="ch-' + esc(s.slot) + '" aria-label="' + esc(ariaSlot(s)) + '">' +
      '<span class="lab">' + esc(labelOf(s)) + '</span>' + (w ? '<b>' + pieceName(w) + '</b>' : '<small>Empty</small>') + '</button>';
  }
  // {worn, total, wantedEmpty (labels, or null when not known yet), chips (html)}. The Main card has no figure: one named chip for EVERY
  // slot (body and accessories), worn or empty. The figure is the Equipment window's.
  function mainCard() {
    const slots = slotsView();
    const by = {};
    slots.forEach(s => { by[s.slot] = s; });
    return {
      worn: slots.filter(s => s.worn).length, total: slots.length,
      wantedEmpty: data ? slots.filter(s => !s.worn && s.wanted).map(labelOf) : null,
      chips: ORDER.map(k => chipButton(by[k])).join('')
    };
  }
  // The Main screen opens the window on a slot (or, with no slot, on the window as it stands). The window's open hook takes it.
  let pending = null;
  WG.equipOpen = function (slot, opener) {
    pending = slot ? {kind: 'slot', slot: slot} : null;
    WG.open('win-equip', opener);
  };
  WG.paperDoll = {ORDER: ORDER, BODY: BODY, ACCESSORY: ACCESSORY, LABEL: LABEL, BOX: BOX, mainCard: mainCard, ariaSlot: ariaSlot};
  WG.equipText = {changesTable: changesTable, bonusText: bonusText};   // the Trade window shows a piece's change on the character with the same table

  function stowedRow(p) {
    const on = chosen && chosen.kind === 'piece' && chosen.id === p.id;
    return '<li><button type="button" class="row-btn no-icon' + (on ? ' chosen' : '') + '" data-stowed="' + esc(p.id) + '" data-fkey="st-' + esc(p.id) +
      '" aria-pressed="' + (on ? 'true' : 'false') + '"><span class="t"><b>' + nameOf(p) + '</b><small>' +
      esc(fitsOf(p).length > 1 ? fitsOf(p).map(WG.pretty).join(' or ') : WG.pretty(p.slot)) + (kindOf(p) ? ' · ' + esc(kindOf(p)) : '') + ' · ' + esc(noteOf(p)) + (p.bonus ? ' · ' + bonusText(p.bonus) : '') + ' · ' + esc(p.condition_label || '') + '</small>' +
      (p.usable ? '' : '<small class="reason">' + esc(p.note || 'Cannot be used yet') + '</small>') + madeOf(p) +
      '</span><span class="go">Compare</span></button></li>';
  }
  function awayRow(o) {
    const ready = o.state === 'ready to collect';
    const when = ready ? '' : o.ready_in ? '<small>Ready in ' + esc(o.ready_in.label) + '</small>' : '';
    return '<li class="row-plain stack"><span class="t"><b>' + esc(o.name) + '</b>' + (o.where ? '<small>' + esc(o.where) + '</small>' : '') + when + '</span>' +
      '<div class="row-line">' + WG.tag(ready ? 'Ready to collect' : 'With the smith', ready ? 'done' : 'dim') +
      WG.stepButton(o.step, 'aw-' + o.id) + '</div></li>';
  }

  // The compare card for a stowed piece: what is worn now, what this would be, and the change it makes. Or, for a slot, what is worn
  // and the stowed pieces that fit it.
  function compareHtml(s) {
    const worn = s.worn;
    const now = worn ? '<b>' + pieceName(worn) + '</b><small>' + esc(kindOf(worn)) + '</small><small>' + esc(noteOf(worn)) + ' · ' + bonusText(worn.bonus) + '</small>' + traitOf(worn) + (worn.note ? '<small class="reason">' + esc(worn.note) + '</small>' : '')
                     : '<b>Empty</b><small>' + (s.wanted ? 'Your class wears something here' : 'Nothing worn here') + '</small>';
    const why = data.can_change ? '' : (data.why_not || 'Gear cannot change here.');
    const piece = chosen.kind === 'piece' ? data.stowed.find(p => p.id === chosen.id) : null;
    if (!piece) {
      const fits = s.options.map(o => '<li class="row-plain stack"><span class="t"><b>' + nameOf(o) + '</b><small>' +
        esc(noteOf(o)) + (o.change ? ' · ' + esc(o.change.text) : '') + '</small></span><div class="row-line">' +
        '<button type="button" class="btn sm" data-compare="' + esc(o.id) + '" data-into="' + esc(s.slot) + '" data-fkey="cp-' + esc(o.id) + '">Compare</button></div></li>').join('');
      return '<section class="window cool compare-card" aria-labelledby="equipCmpH"><div class="in">' +
        '<h3 class="window-head" id="equipCmpH" tabindex="-1">' + esc(s.label) + '</h3><div class="window-body">' +
        '<div class="cmp-pieces one"><div><span class="lab">Worn now</span>' + now + '</div></div>' +
        (worn ? (changesTable('What taking off ' + worn.name + ' changes', worn.changes_if_off) ?
          '<h3 class="block-sub">You would lose</h3>' + changesTable('What taking off ' + worn.name + ' changes', worn.changes_if_off) : '') +
          '<div class="cmp-acts">' + act('Take off', 'btn', 'data-takeoff="' + esc(worn.id) + '"', data.can_change, why, 'to-' + worn.id) + '</div>' : '') +
        '<h3 class="block-sub">Stowed for this slot</h3>' +
        (fits ? '<ul class="rows scroll">' + fits + '</ul>' : '<p class="hint">Nothing stowed fits this slot.</p>') +
        '<div class="cmp-acts"><button type="button" class="btn quiet" data-keep data-fkey="close">Close</button></div>' +
        '</div></div></section>';
    }
    const fits = fitsOf(piece);
    if (fits.length > 1 && !targetOf(chosen)) return chooseSlotHtml(piece, fits);
    const opt = s.options.find(o => o.id === piece.id);
    const change = opt && opt.change;
    const cls = !change ? 'same' : change.amount > 0 ? 'up' : change.amount < 0 ? 'down' : 'same';
    const reason = !data.can_change ? why : (opt && opt.blocked) ? opt.blocked : !piece.usable ? (piece.note || 'Cannot be used yet') : '';
    return '<section class="window cool compare-card" aria-labelledby="equipCmpH"><div class="in">' +
      '<h3 class="window-head" id="equipCmpH" tabindex="-1">Compare · ' + esc(s.label) + ' <span class="r">' + esc(piece.name) + '</span></h3>' +
      '<div class="window-body">' +
      '<div class="cmp-pieces"><div><span class="lab">Now</span>' + now + '</div>' +
      '<div><span class="lab">New</span><b>' + nameOf(piece) + '</b><small>' + esc(kindOf(piece)) + '</small><small>' + esc(noteOf(piece)) + '</small>' + traitOf(piece) + '</div></div>' +
      (opt && opt.changes && opt.changes.length ? changesTable('Changes if you equip ' + piece.name, opt.changes)
        : (change ? '<p class="cmp-change"><span class="delta ' + cls + '">' + esc(change.text) + '</span></p>' : '')) +
      (opt && opt.proficiency ? '<p class="cmp-prof"><span class="lab">Proficiency</span> ' + esc(opt.proficiency.label) + '</p>' : '') +
      (fits.length > 1 ? slotPickHtml(piece, fits, s.slot) : '') +
      (worn ? '<p class="hint">' + pieceName(worn) + ' goes into your pack, stowed.</p>' : '') +
      (opt && opt.also_takes_off ? '<p class="hint">Both hands are needed: ' + esc(opt.also_takes_off) + ' goes into your pack too.</p>' : '') +
      '<div class="cmp-acts">' +
      act('Equip', 'btn primary', 'data-equip="' + esc(piece.id) + '"' + (fits.length > 1 ? ' data-into="' + esc(s.slot) + '"' : ''), !reason, reason, 'eq-' + piece.id) +
      act('Keep stowed', 'btn quiet', 'data-keep', true, '', 'keep-' + piece.id) +
      '</div></div></div></section>';
  }

  const slotName = k => LABEL[k] || WG.pretty(k);
  // Both slots a ring or a bracelet fits are full: ask which piece it replaces, as two buttons that show what is worn, and Cancel. Nothing is changed until one is chosen.
  function chooseSlotHtml(piece, fits) {
    const rows = fits.map(f => {
      const w = wornIn(f);
      return '<li><button type="button" class="row-btn no-icon" data-target="' + esc(f) + '" data-fkey="tg-' + esc(f) + '"><span class="t"><b>' + esc(slotName(f)) + ': ' +
        (w ? nameOf(w) : 'Empty') + '</b>' + (w ? '<small>' + esc(noteOf(w)) + ' · ' + bonusText(w.bonus) + '</small>' + traitOf(w) : '') +
        '</span><span class="go">Replace</span></button></li>';
    }).join('');
    return '<section class="window cool compare-card" aria-labelledby="equipCmpH"><div class="in">' +
      '<h3 class="window-head" id="equipCmpH" tabindex="-1">Which to replace? <span class="r">' + esc(piece.name) + '</span></h3><div class="window-body">' +
      '<div class="cmp-pieces one"><div><span class="lab">New</span><b>' + nameOf(piece) + '</b><small>' + esc(kindOf(piece)) + '</small><small>' + esc(noteOf(piece)) + '</small>' + traitOf(piece) + '</div></div>' +
      '<p class="hint">Both ' + esc(fits.map(slotName).join(' and ')) + ' slots are full. Choose the piece ' + esc(piece.name) + ' takes the place of; it goes into your pack.</p>' +
      '<ul class="rows" aria-label="Pieces it can replace">' + rows + '</ul>' +
      '<div class="cmp-acts"><button type="button" class="btn quiet" data-keep data-fkey="cancel-' + esc(piece.id) + '">Cancel</button></div>' +
      '</div></div></section>';
  }
  // Where the piece goes, in the compare card: one button for each slot it fits, with what is worn there; the chosen one is pressed.
  function slotPickHtml(piece, fits, now) {
    return '<div class="slot-pick" role="group" aria-label="Put ' + esc(piece.name) + ' in"><span class="lab">Put it in</span>' + fits.map(f => {
      const w = wornIn(f);
      return '<button type="button" class="btn sm' + (f === now ? '' : ' quiet') + '" data-target="' + esc(f) + '" data-fkey="tg-' + esc(f) + '" aria-pressed="' + (f === now ? 'true' : 'false') + '">' +
        esc(slotName(f)) + ' · ' + (w ? nameOf(w) : 'Empty') + '</button>';
    }).join('') + '</div>';
  }

  function draw() {
    WG.keepFocus($('win-equip'), () => {
      if (failure && !data) {
        ['equipStage', 'equipStowed', 'equipAway', 'equipCompare'].forEach(id => { $(id).innerHTML = ''; });
        $('equipStage').innerHTML = errorHtml();
        $('equipStage').classList.add('pd-failed');
        $('equipWorn').textContent = '';
        $('equipNot').innerHTML = '';
        return;
      }
      if (!data) { $('equipStage').classList.add('pd-failed'); $('equipStage').innerHTML = '<p class="hint">Loading...</p>'; return; }

      $('equipStage').classList.remove('pd-failed');
      const worn = data.slots.filter(s => s.worn).length;
      const lacking = data.slots.filter(s => !s.worn && s.wanted).length;
      $('equipWorn').textContent = 'Worn: ' + worn + ' of ' + data.slots.length + ' slots · ' + lacking + ' wanted slot' + (lacking === 1 ? '' : 's') +
        ' empty. Choose a slot, or a stowed piece, to compare it with what is worn.';
      $('equipNot').innerHTML = data.can_change ? '' :
        '<section class="alert err not-safe" role="alert" aria-labelledby="notSafeH"><div class="in"><div class="src">The System</div>' +
        '<h3 id="notSafeH">Not safe here</h3><p>' + esc(data.why_not || 'Gear cannot change here.') + '</p></div></section>';
      const bySlot = {};
      data.slots.forEach(x => { bySlot[x.slot] = x; });
      $('equipStage').innerHTML = stageArt() + ORDER.filter(k => bySlot[k]).map(k => slotButton(bySlot[k])).join('');
      $('equipStowed').innerHTML = data.stowed.length
        ? '<ul class="rows stowed-rows scroll" aria-label="Stowed pieces">' + data.stowed.map(stowedRow).join('') + '</ul>'
        : WG.empty('Nothing stowed', (data.empty && data.empty.stowed) || 'Take a piece off and it waits here.');
      $('equipAway').innerHTML = data.away && data.away.length
        ? '<ul class="rows">' + data.away.map(awayRow).join('') + '</ul>'
        : WG.empty('Nothing away', (data.empty && data.empty.away) || 'A smith or an enchanter holds pieces while they make them.');

      const s = slotOf(chosen) && data.slots.find(x => x.slot === slotOf(chosen));
      $('equipCompare').innerHTML = s ? compareHtml(s)
        : '<p class="hint">Choose a slot, or a stowed piece, to see what it would change.</p>';
    });
  }

  // What the state said was worn when the equipment was last read: a change in it means the Main card's wanted flags may be stale.
  const wornSig = () => ((WG.state && WG.state.equipment) || []).map(p => p.id + ':' + (p.enhancement || 0)).join(',');
  let readSig = null;
  async function load() {
    const n = ++seq;
    readSig = wornSig();
    const j = await WG.getRetry('/api/player/equipment?player=' + WG.PLAYER);
    if (n !== seq) return;
    if (j && j.ok) { data = j; failure = null; } else { failure = (j && j.error) || null; }
    draw();
    if (WG.drawMainEquip) WG.drawMainEquip();
  }

  // Equip, Take off: the engine does it (an instant action); its words, or its refusal, are said in the window.
  async function change(btn, action, target, choices) {
    btn.setAttribute('aria-busy', 'true');
    const r = await WG.interactNow(action, target, choices);
    const msg = $('equipMsg');
    msg.textContent = r.ok ? r.text : r.error;
    msg.className = 'msg ' + (r.ok ? 'good' : 'bad');
    if (r.ok) chosen = null;
    draw();
  }

  $('win-equip').addEventListener('click', e => {
    if (e.target.closest('button[data-retry]')) { load(); return; }
    const b = e.target.closest('button');
    if (!b || b.getAttribute('aria-disabled') === 'true' || b.getAttribute('aria-busy') === 'true') return;
    if (b.dataset.slotKey) { chosen = {kind: 'slot', slot: b.dataset.slotKey}; draw(); focusCompare(); return; }
    if (b.dataset.stowed) {   // a worn slot chosen first, then a stowed ring it fits: the ring is meant for that slot
      const p = data && data.stowed.find(x => x.id === b.dataset.stowed);
      const into = chosen && chosen.kind === 'slot' && p && fitsOf(p).length > 1 && fitsOf(p).includes(chosen.slot) ? chosen.slot : null;
      chosen = {kind: 'piece', id: b.dataset.stowed, target: into}; draw(); focusCompare(); return;
    }
    if (b.dataset.compare) { chosen = {kind: 'piece', id: b.dataset.compare, target: b.dataset.into || null}; draw(); focusCompare(); return; }
    if (b.dataset.target) { if (chosen && chosen.kind === 'piece') { chosen.target = b.dataset.target; draw(); focusCompare(); } return; }
    if (b.dataset.equip) { change(b, 'equip_piece', b.dataset.equip, b.dataset.into ? {slot: b.dataset.into} : undefined); return; }
    if (b.dataset.takeoff) { change(b, 'stow_piece', b.dataset.takeoff); return; }
    if (b.hasAttribute('data-keep')) { chosen = null; draw(); return; }
    if (b.dataset.step) {
      b.setAttribute('aria-busy', 'true');
      WG.doStep(JSON.parse(b.dataset.step)).finally(() => b.removeAttribute('aria-busy'));
    }
  });

  // A choice made by a click or key moves to its card, so the card is read next; on a phone the card sits under the stowed list.
  function focusCompare() {
    const h = $('equipCompare').querySelector('.window-head');
    if (h) h.focus({preventScroll: true});
    if (window.matchMedia('(max-width: 760px)').matches) $('equipCompare').scrollIntoView({block: 'nearest'});
  }

  // Opened from the Main card on a slot, the window comes up with that slot chosen; opened any other way, with nothing chosen.
  WG.windowHooks['win-equip'] = {open: function () {
    chosen = pending; pending = null;
    $('equipMsg').textContent = '';
    if (data) draw();
    return load().then(() => { if (chosen && slotOf(chosen)) focusCompare(); });
  }};
  // The window reads again while it is open; the Main card reads again only when what is worn has changed.
  WG.screens.equip = {onState: function (state) {
    if (WG.top() && WG.top().id === 'win-equip') return load();
    if (state && state.character && wornSig() !== readSig) return load();
  }};
})();
