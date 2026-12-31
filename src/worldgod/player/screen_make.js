/* Make things: the bench (making.py). The recipes your class works on the left, grouped by what they make, each with what it needs and what is missing; for the one chosen, on the right, the pieces it
   could turn out as with the numbers each would give at the worst and the best grade, the odds of each grade, the inputs from your pack and from the market with the coin for the shortfall, how
   long it takes, and Make. Everything comes from /api/player/make (session.make_view); the page only chooses. Make is the recipe's own action, run as a timed action, so the engine's rules decide
   and a refusal is shown here, in words, with nothing taken. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  let data = null, failure = null, sel = null, det = undefined, busy = false;
  let note = {text: '', kind: ''};
  let seq = 0, dseq = 0;

  const money = n => WG.trimNumber(n);
  const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
  const bonusText = b => WG.equipText ? WG.equipText.bonusText(b) : '';
  const recipeOf = id => ((data && data.recipes) || []).find(r => r.id === id);
  const needs = r => r.inputs.map(i => i.need + ' ' + i.label).join(', ');
  // what the rest would cost, said on each row: "all in your pack", "buy 3 for 5 coin"
  function supply(r) {
    const buy = r.inputs.filter(i => i.buy > 0);
    if (!buy.length) return '<b>In your pack</b><small class="muted">no coin</small>';
    return '<b>' + esc(money(r.cost)) + ' coin</b><small class="muted">to buy ' + esc(buy.map(i => money(i.buy) + ' ' + i.label).join(', ')) + '</small>';
  }

  // ---- drawing ---------------------------------------------------------------------------------------------------------------------------
  function rowHtml(r) {
    const off = !r.can, on = sel === r.id;
    return '<li class="cw-row' + (off ? ' off' : '') + (on ? ' on' : '') + '"><button type="button" class="cw-name" data-recipe="' + esc(r.id) + '" data-fkey="rc-' + esc(r.id) + '" aria-pressed="' + (on ? 'true' : 'false') +
      '" aria-describedby="mkDetail"><b>' + esc(r.label) + '</b><small>' + esc(needs(r) + (r.level ? ' \u00b7 level ' + r.level : '')) + '</small>' +
      (r.reason ? '<small class="reason">' + esc(cap(r.reason)) + '</small>' : '') + '</button><span class="cw-right">' + supply(r) + '</span></li>';
  }
  function listHtml() {
    if (!data.recipes.length) return '<p class="hint cw-empty">Your class knows no craft.</p>';
    const kinds = [];
    data.recipes.forEach(r => { if (!kinds.includes(r.kind)) kinds.push(r.kind); });
    return kinds.map(k => '<h3 class="cmd-group-t mk-kind">' + esc(k) + '</h3><ul class="cw-list" role="list">' + data.recipes.filter(r => r.kind === k).map(rowHtml).join('') + '</ul>').join('');
  }
  function inputsHtml(d) {
    return '<table class="mk-inputs"><thead><tr><th scope="col">Material</th><th scope="col">Needs</th><th scope="col">Your pack</th><th scope="col">Buy</th></tr></thead><tbody>' +
      d.inputs.map(i => '<tr><th scope="row">' + esc(cap(i.label)) + '</th><td>' + esc(money(i.need)) + '</td><td>' + esc(money(i.have)) + '</td><td' + (i.buy > 0 ? ' class="buy"' : '') + '>' +
        (i.buy > 0 ? esc(money(i.buy)) + ' <small class="muted">for ' + esc(money(i.cost)) + ' coin</small>' : '<span class="muted">none</span>') + '</td></tr>').join('') + '</tbody></table>';
  }
  function piecesHtml(d) {
    if (!d.pieces.length) return d.makes ? '<p>It makes <b>' + esc(d.makes) + '</b>, into your pack.</p>' : '';
    // pieces that give the same numbers share a line ("Flail, Hand axe, Longsword" ATK 3.4 to 4.6), so a recipe for a whole family stays short
    const groups = [];
    d.pieces.forEach(p => {
      const a = bonusText(p.worst), b = bonusText(p.best), kind = [p.kind, p.hands >= 2 ? 'Two-handed' : ''].filter(Boolean).join(' \u00b7 ');
      const key = [a, b, kind, p.note || ''].join('|');
      const g = groups.find(x => x.key === key);
      if (g) g.labels.push(p.label); else groups.push({key: key, labels: [p.label], a: a, b: b, kind: kind, note: p.note});
    });
    return '<p class="lab">Could make</p><ul class="mk-pieces">' + groups.map(g =>
      '<li><b>' + esc(g.labels.join(', ')) + '</b><span class="mk-nums">' + (g.a === g.b ? esc(g.b) : esc(g.a) + ' to <b>' + esc(g.b) + '</b>') + '</span><small class="muted">' + esc(g.kind) + '</small>' +
      (g.note ? '<small class="reason">' + esc(g.note) + '</small>' : '') + '</li>').join('') + '</ul>';
  }
  function oddsHtml(d) {
    if (!d.odds.length) return '';
    return '<dt>Grade</dt><dd>' + d.odds.map(o => '<span class="mk-odd"><b>' + esc(o.grade) + '</b> ' + esc(Math.round(o.share * 100)) + '%</span>').join(' ') +
      (d.masterwork ? '<small class="muted"> (includes a ' + esc(Math.round(d.masterwork * 100)) + '% chance of one grade finer, from your skills)</small>' : '') + '</dd>';
  }
  function detailHtml() {
    const r = sel && recipeOf(sel);
    if (!r) return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in"><p class="hint">Choose a recipe to see what it needs and what comes out.</p></div>';
    if (det === undefined) return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in"><p><b>' + esc(r.label) + '</b></p><p class="hint">Reading the recipe...</p></div>';
    if (det === null) return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in"><p><b>' + esc(r.label) + '</b></p><p class="hint">The recipe could not be read.</p></div>';
    let body = '<p><b>' + esc(det.label) + '</b></p>' + piecesHtml(det) + inputsHtml(det);
    body += '<dl class="cw-terms"><dt>Coin to buy the rest</dt><dd><b>' + esc(money(det.cost)) + '</b></dd>' + oddsHtml(det) + '<dt>Time</dt><dd>' + esc(det.time.label) + ' at the bench</dd>' +
      '<dt>Goes to</dt><dd>' + (det.pieces.length ? 'your stash, marked <b>Made by ' + esc(det.mark) + '</b>' : esc(det.to)) + '</dd></dl>';
    if (det.short > 0) body += '<p class="tw-short" role="alert">You are short by ' + esc(money(det.short)) + ' coin for the missing materials.</p>';
    else if (det.reason) body += '<p class="tw-short" role="alert">' + esc(cap(det.reason)) + '.</p>';
    body += '<div class="tw-acts cw-confirm"><button type="button" class="btn primary" id="mkConfirm" data-fkey="mk-confirm"' + (det.reason || busy ? ' disabled' : '') + '>Make it</button></div>';
    return '<h3 class="cmd-group-t">Terms</h3><div class="tw-detail-in">' + body + '</div>';
  }
  function packHtml() {
    const rows = Object.keys(data.pack || {});
    return rows.length ? '<span>In your pack: ' + rows.map(k => esc(money(data.pack[k])) + ' ' + esc(k.replace(/_/g, ' '))).join(', ') + '</span>' : '<span>Your pack holds no materials</span>';
  }
  function draw() {
    const box = $('make');
    if (failure) { box.innerHTML = '<div class="window-body">' + WG.empty('This could not be read', failure) + '<p><button type="button" class="btn sm" data-retry>Try again</button></p></div>'; return; }
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    if (data.refusal) { box.innerHTML = '<div class="window-body">' + WG.empty('Nothing to make here', cap(data.refusal) + '.') + '</div>'; return; }
    box.innerHTML = '<div class="tw-top"><p class="tw-purse"><span class="who">' + packHtml() + '</span><span>You carry <b>' + esc(money(data.coin)) + ' coin</b></span></p>' +
      (note.text ? '<p class="tw-note ' + note.kind + '" role="' + (note.kind === 'bad' ? 'alert' : 'status') + '">' + esc(note.text) + '</p>' : '') + '</div>' +
      '<div class="tw-body"><div class="tw-main"><p class="muted tw-hint">Materials come from your pack first. What is missing is bought here at the market price, or the recipe is refused whole.</p>' + listHtml() +
      '</div><aside class="tw-side"><section class="tw-detail" id="mkDetail" aria-live="polite">' + detailHtml() + '</section></aside></div>';
  }
  function redraw() {
    const scroller = $('make').closest('.panel-body'), top = scroller ? scroller.scrollTop : 0;
    WG.keepFocus($('make'), draw);
    if (scroller && top) scroller.scrollTop = top;
  }

  // ---- reading ---------------------------------------------------------------------------------------------------------------------------
  const url = extra => '/api/player/make?player=' + WG.PLAYER + (extra || '');
  async function load() {
    const mine = ++seq;
    let j;
    try { j = await WG.get(url()); } catch (error) { j = {ok: false, error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (!j.ok) { failure = j.error || 'It could not be read.'; data = null; } else { failure = null; data = j; }
    if (sel && !recipeOf(sel)) { sel = null; det = undefined; }
    redraw();
    if (sel) readTerms();
  }
  async function readTerms() {
    const mine = ++dseq;
    det = undefined;
    const box = $('mkDetail'); if (box) box.innerHTML = detailHtml();
    let j;
    try { j = await WG.get(url('&detail=' + encodeURIComponent(sel))); } catch (error) { j = {ok: false}; }
    if (mine !== dseq) return;
    det = j && j.ok ? j : null;
    redraw();
  }

  // ---- doing -----------------------------------------------------------------------------------------------------------------------------
  async function confirm() {
    if (busy || !det || det.reason || !sel) return;
    busy = true;
    note = {text: '', kind: ''};
    redraw();
    const r = recipeOf(sel);
    const answer = await WG.actTimed(sel, null, 'Making ' + (r ? r.label.toLowerCase() : 'it'));
    busy = false;
    const said = (WG.skipEvents || []).map(e => e.text).filter(t => /stash|pack/.test(t || '')).pop();
    note = answer && answer.ok === false ? {text: cap(String(answer.error || 'That could not be done').replace(/[.\s]*$/, '')) + '. Nothing was taken.', kind: 'bad'}
      : {text: said || 'Done.', kind: 'good'};
    det = undefined;
    await load();
    const next = document.querySelector('#make .cw-name'); if (next) next.focus({preventScroll: true});
  }

  const box = $('make');
  box.addEventListener('click', e => {
    const t = e.target.closest('button');
    if (!t) return;
    if (t.dataset.retry !== undefined) { failure = null; data = null; draw(); load(); return; }
    if (t.dataset.recipe) { sel = t.dataset.recipe; note = {text: '', kind: ''}; redraw(); readTerms(); return; }
    if (t.id === 'mkConfirm') confirm();
  });
  box.addEventListener('keydown', e => {
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
    const names = Array.from(box.querySelectorAll('button[data-recipe]')), at = names.indexOf(document.activeElement);
    if (at < 0) return;
    e.preventDefault();
    const next = e.key === 'ArrowDown' ? Math.min(names.length - 1, at + 1) : e.key === 'ArrowUp' ? Math.max(0, at - 1) : e.key === 'Home' ? 0 : names.length - 1;
    names[next].focus(); names[next].scrollIntoView({block: 'nearest'});
  });

  // The place's "Make things" row opens the window (screen_class.js openCard). A recipe a row names is chosen when it opens.
  WG.openMake = function (entry, opener) {
    sel = null;
    WG.open('win-make', opener);
  };
  WG.windowHooks['win-make'] = {open: function () {
    data = null; failure = null; det = undefined; busy = false; note = {text: '', kind: ''};
    draw();
    return load();
  }};
  WG.screens.make = {onState: function () { if (WG.top() && WG.top().id === 'win-make' && !busy) return load(); }};
})();
