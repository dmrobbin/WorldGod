/* Trade: one window for everything bought and sold at a counter (trade.py). Two panes, Buy (what the counter sells: name, kind, grade, price, how many) and Sell (what the
   counter takes of the pack, at the price it pays); a quantity on each line builds one basket; one Confirm settles the whole of it, or none of it. A line says what it is on
   the right as it is pointed at or focused: a piece of gear shows what it would change on the character, as the Equipment screen's compare does. Everything comes from
   /api/player/trade (session.trade_view): prices, the market's tax and the Haggler skill are the engine's; the page only multiplies by the quantity and adds up. Confirm is
   one instant action (the counter's `trade_*` action) whose choices carry the basket, so the engine refuses a basket that cannot be done and changes nothing. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const EPS = 1e-9;

  let ctx = null;          // {action, target}: which counter's window this is
  let data = null;         // the last view
  let failure = null;      // why the view could not be read
  let tab = 'buy';
  let qty = {buy: {}, sell: {}};   // quantity by line key, in the basket
  let note = {text: '', kind: ''}; // what the last Confirm said
  let seq = 0, busy = false;
  let asking = false;      // the Sell button was pressed with a piece in the basket that a System quest depends on: the basket asks once more before it sells it
  let shown = null;        // the key of the line whose details are on the right
  const details = {};      // details already fetched, by key
  let hoverTimer = 0;

  const money = n => WG.trimNumber(n);
  const coinWords = n => money(n) + ' coin';
  const whole = n => Math.abs(n - Math.round(n)) < EPS;
  const amount = n => whole(n) ? String(Math.round(n)) : String(Math.round(n * 10) / 10);
  const lines = kind => (data ? data[kind] : []) || [];
  const lineOf = (kind, key) => lines(kind).find(l => l.key === key);

  // ---- the basket ----------------------------------------------------------------------------------------------------------------------
  function basket() {
    const sell = lines('sell').filter(l => (qty.sell[l.key] || 0) > EPS).map(l => ({line: l, n: qty.sell[l.key], coin: qty.sell[l.key] * l.unit}));
    const buy = lines('buy').filter(l => (qty.buy[l.key] || 0) > EPS).map(l => ({line: l, n: qty.buy[l.key], coin: qty.buy[l.key] * l.price}));
    const got = sell.reduce((s, r) => s + r.coin, 0), paid = buy.reduce((s, r) => s + r.coin, 0);
    const warn = [...new Set(sell.map(r => r.line.quest_warning).filter(Boolean))];   // "Selling Lumenveil fails Holy Champion": what the engine says a sale would cost (quests.sale_warning)
    return {sell: sell, buy: buy, got: got, paid: paid, after: data.coin + got - paid, count: sell.length + buy.length, warn: warn};
  }
  function summary(b) {
    const buyN = b.buy.reduce((s, r) => s + r.n, 0), sellN = b.sell.reduce((s, r) => s + r.n, 0);
    const parts = [];
    if (b.buy.length) parts.push('Buy ' + amount(buyN));
    if (b.sell.length) parts.push((parts.length ? 's' : 'S') + 'ell ' + amount(sellN));
    const net = b.paid - b.got;
    const coin = Math.abs(net) < 0.005 ? 'no coin changes hands' : net > 0 ? 'you pay ' + coinWords(net) : 'you receive ' + coinWords(-net);
    return parts.join(', ') + ' \u00b7 ' + coin;
  }
  function setQty(kind, key, n) {
    const l = lineOf(kind, key);
    if (!l) return;
    let v = Number(n);
    if (!isFinite(v) || v < 0) v = 0;
    v = Math.min(v, l.max);
    if (kind === 'buy' || l.whole) v = Math.floor(v + EPS);
    else v = Math.round(v * 100) / 100;
    if (v <= EPS) delete qty[kind][key]; else qty[kind][key] = v;
  }
  function prune() {   // after a fresh view: a line that is gone leaves the basket, and one that has shrunk is cut to what is left
    ['buy', 'sell'].forEach(kind => Object.keys(qty[kind]).forEach(key => setQty(kind, key, qty[kind][key])));
  }

  // ---- drawing -------------------------------------------------------------------------------------------------------------------------
  function bits(l, kind) {
    if (kind === 'sell' && l.gear) return [l.kind, l.material ? WG.pretty(l.material) : '', l.grade ? 'grade ' + l.grade : '', l.hands >= 2 ? 'Two-handed' : '', l.worn ? 'worn' : 'in your pack'].filter(Boolean);
    if (kind === 'sell') return [l.kind, 'you carry ' + amount(l.have)];
    return [l.kind, l.material ? WG.pretty(l.material) : '', l.grade ? 'grade ' + l.grade : '', l.hands >= 2 ? 'Two-handed' : ''].filter(Boolean);
  }
  function bonusText(b) {
    if (!b) return '';
    const a = Math.round(b.amount * 10) / 10;
    return b.type === 'attack' ? 'ATK ' + a : b.type === 'armour' ? 'ARM ' + a : b.type === 'stat' ? (b.stat || 'STAT') + ' +' + a : 'FOCUS +' + a;
  }
  function stepper(kind, l) {
    const n = qty[kind][l.key] || 0;
    if (l.reason || l.max <= EPS) return '';
    const label = esc(l.name);
    if ((kind === 'buy' || l.gear) && l.max === 1) {
      return '<button type="button" class="btn sm tw-toggle' + (n ? ' on' : '') + '" data-toggle="' + esc(l.key) + '" data-fkey="tg-' + esc(l.key) + '" aria-pressed="' + (n ? 'true' : 'false') + '" aria-label="' +
        (n ? 'Take ' + label + ' out of the basket' : 'Put ' + label + ' in the basket') + '">' + (n ? 'In basket' : kind === 'sell' ? 'Sell' : 'Add') + '</button>';
    }
    return '<span class="tw-step" role="group" aria-label="Quantity of ' + label + '">' +
      '<button type="button" class="btn sm" data-dec="' + esc(l.key) + '" data-fkey="dc-' + esc(l.key) + '" aria-label="One fewer ' + label + '"' + (n ? '' : ' disabled') + '>\u2212</button>' +
      '<input type="number" class="tw-q" data-qty="' + esc(l.key) + '" data-fkey="q-' + esc(l.key) + '" min="0" max="' + esc(l.max) + '" step="' + (kind === 'buy' || l.whole ? '1' : 'any') + '" value="' + (n || 0) +
      '" inputmode="decimal" aria-label="Quantity of ' + label + '">' +
      '<button type="button" class="btn sm" data-inc="' + esc(l.key) + '" data-fkey="ic-' + esc(l.key) + '" aria-label="One more ' + label + '"' + (n + 1 > l.max + EPS ? ' disabled' : '') + '>+</button>' +
      (kind === 'sell' ? '<button type="button" class="btn sm" data-all="' + esc(l.key) + '" data-fkey="al-' + esc(l.key) + '" aria-label="Sell all ' + label + '">All</button>' : '') + '</span>';
  }
  function rowHtml(kind, l) {
    const n = qty[kind][l.key] || 0, off = !!l.reason || l.max <= EPS;
    const price = kind === 'sell' ? l.unit : l.price;
    const stock = kind === 'sell' ? (l.gear ? '' : l.partial ? 'takes ' + amount(l.max) : 'takes all') : (l.max === 1 ? '' : 'up to ' + amount(l.max));
    return '<li class="tw-row' + (off ? ' off' : '') + (n ? ' in' : '') + '" data-key="' + esc(l.key) + '">' +
      '<button type="button" class="tw-name" data-pick="' + esc(l.key) + '" data-kind="' + kind + '" data-fkey="nm-' + esc(l.key) + '" aria-describedby="trDetail">' +
      '<b>' + esc(l.name) + '</b><small>' + esc(bits(l, kind).join(' \u00b7 ')) + (kind === 'buy' && l.bonus ? ' \u00b7 ' + esc(bonusText(l.bonus)) : '') + '</small>' +
      (l.reason ? '<small class="reason">' + esc(l.reason.charAt(0).toUpperCase() + l.reason.slice(1)) + '</small>' : l.quest_warning ? '<small class="tw-quest">' + esc(l.quest_warning) + '</small>' : '') + '</button>' +
      '<span class="tw-price"><span class="pr"><b>' + esc(money(price)) + '</b> <span class="muted">coin' + (kind === 'sell' && !l.gear ? ' each' : '') + '</span></span>' +
      (l.tax ? '<small class="muted">' + esc(money(l.tax)) + ' of it tax</small>' : '') + (stock && !off ? '<small class="muted">' + esc(stock) + '</small>' : '') + '</span>' +
      (stepper(kind, l) || '<span></span>') + '</li>';
  }
  function listHtml() {
    const rows = lines(tab);
    if (!rows.length) {
      return '<p class="hint tw-empty">' + (tab === 'buy' ? 'Nothing is for sale here just now.'
        : data.sell_note ? 'You carry nothing this counter buys.' : 'This counter does not buy anything from you.') + '</p>';
    }
    const group = list => list.filter(l => !l.reason && l.max > EPS).concat(list.filter(l => l.reason || l.max <= EPS));
    if (tab === 'sell' && rows.some(l => l.gear) && rows.some(l => !l.gear)) {   // a counter that buys goods and gear keeps them apart
      const head = t => '<li class="tw-sechead" role="presentation">' + t + '</li>';
      return '<ul class="tw-list" role="list">' + head('Materials, books and scrolls') + group(rows.filter(l => !l.gear)).map(l => rowHtml(tab, l)).join('') +
        head('Gear: worn and in your pack') + group(rows.filter(l => l.gear)).map(l => rowHtml(tab, l)).join('') + '</ul>';
    }
    return '<ul class="tw-list" role="list">' + group(rows).map(l => rowHtml(tab, l)).join('') + '</ul>';
  }
  function basketHtml() {
    const b = basket(), short = b.after < -0.005;
    const rows = b.sell.map(r => '<li><span class="k">Sell</span><span class="n">' + esc((r.line.gear ? '' : amount(r.n) + ' ') + r.line.name) + '</span><span class="c up">+' + esc(money(r.coin)) + '</span></li>')
      .concat(b.buy.map(r => '<li><span class="k">Buy</span><span class="n">' + esc((r.n === 1 ? '' : amount(r.n) + ' ') + r.line.name) + '</span><span class="c">\u2212' + esc(money(r.coin)) + '</span></li>')).join('');
    const label = b.count ? summary(b) : 'Nothing in the basket yet';
    return '<h3 class="cmd-group-t">Basket</h3><div class="tw-basket-in">' +
      (b.count ? '<ul class="tw-lines" aria-label="In the basket">' + rows + '</ul>' : '<p class="hint">Add something to buy or sell. Nothing changes until you confirm.</p>') +
      '<dl class="tw-sum"><dt>In hand</dt><dd>' + esc(money(data.coin)) + '</dd>' +
      (b.count ? '<dt>' + (b.paid - b.got > 0.005 ? 'You pay' : b.paid - b.got < -0.005 ? 'You receive' : 'Net') + '</dt><dd>' + esc(money(Math.abs(b.paid - b.got))) + '</dd><dt>After</dt><dd class="' + (short ? 'down' : '') + '">' + esc(money(b.after)) + '</dd>' : '') + '</dl>' +
      (short ? '<p class="tw-short" id="trShort" role="alert">You are short by ' + esc(coinWords(-b.after)) + '. Sell something or take a line out.</p>' : '') +
      (b.warn.length ? '<div class="tw-ask" id="trAsk" role="alert">' + b.warn.map(w => '<p><b>' + esc(w) + '.</b></p>').join('') + (asking ? '<p>Sell it anyway?</p><div class="tw-acts"><button type="button" class="btn" id="trKeep" data-fkey="tw-keep">Keep it</button><button type="button" class="btn primary" id="trSellAnyway" data-fkey="tw-anyway">Sell anyway</button></div>' : '') + '</div>' : '') +
      (asking && b.warn.length ? '' : '<div class="tw-acts"><button type="button" class="btn primary" id="trConfirm" data-fkey="tw-confirm"' + (b.count && !short && !busy ? '' : ' disabled') + (short ? ' aria-describedby="trShort"' : '') + '>' + esc(label) + '</button>' +
      '<button type="button" class="btn quiet sm" id="trClear" data-fkey="tw-clear"' + (b.count ? '' : ' disabled') + '>Clear the basket</button></div>') +
      '<p class="tw-time muted">' + esc(data.time && data.time.beats > 0 ? 'Takes ' + (data.time.label || data.time.beats + ' beats') + '.' : 'Takes no time. What you sell is settled first, so it can pay for what you buy.') + '</p>' +
      '</div>';
  }
  function detailHtml() {
    const key = shown;
    const kind = key && lineOf('sell', key) && tab === 'sell' ? 'sell' : 'buy';
    const l = key ? lineOf(kind, key) : null;
    if (!l) {
      return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in">' +
        (data.keeper ? '<p><b>' + esc(data.keeper.name) + '</b>' + (data.keeper.level ? '<small class="muted"> level ' + esc(data.keeper.level) + (data.keeper.best_grade ? ', best work grade ' + esc(data.keeper.best_grade) : '') + '</small>' : '') + '</p>' : '') +
        '<p class="hint">Point at a line, or move to it, to see what it is' + (tab === 'buy' ? ' and what it would change on you' : '') + '.</p></div>';
    }
    let body = '';
    if (kind === 'sell' && l.gear) {
      const d = details[key], s = d && d.sale;
      body = '<p class="muted">' + esc(bits(l, 'sell').join(' \u00b7 ') + (l.bonus ? ' \u00b7 ' + bonusText(l.bonus) : '')) + '</p>' + (l.trait ? '<p class="trait"><span class="lab">Trait</span> ' + esc(l.trait) + '</p>' : '') +
        (l.reason ? '<p class="reason">' + esc(l.reason.charAt(0).toUpperCase() + l.reason.slice(1)) + '.</p>' : '<p>Pays ' + esc(money(l.unit)) + ' coin.</p>');
      if (d === undefined) body += '<p class="hint">Reading what it would take from you...</p>';
      else if (d === null) body += '<p class="hint">What it would take from you could not be read.</p>';
      else if (s.worn) {
        const table = WG.equipText && WG.equipText.changesTable;
        body += '<p class="cmp-prof"><span class="lab">Worn</span> ' + esc(s.slot_label) + '. Selling it takes it off first.</p>' + (table && s.changes.length ? table('What selling ' + s.name + ' takes from you', s.changes) : '');
      } else if (!l.reason) body += '<p class="muted">In your pack. Selling it changes nothing you wear.</p>';
    } else if (kind === 'sell') {
      body = '<p class="muted">' + esc(l.kind) + '. You carry ' + esc(amount(l.have)) + '.</p><p>Pays ' + esc(money(l.unit)) + ' coin each' + (l.partial ? ', and takes only ' + esc(amount(l.max)) + ' of it now' : '') + '.</p>';
    } else {
      body = '<p class="muted">' + esc(bits(l, 'buy').join(' \u00b7 ') + (l.bonus ? ' \u00b7 ' + bonusText(l.bonus) : '')) + '</p>' +
        (l.trait ? '<p class="trait"><span class="lab">Trait</span> ' + esc(l.trait) + '</p>' : '') + (l.note && !l.gear ? '<p>' + esc(l.note) + '</p>' : '') +
        (l.inputs ? '<p class="muted">Made on the spot from ' + esc(Object.keys(l.inputs).sort().map(m => l.inputs[m] + ' ' + WG.pretty(m).toLowerCase()).join(', ')) + ' of the realm\'s stock.</p>' : '');
      if (l.gear) {
        const d = details[key];
        if (d === undefined) body += '<p class="hint">Reading what it would change...</p>';
        else if (d === null) body += '<p class="hint">What it would change could not be read.</p>';
        else body += compareHtml(d.compare);
      }
    }
    return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in"><p><b>' + esc(l.name) + '</b></p>' + body + '</div>';
  }
  function compareHtml(c) {
    if (!c) return '';
    const table = WG.equipText && WG.equipText.changesTable;
    return (c.note ? '<p class="reason">' + esc(c.note) + '</p>' : '') + (c.proficiency ? '<p class="cmp-prof"><span class="lab">Proficiency</span> ' + esc(c.proficiency.label) + '</p>' : '') +
      (c.slots || []).map(s => '<div class="tw-slot"><p class="lab">If worn in ' + esc(s.label) + '</p><p class="muted">' + (s.worn ? 'Replaces ' + esc(s.worn) + '.' : 'The slot is empty now.') +
        (s.also_takes_off ? ' Both hands are needed: ' + esc(s.also_takes_off) + ' goes into your pack too.' : '') + '</p>' +
        (table ? table('Changes if you wear ' + c.name, s.changes) : '') + '</div>').join('');
  }
  function tabsHtml() {
    const n = k => Object.keys(qty[k]).length;
    const one = (k, title) => '<button type="button" role="tab" id="trTab-' + k + '" class="tw-tab" data-tab="' + k + '" data-fkey="tab-' + k + '" aria-selected="' + (tab === k ? 'true' : 'false') + '" aria-controls="trPane" tabindex="' + (tab === k ? '0' : '-1') + '">' +
      title + ' <span class="n">' + lines(k).length + '</span>' + (n(k) ? ' <span class="in-basket">' + n(k) + ' in basket</span>' : '') + '</button>';
    return '<div class="tw-tabs" role="tablist" aria-label="Buy or sell">' + one('buy', 'Buy') + (data.sell_note ? one('sell', 'Sell') : '') + '</div>';
  }
  function draw() {
    const box = $('trade');
    if (data && !basket().warn.length) asking = false;
    if (failure) { box.innerHTML = '<div class="window-body">' + WG.empty('This counter could not be read', failure) + '<p><button type="button" class="btn sm" data-retry>Try again</button></p></div>'; return; }
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    if (data.refusal) {
      box.innerHTML = '<div class="window-body">' + WG.empty('Nothing can be traded now', data.refusal.charAt(0).toUpperCase() + data.refusal.slice(1) + '.') + '</div>';
      return;
    }
    const pane = (tab === 'buy' ? data.buy_note : data.sell_note) || '';
    const hint = lines(tab).some(l => !l.reason && l.max > EPS) ? 'Choose a line to add it to the basket, or set the amount beside it.' : '';
    box.innerHTML = '<div class="tw-top"><p class="tw-purse"><span class="who">' + (data.keeper ? 'Served by <b>' + esc(data.keeper.name) + '</b>' + (data.keeper.level ? ', level ' + esc(data.keeper.level) : '') : '') + '</span><span>You carry <b>' + esc(coinWords(data.coin)) + '</b></span></p>' + tabsHtml() +
      (note.text ? '<p class="tw-note ' + note.kind + '" role="' + (note.kind === 'bad' ? 'alert' : 'status') + '">' + esc(note.text) + '</p>' : '') + '</div>' +
      '<div class="tw-body"><div class="tw-main" role="tabpanel" id="trPane" aria-labelledby="trTab-' + tab + '">' + (pane ? '<p class="hint tw-pane-note">' + esc(pane) + '</p>' : '') + (hint ? '<p class="muted tw-hint">' + esc(hint) + '</p>' : '') + (tab === 'buy' && !data.sell_note ? '<p class="muted tw-hint">This counter buys nothing from you.</p>' : '') + listHtml() + '</div>' +
      '<aside class="tw-side"><section class="tw-basket" aria-label="Basket">' + basketHtml() + '</section><section class="tw-detail" id="trDetail" aria-live="polite">' + detailHtml() + '</section></aside></div>';
  }
  // Every change redraws the window; the list keeps its place and the focus stays on the control it was on (data-fkey).
  function redraw() {
    const scroller = $('trade').closest('.panel-body'), top = scroller ? scroller.scrollTop : 0;
    WG.keepFocus($('trade'), draw);
    if (scroller && top) scroller.scrollTop = top;
  }
  const refreshBasket = redraw;

  // ---- reading -------------------------------------------------------------------------------------------------------------------------
  function url(extra) {
    return '/api/player/trade?player=' + WG.PLAYER + '&action=' + encodeURIComponent(ctx.action) + (ctx.target ? '&target=' + encodeURIComponent(ctx.target) : '') + (extra || '');
  }
  async function load() {
    if (!ctx) return;
    const mine = ++seq;
    let j;
    try { j = await WG.get(url()); } catch (error) { j = {ok: false, error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (!j.ok) { failure = j.error || 'It could not be read.'; data = null; } else { failure = null; data = j; prune(); }
    if (data && data.title) {
      const sec = $('win-trade'); if (sec) sec.setAttribute('data-window', data.title);
      const h = $('windowTitle'); if (h && WG.top() && WG.top().id === 'win-trade') h.textContent = data.title;
    }
    redraw();
  }
  async function fetchDetail(key) {
    if (details[key] !== undefined) return;
    details[key] = undefined;
    let j;
    try { j = await WG.get(url('&detail=' + encodeURIComponent(key))); } catch (error) { j = {ok: false}; }
    details[key] = j && j.ok ? j : null;
    if (shown === key) { const box = $('trDetail'); if (box) box.innerHTML = detailHtml(); }
  }
  function show(key, kind) {
    if (!data) return;
    shown = key;
    const l = lineOf(kind, key);
    if (l && l.gear && details[key] === undefined) fetchDetail(key);
    const box = $('trDetail');
    if (box) box.innerHTML = detailHtml();
  }

  // ---- doing ---------------------------------------------------------------------------------------------------------------------------
  async function confirm() {
    if (busy || !data) return;
    const b = basket();
    if (!b.count || b.after < -0.005) return;
    asking = false;
    busy = true;
    const sent = {sell: b.sell.map(r => ({item: r.line.item, qty: r.n})), buy: b.buy.map(r => ({key: r.line.key, qty: r.n}))};
    redraw();
    const r = await WG.interactNow(ctx.action, ctx.target, {basket: sent});
    busy = false;
    if (r.ok) { qty = {buy: {}, sell: {}}; note = {text: 'Done. ' + r.text, kind: 'good'}; Object.keys(details).forEach(k => delete details[k]); }
    else note = {text: (r.error || 'That could not be done').replace(/^./, c => c.toUpperCase()).replace(/[.\s]*$/, '') + '. Nothing was bought or sold.', kind: 'bad'};
    await load();
    const again = $('trConfirm');
    if (again && !again.disabled) again.focus({preventScroll: true}); else { const t = document.querySelector('#trade .tw-name'); if (t) t.focus({preventScroll: true}); }
  }

  const box = $('trade');
  box.addEventListener('click', e => {
    const t = e.target.closest('button');
    if (!t) return;
    if (t.dataset.retry !== undefined) { failure = null; data = null; draw(); load(); return; }
    if (t.dataset.tab) { tab = t.dataset.tab; shown = null; note = {text: '', kind: ''}; redraw(); return; }
    const key = t.dataset.toggle || t.dataset.inc || t.dataset.dec || t.dataset.all || t.dataset.pick;
    if (key && !t.dataset.pick) {
      const l = lineOf(tab, key), n = qty[tab][key] || 0;
      if (t.dataset.toggle) setQty(tab, key, n ? 0 : 1);
      else if (t.dataset.inc) setQty(tab, key, n + 1);
      else if (t.dataset.dec) setQty(tab, key, n - 1);
      else if (t.dataset.all && l) setQty(tab, key, qty[tab][key] ? 0 : l.max);
      note = {text: '', kind: ''};
      refreshBasket();
      return;
    }
    if (t.dataset.pick) {   // choosing a line shows it, and adds one of it, or takes the last one out of a line that holds one piece
      show(t.dataset.pick, t.dataset.kind);
      const l = lineOf(tab, t.dataset.pick);
      if (l && !l.reason && l.max > EPS) { setQty(tab, t.dataset.pick, l.max === 1 ? ((qty[tab][t.dataset.pick] || 0) ? 0 : 1) : (qty[tab][t.dataset.pick] || 0) + 1); note = {text: '', kind: ''}; refreshBasket(); }
      return;
    }
    if (t.id === 'trClear') { qty = {buy: {}, sell: {}}; note = {text: '', kind: ''}; redraw(); const c = document.querySelector('#trade .tw-name'); if (c) c.focus({preventScroll: true}); return; }
    if (t.id === 'trConfirm') {
      if (basket().warn.length && !asking) { asking = true; redraw(); const a = $('trKeep'); if (a) a.focus({preventScroll: true}); return; }   // a sale that fails a quest asks once more
      confirm();
    }
    if (t.id === 'trSellAnyway') { asking = false; confirm(); }
    if (t.id === 'trKeep') {   // the pieces a quest depends on come out of the basket
      lines('sell').filter(l => l.quest_warning).forEach(l => setQty('sell', l.key, 0));
      asking = false; redraw();
      const c = document.querySelector('#trade .tw-name'); if (c) c.focus({preventScroll: true});
    }
  });
  box.addEventListener('change', e => {
    const input = e.target.closest('input[data-qty]');
    if (!input) return;
    setQty(tab, input.dataset.qty, input.value);
    input.value = qty[tab][input.dataset.qty] || 0;
    note = {text: '', kind: ''};
    refreshBasket();
  });
  box.addEventListener('mouseover', e => {
    const b = e.target.closest('button[data-pick]');
    if (!b || b.dataset.pick === shown) return;
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(() => show(b.dataset.pick, b.dataset.kind), 90);
  });
  box.addEventListener('focusin', e => { const b = e.target.closest('button[data-pick]'); if (b) show(b.dataset.pick, b.dataset.kind); });
  // The tabs are a tablist: Left and Right move between them. The lines are a list: Up and Down walk the names (Home and End jump).
  box.addEventListener('keydown', e => {
    const tabBtn = e.target.closest('.tw-tab');
    if (tabBtn && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
      e.preventDefault();
      if (!data || !data.sell_note) return;
      tab = tab === 'buy' ? 'sell' : 'buy'; shown = null; redraw();
      const next = document.querySelector('#trade .tw-tab[data-tab="' + tab + '"]'); if (next) next.focus();
      return;
    }
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key) || e.target.closest('input')) return;
    const names = Array.from(box.querySelectorAll('button[data-pick]')), at = names.indexOf(document.activeElement);
    if (at < 0) return;
    e.preventDefault();
    const next = e.key === 'ArrowDown' ? Math.min(names.length - 1, at + 1) : e.key === 'ArrowUp' ? Math.max(0, at - 1) : e.key === 'Home' ? 0 : names.length - 1;
    names[next].focus(); names[next].scrollIntoView({block: 'nearest'});
  });

  // The Trade row of a counter opens the window. Escape and Back close it, as for any window, and focus goes back to the row.
  WG.openTrade = function (entry, opener) {
    ctx = {action: entry.action, target: entry.target || null};
    WG.open('win-trade', opener);
  };
  WG.windowHooks['win-trade'] = {open: function () {
    data = null; failure = null; tab = 'buy'; qty = {buy: {}, sell: {}}; note = {text: '', kind: ''}; shown = null; busy = false;
    Object.keys(details).forEach(k => delete details[k]);
    draw();
    return load();
  }};
  WG.screens.trade = {onState: function () { if (WG.top() && WG.top().id === 'win-trade' && !busy) return load(); }};
})();
