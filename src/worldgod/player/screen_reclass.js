/* Reclass: the guild desk's one menu of classes. Every class of the character's caste in two groups: "You qualify" (the ones they can take now) and "Not yet" (each greyed, with what
   is missing), each alphabetical; their own class is marked and cannot be picked. A row opens the class card: the open ones the lesson's card (the confirm step is the card's), the
   others the same card read-only, with the reason. Everything comes from /api/player/reclass (session.reclass_view); the page works nothing out. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const TIER = {basic: 'Basic', advanced: 'Advanced', epic: 'Epic'};
  const FILTER_FROM = 20;   // a filter box above the list once it has more rows than this
  let data = null, seq = 0, query = '';

  const priceText = r => (r.price > 0 ? WG.trimNumber(r.price) + ' coin' : 'Free');
  const familyText = r => (r.families && r.families.length ? r.families : [r.family]).filter(Boolean).map(WG.pretty).join(' and ');   // a class of two families (the Sacred Armsman) names both
  const factsOf = r => [TIER[r.tier] || r.tier, familyText(r), r.current ? '' : priceText(r)].filter(Boolean).join(' · ');
  const matches = r => !query || (r.label + ' ' + (TIER[r.tier] || r.tier) + ' ' + familyText(r)).toLowerCase().indexOf(query) >= 0;

  function rowHtml(r) {
    const open = r.eligible;
    return '<li><button type="button" class="row-btn no-icon rc-row' + (open ? '' : ' rc-dim') + '" data-class="' + esc(r.id) + '" data-fkey="rc-' + esc(r.id) + '"' +
      ' aria-label="' + esc(r.label + ', ' + factsOf(r) + (open ? ', you qualify' : ', not yet. ' + r.reason)) + '">' +
      '<span class="t"><b>' + esc(r.label) + '</b><small>' + esc(factsOf(r)) + '</small>' +
      (r.description ? '<small class="muted help">' + esc(r.description) + '</small>' : '') +
      (open ? '' : '<small class="rc-why">' + esc(r.reason) + '</small>') + '</span>' +
      '<span class="go"><span class="txt">' + (open ? 'Review' : 'View') + '</span>' + WG.icon(open ? 'next' : 'lock') + '</span></button></li>';
  }
  function currentHtml(r) {
    return '<ul class="rows rc-mine"><li class="shut-row"><div class="row-btn no-icon" aria-disabled="true"><span class="t"><b>' + esc(r.label) + '</b><small>' + esc(factsOf(r)) +
      '</small></span><span class="go"><span class="txt">Your class</span></span></div></li></ul>';
  }
  function group(title, list, tone) {
    return '<h3 class="cmd-group-t rc-group" data-tone="' + tone + '">' + esc(title) + ' · ' + list.length + '</h3>' +
      (list.length ? '<ul class="rows" role="list">' + list.map(rowHtml).join('') + '</ul>' : '<p class="hint rc-none">' + (tone === 'open' ? 'No class is open to you yet.' : 'Nothing else.') + '</p>');
  }

  function listHtml() {
    const rows = data.rows.filter(matches), mine = data.rows.find(r => r.current);
    const open = rows.filter(r => r.eligible), shut = rows.filter(r => !r.eligible && !r.current);
    if (!open.length && !shut.length) return '<p class="hint">No class matches "' + esc(query) + '".</p>';
    return (mine && matches(mine) ? currentHtml(mine) : '') + group('You qualify', open, 'open') + group('Not yet', shut, 'shut');
  }
  function draw() {
    const box = $('reclass');
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    const many = data.rows.length > FILTER_FROM;
    box.innerHTML = '<div class="window-body">' + (data.intro ? '<p class="hint desk-intro">' + esc(data.intro) + '</p>' : '') +
      '<p class="rc-count"><b>' + data.open + '</b> of ' + (data.rows.length - 1) + ' ' + (data.open === 1 ? 'class is' : 'classes are') + ' open to you · ' + esc(WG.coin(data.purse)) + ' coin in hand</p>' +
      (many ? '<label class="rc-filter"><span class="lab">Filter classes</span><input type="search" id="reclassQ" autocomplete="off" placeholder="A name, a tier or a family" value="' + esc(query) + '"></label>' : '') + '</div>' +
      '<div id="reclassList" class="rc-list">' + listHtml() + '</div>';
  }
  function redrawList() {
    const list = $('reclassList');
    if (list) list.innerHTML = listHtml();
  }

  async function load() {
    const mine = ++seq;
    let j;
    try { j = await WG.get('/api/player/reclass?player=' + WG.PLAYER); } catch (error) { j = {error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (j.error) { $('reclass').innerHTML = '<div class="window-body">' + WG.empty('The class list could not be read', j.error) + '</div>'; return; }
    data = j;
    WG.keepFocus($('reclass'), draw);
  }

  // A row: the lesson's card for a class that is open (the menu row has its preview and its time), the same card read-only for the rest.
  async function pick(b) {
    const id = b.dataset.class, row = data.rows.find(r => r.id === id);
    if (!row) return;
    const entry = row.eligible ? ((WG.state && WG.state.menu) || []).find(e => e.action === 'learn_class' && e.target === id && e.eligible && e.preview) : null;
    if (entry) { WG.reviewLearn(entry); return; }
    let j;
    try { j = await WG.get('/api/player/reclass?player=' + WG.PLAYER + '&class=' + encodeURIComponent(id)); } catch (error) { j = {error: 'The game did not answer.'}; }
    if (!j.preview) { WG.toast('Class card', j.error || 'The card could not be read.'); return; }
    WG.reviewClassInfo(j.preview, row.eligible ? 'This class is open to you, but the desk could not be read just now. Close this and open the list again.' : row.reason);
  }

  $('reclass').addEventListener('click', e => { const b = e.target.closest('button[data-class]'); if (b) pick(b); });
  $('reclass').addEventListener('input', e => { if (e.target.id === 'reclassQ') { query = e.target.value.trim().toLowerCase(); redrawList(); } });
  // The list is one tab stop's worth of rows: Up and Down walk it, Home and End jump, and the filter box is one step above the first row.
  $('reclass').addEventListener('keydown', e => {
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
    const rows = Array.from($('reclass').querySelectorAll('button[data-class]')), q = $('reclassQ');
    const at = rows.indexOf(document.activeElement), onFilter = document.activeElement === q;
    if (!rows.length || (at < 0 && !onFilter)) return;
    let next = at;
    if (e.key === 'ArrowDown') next = onFilter ? 0 : Math.min(rows.length - 1, at + 1);
    else if (e.key === 'ArrowUp') { if (at === 0 && q) { e.preventDefault(); q.focus(); return; } next = Math.max(0, at - 1); }
    else if (e.key === 'Home') next = 0;
    else next = rows.length - 1;
    e.preventDefault();
    rows[next].focus();
    rows[next].scrollIntoView({block: 'nearest'});
  });

  WG.openReclass = function (opener) { WG.open('win-reclass', opener); };
  WG.windowHooks['win-reclass'] = {open: function () { data = null; query = ''; draw(); return load(); }};
  WG.screens.reclass = {onState: function () { if (WG.top() && WG.top().id === 'win-reclass') return load(); }};
})();
