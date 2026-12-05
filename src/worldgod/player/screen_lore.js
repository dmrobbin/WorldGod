/* Lore: what the character has learned. The foes they have fought (and any a guide has written up), with how they look and what they
   have noticed; and the readable things in the pack (a map, a field guide), each with a Read button. Everything comes from
   /api/player/lore; the engine decides what can be read and says why not. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;   // a slow answer for an old open is dropped

  function foeRow(b) {
    const tags = [];
    if (b.fought) tags.push('fought ' + (b.fought === 1 ? 'once' : b.fought + ' times'));
    if (b.from_guide) tags.push('from a guide');
    const notes = (b.notes || []).join(' · ');
    return '<li class="row-plain"><span class="t"><b>' + esc(b.name) + '</b>' +
      (b.look ? '<small>' + esc(b.look) + '</small>' : '') +
      (notes ? '<small>' + esc(notes) + '</small>' : '') +
      (tags.length ? '<small class="muted">' + esc(tags.join(' · ')) + '</small>' : '') + '</span></li>';
  }
  function packRow(it) {
    const count = it.count > 1 ? ' × ' + it.count : '';
    const key = 'rd-' + it.id;
    const button = it.can_read
      ? '<button type="button" class="btn primary sm" data-read="' + esc(it.id) + '" data-fkey="' + esc(key) + '">Read</button>'
      : '<button type="button" class="btn sm" data-read="' + esc(it.id) + '" data-fkey="' + esc(key) + '" aria-disabled="true" aria-describedby="r-' + esc(it.id) + '">Read</button>' +
        '<small class="reason" id="r-' + esc(it.id) + '">' + esc(it.reason || 'Nothing new to read') + '</small>';
    return '<li class="row-plain"><span class="t"><b>' + esc(it.label) + esc(count) + '</b><small>' + esc(it.blurb || '') + '</small></span>' +
      '<div class="row-line">' + button + '</div></li>';
  }
  function drawFoes(list) {
    WG.keepFocus($('loreFoes'), () => {
      $('loreFoes').innerHTML = list.length
        ? '<ul class="rows">' + list.map(foeRow).join('') + '</ul>'
        : WG.empty('No foes yet', 'Fight in a dungeon and the foes you meet are written up here. A field guide from the guild hall tells you of them too.');
    });
  }
  function drawPack(list) {
    WG.keepFocus($('lorePack'), () => {
      $('lorePack').innerHTML = list.length
        ? '<ul class="rows">' + list.map(packRow).join('') + '</ul>'
        : WG.empty('Nothing to read', 'A traveller’s map from the market, or a field guide from the guild hall, goes in your pack to read.');
    });
  }
  function drawError(message) {
    const html = WG.empty('The lore could not be read', message || 'Try again in a moment.');
    $('loreFoes').innerHTML = html;
    $('lorePack').innerHTML = '';
  }

  async function load() {
    const n = ++seq;
    let j;
    try { j = await WG.get('/api/player/lore?player=' + WG.PLAYER); } catch (error) { j = {ok: false, error: 'The game did not answer.'}; }
    if (n !== seq) return;
    if (!j.ok) { drawError(j.error); return; }
    drawFoes(j.bestiary || []);
    drawPack(j.pack || []);
  }

  // Read: the engine reads it (the map or the guide) and says what it told; the page only asks.
  $('lorePack').addEventListener('click', async e => {
    const b = e.target.closest('button[data-read]');
    if (!b || b.getAttribute('aria-disabled') === 'true') return;
    b.setAttribute('aria-busy', 'true');
    const r = await WG.interactNow('read_lore', b.dataset.read);
    b.removeAttribute('aria-busy');
    $('loreMsg').textContent = r.ok ? r.text : r.error;
    $('loreMsg').className = 'msg ' + (r.ok ? 'good' : 'bad');
    if (r.ok) load();
  });

  WG.windowHooks['win-lore'] = {open: function () { $('loreMsg').textContent = ''; load(); }};
  // Refreshed with the rest of the page while it is open (a foe fought, a thing read, a guide bought).
  WG.screens.lore = {onState: function () { if (WG.top() && WG.top().id === 'win-lore') return load(); }};
})();
