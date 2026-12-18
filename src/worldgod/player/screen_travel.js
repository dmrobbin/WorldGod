/* Travel and sleep: choose where the character goes (one trip, taken over the beats), see a trip in progress, go to bed at an
   inn or at home, or wake. Everything comes from /api/player/travel; the engine decides what is allowed and says why not. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let view = null;   // the last /api/player/travel answer

  // A beat is a number of in-game minutes (six, from the engine), so a trip's length is beats times that.
  function timeOf(beats) {
    const mins = Math.round(beats * ((view && view.minutes_per_beat) || 6));
    if (mins < 1) return 'now';
    const h = Math.floor(mins / 60), m = mins % 60;
    return [h ? h + ' h' : '', m ? m + ' min' : ''].filter(Boolean).join(' ');
  }
  function labelOf(to) {
    const ex = (view && view.exits) || {};
    if (to.type === 'place') { const p = (ex.places || []).find(x => x.id === to.id); return p ? p.name : WG.pretty(to.id); }
    if (to.type === 'home') { const h = (ex.homes || []).find(x => x.person === to.id); return h ? 'the door of ' + h.name : 'a home'; }
    if (to.type === 'site') { const s = (ex.sites || []).find(x => x.id === to.id); return s ? s.name : WG.pretty(to.id); }
    if (to.type === 'zone') { const z = (ex.zones || []).find(x => x.id === to.id); return z ? 'the ' + z.terrain : 'open country'; }
    return 'somewhere';
  }
  function drawHere() {
    const box = $('travelHere');
    if (!view || !view.available) { box.textContent = 'Create a character to travel.'; return; }
    const h = view.here || {};
    box.textContent = 'You are ' + (h.place ? 'at ' + h.place : 'out in the open') + (h.site ? ', ' + h.site : '') + '.';
  }
  function drawTrip() {
    const box = $('travelTrip');
    if (!view || !view.trip) { box.innerHTML = ''; return; }
    const left = view.trip.beats_left;
    box.innerHTML = '<div class="window cool"><div class="in"><div class="window-body">' +
      '<p class="lab">' + WG.icon('map') + ' On the road</p>' +
      '<p>Heading to ' + esc(labelOf(view.trip.dest)) + ', about ' + esc(timeOf(left)) + ' to go.</p>' +
      '<div class="acts"><button type="button" class="btn primary" id="travelGo">Carry on</button><button type="button" class="btn" id="travelStop">Cancel trip</button></div>' +
      '<p class="hint">Cancel trip stops you where you are now: at the last place or stretch of road you reached.</p></div></div></div>';
  }
  function drawQueued() {
    const q = view && view.queued;
    const box = $('travelQueued');
    if (!q) { box.textContent = ''; box.className = 'msg'; return; }
    let text = '';
    if (q.kind === 'move') text = q.payload.to && q.payload.to.type === 'stop' ? 'Chosen: stop the trip.' : 'Chosen: go to ' + labelOf(q.payload.to || {}) + '.';
    else if (q.kind === 'sleep') text = 'Chosen: sleep ' + (q.payload.at === 'inn' ? 'at the inn.' : 'at home.');
    else if (q.kind === 'wake') text = 'Chosen: wake early.';
    box.textContent = text;
    box.className = 'msg good';
  }
  // On a shift nothing can be entered; the shift's reason takes the place of a closed-hours reason.
  function row(to, label, small, beats, closedWhy) {
    const onShift = !!(view && view.shift);
    const why = onShift ? WG.shiftReason(view.loc) : closedWhy;
    const dis = !!why;
    return '<li><button type="button" class="row-btn no-icon"' + (dis ? ' aria-disabled="true" aria-describedby="why-' + esc(to.type + '-' + to.id) + '"' : '') +
      ' data-type="' + esc(to.type) + '" data-id="' + esc(to.id) + '">' +
      '<span class="t"><b>' + esc(label) + '</b><small>' + esc(small) + ', ' + esc(timeOf(beats)) + '</small>' +
      (dis ? '<small class="reason" id="why-' + esc(to.type + '-' + to.id) + '">' + esc(why) + '</small>' : '') + '</span>' +
      '<span class="go"><span class="txt">' + (dis ? (onShift ? 'Not now' : 'Closed') : 'Go') + '</span>' + WG.icon(dis ? 'lock' : 'next') + '</span></button></li>';
  }
  function drawList() {
    const ex = (view && view.exits) || {};
    const rows = [];
    (ex.places || []).forEach(p => rows.push(row({type: 'place', id: p.id}, p.name, WG.pretty(p.kind) + ' in this settlement', p.beats,
      p.open ? '' : 'Closed at this hour')));
    (ex.homes || []).forEach(h => rows.push(row({type: 'home', id: h.person}, 'The door of ' + h.name, WG.pretty(h.home_kind) + ', visit', h.beats, '')));
    (ex.sites || []).forEach(s => rows.push(row({type: 'site', id: s.id}, s.name, WG.pretty(s.kind), s.beats, '')));
    (ex.zones || []).forEach(z => rows.push(row({type: 'zone', id: z.id}, 'Out onto the ' + z.terrain, 'Open country' + (z.name ? ', ' + z.name : '') + (z.site ? ', near ' + WG.pretty(z.site) : ''), z.beats, '')));
    WG.keepFocus($('travelList'), () => {
      $('travelList').innerHTML = rows.length ? rows.join('') :
        WG.empty(view && view.available ? 'Nowhere to go from here' : 'No character yet', view && view.available ? 'Routes appear once the world has places to reach.' : 'Create a character to see where you can go.');
    });
    $('travelList').classList.toggle('scroll', rows.length > 0);
  }
  function drawSleep() {
    const box = $('sleepBox');
    if (!view || !view.available) { box.innerHTML = ''; return; }
    if (view.asleep) {
      box.innerHTML = '<div class="window cool"><div class="in"><div class="window-body">' +
        '<p class="lab">' + WG.icon('moon') + ' Asleep</p>' +
        '<p>You are asleep until ' + esc(view.wakes) + '. Nothing you choose happens until you wake.</p>' +
        '<div class="acts"><button type="button" class="btn primary" data-sleep="wake">Wake now</button></div>' +
        '<p class="hint">Waking early gives no rest.</p></div></div></div>';
      return;
    }
    if (view.shift) {
      box.innerHTML = '<div class="window cool"><div class="in"><div class="window-body">' +
        '<p class="lab">' + WG.icon('bag') + ' ' + esc(view.shift.label || 'Busy') + '</p>' +
        '<p class="reason">' + esc(WG.busyText(view.loc)) + '. You can sleep once it ends.</p></div></div></div>';
      return;
    }
    const s = view.sleep || {};
    const at = s.at || [];
    let buttons = '';
    if (at.indexOf('inn') >= 0) buttons += '<button type="button" class="btn" data-sleep="inn">Sleep at the inn · ' + esc(WG.coin(s.fee)) + ' coin · until ' + esc(s.wakes || 'morning') + '</button>';
    if (at.indexOf('home') >= 0) buttons += '<button type="button" class="btn" data-sleep="home">Sleep at home · until ' + esc(s.wakes || 'morning') + '</button>';
    box.innerHTML = '<div class="window cool"><div class="in"><div class="window-body">' +
      '<p class="hint">Sleep until ' + esc(s.wakes || 'morning') + '. You are rested when you wake.</p>' +
      (buttons ? '<div class="acts">' + buttons + '</div>' : '<p class="reason">' + esc(s.why_not || 'You cannot sleep here.') + '</p>') +
      '</div></div></div>';
  }
  function draw() { drawHere(); drawTrip(); drawQueued(); drawList(); drawSleep(); }

  // The exits, the sleep offers, the trip and the sleep state all come from the state's location block. The chosen move is
  // not in the state, so it is asked for on its own.
  async function load() {
    const s = WG.state, loc = s && s.location;
    if (!loc) { view = {available: false}; draw(); return; }
    let queued = null;
    try { queued = (await WG.get('/api/player/travel?player=' + WG.PLAYER)).queued || null; } catch (error) { queued = null; }
    view = {
      available: true, cycle: s.cycle, minutes_per_beat: 6, queued: queued,
      here: {place: loc.place ? loc.place.name : '', site: loc.site ? loc.site.name : '', zone: loc.zone ? loc.zone.id : ''},
      asleep: !!loc.asleep, wakes: loc.asleep ? loc.asleep.until : null, shift: loc.shift, loc: loc,
      trip: loc.trip ? {dest: loc.trip.dest, beats_left: loc.trip.beats_left} : null,
      exits: loc.exits, sleep: loc.actions.sleep,
    };
    draw();
  }
  function say(j) {
    $('travelMsg').textContent = j.ok ? 'Done.' : j.error;
    $('travelMsg').className = 'msg ' + (j.ok ? 'good' : 'bad');
  }
  // A walk or a night's sleep is a timed choice: it runs through the one loop in screen_location (WG.runTimed).
  async function moveTo(to) {
    const j = await WG.runTimed({move: to}, null, to.type === 'stop' ? 'Stopping' : 'Walking');
    say(j);
    if (!j.ok) load();
  }
  // Sleeping at an inn or at home, and waking, are the same intent the place screen sends (screen_location: WG.sleepAt).
  async function sleepAt(at) {
    const j = await WG.sleepAt(at);
    say(j);
    if (!j.ok) load();
  }

  $('travelList').addEventListener('click', e => {
    const b = e.target.closest('button[data-type]');
    if (!b || b.getAttribute('aria-disabled') === 'true') return;
    moveTo({type: b.dataset.type, id: b.dataset.id});
  });
  $('win-travel').addEventListener('click', e => {
    if (e.target.closest('#travelStop')) { moveTo({type: 'stop'}); return; }
    if (e.target.closest('#travelGo')) { WG.runTimed(null, null, 'Walking').then(say).then(load); return; }
    const s = e.target.closest('button[data-sleep]');
    if (s) sleepAt(s.dataset.sleep);
  });

  WG.windowHooks['win-travel'] = {open: function () { $('travelMsg').textContent = ''; load(); }};
  WG.screens.travel = {onState: function () { return load(); }};
})();
