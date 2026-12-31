/* Recruit: everyone the character could ask along from where they stand, in one list (recruit.py). Each person shows their name, level, class, rank, the gear they wear (every filled
   slot, with its grade) and the numbers that matter; pointing at or focusing a person shows the whole of it in the side pane. Ask sends the menu's own action, `ask_along`, so the
   engine's rules, and its refusals, are all that decide it: a refusal is said in the window and the window stays open. Everything comes from /api/player/recruit
   (session.recruit_view); the page works nothing out except the filter and the order the engine already sent. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const FILTER_FROM = 6;   // a filter box above the list once it has this many people

  let data = null, failure = null, query = '', caste = '', shown = null, seq = 0, busy = false;
  let note = {text: '', kind: ''};
  let hoverTimer = 0;

  const money = n => WG.trimNumber(n);
  const bar = (now, most) => {
    const cells = 10, full = most > 0 ? Math.max(0, Math.min(cells, Math.round(now / most * cells))) : 0;
    return '<span class="rq-bar" aria-hidden="true">' + Array.from({length: cells}, (_, i) => '<i' + (i < full ? ' class="on"' : '') + '></i>').join('') + '</span>';
  };
  const gearLine = p => p.slots.length ? p.slots.map(s => s.name + ' ' + s.grade).join(' \u00b7 ') : 'Nothing worn';
  const statLine = p => data.stats.map(s => s.label + ' ' + money(p.stats[s.key]) + s.unit).join(' \u00b7 ');
  const factsOf = p => (p.caste_label ? p.caste_label + ' \u00b7 ' : '') + 'Level ' + p.level + ' \u00b7 ' + p.cls_label + ' \u00b7 Rank ' + p.rank;
  const where = p => (p.here ? 'Here' : p.walk ? 'Comes in about ' + p.walk : 'Not here');
  const matches = p => (!caste || p.caste === caste) && (!query || (p.name + ' ' + p.caste_label + ' ' + p.cls_label + ' ' + p.rank + ' ' + p.slots.map(s => s.name).join(' ')).toLowerCase().indexOf(query) >= 0);
  const personOf = id => (data ? data.people : []).find(p => p.id === id);
  const full = () => data && data.party.room <= 0;

  function rowHtml(p) {
    const can = p.ask.ok && !busy;
    return '<li class="rq-row' + (p.ask.ok ? '' : ' off') + '" data-person="' + esc(p.id) + '">' +
      '<button type="button" class="rq-name" data-pick="' + esc(p.id) + '" data-fkey="nm-' + esc(p.id) + '" aria-describedby="rqDetail">' +
        '<span class="rq-who"><b>' + esc(p.name) + '</b><span class="rq-facts">' + esc(factsOf(p)) + ' \u00b7 <span class="rq-where' + (p.here ? ' here' : '') + '">' + esc(where(p)) + '</span></span></span>' +
        '<span class="rq-gear">' + esc(gearLine(p)) + '</span>' +
        '<span class="rq-stats">' + esc(statLine(p)) + '</span></button>' +
      '<span class="rq-act">' + (can ? '<button type="button" class="btn sm primary" data-ask="' + esc(p.id) + '" data-fkey="ask-' + esc(p.id) + '" aria-label="Ask ' + esc(p.name) + ' to come along">Ask</button>'
        : '<span class="rq-shut">' + (p.ask.ok ? 'Asking...' : 'Party full') + '</span>') + '</span></li>';
  }
  function listHtml() {
    const rows = data.people.filter(matches);
    if (!data.people.length) return '';
    if (!rows.length) return '<p class="hint rq-none">No one matches "' + esc(query) + '".</p>';
    return '<ul class="rq-list" role="list">' + rows.map(rowHtml).join('') + '</ul>';
  }
  function partyHtml() {
    const pt = data.party;
    return '<h3 class="cmd-group-t">Your party</h3><div class="rq-side-in"><p class="rq-size"><b>' + pt.size + '</b> of ' + pt.max + (pt.room <= 0 ? ' \u00b7 full' : ' \u00b7 room for ' + pt.room) + '</p>' +
      '<p class="muted rq-limit">Limit ' + pt.max + ': ' + pt.base + ' + leadership ' + pt.leadership + '.' + (pt.why ? ' <span class="rq-why">' + esc(pt.why) + '</span>' : '') + '</p>' +
      '<p class="muted">You' + (pt.members.length ? ' and ' + esc(pt.members.map(m => m.name).join(', ')) : ' alone') + '. A dungeon takes at least ' + pt.min + '.</p>' +
      '<p class="muted">Asking costs ' + (data.terms.fee > 0 ? money(data.terms.fee) + ' coin' : 'nothing') + (data.terms.beats > 0 ? ' and takes some time' : ' and takes no time') +
      '. They go where you go until you part ways.</p></div>';
  }
  function detailHtml() {
    const p = shown ? personOf(shown) : null;
    if (!p) return '<h3 class="cmd-group-t">Details</h3><div class="rq-side-in"><p class="hint">Point at someone, or move to them, to see all they wear and carry.</p></div>';
    const slots = p.slots.length ? '<ul class="rq-slots">' + p.slots.map(s => '<li><span class="k">' + esc(s.label) + '</span><span class="v">' + esc(s.name) + ' <b>' + esc(s.grade) + '</b>' +
      '<small class="muted">' + esc(s.bonus.text) + (s.trait ? ' \u00b7 ' + esc(s.trait) : '') + '</small></span></li>').join('') + '</ul>' : '<p class="muted">Nothing worn.</p>';
    return '<h3 class="cmd-group-t">Details</h3><div class="rq-side-in"><p><b>' + esc(p.name) + '</b><small class="muted"> ' + esc(factsOf(p)) + '</small></p>' +
      '<p class="muted">' + esc(where(p)) + ' \u00b7 ' + esc(p.fit_label) + '</p>' +
      '<p class="rq-vit"><span class="k">HP</span> ' + bar(p.hp, p.max_hp) + ' <span class="n">' + esc(money(p.hp)) + ' / ' + esc(money(p.max_hp)) + '</span></p>' +
      (p.max_mp > 0 ? '<p class="rq-vit"><span class="k">MP</span> ' + bar(p.mp, p.max_mp) + ' <span class="n">' + esc(money(p.mp)) + ' / ' + esc(money(p.max_mp)) + '</span></p>' : '') +
      '<p class="rq-nums">' + data.stats.map(s => '<span><span class="k">' + esc(s.label) + '</span> ' + esc(money(p.stats[s.key])) + esc(s.unit) + '</span>').join('') + '</p>' +
      '<p class="lab">Wears</p>' + slots + '</div>';
  }
  function topHtml() {
    const refused = data.refusal ? '<p class="rq-empty-why">' + esc(data.refusal.charAt(0).toUpperCase() + data.refusal.slice(1)) + '.</p>' : '';
    const n = data.people.length;
    const count = n ? '<p class="rq-count"><b>' + n + '</b> ' + (n === 1 ? 'person' : 'people') + ' you could ask here' + (full() ? ' \u00b7 your party is full, so every ask is refused until someone parts ways' : '') + '</p>' : '';
    const many = n >= FILTER_FROM;
    const present = (data.castes || []).filter(c => data.people.some(p => p.caste === c.id));
    const chips = present.length > 1 ? '<div class="rq-castes" role="group" aria-label="Show">' + [{id: '', label: 'Everyone'}].concat(present).map(c =>
      '<button type="button" class="btn sm' + (caste === c.id ? ' on' : '') + '" data-caste="' + esc(c.id) + '" aria-pressed="' + (caste === c.id) + '">' + esc(c.label) + ' <b>' +
      (c.id ? data.people.filter(p => p.caste === c.id).length : n) + '</b></button>').join('') + '</div>' : '';
    return refused + count + chips +
      (many ? '<label class="rq-filter"><span class="lab">Filter people</span><input type="search" id="rqQ" data-fkey="rq-q" autocomplete="off" placeholder="A name, a class, a rank or a piece of gear" value="' + esc(query) + '"></label>' : '') +
      (note.text ? '<p class="rq-note ' + note.kind + '" role="' + (note.kind === 'bad' ? 'alert' : 'status') + '">' + esc(note.text) + '</p>' : '');
  }
  function draw() {
    const box = $('recruit');
    if (failure) { box.innerHTML = '<div class="window-body">' + WG.empty('The list could not be read', failure) + '<p><button type="button" class="btn sm" data-retry>Try again</button></p></div>'; return; }
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    if (data.refusal) { box.innerHTML = '<div class="window-body">' + WG.empty('No one can be asked from here', data.refusal.charAt(0).toUpperCase() + data.refusal.slice(1) + '. Companions are asked at the ' + data.where + '.') + '</div>'; return; }
    box.innerHTML = '<div class="rq-top" id="rqTop">' + topHtml() + '</div>' +
      '<div class="rq-body"><div class="rq-main" id="rqMain">' + (data.people.length ? listHtml() : WG.empty('No one here is free to come along', data.empty)) + '</div>' +
      '<aside class="rq-side"><section class="rq-panel" aria-label="Your party">' + partyHtml() + '</section><section class="rq-panel" id="rqDetail" aria-live="polite">' + detailHtml() + '</section></aside></div>';
  }
  function redraw() {
    const scroller = $('recruit').closest('.panel-body'), top = scroller ? scroller.scrollTop : 0;
    WG.keepFocus($('recruit'), draw);
    if (scroller && top) scroller.scrollTop = top;
  }
  function redrawList() {   // typing in the filter: only the list changes, so the box keeps its caret
    const main = $('rqMain');
    if (main && data && data.people.length) main.innerHTML = listHtml();
  }
  function show(id) {
    if (!data || id === shown) return;
    shown = id;
    const box = $('rqDetail');
    if (box) box.innerHTML = detailHtml();
  }

  async function load() {
    const mine = ++seq;
    let j;
    try { j = await WG.get('/api/player/recruit?player=' + WG.PLAYER); } catch (error) { j = {ok: false, error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (!j.ok) { failure = j.error || 'It could not be read.'; data = null; } else { failure = null; data = j; if (shown && !personOf(shown)) shown = null; }
    redraw();
  }

  async function ask(id) {
    if (busy || !data) return;
    const p = personOf(id), rows = Array.from(document.querySelectorAll('#recruit button[data-pick]')), at = rows.findIndex(b => b.dataset.pick === id);
    if (!p) return;
    busy = true;
    note = {text: '', kind: ''};
    redraw();
    const r = await WG.interactNow('ask_along', id, {});
    busy = false;
    if (r.ok) note = {text: (r.text || p.name + ' comes along') + '', kind: 'good'};
    else { const why = (r.error || 'that could not be done').replace(/[.\s]*$/, ''); note = {text: (why.indexOf(p.name) >= 0 ? why.charAt(0).toUpperCase() + why.slice(1) : p.name + ': ' + why) + '. Nothing changed.', kind: 'bad'}; }
    await load();
    const names = Array.from(document.querySelectorAll('#recruit button[data-pick]'));   // the person left the list (or stayed, refused): focus the one now in their place
    const target = names.find(b => b.dataset.pick === id) || names[Math.min(Math.max(at, 0), names.length - 1)] || document.getElementById('rqQ');
    if (target) target.focus({preventScroll: true});
  }

  const box = $('recruit');
  box.addEventListener('click', e => {
    const t = e.target.closest('button');
    if (!t) return;
    if (t.dataset.retry !== undefined) { failure = null; data = null; draw(); load(); return; }
    if (t.dataset.ask) { ask(t.dataset.ask); return; }
    if (t.dataset.caste !== undefined) { caste = t.dataset.caste; redraw(); return; }
    if (t.dataset.pick) show(t.dataset.pick);
  });
  box.addEventListener('input', e => { if (e.target.id === 'rqQ') { query = e.target.value.trim().toLowerCase(); redrawList(); } });
  box.addEventListener('mouseover', e => {
    const b = e.target.closest('button[data-pick]');
    if (!b || b.dataset.pick === shown) return;
    clearTimeout(hoverTimer);
    hoverTimer = setTimeout(() => show(b.dataset.pick), 90);
  });
  box.addEventListener('focusin', e => { const b = e.target.closest('button[data-pick]'); if (b) show(b.dataset.pick); });
  // The people are a list: Up and Down walk the names, Home and End jump, and the filter box is one step above the first.
  box.addEventListener('keydown', e => {
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
    const names = Array.from(box.querySelectorAll('button[data-pick]')), q = $('rqQ');
    const at = names.indexOf(document.activeElement), onFilter = document.activeElement === q;
    if (!names.length || (at < 0 && !onFilter)) return;
    if (onFilter && (e.key === 'Home' || e.key === 'End')) return;   // the box's own caret keys
    let next = at;
    if (e.key === 'ArrowDown') next = onFilter ? 0 : Math.min(names.length - 1, at + 1);
    else if (e.key === 'ArrowUp') { if (at === 0 && q) { e.preventDefault(); q.focus(); return; } next = Math.max(0, at - 1); }
    else if (e.key === 'Home') next = 0;
    else next = names.length - 1;
    e.preventDefault();
    names[next].focus();
    names[next].scrollIntoView({block: 'nearest'});
  });

  // The Recruit row opens the window. Escape and Back close it, as for any window, and focus goes back to the row.
  WG.openRecruit = function (entry, opener) { WG.open('win-recruit', opener); };
  WG.windowHooks['win-recruit'] = {open: function () {
    data = null; failure = null; query = ''; caste = ''; shown = null; busy = false; note = {text: '', kind: ''};
    draw();
    return load();
  }};
  WG.screens.recruit = {onState: function () { if (WG.top() && WG.top().id === 'win-recruit' && !busy) return load(); }};
})();
