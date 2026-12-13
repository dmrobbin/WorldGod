/* Quick search: "/" or Ctrl+K (or the Search button in the header) opens a palette over the page. One box finds the places here, what
   you can do here, what you can do somewhere else (and walks you there), and the places further away that you know of. It reads only what
   the state already tells the player (location.exits is limited to sites the character knows; the menu is their own), so nothing unknown
   or fogged is ever listed. Up and Down choose, Enter goes or does it, Esc closes (the dialog's own close: one step). Nothing here spends
   time by itself: Enter runs the same walk or action the page's own buttons run. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const PER_GROUP_EMPTY = 6;   // with nothing typed, each group shows this many

  let rows = [];   // what is on screen now: [{id, run, off}]
  let sel = 0;

  const words = q => String(q || '').toLowerCase().split(/\s+/).filter(Boolean);
  const matches = (hay, q) => { const h = hay.toLowerCase(); return words(q).every(w => h.indexOf(w) >= 0); };

  // The entries, in groups. Each: {name, sub, tag, go, off (a reason, or ''), hay (what the query is matched against), run}
  function index() {
    const s = WG.state, loc = s && s.location;
    if (!s || !s.character || !loc) return [];
    const why = loc.shift ? WG.shiftReason(loc) : (loc.trip ? 'You are on the road.' : '');
    const goalTo = s.goal && s.goal.step && s.goal.step.kind === 'move' && s.goal.step.to ? s.goal.step.to.id : null;
    const out = [];
    const town = loc.site ? loc.site.name : '';

    // Places in this settlement
    const places = ((loc.exits && loc.exits.places) || []).map(p => {
      const time = WG.minutesText(p.beats);
      const shut = !p.open;
      return {
        name: p.name, sub: WG.pretty(p.kind) + ' · ' + time + (shut ? ' · closed now' : '') + (goalTo === p.id ? ' · your goal' : ''), tag: 'Place',
        go: shut ? 'Closed' : 'Take me there', off: why || (shut ? (p.opens_in != null ? 'Opens ' + String(p.opens).padStart(2, '0') + ':00.' : 'Closed at this hour.') : ''),
        hay: p.name + ' ' + WG.pretty(p.kind) + ' ' + p.kind, goal: goalTo === p.id,
        run: () => WG.moveTo({type: 'place', id: p.id}, 'Walking to ' + p.name)
      };
    });
    places.sort((a, b) => (b.goal ? 1 : 0) - (a.goal ? 1 : 0));   // the goal's place first
    out.push({title: town ? 'Places in ' + town : 'Places here', list: places});

    // What can be done here, and what needs a walk first
    const menu = WG.town.verbList('');
    const here = menu.filter(e => e.eligible).map(e => ({
      name: WG.town.verbName(e), sub: [(e.cost && e.cost.label), (e.time && e.time.label)].filter(Boolean).join(' · ') || 'Here', tag: 'Action', go: 'Do it', off: '',
      hay: WG.town.verbName(e) + ' ' + (e.label || '') + ' ' + e.action, run: () => runVerb(e)
    }));
    out.push({title: 'What you can do here', list: here});
    const seen = new Set();
    const elsewhere = [];
    menu.filter(e => !e.eligible && e.next_step && e.next_step.kind === 'move').forEach(e => {
      const n = e.next_step, key = JSON.stringify(n.to || n.label);
      if (seen.has(key)) return;
      seen.add(key);
      elsewhere.push({
        name: WG.town.verbName(e), sub: n.label, tag: 'Action', go: n.open === false ? 'Shut now' : 'Take me there',
        off: why || (n.open === false ? 'It is shut now. ' + n.label : ''),
        hay: WG.town.verbName(e) + ' ' + (e.label || '') + ' ' + n.label, run: () => WG.doStep(n)
      });
    });
    out.push({title: 'Needs a walk first', list: elsewhere});

    // Further away: only what the engine says this character knows
    const ex = loc.exits || {};
    const far = (ex.sites || []).map(x => ({
      name: x.name, sub: WG.pretty(x.kind) + (x.rank ? ' · rank ' + x.rank : '') + ' · ' + WG.minutesText(x.beats) + ' away' + (goalTo === x.id ? ' · your goal' : ''), tag: 'Site',
      go: 'Take me there', off: why, hay: x.name + ' ' + x.kind + ' ' + (x.rank || ''), run: () => WG.moveTo({type: 'site', id: x.id}, 'Walking to ' + x.name)
    })).concat((ex.zones || []).map(z => ({
      name: z.name || z.id, sub: (z.terrain ? WG.pretty(z.terrain) : 'Open country') + (z.dir ? ' · ' + z.dir : '') + ' · ' + WG.minutesText(z.beats) + ' away', tag: 'Zone',
      go: 'Take me there', off: why, hay: (z.name || z.id) + ' ' + (z.terrain || '') + ' ' + (z.dir || ''), run: () => WG.moveTo({type: 'zone', id: z.id}, 'Walking to ' + (z.name || z.id))
    })));
    out.push({title: 'Known further away', list: far});

    // Pages: opening one spends no time (Wait and Rest open their own windows, where the time is chosen)
    const PAGES = [['win-wait', 'Wait', 'Let time pass'], ['win-rest', 'Rest', 'Rest and recover'], ['win-travel', 'Travel and sleep', 'Routes, journeys and a bed'],
      ['win-equip', 'Equipment', 'What you wear'], ['win-pack-carried', 'Pack', 'What you carry'], ['win-journal-now', 'Journal', 'Goals, news and orders'],
      ['win-book', 'Skill book', 'Skills and classes'], ['win-party', 'Party', 'Who goes where you go'], ['win-log', 'Log', 'What has happened']];
    out.push({title: 'Open a page', cap: 3, list: PAGES.filter(x => $(x[0])).map(x => ({
      name: x[1], sub: x[2], tag: 'Page', go: 'Open', off: '', hay: x[1] + ' ' + x[2] + ' page window',
      run: () => { WG.stack.length = 0; WG.open(x[0], document.querySelector('[data-open-search]')); }
    }))});
    return out;
  }

  // An action entry runs the way its row on the page does: the row's own button is built and clicked (cards, sleep, log off and plain actions
  // all keep their handlers in WG.townClick).
  function runVerb(e) {
    const holder = document.createElement('div');
    holder.innerHTML = WG.town.verbRow(e);
    const b = holder.querySelector('button[data-interact], button[data-verb], button[data-sleep-at], button[data-log-off], button[data-card]');
    if (b) WG.townClick({target: b});
  }

  function draw() {
    const q = $('searchInput').value.trim();
    rows = [];
    let html = '';
    index().forEach(g => {
      const list = g.list.filter(x => !q || matches(x.hay, q));
      const shown = q ? list : list.slice(0, g.cap || PER_GROUP_EMPTY);
      if (!shown.length) return;
      html += '<p class="lab">' + esc(g.title) + (!q && list.length > shown.length ? ' · ' + list.length + ' (type to find the rest)' : '') + '</p><ul role="presentation">';
      shown.forEach(x => {
        const i = rows.length;
        rows.push(x);
        html += '<li role="option" id="sr' + i + '" data-i="' + i + '" aria-selected="false" class="sr-row' + (x.off ? ' off' : '') + (x.goal ? ' goal' : '') + '"' + (x.off ? ' aria-disabled="true"' : '') + '>' +
          '<span class="t"><b>' + esc(x.name) + '</b><small>' + esc(x.sub) + '</small></span><span class="tag dim">' + esc(x.tag) + '</span><span class="go">' + esc(x.go) + '</span></li>';
      });
      html += '</ul>';
    });
    if (!rows.length) html = WG.empty('Nothing matches "' + esc(q) + '"', 'Try a place, a service or an action, such as inn, rest or hunt. Only things you know of are listed.');
    const busy = WG.skipBusy ? '<p class="hint sr-note">Something is under way. Stop it first, then choose.</p>' : '';
    $('searchList').innerHTML = busy + html;
    pick(Math.min(sel, rows.length - 1), false);
  }

  function pick(i, scroll) {
    sel = Math.max(0, i);
    $('searchList').querySelectorAll('[aria-selected="true"]').forEach(x => { x.setAttribute('aria-selected', 'false'); x.classList.remove('sel'); });
    const el = $('sr' + sel);
    if (el) {
      el.setAttribute('aria-selected', 'true');
      el.classList.add('sel');
      $('searchInput').setAttribute('aria-activedescendant', el.id);
      if (scroll !== false) el.scrollIntoView({block: 'nearest'});
    } else $('searchInput').removeAttribute('aria-activedescendant');
  }

  function choose(i) {
    const x = rows[i];
    if (!x) return;
    if (x.off) { WG.toast('Not now', x.off); return; }   // the reason, and the box stays open
    close();
    x.run();
  }

  function canOpen() {
    return WG.mode() === 'play' && !WG.combatActive && !WG.pendingRunCard && !document.querySelector('dialog[open]');
  }
  function open() {
    if (!canOpen()) return false;
    WG.closeMore && WG.closeMore(false);
    $('searchInput').value = '';
    sel = 0;
    draw();
    $('searchDialog').showModal();
    $('searchInput').focus();
    return true;
  }
  function close() { if ($('searchDialog').open) $('searchDialog').close(); }
  WG.openSearch = open;

  $('searchInput').addEventListener('input', () => { sel = 0; draw(); });
  $('searchInput').addEventListener('keydown', e => {
    if (e.key === 'ArrowDown') { e.preventDefault(); if (rows.length) pick((sel + 1) % rows.length); }
    else if (e.key === 'ArrowUp') { e.preventDefault(); if (rows.length) pick((sel + rows.length - 1) % rows.length); }
    else if (e.key === 'Enter') { e.preventDefault(); choose(sel); }
  });
  $('searchList').addEventListener('click', e => { const li = e.target.closest('li[data-i]'); if (li) choose(Number(li.dataset.i)); });
  $('searchList').addEventListener('mousemove', e => { const li = e.target.closest('li[data-i]'); if (li && Number(li.dataset.i) !== sel) pick(Number(li.dataset.i), false); });
  $('searchClose').addEventListener('click', close);
  document.querySelectorAll('[data-open-search]').forEach(b => b.addEventListener('click', open));

  // "/" opens it anywhere that is not a field; Ctrl+K (or Cmd+K) opens it from anywhere.
  document.addEventListener('keydown', e => {
    const t = e.target, typing = t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable);
    const slash = e.key === '/' && !e.ctrlKey && !e.metaKey && !e.altKey && !typing;
    const ctrlK = (e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === 'k';
    if (!slash && !ctrlK) return;
    if (open()) e.preventDefault();
    else if (ctrlK && $('searchDialog').open) e.preventDefault();
  });
})();
