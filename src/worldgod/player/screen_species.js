/* Species: a player's monster has this where a human has a class. The line and the stage it is, what it is (its categories, how its stats grow), the skills
   of the stage, the paths it may evolve along with what each still needs, and the whole evolution tree with the monster's place in it. Everything comes from
   /api/player/species (monster_player.species_view); the page works nothing out. A human character never sees this window. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let data = null;

  const WORDS = {tree: 'Evolution tree', details: 'Stage details', start: 'The first stage', here: 'You are here', hereLong: 'This is your stage now.', current: 'your stage now', none: 'No further stages.'};
  const TIERS = {basic: 'First stage', advanced: 'Evolution', epic: 'Later stage'};

  const need = n => '<li class="' + (n.met ? 'met' : 'unmet') + '"><span class="mk" aria-hidden="true">' + (n.met ? '✓' : '·') + '</span> ' + esc(n.text) +
    '<span class="vh">' + (n.met ? ' (met)' : ' (not yet)') + '</span></li>';

  function skillHtml(s) {
    return '<li><span><b>' + esc(s.label) + '</b> <small class="muted">' + esc(WG.pretty(s.kind || 'skill')) + ' · level ' + esc(s.level) + '</small>' +
      (s.learned === true ? ' ' + WG.tag('Learned', 'done') : s.learned === false ? ' ' + WG.tag('Not yet', 'dim') : '') + '</span>' +
      (s.description ? '<small>' + esc(s.description) + '</small>' : '') + '</li>';
  }

  function choiceHtml(c) {
    const growth = Object.keys(c.growth || {}).map(k => k + ' +' + c.growth[k]).join(', ');
    return '<li class="sp-choice' + (c.ready ? ' is-ready' : '') + (c.art ? ' has-art' : '') + '">' + WG.art(c.art, 64) + '<div class="sp-head"><b>' + esc(c.label) + '</b> <small class="muted">rank ' + esc(c.rating) +
      (c.branch ? ' · a branch into another line' : '') + '</small> ' + (c.ready ? WG.tag('Ready', 'done') : WG.tag('Not ready', 'dim')) + '</div>' +
      (c.description ? '<p class="muted">' + esc(c.description) + '</p>' : '') +
      '<ul class="sp-needs" aria-label="What ' + esc(c.label) + ' needs">' + c.needs.map(need).join('') + '</ul>' +
      (growth ? '<p class="muted"><span class="lab">Grows</span> ' + esc(growth) + '</p>' : '') +
      ((c.grants || []).length ? '<details class="sp-grants"><summary>Skills it gives (' + c.grants.length + ')</summary><ul class="cc-abilities">' + c.grants.map(skillHtml).join('') + '</ul></details>' : '') + '</li>';
  }

  function draw() {
    const box = $('species');
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    const d = data;
    const facts = [
      ['Line', d.line_label], ['Stage in its line', d.stages_in_line > 1 ? d.stage_number + ' of ' + d.stages_in_line + (d.top ? ' (the last)' : '') : ''], ['Rank', d.rating],
      ['What it is', (d.categories || []).join(', ')], ['Strongest stats', (d.strengths || []).join(', ')],
      ['Growth at this stage', Object.keys(d.growth || {}).map(k => k + ' +' + d.growth[k]).join(', ') || 'none'],
      ['Stands in the', d.row === 'back' ? 'back row' : 'front row'],
      ['Bio-mass', String(d.biomass)], ['Evolutions so far', String(d.evolutions) + (d.rebirths ? ' · reborn ' + d.rebirths + 'x' : '')], ['Time at this stage', d.time_here]]
      .filter(f => f[1] !== '' && f[1] != null);
    box.innerHTML =
      '<div class="window-body"><div class="sp-top' + (d.art ? ' has-art' : '') + '">' + WG.art(d.art, 128) + '<div><p><strong>' + esc(d.name) + '</strong>, ' + esc(d.stage_label) + ', level ' + esc(d.level) + '.</p>' +
      (d.description ? '<p class="muted">' + esc(d.description) + '</p>' : '') + '</div></div>' +
      '<dl class="facts" aria-label="Species">' + facts.map(f => '<dt>' + esc(f[0]) + '</dt><dd class="num">' + esc(f[1]) + '</dd>').join('') + '</dl></div>' +
      '<div class="window-body"><h3 class="cmd-group-t">Skills of this stage</h3>' +
      ((d.skills || []).length ? '<ul class="cc-abilities">' + d.skills.map(skillHtml).join('') + '</ul>' : '<p class="hint">This stage gives no skills of its own.</p>') + '</div>' +
      '<div class="window-body"><h3 class="cmd-group-t">Where you can evolve</h3>' +
      ((d.choices || []).length ? '<ul class="sp-choices">' + d.choices.map(choiceHtml).join('') + '</ul>' + (d.ready ? '<p class="msg good" role="status">A path is open to you.</p>' : '') :
        '<p class="hint">Nothing further. This is the last stage of its line.</p>') + '</div>' +
      '<div class="window-body" id="speciesTree"></div>';
    const el = $('speciesTree');
    if (d.tree && WG.classTree) WG.classTree.mount(el, d.tree, {title: 'Everything ' + d.stage_label + ' can become', words: WORDS, tiers: TIERS});
  }

  async function load() {
    if (!WG.isMonster()) return;
    const mine = ++seq;
    let j;
    try { j = await WG.get('/api/player/species?player=' + WG.PLAYER); } catch (error) { j = {error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (j.error) { $('species').innerHTML = '<div class="window-body">' + WG.empty('Your species could not be read', j.error) + '</div>'; return; }
    data = j;
    WG.keepFocus($('species'), draw);
  }

  WG.windowHooks['win-species'] = {open: function () { data = null; draw(); return load(); }};
  WG.screens.species = {onState: function () { if (WG.top() && WG.top().id === 'win-species') return load(); }};
})();
