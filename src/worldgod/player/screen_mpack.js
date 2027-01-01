/* The Pack window of a monster (docs/LABYRINTHS.md, E1): the creatures that fight beside it, each with its species, level, hit points, parts and skills, a way to rename it and a way to let it go
   (with a confirmation: the only thing here that cannot be taken back). Everything comes from /api/player/pack_members (pack.view); a rename or a release is an instant, logged
   as the party's joining is (POST /api/player/pack_members). The Main screen's card is the same pack in a few lines (WG.screens.mpack.mainCard). A human character never sees this window. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let data = null;
  let asking = null;    // {id, what: 'release' | 'rename'}: the member whose confirmation or name box is open
  let said = null;      // {text, kind}: the answer to the last rename or release

  function memberHtml(m) {
    const ask = asking && asking.id === m.id ? asking.what : '';
    const parts = (m.parts || []).length
      ? '<ul class="mp-list">' + m.parts.map(p => '<li><b>' + esc(p.label) + '</b> <small class="muted">' + esc(p.slot) + '</small>' + (p.text ? '<small class="mp-text">' + esc(p.text) + '</small>' : '') + '</li>').join('') + '</ul>'
      : '<p class="hint">No parts grown yet.</p>';
    const skills = (m.skills || []).length
      ? '<ul class="mp-list">' + m.skills.map(s => '<li><b>' + esc(s.label) + '</b>' + (s.description ? '<small class="mp-text">' + esc(s.description) + '</small>' : '') + '</li>').join('') + '</ul>'
      : '<p class="hint">No skills yet.</p>';
    const next = m.next
      ? '<p class="hint">' + (m.next.ready ? esc(m.name) + ' is ready to evolve into ' + esc(m.next.label) + ' and will do so on their own.' : 'Next: ' + esc(m.next.label) + '. Needs ' + esc((m.next.missing || []).join(', ')) + '.') + '</p>'
      : '<p class="hint">' + esc(m.name) + ' is at the end of their line.</p>';
    const actions = ask === 'release'
      ? '<div class="dp-sure" role="group" aria-label="Let ' + esc(m.name) + ' go"><p>Let <b>' + esc(m.name) + '</b> go? They leave your pack and will not come back.</p>' +
        '<div class="acts"><button type="button" class="btn danger" data-mp-do="release" data-mp-id="' + esc(m.id) + '">Let ' + esc(m.name) + ' go</button>' +
        '<button type="button" class="btn" data-mp-cancel="1">Keep ' + esc(m.name) + '</button></div></div>'
      : ask === 'rename'
        ? '<form class="mp-rename" data-mp-form="' + esc(m.id) + '"><label class="field"><span>New name</span><input type="text" name="name" maxlength="24" value="' + esc(m.name) + '" autocomplete="off" required></label>' +
          '<div class="acts"><button type="submit" class="btn primary">Save name</button><button type="button" class="btn" data-mp-cancel="1">Cancel</button></div></form>'
        : '<div class="acts"><button type="button" class="btn sm" data-mp-ask="rename" data-mp-id="' + esc(m.id) + '">Rename</button>' +
          '<button type="button" class="btn sm" data-mp-ask="release" data-mp-id="' + esc(m.id) + '">Let go</button></div>';
    return '<li class="mp-member' + (m.hurt ? ' is-hurt' : '') + (m.art ? ' has-art' : '') + '">' + WG.art(m.art, 64) + '<div class="mp-head"><span><b class="mp-name">' + esc(m.name) + '</b> <span class="muted">' + esc(m.stage_label) + ' · level ' + esc(m.level) + '</span></span>' +
      '<span class="mp-tags">' + WG.tag('Rank ' + m.rating) + (m.line_label && m.line_label !== m.stage_label ? WG.tag(m.line_label) : '') + (m.hurt ? WG.tag('Hurt', 'foe') : '') + '</span></div>' +
      WG.meter('HP', 'Hit points', 'hp', m.hp, m.max_hp, 'heart') + WG.meter('MP', 'Mana', 'mp', m.mp, m.max_mp, 'drop') +
      '<p class="mp-facts"><span>Experience <b class="num">' + esc(m.xp) + '</b></span><span>Bio-mass <b class="num">' + esc(m.biomass) + '</b></span><span>Stands <b>' + esc(m.row === 'back' ? 'in the back' : 'in the front') +
      '</b></span><span>Evolutions <b class="num">' + esc(m.evolutions) + '</b></span></p>' +
      (m.growth ? '<p class="mp-growth"><span class="lab">Growth</span> ' + WG.growthStrip(m.growth) + '</p>' : '') + next +
      '<details class="mp-more"><summary>Parts (' + (m.parts || []).length + ')</summary>' + parts + '</details>' +
      '<details class="mp-more"><summary>Skills (' + (m.skills || []).length + ')</summary>' + skills + '</details>' + actions + '</li>';
  }

  function draw() {
    const box = $('mpack');
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    const d = data;
    const places = d.size + ' of ' + d.cap + (d.cap === 1 ? ' place' : ' places') + ' filled';
    box.innerHTML =
      '<div class="window-body"><p><strong>' + esc(places) + '</strong> <span class="muted">· as a rank ' + esc(d.rating) + ' creature</span></p>' +
      (d.text ? '<p class="hint">' + esc(d.text) + '</p>' : '') +
      '<p class="hint">Room by rank: ' + d.sizes.map(s => (s.rating === d.rating ? '<b>' : '') + esc(s.rating) + ' ' + esc(s.size) + (s.rating === d.rating ? '</b>' : '')).join(' · ') + '.' +
      (d.over ? ' You hold more than your rank allows: no one new joins until someone is lost.' : '') + '</p>' +
      (said ? '<p class="msg ' + esc(said.kind) + '" role="status">' + esc(said.text) + '</p>' : '') + '</div>' +
      '<div class="window-body">' + (d.members.length ? '<ul class="mp-members" aria-label="Your pack">' + d.members.map(memberHtml).join('') + '</ul>'
        : WG.empty('No one follows you yet', d.empty || 'Creatures that choose you will fight at your side.')) + '</div>' +
      (d.log.length ? '<div class="window-body"><h3 class="cmd-group-t">News of the pack</h3><ul class="mp-log">' + d.log.map(l => '<li>' + esc(l) + '</li>').join('') + '</ul></div>' : '');
  }

  async function load() {
    if (!WG.isMonster()) return;
    const mine = ++seq;
    let j;
    try { j = await WG.get('/api/player/pack_members?player=' + WG.PLAYER); } catch (error) { j = {error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (j.error) { $('mpack').innerHTML = '<div class="window-body">' + WG.empty('Your pack could not be read', j.error) + '</div>'; return; }
    data = j;
    WG.keepFocus($('mpack'), draw);
    if (WG.drawDepths) WG.drawDepths();
  }

  // The card on the Main screen: who is in the pack (name, species, level, hit points and mana) and the way into the window.
  function mainCard(p) {
    if (!p) return '';
    const rows = (p.members || []).map(m => '<li class="dp-pm' + (m.hurt ? ' is-hurt' : '') + '"><span><b>' + esc(m.name) + '</b> <small class="muted">' + esc(m.stage_label) + ' · level ' + esc(m.level) + '</small></span>' +
      '<small class="num">HP ' + esc(m.hp) + '/' + esc(m.max_hp) + ' · MP ' + esc(m.mp) + '/' + esc(m.max_mp) + '</small></li>').join('');
    return '<p class="hint"><b class="num">' + esc(p.size) + '</b> of <b class="num">' + esc(p.cap) + '</b> ' + (p.cap === 1 ? 'place' : 'places') + ' filled' + (p.over ? ' (more than your rank allows)' : '') + '.</p>' +
      (rows ? '<ul class="dp-pack" aria-label="Your pack">' + rows + '</ul>' : '<p class="hint">' + esc(p.empty || 'No one follows you yet.') + '</p>') +
      '<div class="acts"><button type="button" class="btn" data-fkey="pk-open" data-pack-open="">Open Pack</button></div>';
  }

  async function act(what, id, name) {
    const j = await WG.post('/api/player/pack_members', {player: WG.PLAYER, do: what, member: id, name: name || ''});
    asking = null;
    said = j.ok ? {text: what === 'release' ? 'They have gone.' : 'Renamed.', kind: 'good'} : {text: j.error, kind: 'bad'};
    if (j.ok && j.pack) data = j.pack;
    WG.keepFocus($('mpack'), draw);
    if (WG.refresh) await WG.refresh();
  }

  $('win-mpack').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.dataset.mpAsk) { asking = {id: b.dataset.mpId, what: b.dataset.mpAsk}; said = null; WG.keepFocus($('mpack'), draw); const f = document.querySelector('#mpack .mp-rename input, #mpack .dp-sure .btn'); if (f) f.focus(); return; }
    if (b.dataset.mpCancel) { asking = null; WG.keepFocus($('mpack'), draw); return; }
    if (b.dataset.mpDo) { b.setAttribute('aria-busy', 'true'); act(b.dataset.mpDo, b.dataset.mpId); }
  });
  $('win-mpack').addEventListener('submit', e => {
    const f = e.target.closest('form[data-mp-form]');
    if (!f) return;
    e.preventDefault();
    act('rename', f.dataset.mpForm, f.elements.name.value);
  });

  WG.windowHooks['win-mpack'] = {open: function () { said = null; asking = null; data = null; draw(); return load(); }};
  WG.screens.mpack = {
    mainCard: mainCard,
    onState: function (state) {
      if (!state || !state.character || state.character.kind !== 'monster') { data = null; return; }
      if (WG.top() && WG.top().id === 'win-mpack') return load();   // small, and a fight may have changed the pack
    },
  };
})();
