/* The Main screen: the default view in adventure mode. The character's status, where they are, the most useful actions here (the
   top few, with a link to the whole place), the places nearby with the search, and the routes further afield. The detailed windows
   stay in the menu bar. It draws with the helpers in screen_location (WG.town), so a verb, a refusal with its next step, a walk and
   the timed loop look and behave the same as on the place screen. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const TOP_ACTIONS = 5;      // the actions shown here; "All actions" opens the place
  const ANYWHERE_ROWS = 3;    // in a room, the unnumbered other actions (anywhere and elsewhere) under the numbered ones
  const STATIONS = 6;         // the stations on a place's map: the list beside it shows as many rows
  const NEARBY = 6;           // the places shown here; "All places" opens the place

  // A zone has a name from the engine when it has one; until then, its id.
  function zoneName(z) { return z.name || z.id; }
  // Actions that matter most at a glance come first (collecting finished work), then whatever is open, then taking off gear (open, but
  // not a thing to do first), then the refusals.
  function topActions(s, loc) {
    const menu = WG.town.verbList('');   // the same deduped list the place screen shows
    const goal = s.goal && s.goal.step && s.goal.step.kind === 'action' ? s.goal.step.action : null;
    // taking off gear and parting ways are open but never the thing to do first: they sink below what the place is for
    const rank = e => (e.action === 'collect_gear' ? 0 : e.eligible ? (e.action === 'stow_piece' || e.action === 'part_ways' ? 2 : e.action === goal ? 0.5 : 1) : 3);
    // inside a place the map's stations come first, in the server's classes (placemap.slot_of): the place's own services, then the jobs here,
    // then the anywhere-actions, which get no station. Within a class the goal's action leads, then finished work to collect, then what is open,
    // then what is locked (a locked service still has its station, so the player sees what the place offers).
    const room = !!(loc && loc.map && loc.map.kind === 'interior');
    const tier = e => (e.slot === 'service' ? 0 : e.slot === 'job' ? 1 : 2);
    const roomRank = e => (tier(e) === 2 ? rank(e) : e.action === goal ? 0 : e.action === 'collect_gear' ? 0.5 : e.eligible ? 1 : 3);
    // the engine lists one entry per person for some actions (twelve "Ask X to come along"): the first of each kind come before the second of any,
    // so a short list shows what there is to do here rather than one action twelve times
    const seen = {};
    return menu.map((e, i) => ({e: e, i: i, n: (seen[e.action] = (seen[e.action] == null ? 0 : seen[e.action] + 1))}))
      .sort((a, b) => (room ? tier(a.e) - tier(b.e) || roomRank(a.e) - roomRank(b.e) : rank(a.e) - rank(b.e)) || (a.e.action === 'hunt_wild' || b.e.action === 'hunt_wild' ? 0 : a.n - b.n) || a.i - b.i).map(x => x.e);
  }

  // ---- Status -----------------------------------------------------------------------------------------------------
  function drawStatus(s) {
    const c = s.character, n = WG.liveNumbers(s.numbers), box = $('mainStatus');   // live: during a fight, HP and MP follow the played event
    const xpSpan = n.xp.next == null ? 1 : n.xp.next - n.xp.level_start;
    const toNext = n.xp.to_next == null ? 'Top level' : Math.round(n.xp.to_next * 10) / 10 + ' xp to level ' + (n.level + 1);
    box.innerHTML =
      '<p class="status-name"><b>' + esc(c.name) + '</b> <span class="muted">' + esc(WG.kindText(c)) + ' · level ' + esc(n.level) +
      ' · rank ' + esc(n.rank) + '</span></p>' +
      WG.meter('HP', 'Hit points', 'hp', n.hp.now, n.hp.max, 'heart') +
      WG.meter('MP', 'Mana', 'mp', n.mp.now, n.mp.max, 'drop') +
      WG.meter('XP', 'Experience into this level', 'xp', n.xp.now - n.xp.level_start, xpSpan, 'diamond') +
      '<p class="status-foot"><span><b class="num">' + esc(WG.purse(n.coin)) + '</b> coin</span><span class="muted">' + esc(toNext) + '</span></p>';
  }

  // ---- Where you are ----------------------------------------------------------------------------------------------
  // The trail comes from the engine (location.trail): each level out to here is a walk with its real time, or nothing to walk. A crumb with a
  // walk is a button that takes you out to that level (the same walk and the same stops as any other: WG.moveTo). Back is the one step out of a
  // building, to the square. Esc does not do it: Esc only closes things, and a walk costs game time.
  const KIND = {region: 'Region', zone: 'Zone', town: 'Town', site: 'Site'};
  function drawWhere(loc) {
    const p = loc.place, trail = loc.trail || [];
    const why = loc.shift ? WG.shiftReason(loc) : (loc.trip ? 'You are on the road.' : '');
    const town0 = trail.find(t => t.kind === 'town' || t.kind === 'site');
    const crumb = t => {
      const kind = t.kind === 'place' ? ((p && (p.label || WG.pretty(p.kind))) || 'Place') : KIND[t.kind];
      // a place whose kind is its name ("Square") says it once
      const small = kind.toLowerCase() === String(t.name).toLowerCase() ? '' : '<small class="k">' + esc(kind) + '</small>';
      // a settlement's zone has the settlement's name: the zone crumb then says what it is (the country round it)
      if (t.kind === 'zone' && town0 && town0.name === t.name) t = Object.assign({}, t, {name: 'Around ' + t.name});
      if (t.here) return '<li><span class="here" aria-current="location">' + esc(t.name) + '</span>' + small + '</li>';
      if (!t.go) return '<li><span class="far">' + esc(t.name) + '</span>' + small + '</li>';
      const time = t.go.time ? t.go.time.label : WG.minutesText(t.go.beats);
      return '<li><button type="button" class="crumb" data-trail-go="' + esc(JSON.stringify(t.go.to)) + '" data-trail-name="' + esc(t.name) + '" data-fkey="tr-' + esc(t.kind) + '"' +
        (why ? ' aria-disabled="true"' : '') + ' title="' + esc((why || 'Walk out to ' + t.name) + ' (' + time + ')') + '" aria-label="' + esc('Go out to ' + t.name + ', ' + time + (why ? '. ' + why : '')) + '">' +
        esc(t.name) + '</button>' + small + '<small class="tm">' + esc(time) + '</small></li>';
    };
    const town = trail.find(t => t.kind === 'town' || t.kind === 'site');
    const back = p && town && town.go ? town : null;   // inside a building: one step out is the square
    const backTime = back ? (back.go.time ? back.go.time.label : WG.minutesText(back.go.beats)) : '';
    const facts = [];
    if (p) facts.push(p.home ? 'A home' : 'Open ' + String(p.opens).padStart(2, '0') + ':00 to ' + String(p.closes).padStart(2, '0') + ':00');
    else facts.push('Out in the open');
    if (loc.zone && loc.zone.terrain) facts.push(WG.pretty(loc.zone.terrain));
    const html =
      '<button type="button" class="btn quiet sm trail-back" data-fkey="tr-back"' + (back && !why ? ' data-trail-go="' + esc(JSON.stringify(back.go.to)) + '" data-trail-name="' + esc(back.name) + '"' : ' aria-disabled="true"') +
      ' title="' + esc(back ? (why || 'Back out to ' + back.name + ' (' + backTime + ')') : 'Nothing to step back to here') + '"' +
      (back ? ' aria-label="' + esc('Back out to ' + back.name + ', ' + backTime + (why ? '. ' + why : '')) + '"' : '') + '>' + WG.icon('back') + ' Back' +
      (back ? '<span class="tm">' + esc(backTime) + '</span>' : '') + '</button>' +
      '<ol class="trail">' + trail.filter(t => t.kind !== 'region' || !loc.site).map(crumb).join('') + '</ol>' +
      '<span class="where-facts">' + esc(facts.join(' · ')) + '</span>';
    WG.keepFocus($('mainWhere'), () => { $('mainWhere').innerHTML = html; });
  }
  $('mainWhere').addEventListener('click', e => {
    const b = e.target.closest('[data-trail-go]');
    if (!b || b.getAttribute('aria-disabled') === 'true') return;
    WG.moveTo(JSON.parse(b.dataset.trailGo), 'Walking to ' + b.dataset.trailName);
  });

  // ---- What you can do here ---------------------------------------------------------------------------------------
  function drawActions(s, loc) {
    const box = $('mainActions');
    WG.keepFocus(box, () => {
      // inside a place the map has up to six stations, one per service or job: the numbered rows are exactly those, so row n is station n.
      // The anywhere-actions follow, unnumbered (they are in the list, not on the map)
      const room = !!(loc.map && loc.map.kind === 'interior'), ranked = topActions(s, loc);
      const list = room ? ranked.filter(e => e.slot === 'service' || e.slot === 'job').slice(0, STATIONS) : ranked.slice(0, TOP_ACTIONS);
      const anywhere = room ? ranked.filter((e, i) => e.slot !== 'service' && e.slot !== 'job' && ranked.findIndex(x => x.action === e.action) === i).slice(0, ANYWHERE_ROWS) : [];   // one row per kind: "All actions" has the rest
      WG.mainActionList = list;
      let html = loc.place
        ? (list.length ? '<ul class="rows indexed">' + list.map(WG.town.verbRow).join('') + '</ul>'
          : room && anywhere.length ? '' : '<p class="hint">Nothing to do here right now.</p>')
        : '<p class="hint">You are out in the open. Walk to a place to act there.</p>';
      if (anywhere.length) html += '<p class="lab main-anywhere">Other actions</p><ul class="rows">' + anywhere.map(WG.town.verbRow).join('') + '</ul>';
      html += '<div class="acts main-more"><button type="button" class="btn sm" data-open-place="1">All actions →</button></div>';
      html += '<div class="main-wait"><p class="lab">Let time pass</p><div class="acts">' +
        '<button type="button" class="btn" data-fkey="main-wait" data-open-wait="1">' + WG.icon('clock') + 'Wait</button>' +
        '<button type="button" class="btn" data-fkey="main-rest" data-open-rest="1">' + WG.icon('heart') + 'Rest</button></div></div>';
      box.innerHTML = html;
      Array.from(box.querySelectorAll('ul.rows.indexed > li')).forEach((li, i) => { li.dataset.for = 'st-' + (i + 1); });   // row n and station n light each other
    });
  }

  // ---- Nearby in this town: the search, then the places ------------------------------------------------------------
  function drawNearby(loc) {
    const box = $('mainNearby');
    const wild = !loc.place && loc.map && loc.map.kind === 'wild';
    $('mainNearbyTitle').textContent = wild ? 'Nearby' : 'Places here';
    WG.keepFocus(box, () => {
      if (WG.town.query()) { box.innerHTML = WG.town.results(loc); return; }
      if (wild) {   // out in the open: the sites of this country, the same ones the map shows
        const why = loc.shift ? WG.shiftReason(loc) : '';
        const tiles = loc.map.tiles.filter(t => !t.here);
        box.innerHTML = tiles.length ? '<ul class="rows">' + tiles.map(t => goRow('site', t.id, t.name, WG.pretty(t.kind) + (t.rank ? ', rank ' + t.rank : '') + ', ' + (t.time ? t.time.label : WG.minutesText(t.beats)) + ' away', t.beats, why)).join('') + '</ul>'
          : '<p class="hint">No place in this country is known to you yet. The routes out are on the map.</p>';
        return;
      }
      const all = WG.town.groupedPlaces(loc).reduce((acc, g) => acc.concat(g.list), []);
      const open = all.filter(p => p.open), shut = all.filter(p => !p.open);
      const shown = open.concat(shut).slice(0, NEARBY);
      box.innerHTML = shown.length
        ? '<ul class="rows indexed">' + shown.map(p => WG.town.placeRow(p, loc)).join('') + '</ul>' +
          (all.length > NEARBY ? '<div class="acts"><button type="button" class="btn sm" data-open-place="all">All places · ' + all.length + '</button></div>' : '')
        : '<p class="hint">No other places in this settlement.</p>';
    });
  }

  // ---- Further afield: other zones and sites, with the time to walk --------------------------------------------
  // A way to somewhere else (a site or a neighbouring zone): the row, with the walk's time, or why not now.
  function goRow(type, id, name, small, beats, why) {
    return '<li data-for="' + esc(id) + '"><button type="button" class="row-btn no-icon"' + (why ? ' aria-disabled="true"' : '') + ' data-go-type="' + esc(type) + '" data-go-id="' + esc(id) +
      '" data-go-name="' + esc(name) + '"><span class="t"><b>' + esc(name) + '</b><small>' + esc(small) + '</small>' +
      (why ? '<small class="reason">' + esc(why) + '</small>' : '') + '</span>' +
      '<span class="go"><span class="txt">' + (why ? 'Not now' : 'Go · ' + esc(WG.minutesText(beats))) + '</span>' + WG.icon(why ? 'lock' : 'next') + '</span></button></li>';
  }
  WG.goRow = goRow;
  function drawFar(s, loc) {
    const box = $('mainFar');
    const ex = loc.exits || {};
    const onShift = !!loc.shift;
    const why = onShift ? WG.shiftReason(loc) : '';
    const row = (type, id, name, small, beats) => goRow(type, id, name, small, beats, why);
    const sites = (ex.sites || []).map(x => row('site', x.id, x.name, WG.pretty(x.kind), x.beats));
    const zones = (ex.zones || []).map(z => row('zone', z.id, zoneName(z), (z.terrain ? WG.pretty(z.terrain) : 'Open country') + (z.dir ? ' · ' + z.dir : ''), z.beats));
    const rows = sites.concat(zones);
    WG.keepFocus(box, () => {
      box.innerHTML = (rows.length ? '<ul class="rows">' + rows.join('') + '</ul>' : '<p class="hint">No routes out of here are known yet.</p>') +
        '<div class="acts main-more"><button type="button" class="btn sm" data-open-travel="1">Travel and sleep</button></div>';
    });
  }

  // ---- Dungeons: the ones you know, how far, and the way in (the party and Enter are in the Dungeons window) ----------
  // What the way forward into a dungeon is called on its row: the sign-on first, the companions, or the walk to the mouth.
  function dungeonVerb(n) {
    if (!n) return 'Prepare';
    if (n.kind === 'action' && n.action === 'sign_on_guild') return 'Sign on first';
    if (/^Sign on/.test(n.label || '')) return 'Sign on first';
    if (/^Find companions/.test(n.label || '')) return 'Find companions';
    return n.kind === 'move' ? 'Go there' : 'Prepare';
  }
  // The way out of a dungeon's mouth: the walk to the country round it (the zone crumb of the trail), else one level out.
  function leaveStep(loc) {
    const trail = (loc && loc.trail) || [];
    return trail.filter(t => t.go && (t.kind === 'zone' || t.kind === 'site')).sort((a, b) => (a.kind === 'zone' ? 0 : 1) - (b.kind === 'zone' ? 0 : 1))[0] || null;
  }
  // The card for the dungeon you stand at: what it is, then the three things to do about it, all one press away.
  function hereCard(x, loc) {
    const small = (x.where ? x.where : '') + ' · you are at its mouth' + (x.inside ? ' · about ' + x.inside.label + ' inside' : '') + (x.taken ? ' · taken by another party' : '');
    const out = leaveStep(loc), why = loc && loc.shift ? WG.shiftReason(loc) : '';
    const time = out ? (out.go.time ? out.go.time.label : WG.minutesText(out.go.beats)) : '';
    return '<div class="dg-here"><p class="t"><b>' + esc(WG.pretty(x.theme)) + '</b><small>' + esc(small) + '</small>' + (x.can_enter ? '' : '<small class="reason">' + esc(x.why_not) + '</small>') + '</p>' +
      '<div class="acts">' +
      '<button type="button" class="btn primary" data-fkey="md-' + esc(x.id) + '" data-dungeon="' + esc(x.id) + '">' + esc(x.can_enter ? 'Enter' : dungeonVerb(x.next_step)) + '</button>' +
      '<button type="button" class="btn" data-fkey="md-party" data-open-party="1">Party</button>' +
      (out ? '<button type="button" class="btn quiet" data-fkey="md-leave" data-trail-go="' + esc(JSON.stringify(out.go.to)) + '" data-trail-name="' + esc(out.name) + '"' + (why ? ' aria-disabled="true"' : '') +
        ' title="' + esc((why || 'Walk out to ' + out.name) + ' (' + time + ')') + '">Leave<span class="tm">' + esc(time) + '</span></button>' : '') +
      '</div>' +
      (!x.can_enter && x.next_step && x.next_step.kind !== 'info' ? '<div class="acts"><button type="button" class="btn sm" data-dstep="' + esc(JSON.stringify(x.next_step)) + '">' + esc(x.next_step.label) + '</button></div>' : '') +
      '</div>';
  }
  WG.drawMainDungeons = function () {
    const d = WG.dungeonData, box = $('mainDungeons');
    if (!d || !box) return;
    setContext();
    WG.keepFocus(box, () => {
      if (!d.dungeons.length) {
        box.innerHTML = '<p class="hint">No dungeon is known to you yet. Read the notice board at the guild hall, or ask about rumours at an inn.</p>' +
          (d.next_step && d.next_step.kind !== 'info' ? '<div class="acts"><button type="button" class="btn primary" data-dstep="' + esc(JSON.stringify(d.next_step)) + '">' + esc(d.next_step.label) + '</button></div>' : '');
        return;
      }
      // the one you stand at leads, with its options on the card (enter, the party, leave); the rest follow as rows
      const mouth = d.dungeons.find(x => x.here), loc = WG.state && WG.state.location;
      const lead = mouth ? hereCard(mouth, loc) : '';
      box.innerHTML = lead + (d.dungeons.length > (mouth ? 1 : 0) ? '<ul class="rows">' : '<ul hidden>') + d.dungeons.filter(x => x !== mouth).map(x => {
        const at = !!x.here;
        const small = (x.where ? x.where : '') + (at ? ' · you are at its mouth' : x.time ? ' · ' + x.time.label + ' away' : '') + (x.inside ? ' · about ' + x.inside.label + ' inside' : '') + (x.taken ? ' · taken by another party' : '');
        const verb = x.can_enter ? 'Enter' : dungeonVerb(x.next_step);
        return '<li><button type="button" class="row-btn no-icon" data-fkey="md-' + esc(x.id) + '" data-dungeon="' + esc(x.id) + '"><span class="t"><b>' + esc(WG.pretty(x.theme)) + '</b><small>' + esc(small) + '</small>' +
          (x.can_enter ? '' : '<small class="reason">' + esc(x.why_not) + '</small>') + '</span><span class="go"><span class="txt">' + esc(verb) + '</span>' + WG.icon('next') + '</span></button>' +
          (!x.can_enter && x.next_step && x.next_step.kind !== 'info' ? '<div class="acts"><button type="button" class="btn sm" data-dstep="' + esc(JSON.stringify(x.next_step)) + '">' + esc(x.next_step.label) + '</button></div>' : '') + '</li>';
      }).join('') + '</ul>' + (WG.partyWaitStep && WG.partyWaitStep() ? '<div class="acts"><button type="button" class="btn primary" data-dstep="' + esc(JSON.stringify(WG.partyWaitStep())) + '">' + esc(WG.partyWaitStep().label) + '</button></div>' : '') + '<p class="hint">Enter opens the party screen: choose who goes with you, send for them, then go in.</p>';
    });
  };
  $('mainDungeons').addEventListener('click', async e => {
    const lv = e.target.closest('[data-trail-go]');
    if (lv) { if (lv.getAttribute('aria-disabled') !== 'true') WG.moveTo(JSON.parse(lv.dataset.trailGo), 'Walking to ' + lv.dataset.trailName); return; }
    const pt = e.target.closest('[data-open-party]');
    if (pt) { WG.open('win-party', pt); return; }
    const b = e.target.closest('[data-dungeon]');
    if (b) { WG.chooseDungeon(b.dataset.dungeon, b); return; }
    const s = e.target.closest('[data-dstep]');
    if (s) { s.setAttribute('aria-busy', 'true'); await WG.doStep(JSON.parse(s.dataset.dstep)); s.removeAttribute('aria-busy'); }
  });

  // ---- Equipment: a small figure with a marker on each body point (solid: worn; hollow: empty; dashed: empty and wanted by the class),
  // the four accessories as chips, and the wanted slots that are empty. A marker or a chip opens the Equipment window on that slot.
  // The figure, the markers and the chips are drawn by screen_equip.js (WG.paperDoll), which owns the slot positions.
  function drawEquip() {
    const box = $('mainEquip');
    const pd = WG.paperDoll;
    if (!box || !pd || !WG.state || !WG.state.character) return;
    $('mainEquipTitle').textContent = WG.isMonster() ? 'Mutations' : 'Equipment';
    if (WG.isMonster()) {   // a monster has its body's parts where a human has gear (screen_mutations.js)
      WG.keepFocus(box, () => { box.innerHTML = WG.screens.mutations.mainCard(); });
      return;
    }
    const c = pd.mainCard();
    WG.keepFocus(box, () => {
      box.innerHTML = '<p class="hint">' + c.worn + ' of ' + c.total + ' slots worn.' +
        (c.wantedEmpty ? (c.wantedEmpty.length ? ' Wanted and empty: ' + esc(c.wantedEmpty.join(', ')) + '.' : ' Nothing your class wants is empty.') : '') + '</p>' +
        '<div class="pd-mini"><div class="pd-chips" role="group" aria-label="All gear slots">' + c.chips + '</div>' +
        '<div class="acts"><button type="button" class="btn" data-fkey="me-open" data-equip-open="">Open Equipment</button></div></div>';
    });
  }
  WG.drawMainEquip = drawEquip;
  $('mainEquip').addEventListener('click', e => {
    const b = e.target.closest('[data-equip-open]');
    if (b) WG.equipOpen(b.dataset.equipOpen || null, b);
  });

  // The whole Main screen. Called after every state change, with the place screen, by WG.drawLocation.
  WG.drawStatus = function () { if (WG.state && WG.state.character && WG.state.numbers) drawStatus(WG.state); };   // the fight redraws it as each event is shown

  // What the player stands at decides which card leads the right column (player.css, #view-home[data-ctx]): the mouth of a dungeon, a room
  // with services, the town square, or the open country. Drawn with the Main screen and again when the dungeons arrive.
  function setContext() {
    const loc = WG.state && WG.state.location, d = WG.dungeonData, root = $('view-home');
    if (!loc || !root) return;
    root.dataset.ctx = d && d.dungeons.some(x => x.here) ? 'dungeon' : loc.map && loc.map.kind === 'interior' ? 'room' : loc.place ? 'town' : 'wild';
  }
  WG.drawMain = function () {
    const s = WG.state;
    const loc = s && s.location;
    if (!s || !s.character || !loc) return;
    WG.town.beginBox();
    drawStatus(s);
    drawWhere(loc);
    drawActions(s, loc);
    drawNearby(loc);
    drawFar(s, loc);
    drawEquip();
    setContext();
    WG.placeMap.draw(loc);
  };

  // A phone reads the map and the lists first: the gear card starts folded (it is one tap away, and the slots are still in the Equipment window).
  if (window.matchMedia && window.matchMedia('(max-width: 760px)').matches) document.querySelector('.main-equip').removeAttribute('open');

  // The Main screen's clicks are the place's clicks (walk, act, next step, wait, open the place or travel).
  $('view-home').addEventListener('click', e => WG.townClick(e));
  $('win-place').addEventListener('click', e => WG.townClick(e));
  $('townSearch').addEventListener('input', () => WG.town.search($('townSearch').value));
  // Esc in the search box clears it: one step back, and the box is empty again (a second Esc then does what Esc does on the page).
  $('townSearch').addEventListener('keydown', e => {
    if (e.key === 'Escape' && $('townSearch').value) { e.preventDefault(); e.stopPropagation(); $('townSearch').value = ''; WG.town.search(''); }
  });
})();
