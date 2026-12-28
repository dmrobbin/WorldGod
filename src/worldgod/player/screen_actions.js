/* Actions (World mode): choose one action for when time next passes. Greyed-out actions say why. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let entries = [];

  function labelOf(e) {
    // a label may carry a {target} placeholder; fill it with the target, otherwise the target follows the label
    const name = e.target ? (WG.personName ? WG.personName(e.target) : e.target) : '';
    if (e.target && e.label.indexOf('{target}') >= 0) return e.label.replace('{target}', name);
    return e.label + (e.target ? ' · ' + name : '');
  }
  function sameAsQueued(e) {
    const q = WG.state && WG.state.queued;
    return !!q && q.action === e.action && (q.target == null ? '' : q.target) === (e.target == null ? '' : e.target);
  }
  function render() {
    const onlyOpen = $('menuOnlyOpen').checked;
    const open = entries.map((e, i) => ({e: e, i: i})).filter(x => x.e.eligible);
    const shut = onlyOpen ? [] : entries.map((e, i) => ({e: e, i: i})).filter(x => !x.e.eligible);
    const one = x => {
        const e = x.e;
        const chosen = sameAsQueued(e);
        const id = 'act-' + x.i;
        return '<li><button type="button" class="row-btn no-icon' + (chosen ? ' chosen' : '') + '" data-fkey="' + x.i + '" data-i="' + x.i + '"' +
          (e.eligible ? '' : ' aria-disabled="true" aria-describedby="' + id + '"') + '>' +
          '<span class="t"><b>' + esc(labelOf(e)) + (chosen ? ' ' + WG.tag('Chosen', 'now') : '') + '</b>' +
          (e.eligible ? '' : '<small class="reason" id="' + id + '">' + esc(e.reason || 'not now') + '</small>') + '</span>' +
          '<span class="go">' + (e.eligible ? '<span class="txt">Choose</span>' + WG.icon('next') : WG.icon('lock')) + '</span></button></li>';
    };
    WG.keepFocus($('menu'), () => {
      // what is open comes first; what is not open follows in its own list, each with its reason, so a long list stays usable
      $('menu').innerHTML =
        (open.length ? open.map(one).join('') : '<li class="row-plain dim">' + (entries.length ? 'Nothing here is open to you right now.' : 'Nothing is open to you here right now.') + '</li>') +
        (shut.length ? '<li class="shut"><p class="cmd-group-t">Not open now (' + shut.length + '), and why</p><ul class="rows scroll" tabindex="0" aria-label="Actions that are not open now">' + shut.map(one).join('') + '</ul></li>' : '');
    });
  }
  $('menuOnlyOpen').addEventListener('change', render);
  $('menu').addEventListener('click', async e => {
    const b = e.target.closest('button[data-i]');
    if (!b || b.getAttribute('aria-disabled') === 'true') return;
    const entry = entries[Number(b.dataset.i)];
    const target = entry.target == null ? null : entry.target;
    // an instant action resolves now; a timed one runs through the same loop as a walk (screen_location)
    if (entry.time && entry.time.kind === 'instant') { WG.interactNow(entry.action, target); return; }
    const j = await WG.runTimed({action: entry.action, target: target}, null, labelOf(entry));
    $('queued').textContent = j.ok ? (j.detail || 'Done.') : j.error;
    $('queued').className = 'msg ' + (j.ok ? 'good' : 'bad');
  });

  WG.screens.actions = {
    onState: function (state) {
      // what happens in a place is listed in that place (screen_location); this window keeps what you can do anywhere
      entries = (state.menu || []).filter(e => !e.unlisted && !(WG.inPlace && WG.inPlace(e)));   // (put on and take off are the Equipment screen's: the menu marks them unlisted)
      render();
      // say the chosen action the way its row reads, not by its id
      const picked = state.queued && entries.find(e => sameAsQueued(e));
      $('queued').textContent = state.queued
        ? 'Chosen: ' + (picked ? labelOf(picked) : state.queued.action) + '. It happens when time next passes.'
        : 'Nothing chosen yet. The character will rest.';
      $('queued').className = 'msg' + (state.queued ? ' good' : '');
    },
  };
})();
