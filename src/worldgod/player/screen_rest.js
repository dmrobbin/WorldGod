/* Rest (the More sheet): the ways to recover here, as the Actions window lists its choices: a verb, what it costs and how long it takes, and why
   it is shut when it is. A shut way with a next step offers the walk to it. Sleep goes through the sleep path (WG.sleepAt), the same as the
   place screen. Everything comes from /api/player/rest. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let current = [];          // the options as drawn, open ones first; a row's index is its data-go

  function rowHtml(o, i) {
    const open = !!o.eligible;
    const id = 'rest-why-' + i;
    const meta = [o.time && o.time.label, o.cost && o.cost.label ? 'costs ' + o.cost.label : ''].filter(Boolean).join(' · ');
    const missing = (o.missing || []).map(m => m.label).filter(Boolean);
    const why = open ? '' : (o.reason || 'Not open now') + (missing.length ? '. ' + missing.join('; ') : '');
    const detail = [o.gives, o.help].filter(Boolean);
    const button = '<button type="button" class="row-btn no-icon" data-go="' + i + '" data-fkey="rest-' + esc(o.action || '') + '-' + esc(o.target || '') + '"' +
      (open ? '' : ' aria-disabled="true" aria-describedby="' + id + '"') + '>' +
      '<span class="t"><b>' + esc(o.verb || o.label || o.action) + '</b>' +
      (detail.length ? '<small>' + esc(detail.join(' ')) + '</small>' : '') +
      (meta ? '<small>' + esc(meta) + '</small>' : '') +
      (open ? '' : '<small class="reason" id="' + id + '">' + esc(why) + '</small>') + '</span>' +
      '<span class="go">' + (open ? '<span class="txt">Choose</span>' + WG.icon('next') : WG.icon('lock')) + '</span></button>';
    const next = !open && o.next_step ? '<div class="row-line">' + WG.stepButton(o.next_step, 'rest-next-' + i) +
      '<small class="muted">' + esc(o.next_step.label || '') + '</small></div>' : '';
    // "Rest until": the same hour of rest, taken again and again until the aim is reached (or something needs you). Each says how long and what it costs.
    const until = open && (o.until || []).length ? '<div class="row-line rest-until" role="group" aria-label="Rest until"><span class="lab">Rest until</span>' +
      o.until.map(u => '<button type="button" class="btn sm" data-go="' + i + '" data-until="' + esc(u.id) + '" data-fkey="rest-until-' + esc(o.action) + '-' + esc(u.id) + '">' +
        esc(u.label.replace(/^Until /, '')) + ' <small>' + esc(u.time.label + (u.fee ? ' · ' + (Math.round(u.fee * 10) / 10) + ' coin' : '')) + '</small></button>').join('') + '</div>' : '';
    return '<li>' + button + until + next + '</li>';
  }

  function drawError(message) {
    $('restState').textContent = '';
    $('restRows').innerHTML = WG.empty('Rest could not be read', message || 'Try again in a moment.') +
      '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
  }

  async function load() {
    const n = ++seq;
    const j = await WG.getRetry('/api/player/rest?player=' + WG.PLAYER);
    if (n !== seq) return;
    if (!j || !j.ok) { drawError(j && j.error); return; }
    const s = j.state || {};
    const hp = s.hp ? Math.round(s.hp.now) + ' of ' + Math.round(s.hp.max) + ' hit points' : '';
    const mp = s.mp ? Math.round(s.mp.now) + ' of ' + Math.round(s.mp.max) + ' mana' : '';
    $('restState').textContent = [s.label, hp, mp].filter(Boolean).join(' · ');
    const options = (j.options || []).slice().sort((a, b) => (b.eligible ? 1 : 0) - (a.eligible ? 1 : 0));
    current = options;
    WG.keepFocus($('restRows'), () => {
      $('restRows').innerHTML = options.length
        ? '<ul class="rows">' + options.map(rowHtml).join('') + '</ul>'
        : WG.empty('Nothing to rest on here', j.empty || 'No bed, bench or healer is listed for this place.');
    });
  }

  // Sleeping is the sleep path; every other way is the engine's action, timed or instant, as the place screen takes it.
  async function choose(o) {
    if (o.intent && o.intent.kind === 'sleep') return WG.sleepAt(o.intent.at);
    return WG.doStep({kind: 'action', action: o.action, target: o.target == null ? null : o.target, time: o.time, label: o.verb || o.label});
  }

  // Rest until healed, rested or morning: take the engine's hour of rest again and again. Each hour is its own timed choice, so the aim is checked
  // against the character's real numbers between hours, the Stop button works, and anything that needs you (a wound, a fight, an offer) ends it.
  function aimReached(aim, startCycle, beats) {
    const s = WG.state, n = s && s.numbers;
    if (!n) return true;
    const hurt = n.hp.now < n.hp.max - 0.05, tired = n.mp.max > 0 && n.mp.now < n.mp.max - 0.05;
    if (aim === 'healed') return !hurt;
    if (aim === 'rested') return !hurt && !tired;
    return s.cycle >= startCycle + beats;   // morning: the hours the engine counted to reach it
  }
  async function restUntil(o, u) {
    const loop = WG.restLoop = {stop: false};
    const start = WG.state ? WG.state.cycle : 0;
    let result = {ok: true}, hours = 0;
    try {
      for (; hours < u.hours + 2; hours++) {
        if (aimReached(u.id, start, u.beats)) break;
        result = await choose(o);
        if (!result || result.ok === false) break;
        if (result.stopped_because && result.stopped_because !== 'done') break;   // something needs you: the stop is said where it happened
        if (loop.stop) break;
      }
    } finally { WG.restLoop = null; }
    const clock = WG.state ? WG.clockOf(WG.state.cycle).replace(/^Day \d+, /, '') : '';
    if (result && result.ok === false) return result;
    if (result && result.stopped_because && result.stopped_because !== 'done') return {ok: true, text: (result.detail || 'Stopped.') + ' Stopped resting at ' + clock + '.'};
    if (loop.stop) return {ok: true, text: 'Stopped resting at ' + clock + '.'};
    return {ok: true, text: aimReached(u.id, start, u.beats) ? ({healed: 'You are healed', rested: 'You are rested', morning: 'It is morning'}[u.id] || 'Done') + ' at ' + clock + '.' : 'Rested until ' + clock + '.'};
  }

  $('restRows').addEventListener('click', e => {
    if (e.target.closest('button[data-retry]')) { load(); return; }
    const go = e.target.closest('button[data-go]');
    if (go && go.getAttribute('aria-disabled') !== 'true' && go.getAttribute('aria-busy') !== 'true') {
      const o = current[Number(go.dataset.go)];
      if (!o) return;
      if (go.dataset.until) {
        const u = (o.until || []).find(x => x.id === go.dataset.until);
        if (!u) return;
        go.setAttribute('aria-busy', 'true');
        restUntil(o, u).then(r => {
          $('restMsg').textContent = r && r.ok && r.text ? r.text : (r && r.error) || 'Done.';
          $('restMsg').className = 'msg ' + (r && r.ok === false ? 'bad' : 'good');
          load();
        }).finally(() => go.removeAttribute('aria-busy'));
        return;
      }
      go.setAttribute('aria-busy', 'true');
      choose(o).then(r => {
        $('restMsg').textContent = r && r.ok && r.text ? r.text : (r && r.error) || 'Done.';
        $('restMsg').className = 'msg ' + (r && r.ok === false ? 'bad' : 'good');
        load();
      }).finally(() => go.removeAttribute('aria-busy'));
      return;
    }
    const step = e.target.closest('button[data-step]');
    if (step) WG.doStep(JSON.parse(step.dataset.step));
  });

  WG.windowHooks['win-rest'] = {open: function () { $('restMsg').textContent = ''; load(); }};
  WG.screens.rest = {onState: function () { if (WG.top() && WG.top().id === 'win-rest') return load(); }};
})();
