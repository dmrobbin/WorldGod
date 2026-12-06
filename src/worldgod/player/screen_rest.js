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
    return '<li>' + button + next + '</li>';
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

  $('restRows').addEventListener('click', e => {
    if (e.target.closest('button[data-retry]')) { load(); return; }
    const go = e.target.closest('button[data-go]');
    if (go && go.getAttribute('aria-disabled') !== 'true' && go.getAttribute('aria-busy') !== 'true') {
      const o = current[Number(go.dataset.go)];
      if (!o) return;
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
