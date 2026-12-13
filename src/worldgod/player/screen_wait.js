/* Wait: let time pass where you stand. The one place for it (it replaces "Next beat" and the loose wait buttons): a length of time, a time of
   day, until a place opens, until someone arrives, or a time of your own. Every row says when it ends. It runs through the one timed loop
   (WG.runTimed), so Stop works, and it stops for anything that needs you (a fight, a wound, an offer, hunger, a levy paid, a companion). The
   choices come from the engine (state.location.actions.wait.until, from config wait.presets); the page keeps no list of its own. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const GROUPS = [['length', 'A while'], ['clock', 'Until a time of day'], ['place', 'Until a place opens'], ['person', 'Until someone arrives']];
  const upfirst = s => s.charAt(0).toUpperCase() + s.slice(1);

  function waits() {
    const loc = WG.state && WG.state.location;
    return (loc && loc.actions && loc.actions.wait && loc.actions.wait.until) || [];
  }
  function endsAt(beats) {
    const d = WG.state;
    if (!d || typeof d.cycle !== 'number') return '';
    const p = WG.clockParts(d.cycle + beats);
    return p.hh + ':' + p.mm;
  }
  // Why waiting is not possible right now, or ''.
  function blocked() {
    const s = WG.state, loc = s && s.location;
    if (!loc) return 'There is nothing to wait in yet.';
    if (WG.skipBusy) return 'Something is already under way. Stop it first.';
    if (s.instance) return 'You are inside a dungeon: the world waits outside until you come out.';
    if (loc.asleep) return 'You are asleep until ' + loc.asleep.until + '.';
    if (loc.trip) return 'You are on the road. Stop the trip first, or let it finish.';
    if (loc.shift) return WG.shiftReason ? WG.shiftReason(loc) : 'You are busy.';
    return '';
  }

  function rowHtml(w, i, off) {
    const when = endsAt(w.beats);
    const small = [w.group === 'length' ? '' : w.time && w.time.label, when ? 'until ' + when : ''].filter(Boolean).join(' · ');   // ("1 hour" need not say "1 h" again)
    return '<li><button type="button" class="row-btn no-icon" data-wait-go="' + esc(w.beats) + '" data-wlabel="' + esc(w.label) + '" data-fkey="wait-' + esc(w.id || w.group + '-' + i) + '"' +
      (off ? ' aria-disabled="true"' : '') + '><span class="t"><b>' + esc(w.group === 'length' ? w.label : upfirst(w.label)) + '</b>' +
      '<small>' + esc(small) + '</small></span><span class="go"><span class="txt">Wait</span>' + WG.icon('next') + '</span></button></li>';
  }

  function draw() {
    const box = $('waitRows');
    if (!box) return;
    const s = WG.state;
    if (!s || !s.location) { box.innerHTML = '<p class="hint">Loading...</p>'; return; }
    const why = blocked();
    const list = waits();
    $('waitNow').textContent = 'Now ' + WG.clockOf(s.cycle).replace(/^Day (\d+), /, 'Day $1 · ');
    $('waitWhy').textContent = why;
    $('waitWhy').hidden = !why;
    WG.keepFocus(box, () => {
      let html = '';
      GROUPS.forEach(g => {
        const rows = list.filter(w => (w.group || 'place') === g[0]);
        if (rows.length) html += '<h3 class="cmd-group-t">' + esc(g[1]) + '</h3><ul class="rows">' + rows.map((w, i) => rowHtml(w, i, !!why)).join('') + '</ul>';
      });
      box.innerHTML = html || WG.empty('Nothing to wait for here', 'Use a time of your own below.');
    });
    drawCustom();
  }

  // A time of your own: hours and minutes, with the clock time it ends at.
  function customBeats() {
    const h = Math.max(0, Math.floor(Number($('waitH').value) || 0)), m = Math.max(0, Math.floor(Number($('waitM').value) || 0));
    return Math.round((h * 60 + m) / WG.clock.minutes);
  }
  function drawCustom() {
    const beats = customBeats();
    const max = (WG.state && WG.state.clock && WG.state.clock.custom_max_beats) || 480;
    const bad = beats < 1 ? 'Choose a time of at least a few minutes.' : beats > max ? 'That is longer than one wait can run (' + WG.minutesText(max) + ').' : '';
    $('waitCustomGo').disabled = !!bad || !!blocked();
    $('waitCustomSay').textContent = bad || ('Ends at ' + endsAt(beats) + ' (' + WG.minutesText(beats) + ').');
  }

  async function go(beats, label) {
    $('waitMsg').textContent = '';
    const r = await WG.runTimed(null, {beats: Number(beats)}, label || 'Waiting');
    draw();
    return r;
  }

  $('waitRows').addEventListener('click', e => {
    const b = e.target.closest('button[data-wait-go]');
    if (!b || b.getAttribute('aria-disabled') === 'true') return;
    go(b.dataset.waitGo, 'Waiting ' + b.dataset.wlabel);
  });
  ['waitH', 'waitM'].forEach(id => $(id).addEventListener('input', drawCustom));
  $('waitCustomGo').addEventListener('click', () => go(customBeats(), 'Waiting'));
  $('waitForm').addEventListener('submit', e => { e.preventDefault(); if (!$('waitCustomGo').disabled) $('waitCustomGo').click(); });

  WG.windowHooks['win-wait'] = {open: function () { $('waitMsg').textContent = ''; draw(); }};
  WG.screens.wait = {onState: function () { if (WG.top() && WG.top().id === 'win-wait') draw(); }};
})();
