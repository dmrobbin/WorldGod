/* Enhance and Enchant: leave a piece of gear with a crafter (craft.py). One window for each service, the same page: the pieces you wear and carry on the left (a piece the
   service cannot work on is greyed, with why), and for the piece chosen on the right what it is now and would be after, what it costs in coin and essence, the chance it works,
   what a failure leaves, and how long it takes. Everything comes from /api/player/craft (session.craft_view); the page only chooses. Confirm is the existing commission action with the
   piece, the enchantment and the essence as its choices, so the engine's own rules decide, and a refusal is shown here with its reason and changes nothing. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  let ctx = null;            // {action, target}
  let data = null;           // the list
  let failure = null;
  let sel = null;            // the piece chosen
  let opt = '', ess = '';    // the enchantment and the essence chosen (enchant only)
  let det = undefined;       // what the chosen piece would be: undefined while it is being read, null if it could not be, else the view
  let note = {text: '', kind: ''};
  let seq = 0, dseq = 0, busy = false;

  const money = n => WG.trimNumber(n);
  const pct = n => Math.round(n * 100) + ' percent';
  const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
  const pieceOf = id => ((data && data.pieces) || []).find(p => p.id === id);
  const bonusText = b => WG.equipText ? WG.equipText.bonusText(b) : '';

  // ---- drawing -------------------------------------------------------------------------------------------------------------------------
  function bits(p) {
    return [p.kind, p.material ? WG.pretty(p.material) : '', p.grade ? 'grade ' + p.grade : '', p.hands >= 2 ? 'Two-handed' : '', p.worn ? 'worn' : 'in your pack',
      p.enchantment ? p.enchantment : ''].filter(Boolean);
  }
  function rowHtml(p) {
    const off = !!p.reason, on = sel === p.id;
    const enhance = data.service === 'enhance';
    const right = off ? '' : enhance
      ? '<b>+' + p.from + ' \u2192 +' + p.to + '</b><small class="muted">' + esc(Math.round(p.chance * 100)) + '% \u00b7 ' + esc(money(p.cost)) + ' coin</small>'
      : '<b>' + esc(p.options) + ' choices</b><small class="muted">from ' + esc(money(p.cost_from)) + ' coin</small>';
    return '<li class="cw-row' + (off ? ' off' : '') + (on ? ' on' : '') + '"><button type="button" class="cw-name" data-piece="' + esc(p.id) + '" data-fkey="pc-' + esc(p.id) + '" aria-pressed="' + (on ? 'true' : 'false') +
      '" aria-describedby="cwDetail"><b>' + esc(p.name) + '</b><small>' + esc(bits(p).join(' \u00b7 ') + (p.bonus ? ' \u00b7 ' + bonusText(p.bonus) : '')) + '</small>' +
      (p.reason ? '<small class="reason">' + esc(cap(p.reason)) + '</small>' : '') + '</button><span class="cw-right">' + right + '</span></li>';
  }
  function listHtml() {
    if (!data.pieces.length) return '<p class="hint cw-empty">You carry no gear to leave here.</p>';
    const ok = data.pieces.filter(p => !p.reason), shut = data.pieces.filter(p => p.reason);
    return '<ul class="cw-list" role="list">' + ok.concat(shut).map(rowHtml).join('') + '</ul>';
  }
  function crafterHtml() {
    const list = data.crafters || [];
    if (list.length < 2) return list.length ? '<span class="who">With <b>' + esc(list[0].name) + '</b>, ' + esc(list[0].class.toLowerCase()) + ' level ' + esc(list[0].level) + '</span>' : '<span></span>';
    const numbers = id => { const c = det && det.crafters && det.crafters.find(x => x.id === id); return c ? ' \u00b7 ' + Math.round(c.chance * 100) + '% \u00b7 ' + money(c.cost) + ' coin' : ''; };
    return '<span class="who">With <span class="cw-crafters" role="group" aria-label="Who does the work">' + list.map(c => '<button type="button" class="btn sm cw-crafter' + (c.selected ? ' on' : '') +
      '" data-crafter="' + esc(c.id) + '" data-fkey="cf-' + esc(c.id) + '" aria-pressed="' + (c.selected ? 'true' : 'false') + '">' + esc(c.name) + ', level ' + esc(c.level) + esc(numbers(c.id)) + '</button>').join('') + '</span></span>';
  }
  function compareHtml(c) {
    if (!c) return '';
    const table = WG.equipText && WG.equipText.changesTable;
    const before = bonusText(c.bonus_now), after = bonusText(c.bonus_after);
    return '<div class="cw-compare"><p class="lab">' + (c.worn ? 'Worn in ' : 'If worn in ') + esc(c.slot_label) + '</p>' +
      (before && after && before !== after ? '<p class="cw-ba"><span>' + esc(before) + '</span> \u2192 <b>' + esc(after) + '</b></p>' : '') +
      (table && c.changes.length ? table('What it changes on you', c.changes) : '') + '</div>';
  }
  function optionsHtml() {
    const opt1 = o => '<option value="' + esc(o.id) + '"' + (o.id === det.option ? ' selected' : '') + '>' + esc(o.label + ' \u00b7 ' + Math.round(o.chance * 100) + '% \u00b7 ' + money(o.cost) + ' coin') + '</option>';
    const rarities = [];
    det.options.forEach(o => { if (!rarities.includes(o.rarity)) rarities.push(o.rarity); });   // the rarity is the group, so each line stays short: name, chance, coin
    const rows = rarities.map(r => '<optgroup label="' + esc(cap(r)) + '">' + det.options.filter(o => o.rarity === r).map(opt1).join('') + '</optgroup>').join('');
    return '<label class="cw-field"><span class="lab">Enchantment</span><select class="cw-select" id="cwOpt" name="cwOpt" data-fkey="cw-opt">' + rows + '</select></label>';
  }
  function essenceHtml() {
    if (!det.has_essence) return '<p class="reason">You carry no brood essence. The market sells it.</p>';
    return '<div class="cw-field cw-essf"><span class="lab">Essence grade</span><div class="cw-ess" role="radiogroup" aria-label="Essence">' + det.grades.map(g => '<label class="cw-es' + (g.grade === det.grade ? ' on' : '') + '" title="' + esc(g.count + ' carried, ' + g.strength + 'x strength') +
      '"><input type="radio" name="cwEss" value="' + esc(g.grade) + '"' + (g.grade === det.grade ? ' checked' : '') + ' data-fkey="es-' + esc(g.grade) + '" aria-label="Grade ' + esc(g.grade) + ', ' + esc(g.count) + ' carried, ' + esc(g.strength) + 'x strength"><span>' + esc(g.grade) + '<small class="muted"> x' + esc(g.count) + ' \u00b7 ' + esc(g.strength) + 'x</small></span></label>').join('') + '</div></div>';
  }
  function detailHtml() {
    const p = sel && pieceOf(sel);
    if (!p) return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in"><p class="hint">Choose a piece to see what ' + (data.service === 'enhance' ? 'improving' : 'enchanting') + ' it would cost and give.</p></div>';
    if (det === undefined) return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in"><p><b>' + esc(p.name) + '</b></p><p class="hint">Reading the terms...</p></div>';
    if (det === null) return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in"><p><b>' + esc(p.name) + '</b></p><p class="hint">The terms could not be read.</p></div>';
    const enhance = det.service === 'enhance';
    let body = '<p><b>' + esc(p.name) + '</b></p><p class="muted cw-bits" title="' + esc(bits(p).join(' \u00b7 ')) + '">' + esc(bits(p).join(' \u00b7 ')) + '</p>';
    if (det.reason) return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in">' + body + '<p class="reason">' + esc(cap(det.reason)) + '.</p></div>';
    // What you choose, then what it costs and what you end with (cost, chance and the new stats come before the small print, so they are in view without scrolling), then Confirm.
    body += enhance ? '<p class="cw-big">+' + det.from + ' \u2192 +' + det.to + '</p>' : '<div class="cw-picks">' + essenceHtml() + optionsHtml() + '</div>' +
      '<ul class="cw-lines" aria-label="What it adds">' + det.lines.map(l => '<li>' + esc(cap(l)) + '</li>').join('') + '</ul>';
    const cost = det.cost, essence = cost.essence ? ' + grade ' + cost.essence.grade + ' essence' : '';
    body += '<dl class="cw-terms"><dt>Cost</dt><dd>' + esc(money(cost.coin)) + ' coin' + esc(essence) + '</dd><dt>Chance</dt><dd><b>' + esc(Math.round(det.chance * 100)) + '%</b>' +
      (det.double ? '<small class="muted"> (' + esc(Math.round(det.double * 100)) + '% for two levels)</small>' : '') + '</dd></dl>';
    body += compareHtml(det.compare);
    body += '<dl class="cw-terms cw-more"><dt>If it fails</dt><dd>' + esc(det.failure) + '</dd><dt>Time</dt><dd>' +
      esc(det.time.ready_label ? 'Ready in about ' + det.time.ready_label + ' (' + det.time.label + ' of work, while the ' + (enhance ? 'smithy' : 'workshop') + ' is open)' : det.time.beats > 0 ? det.time.label + ' of work, while the ' + (enhance ? 'smithy' : 'workshop') + ' is open' : 'none') + '</dd><dt>Paid</dt><dd>When the work is done, not now. The piece waits with ' +
      esc(det.crafter.name) + ' until you collect it.</dd></dl>';
    if (det.short > 0) body += '<p class="tw-short" role="alert">You are short by ' + esc(money(det.short)) + ' coin.</p>';
    else if (det.refusal) body += '<p class="tw-short" role="alert">' + esc(cap(det.refusal)) + '.</p>';
    body += '<div class="tw-acts cw-confirm"><button type="button" class="btn primary" id="cwConfirm" data-fkey="cw-confirm"' + (det.refusal || busy ? ' disabled' : '') + '>' +
      esc(enhance ? 'Leave it to be improved' : 'Leave it to be enchanted') + '</button></div>';
    return '<h3 class="cmd-group-t">Terms</h3><div class="tw-detail-in">' + body + '</div>';
  }
  function draw() {
    const box = $('craft');
    if (failure) { box.innerHTML = '<div class="window-body">' + WG.empty('This could not be read', failure) + '<p><button type="button" class="btn sm" data-retry>Try again</button></p></div>'; return; }
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    if (data.refusal) { box.innerHTML = '<div class="window-body">' + WG.empty('Nothing can be done now', cap(data.refusal) + '.') + '</div>'; return; }
    const enhance = data.service === 'enhance';
    const hint = enhance ? 'Each attempt adds one level, up to +9. The coin is paid when the work is done, win or lose.'
      : 'One enchantment to a piece, for good. It takes a brood essence and coin, and the attempt can fail.';
    box.innerHTML = '<div class="tw-top"><p class="tw-purse">' + crafterHtml() + '<span>You carry <b>' + esc(money(data.coin)) + ' coin</b></span></p>' +
      (note.text ? '<p class="tw-note ' + note.kind + '" role="' + (note.kind === 'bad' ? 'alert' : 'status') + '">' + esc(note.text) + '</p>' : '') + '</div>' +
      '<div class="tw-body"><div class="tw-main"><p class="muted tw-hint">' + esc(hint) + '</p>' + listHtml() + '</div><aside class="tw-side"><section class="tw-detail" id="cwDetail" aria-live="polite">' + detailHtml() + '</section></aside></div>';
  }
  function redraw() {
    const scroller = $('craft').closest('.panel-body'), top = scroller ? scroller.scrollTop : 0;
    WG.keepFocus($('craft'), draw);
    if (scroller && top) scroller.scrollTop = top;
  }

  // ---- reading -------------------------------------------------------------------------------------------------------------------------
  function url(extra) {
    return '/api/player/craft?player=' + WG.PLAYER + '&action=' + encodeURIComponent(ctx.action) + (ctx.target ? '&target=' + encodeURIComponent(ctx.target) : '') + (extra || '');
  }
  async function load() {
    if (!ctx) return;
    const mine = ++seq;
    let j;
    try { j = await WG.get(url()); } catch (error) { j = {ok: false, error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (!j.ok) { failure = j.error || 'It could not be read.'; data = null; } else { failure = null; data = j; ctx.target = j.target || ctx.target; }
    if (data && data.title) {
      const sec = $('win-craft'); if (sec) sec.setAttribute('data-window', data.title);
      const h = $('craftTitle'); if (h) h.textContent = data.title;
      const top = $('windowTitle'); if (top && WG.top() && WG.top().id === 'win-craft') top.textContent = data.title;
    }
    if (sel && !pieceOf(sel)) { sel = null; det = undefined; }
    redraw();
    if (sel) readTerms();
  }
  async function readTerms() {
    const mine = ++dseq;
    det = undefined;
    const box = $('cwDetail'); if (box) box.innerHTML = detailHtml();
    let j;
    try { j = await WG.get(url('&detail=' + encodeURIComponent(sel) + (opt ? '&option=' + encodeURIComponent(opt) : '') + (ess ? '&essence=' + encodeURIComponent(ess) : ''))); } catch (error) { j = {ok: false}; }
    if (mine !== dseq) return;
    det = j && j.ok ? j : null;
    if (det && det.service === 'enchant') { opt = det.option || opt; ess = det.has_essence ? det.grade : ''; }
    if (det && det.crafters && data && data.crafters) data.crafters.forEach(c => { c.selected = c.id === (det.crafter && det.crafter.id); });
    redraw();
  }

  // ---- doing ---------------------------------------------------------------------------------------------------------------------------
  async function confirm() {
    if (busy || !det || det.refusal || !sel) return;
    busy = true;
    redraw();
    const choices = {piece: sel};
    if (det.service === 'enchant') { choices.option = det.option; choices.essence = det.grade; }
    const piece = pieceOf(sel);
    const r = await WG.interactNow(ctx.action, det.crafter.id, choices);
    busy = false;
    if (r.ok) {
      note = {text: 'Done. ' + r.text, kind: 'good'};
      sel = null; det = undefined; opt = ''; ess = '';
    } else note = {text: (r.error || 'That could not be done').replace(/^./, c => c.toUpperCase()).replace(/[.\s]*$/, '') + '. Nothing was handed over' + (piece ? ': ' + piece.name + ' is still with you' : '') + '.', kind: 'bad'};
    await load();
    const next = document.querySelector('#craft .cw-name'); if (next) next.focus({preventScroll: true});
  }

  const box = $('craft');
  box.addEventListener('click', e => {
    const t = e.target.closest('button');
    if (!t) return;
    if (t.dataset.retry !== undefined) { failure = null; data = null; draw(); load(); return; }
    if (t.dataset.piece) { sel = t.dataset.piece; opt = ''; ess = ''; note = {text: '', kind: ''}; redraw(); readTerms(); return; }
    if (t.dataset.crafter) { ctx.target = t.dataset.crafter; note = {text: '', kind: ''}; if (data) data.crafters.forEach(c => { c.selected = c.id === ctx.target; }); if (sel) { redraw(); load(); } else load(); return; }
    if (t.id === 'cwConfirm') confirm();
  });
  box.addEventListener('change', e => {
    const r = e.target.closest('input[type=radio], select');
    if (!r) return;
    if (r.name === 'cwOpt') opt = r.value; else if (r.name === 'cwEss') ess = r.value; else return;
    note = {text: '', kind: ''};
    readTerms();
  });
  // The pieces are a list: Up and Down walk the names (Home and End jump).
  box.addEventListener('keydown', e => {
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key) || e.target.closest('input')) return;
    const names = Array.from(box.querySelectorAll('button[data-piece]')), at = names.indexOf(document.activeElement);
    if (at < 0) return;
    e.preventDefault();
    const next = e.key === 'ArrowDown' ? Math.min(names.length - 1, at + 1) : e.key === 'ArrowUp' ? Math.max(0, at - 1) : e.key === 'Home' ? 0 : names.length - 1;
    names[next].focus(); names[next].scrollIntoView({block: 'nearest'});
  });

  // The row of the place opens the window. Escape and Back close it, as for any window, and focus goes back to the row.
  WG.openCraft = function (entry, opener) {
    ctx = {action: entry.action, target: entry.target || null};
    WG.open('win-craft', opener);
  };
  WG.windowHooks['win-craft'] = {open: function () {
    data = null; failure = null; sel = null; det = undefined; opt = ''; ess = ''; note = {text: '', kind: ''}; busy = false;
    draw();
    return load();
  }};
  WG.screens.craft = {onState: function () { if (WG.top() && WG.top().id === 'win-craft' && !busy) return load(); }};
})();
