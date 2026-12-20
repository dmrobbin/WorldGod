/* Pack: what the character carries (Carried) and what the smith or enchanter is making (Orders). Carried is one list from /api/player/pack,
   narrowed by a group, a search and a sort; the engine says what can be sold or used and, when a thing cannot be used, why. Orders is the
   journal's orders (screen_journal.js), redrawn whenever the journal is read. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const GROUPS = [['', 'All'], ['materials', 'Materials'], ['consumables', 'Consumables'], ['readables', 'Readables'], ['other', 'Other']];
  const LIMIT = 60;          // the engine's most rows in one answer
  let group = '';            // '' is every group
  let seq = 0;               // a slow answer for an old filter is dropped

  function money(v) { return WG.coin(v); }
  function rate(v) { return String(Math.round((Number(v) || 0) * 10) / 10); }   // a price for one (it can be a fraction of a coin)

  function groupTabs(counts) {
    const total = Object.keys(counts || {}).reduce((a, k) => a + (counts[k] || 0), 0);
    $('packGroups').innerHTML = GROUPS.map(([key, label]) => {
      const n = key === '' ? total : (counts && counts[key]) || 0;
      return '<button type="button" class="tab" aria-pressed="' + (key === group ? 'true' : 'false') + '" data-group="' + key + '" data-fkey="grp-' + key + '">' +
        esc(label) + ' <span class="muted">(' + n + ')</span></button>';
    }).join('');
  }

  function rowHtml(r) {
    const count = r.count > 1 ? ' × ' + r.count : '';
    const worth = r.value ? '<small class="num">Worth ' + money(r.value) + ' coin' + (r.unit ? ' (' + rate(r.unit) + ' each)' : '') + '</small>' : '';
    const step = r.step;
    const info = step && step.kind === 'info' ? '<small class="muted">' + esc(step.label) + '</small>' : '';
    const why = !r.can_use && r.use ? '<small class="reason">' + esc(r.use) + '</small>' : '';
    const button = WG.stepButton(step, 'pk-' + r.id) + (r.sell ? WG.stepButton(r.sell, 'pks-' + r.id).replace('btn sm primary', 'btn sm') : '');
    return '<li class="row-plain stack"><span class="t"><b>' + esc(r.label) + esc(count) + '</b>' +
      (r.blurb ? '<small>' + esc(r.blurb) + '</small>' : '') + worth + info + why + '</span>' +
      (button ? '<div class="row-line">' + button + '</div>' : '') + '</li>';
  }

  function errorHtml(message) {
    return WG.empty('The pack could not be read', message || 'Try again in a moment.') +
      '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
  }

  async function load() {
    const n = ++seq;
    const q = $('packQ').value.trim();
    const path = '/api/player/pack?player=' + WG.PLAYER + (group ? '&group=' + group : '') + (q ? '&q=' + encodeURIComponent(q) : '') +
      '&sort=' + encodeURIComponent($('packSort').value) + '&limit=' + LIMIT;
    const j = await WG.getRetry(path);
    if (n !== seq) return;
    if (!j || !j.ok) { $('packRows').innerHTML = errorHtml(j && j.error); $('packTotal').textContent = ''; return; }
    WG.keepFocus($('packGroups'), () => groupTabs(j.groups));
    WG.keepFocus($('packRows'), () => {
      $('packRows').innerHTML = j.rows && j.rows.length
        ? '<ul class="rows scroll">' + j.rows.map(rowHtml).join('') + '</ul>'
        : (!group && !q ? WG.empty('Your pack is empty', j.empty || 'Loot from dungeons and what you buy is carried here.')
                        : WG.empty('Nothing matches', 'Clear the search, or choose All, to see everything carried.'));
    });
    $('packTotal').textContent = j.rows && j.rows.length
      ? 'Together worth ' + money(j.total_value) + ' coin' + (j.more ? '. Showing the first ' + LIMIT + '; narrow the search or the group to see the rest.' : '.')
      : '';
  }

  // Each step is one of the pack's own (a sale, a drink, a read): taken the way any next step is, then the pack and the page redraw.
  async function takeStep(b) {
    const msg = $('packMsg');
    b.setAttribute('aria-busy', 'true');
    const r = await WG.doStep(JSON.parse(b.dataset.step));
    b.removeAttribute('aria-busy');
    msg.textContent = r && r.ok && r.text ? r.text : (r && r.error) || '';
    msg.className = 'msg ' + (r && r.ok ? 'good' : 'bad');
    if (r && r.ok) load();
  }

  $('packRows').addEventListener('click', e => {
    if (e.target.closest('button[data-retry]')) { load(); return; }
    const b = e.target.closest('button[data-step]');
    if (b && b.getAttribute('aria-busy') !== 'true') takeStep(b);
  });
  $('packGroups').addEventListener('click', e => {
    const b = e.target.closest('button[data-group]');
    if (!b || b.dataset.group === group) return;
    group = b.dataset.group;
    load();
  });
  let timer = null;
  $('packQ').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(load, 250); });
  $('packSort').addEventListener('change', load);

  // ---- Orders -----------------------------------------------------------------------------------------------------
  function orderRow(o) {
    const ready = o.state === 'ready to collect';
    const where = o.where ? '<small>' + esc(o.where) + '</small>' : '';
    const when = ready ? '' : o.ready_in ? '<small>Ready in ' + esc(o.ready_in.label) + '</small>' : '<small>Not ready yet</small>';
    const info = o.step && o.step.kind === 'info' ? '<small class="muted">' + esc(o.step.label) + '</small>' : '';
    return '<li class="row-plain stack"><span class="t"><b>' + esc(o.name) + '</b>' + where + when + info + '</span>' +
      '<div class="row-line">' + WG.tag(ready ? 'Ready to collect' : 'With the smith', ready ? 'done' : 'dim') +
      WG.stepButton(o.step, 'o-' + o.id) + '</div></li>';
  }
  function drawOrders() {
    const box = $('packOrders');
    WG.keepFocus(box, () => {
      if (WG.journalError) { box.innerHTML = errorHtml(WG.journalError); return; }
      const j = WG.journal;
      if (!j) { box.innerHTML = '<p class="hint">Loading...</p>'; return; }
      box.innerHTML = j.orders && j.orders.length
        ? '<ul class="rows">' + j.orders.map(orderRow).join('') + '</ul>'
        : WG.empty('No orders', (j.empty && j.empty.orders) || 'A smith or an enchanter takes commissions at their shop.');
    });
  }
  WG.journalSubs.push(drawOrders);
  $('packOrders').addEventListener('click', e => {
    if (e.target.closest('button[data-retry]')) { WG.loadJournal(); return; }
    const b = e.target.closest('button[data-step]');
    if (!b || b.getAttribute('aria-busy') === 'true') return;
    b.setAttribute('aria-busy', 'true');
    WG.doStep(JSON.parse(b.dataset.step)).finally(() => b.removeAttribute('aria-busy'));
  });

  WG.windowHooks['win-pack-carried'] = {open: function () { load(); }};
  WG.windowHooks['win-pack-orders'] = {open: function () { WG.loadJournal(); }};
  WG.screens.pack = {onState: function () { if (WG.top() && WG.top().id === 'win-pack-carried') return load(); }};
})();
