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

  function slotOf(c) {
    if (!c || !data) return null;
    if (c.kind === 'slot') return c.slot;
    const p = data.stowed.find(x => x.id === c.id);
    return p ? p.slot : null;
  }

  function slotButton(s) {
    const w = s.worn;
    const on = slotOf(chosen) === s.slot;
    const label = (w ? pieceName(w) : 'nothing worn') + (s.wanted ? ', wanted by your class' : '');
    return '<button type="button" class="eq-slot' + (w ? '' : ' empty') + '" data-slot-key="' + esc(s.slot) + '" data-fkey="es-' + esc(s.slot) +
      '" aria-pressed="' + (on ? 'true' : 'false') + '" aria-label="' + esc(s.label + ': ' + label) + '">' +
      '<span class="eq-top"><span class="lab">' + esc(s.label) + '</span>' + (s.wanted ? WG.tag('Wanted') : '') + '</span>' +
      (w ? '<b>' + pieceName(w) + '</b><small>' + bonusText(w.bonus) + ' · ' + esc(w.condition_label || '') + '</small>'
         : '<b>Nothing worn</b>') + '</button>';
  }
  function pieceName(p) { return nameOf(p); }

  function stowedRow(p) {
    const on = chosen && chosen.kind === 'piece' && chosen.id === p.id;
    return '<li><button type="button" class="row-btn no-icon' + (on ? ' chosen' : '') + '" data-stowed="' + esc(p.id) + '" data-fkey="st-' + esc(p.id) +
      '" aria-pressed="' + (on ? 'true' : 'false') + '"><span class="t"><b>' + nameOf(p) + '</b><small>' +
      esc(WG.pretty(p.slot)) + ' · ' + esc(noteOf(p)) + (p.bonus ? ' · ' + bonusText(p.bonus) : '') + ' · ' + esc(p.condition_label || '') + '</small>' +
      (p.usable ? '' : '<small class="reason">' + esc(p.note || 'Cannot be used yet') + '</small>') +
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
    const now = worn ? '<b>' + pieceName(worn) + '</b><small>' + esc(noteOf(worn)) + ' · ' + bonusText(worn.bonus) + '</small>'
                     : '<b>Empty</b><small>' + (s.wanted ? 'Your class wears something here' : 'Nothing worn here') + '</small>';
    const why = data.can_change ? '' : (data.why_not || 'Gear cannot change here.');
    const piece = chosen.kind === 'piece' ? data.stowed.find(p => p.id === chosen.id) : null;
    if (!piece) {
      const fits = s.options.map(o => '<li class="row-plain stack"><span class="t"><b>' + nameOf(o) + '</b><small>' +
        esc(noteOf(o)) + (o.change ? ' · ' + esc(o.change.text) : '') + '</small></span><div class="row-line">' +
        '<button type="button" class="btn sm" data-compare="' + esc(o.id) + '" data-fkey="cp-' + esc(o.id) + '">Compare</button></div></li>').join('');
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
    const opt = s.options.find(o => o.id === piece.id);
    const change = opt && opt.change;
    const cls = !change ? 'same' : change.amount > 0 ? 'up' : change.amount < 0 ? 'down' : 'same';
    const reason = !data.can_change ? why : !piece.usable ? (piece.note || 'Cannot be used yet') : '';
    return '<section class="window cool compare-card" aria-labelledby="equipCmpH"><div class="in">' +
      '<h3 class="window-head" id="equipCmpH" tabindex="-1">Compare · ' + esc(s.label) + ' <span class="r">' + esc(piece.name) + '</span></h3>' +
      '<div class="window-body">' +
      '<div class="cmp-pieces"><div><span class="lab">Now</span>' + now + '</div>' +
      '<div><span class="lab">New</span><b>' + nameOf(piece) + '</b><small>' + esc(noteOf(piece)) + '</small></div></div>' +
      (opt && opt.changes && opt.changes.length ? changesTable('Changes if you equip ' + piece.name, opt.changes)
        : (change ? '<p class="cmp-change"><span class="delta ' + cls + '">' + esc(change.text) + '</span></p>' : '')) +
      (opt && opt.proficiency ? '<p class="cmp-prof"><span class="lab">Proficiency</span> ' + esc(opt.proficiency.label) + '</p>' : '') +
      (worn ? '<p class="hint">' + pieceName(worn) + ' goes into your pack, stowed.</p>' : '') +
      '<div class="cmp-acts">' +
      act('Equip', 'btn primary', 'data-equip="' + esc(piece.id) + '"', !reason, reason, 'eq-' + piece.id) +
      act('Keep stowed', 'btn quiet', 'data-keep', true, '', 'keep-' + piece.id) +
      '</div></div></div></section>';
  }

  function draw() {
    WG.keepFocus($('win-equip'), () => {
      if (failure && !data) {
        ['equipGrid', 'equipStowed', 'equipAway', 'equipCompare'].forEach(id => { $(id).innerHTML = ''; });
        $('equipGrid').innerHTML = errorHtml();
        $('equipWorn').textContent = '';
        $('equipNot').innerHTML = '';
        return;
      }
      if (!data) { $('equipGrid').innerHTML = '<p class="hint">Loading...</p>'; return; }

      const wanted = data.slots.filter(s => s.wanted).length;
      $('equipWorn').textContent = data.slots.length + ' slots · ' + wanted + ' wanted';
      $('equipNot').innerHTML = data.can_change ? '' :
        '<section class="alert err not-safe" role="alert" aria-labelledby="notSafeH"><div class="in"><div class="src">The System</div>' +
        '<h3 id="notSafeH">Not safe here</h3><p>' + esc(data.why_not || 'Gear cannot change here.') + '</p></div></section>';
      $('equipGrid').innerHTML = data.slots.map(slotButton).join('');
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

  async function load() {
    const n = ++seq;
    const j = await WG.getRetry('/api/player/equipment?player=' + WG.PLAYER);
    if (n !== seq) return;
    if (j && j.ok) { data = j; failure = null; } else { failure = (j && j.error) || null; }
    draw();
  }

  // Equip, Take off: the engine does it (an instant action); its words, or its refusal, are said in the window.
  async function change(btn, action, target) {
    btn.setAttribute('aria-busy', 'true');
    const r = await WG.interactNow(action, target);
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
    if (b.dataset.stowed) { chosen = {kind: 'piece', id: b.dataset.stowed}; draw(); focusCompare(); return; }
    if (b.dataset.compare) { chosen = {kind: 'piece', id: b.dataset.compare}; draw(); focusCompare(); return; }
    if (b.dataset.equip) { change(b, 'equip_piece', b.dataset.equip); return; }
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

  WG.windowHooks['win-equip'] = {open: function () { chosen = null; $('equipMsg').textContent = ''; load(); }};
  WG.screens.equip = {onState: function () { if (WG.top() && WG.top().id === 'win-equip') return load(); }};
})();
