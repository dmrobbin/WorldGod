/* People: take up someone in the realm as your character, log off in a town, log back on, or give your character up. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const tabs = WG.tabs($('peopleTabs'));
  const MANY = 10;
  let people = [];

  async function peopleCall(path, body) {
    const j = await WG.post(path, Object.assign({player: WG.PLAYER}, body || {}));
    $('peopleMsg').textContent = j.ok ? 'Done.' : j.error;
    $('peopleMsg').className = 'msg ' + (j.ok ? 'good' : 'bad');
    if (j.ok) await WG.refresh();
    return j;
  }
  function draw() {
    const f = $('peopleFilter').value.trim().toLowerCase();
    $('peopleFilterWrap').hidden = people.length < MANY;
    const shown = people.filter(p => !f || (p.name + ' ' + p.cls + ' ' + (p.region_name || '')).toLowerCase().indexOf(f) >= 0);
    WG.keepFocus($('peopleList'), () => {
      $('peopleList').innerHTML = people.length
        ? (shown.length ? shown.map(p => '<li><button type="button" class="row-btn no-icon" data-npc="' + esc(p.id) + '" data-fkey="' + esc(p.id) + '">' +
          '<span class="t"><b>Take up ' + esc(p.name) + '</b><small>' + esc(WG.pretty(p.cls)) + ', ' + esc(p.region_name || '') + '</small>' + WG.growthStrip(p.growth) + '</span>' +
          '<span class="go"><span class="txt">Take up</span>' + WG.icon('next') + '</span></button></li>').join('')
          : '<li class="row-plain muted">No one matches. Clear the search to see everyone.</li>')
        : '<li class="row-plain muted">Nobody is free to take up.</li>';
    });
    $('peopleList').classList.toggle('scroll', people.length > 0);
  }
  async function loadPeople() {
    try { people = (await WG.get('/api/player/claimable')).people || []; } catch (error) { people = []; }
    draw();
  }
  $('peopleFilter').addEventListener('input', draw);
  $('peopleList').addEventListener('click', e => {
    const b = e.target.closest('button[data-npc]');
    if (b) peopleCall('/api/player/claim', {npc: b.dataset.npc}).then(loadPeople);
  });
  $('logOffBtn').addEventListener('click', () => peopleCall('/api/player/logoff'));
  $('logOnBtn').addEventListener('click', () => peopleCall('/api/player/logon'));
  // Giving a character up cannot be undone, so the button asks first, in place.
  $('abandonBtn').addEventListener('click', e => {
    WG.confirmInPlace(e.currentTarget, {
      question: 'Give this character up? It goes back to the realm and you will create another.',
      yes: 'Yes, give up', no: 'Keep',
      onYes: () => peopleCall('/api/player/abandon').then(() => WG.closeAll()),
    });
  });

  WG.windowHooks['win-settings'] = {open: function () { tabs.select(0); $('peopleMsg').textContent = ''; loadPeople(); }};
  WG.screens.people = {onState: function () {}};
})();
