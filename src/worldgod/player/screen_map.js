/* The map: the character's fogged map from /api/player/map, with the places they can go to drawn on it. A place is chosen on the map
   or from the list beside it (the list is the keyboard way in); the route is drawn, and Go walks it through the one timed loop. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let map = null;        // the last /api/player/map answer
  let chosen = null;     // the place whose route is drawn: a site id from exits.sites
  let seq = 0;           // a slow answer for an old choice is dropped

  function pct(n) { return (Number(n) * 100).toFixed(2) + '%'; }

  // The map is drawn as the engine's SVG on a stage the hit targets sit over. The stage is at least 560 px wide, so on a phone the frame
  // scrolls sideways rather than squeezing the map.
  function drawMap() {
    const canvas = $('mapCanvas');
    if (!map || !map.svg) { canvas.innerHTML = ''; return; }
    const places = map.places || [];
    const hits = places.filter(p => p.can_go && p.id).map(p =>
      '<button type="button" class="map-hit' + (p.route ? ' is-route' : '') + '" tabindex="-1" aria-hidden="true" data-place="' + esc(p.id) +
      '" style="left:' + pct(p.sx) + ';top:' + pct(p.sy) + '" title="' + esc(p.name) + '"></button>').join('');
    const you = map.you && map.you.sx != null
      ? '<span class="map-you" aria-hidden="true" style="left:' + pct(map.you.sx) + ';top:' + pct(map.you.sy) + '"></span>' : '';
    canvas.innerHTML = '<div class="map-stage">' + map.svg + '<div class="map-overlay">' + you + hits + '</div></div>';
  }
  function drawList() {
    const places = (map && map.places) || [];
    const rows = places.map(p => {
      const time = p.time ? p.time.label : '';
      const small = WG.pretty(p.kind) + (p.zone_name ? ', ' + p.zone_name : '') + (p.rank ? ', rank ' + p.rank : '');
      if (p.here) return '<li class="row-plain"><span class="t"><b>' + esc(p.name) + '</b><small>' + esc(small) + '</small><small>You are here</small></span></li>';
      if (!p.can_go || !p.id) return '<li class="row-plain muted"><span class="t"><b>' + esc(p.name) + '</b><small>' + esc(small) + '</small><small>Not reachable from here</small></span></li>';
      return '<li><button type="button" class="row-btn no-icon' + (p.route ? ' is-chosen' : '') + '" data-place="' + esc(p.id) + '"' + (p.route ? ' aria-current="true"' : '') + '>' +
        '<span class="t"><b>' + esc(p.name) + '</b><small>' + esc(small) + '</small></span>' +
        '<span class="go"><span class="txt">' + esc(time ? 'Route · ' + time : 'Route') + '</span>' + WG.icon('next') + '</span></button></li>';
    });
    WG.keepFocus($('mapList'), () => { $('mapList').innerHTML = rows.length ? rows.join('') : '<li class="row-plain muted">No places are known yet.</li>'; });
  }
  function drawConfirm() {
    const box = $('mapConfirm');
    const r = map && map.route;
    if (!r) { box.hidden = true; box.innerHTML = ''; return; }
    const was = box.hidden ? null : box.dataset.to;
    box.hidden = false;
    box.dataset.to = r.to;
    box.innerHTML = '<div class="window cool"><div class="in"><div class="window-body">' +
      '<p class="lab">' + WG.icon('map') + ' Route to ' + esc(r.name) + '</p>' +
      '<p>' + esc(r.label) + '. The walk runs over the next beats, and you can stop it on the way.</p>' +
      '<div class="acts"><button type="button" class="btn primary" id="mapGo">Go · ' + esc(r.time.label) + '</button>' +
      '<button type="button" class="btn" id="mapCancel">Cancel</button></div></div></div></div>';
    if (was !== r.to) $('mapGo').focus({preventScroll: true});
  }
  // A new character's map shows only their own country's first few places; the hint says how to see more.
  function drawHere() {
    const y = map && map.you;
    const few = !!(map && (map.places || []).length <= 5);
    $('mapHere').textContent = (y ? 'You are in ' + (y.zone_name || 'the open country') + '.' : '') +
      (few ? (y ? ' ' : '') + 'Explore, ask people or buy a map to learn more.' : '');
  }
  function drawAll() { drawMap(); drawList(); drawConfirm(); drawHere(); }

  // One request per choice: the route (if any) is part of the answer, so the map, the list and the confirm line never disagree.
  async function load() {
    const n = ++seq;
    const j = await WG.get('/api/player/map?player=' + WG.PLAYER + (chosen ? '&to=' + encodeURIComponent(chosen) : '') + '&scale=auto');
    if (n !== seq) return;
    if (!j.ok) {
      chosen = null;   // the chosen place is no longer reachable: draw the map without a route
      $('mapMsg').textContent = j.error;
      $('mapMsg').className = 'msg bad';
      map = null;
      drawAll();
      return;
    }
    map = j;
    drawAll();
    drawThumb();
  }
  // The Main screen's card: the same map, small, from the same answer.
  function drawThumb() {
    const t = $('mainMapThumb');
    if (!t || !map || !map.svg) return;
    t.innerHTML = map.svg;
  }
  function choose(id) {
    chosen = id;
    $('mapMsg').textContent = '';
    $('mapMsg').className = 'msg';
    load();
  }
  async function go() {
    const id = chosen;
    if (!id) return;
    const btn = $('mapGo');
    if (btn) btn.disabled = true;
    const j = await WG.runTimed({move: {type: 'site', id: id}}, null, 'Walking');
    $('mapMsg').textContent = j.ok ? 'Done.' : j.error;
    $('mapMsg').className = 'msg ' + (j.ok ? 'good' : 'bad');
    chosen = null;
    load();
  }

  $('win-map').addEventListener('click', e => {
    if (e.target.closest('#mapGo')) { go(); return; }
    if (e.target.closest('#mapCancel')) { chosen = null; $('mapMsg').textContent = ''; load(); $('mapList').querySelector('button') && $('mapList').querySelector('button').focus(); return; }
    const b = e.target.closest('[data-place]');
    if (b && b.getAttribute('aria-disabled') !== 'true') choose(b.dataset.place);
  });
  // The Main screen's card opens the map window.
  $('view-home').addEventListener('click', e => {
    if (e.target.closest('[data-open-map]')) WG.open('win-map', e.target.closest('[data-open-map]'));
  });

  WG.windowHooks['win-map'] = {open: function () { $('mapMsg').textContent = ''; load(); }};
  WG.screens.map = {onState: function (state) { if (state.character && state.location) return load(); }};
})();
