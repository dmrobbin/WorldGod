/* Skills (your tree) and the skill book (every caste, tier, class and skill, one step at a time). */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  // ---- Your skill tree ---------------------------------------------------------------------------------------------
  const STATUS_TEXT = {learned: '✓ learned', available: 'available', locked: 'locked'};
  function nodeHtml(n) {
    let state = STATUS_TEXT[n.status] || n.status;
    if (n.status === 'locked' && n.reason) state += ' · ' + n.reason;
    if (n.status === 'closed') state = 'closed: took ' + n.taken;
    if (n.off_line) state = 'learned · off';
    const tag = n.off_line ? WG.tag('Off', 'dim') : n.status === 'learned' ? WG.tag('Learned', 'done') : n.next ? WG.tag('Next', 'goal')
      : n.status === 'closed' ? WG.tag('Closed', 'dim') : n.status === 'locked' ? WG.tag('Locked', 'dim') : WG.tag('Available');
    const needs = n.off_line ? '<span class="needs unmet">' + esc(n.unmet) + ' ' + (n.kind === 'passive' ? 'Its effect is off' : 'It cannot be used') + ' until you return.</span>'
      : n.unmet ? '<span class="needs unmet">' + 'Not usable with what you hold now. ' + esc(n.unmet) + '</span>' : n.needs && n.status !== 'learned' ? '<span class="needs">' + esc(n.needs) + '</span>' : '';
    return '<div class="node ' + esc(n.status) + (n.unmet ? ' unmet' : '') + (n.off_line ? ' off-line' : '') + '"><span class="mk" aria-hidden="true">' + (n.status === 'learned' ? '✓' : n.next ? '▸' : ' ') + '</span>' +
      '<span class="lv">' + esc(n.level) + '</span><span class="nm">' + esc(n.label) + ' ' + tag +
      '<span class="meta">' + esc(n.kind) + (n.mp ? ' · ' + n.mp + ' MP' : '') + ' · ' + esc(state) + '</span>' +
      (n.status === 'learned' && n.description ? '<span class="desc">' + esc(n.description) + '</span>' : '') + needs + '</span></div>';   // a learned skill says what it does, as in the skill book
  }
  function clusterHtml(cluster) {
    // Nodes that share a choice group sit side by side as one row: the two sides of the choice.
    const rows = [];
    for (const n of cluster.nodes) {
      const last = rows[rows.length - 1];
      if (n.choice && last && last.choice === n.choice) last.nodes.push(n);
      else rows.push({choice: n.choice, nodes: [n]});
    }
    const body = rows.map(r => r.nodes.length > 1
      ? '<div class="choice-pair" role="group" aria-label="One of these two">' + r.nodes.map(nodeHtml).join('') + '</div>'
      : nodeHtml(r.nodes[0])).join('');
    return '<details class="cluster"' + (cluster.open ? ' open' : '') + '><summary>' + esc(cluster.label) + '</summary>' + body + '</details>';
  }
  // The spells the character knows, in the rows of the skill list: the level each is cast at, its name and whether it can be cast now (and why not), its line and mana, and what it does.
  // A character with no Spell book skill, no spells and no picks has no section.
  function spellNodeHtml(s) {
    const tag = s.castable ? WG.tag('Castable', 'done') : WG.tag('Cannot cast', 'dim');
    const note = !s.castable ? '<span class="needs unmet">' + esc(s.reason) + '</span>'
      : s.other_line ? '<span class="needs">Kept from another line. Still castable.</span>' : '';
    return '<div class="node ' + (s.castable ? 'learned' : 'locked unmet') + '"><span class="mk" aria-hidden="true">' + (s.castable ? '✓' : ' ') + '</span>' +
      '<span class="lv">' + esc(s.level) + '</span><span class="nm">' + esc(s.label) + ' ' + tag +
      '<span class="meta">spell · ' + esc(s.line_label) + ' · ' + esc(s.mp) + ' MP</span>' +
      (s.description ? '<span class="desc">' + esc(s.description) + '</span>' : '') + note + '</span></div>';
  }
  function spellsHtml(t) {
    const spells = t.spells || [], picks = t.progress.spell_picks || 0;
    if (!spells.length && !picks && !t.has_spell_book) return '';
    const waiting = picks ? '<div class="window-body"><p><strong>' + picks + (picks === 1 ? ' spell pick' : ' spell picks') + ' waiting.</strong> Choose ' + (picks === 1 ? 'it' : 'them') + ' from the prompt on the Main screen.</p></div>' : '';
    const none = spells.length ? '' : '<div class="window-body"><p class="hint">You know no spells yet. A spell book from your Bag (I) teaches one when read' + (t.has_spell_book ? '' : '; casting needs a Spell book skill') + '.</p></div>';
    return '<h3 class="cmd-group-t">Spells · ' + spells.length + ' known</h3>' + waiting + none + spells.map(spellNodeHtml).join('');
  }
  async function loadTree() {
    let j;
    try { j = await WG.get('/api/player/tree?player=' + WG.PLAYER); } catch (error) { return; }
    if (!j.tree) { $('tree').innerHTML = '<div class="window-body">' + WG.empty('No skills to show', 'Create a character to see its skill tree.') + '</div>'; return; }
    const t = j.tree, p = t.progress;
    $('treeHint').textContent = WG.isMonster() ? 'The skills of each stage you have been through, and of the one ahead. A skill is learned at its level; those of the next stage come when you evolve.' : 'Levels are grouped in tens for now. A group opens once its first skill is learned.';
    $('tree').innerHTML = '<div class="window-body"><p><strong>' + esc(t.branch.label) + '</strong> · learned ' + p.skills.length + ' skills</p></div>' +
      spellsHtml(t) +
      (t.spine.length ? '<h3 class="cmd-group-t">Shared ' + esc(t.family) + ' skills</h3>' + t.spine.map(nodeHtml).join('') : '') +
      '<h3 class="cmd-group-t">' + esc(t.branch.label) + '</h3>' + t.branch.clusters.map(clusterHtml).join('') + otherHtml(t.other);
  }
  // Skills kept from another line (G13): greyed out with the line each needs, and woken if you go back.
  function otherHtml(other) {
    if (!other || !other.length) return '';
    return '<h3 class="cmd-group-t">From other lines</h3><div class="window-body"><p class="hint">These stay in your book. They do not work while you are in another line, and wake as you left them if you return.</p></div>' +
      other.map(g => '<details class="cluster other-line"><summary>' + esc(g.label) + ' · ' + g.nodes.length + (g.nodes.length === 1 ? ' skill' : ' skills') + '</summary>' +
        g.nodes.map(n => nodeHtml({...n, off_line: true})).join('') + '</details>').join('');
  }
  WG.screens.skills = {onState: loadTree};

  // ---- The skill book ------------------------------------------------------------------------------------------------
  // It drills down one step at a time: caste, tier, class, skill. Back steps out of the book first.
  const bookPath = [];
  const LEVEL_NAMES = ['caste', 'tier', 'class', 'skill'];
  const choose = (value, label, sub) => '<li><button type="button" class="row-btn no-icon" data-value="' + esc(value) + '" data-label="' + esc(label) + '">' +
    '<span class="t"><b>' + esc(label) + '</b>' + (sub ? '<small>' + esc(sub) + '</small>' : '') + '</span><span class="go"><span class="txt">Open</span>' + WG.icon('next') + '</span></button></li>';
  async function bookRender() {
    const q = new URLSearchParams();
    bookPath.forEach((step, i) => q.set(LEVEL_NAMES[i], step.value));
    const body = $('bookBody');
    let j;
    q.set('player', WG.PLAYER);
    try { j = await WG.get('/api/skills/browse?' + q.toString()); } catch (error) { j = {error: 'The game did not answer. Is the studio still running?'}; }
    $('bookPath').textContent = bookPath.length ? bookPath.map(s => s.label).join(' › ') : 'Castes';
    if (j.error) { body.innerHTML = '<div class="window-body"><p class="bad">' + esc(j.error) + '</p></div>'; return; }
    if (j.castes) body.innerHTML = '<ul class="rows indexed">' + j.castes.map(c => choose(c.id, c.label)).join('') + '</ul>';
    else if (j.tiers) body.innerHTML = '<ul class="rows indexed">' + j.tiers.map(t => choose(t, t[0].toUpperCase() + t.slice(1))).join('') + '</ul>';
    else if (j.classes) body.innerHTML = '<ul class="rows indexed">' + j.classes.map(c => choose(c.id, c.label)).join('') + '</ul>';
    else if (j.class) {
      const c = j.class;
      const row = n => choose(n.id, n.level + ' · ' + n.label, n.kind + (n.mp ? ' · ' + n.mp + ' MP' : '') + (n.held ? (n.unmet ? ' · you hold it, off: ' + n.unmet : ' · you hold it') : ''));
      body.innerHTML = '<h3 class="cmd-group-t">Shared ' + esc(c.family) + ' skills</h3><ul class="rows indexed">' + c.spine.map(row).join('') + '</ul>' +
        '<h3 class="cmd-group-t">' + esc(c.label) + '</h3>' +
        c.branch.clusters.map(cl => '<h4 class="cmd-group-t" style="color:var(--ink)">' + esc(cl.label) + '</h4><ul class="rows indexed">' + cl.nodes.map(row).join('') + '</ul>').join('');
    } else if (j.skill) {
      const k = j.skill;
      body.innerHTML = '<div class="window-body"><p><strong>' + esc(k.label) + '</strong> · ' + esc(k.kind) + (k.mp ? ' · ' + k.mp + ' MP' : '') +
        ' · learned at level ' + esc(k.level) + '</p>' +
        (k.choice ? '<p class="hint">Choice: ' + esc(k.choice) + '. Taking one side closes the other.</p>' : '') +
        (k.upgrade_of ? '<p class="hint">Upgrades ' + esc(k.upgrade_of) + '.</p>' : '') +
        (k.held ? '<p class="' + (k.unmet ? 'bad' : 'hint') + '">' + (k.unmet ? 'You hold this skill, but it is off. ' + esc(k.unmet) + ' It wakes if you return.' : 'You hold this skill.') + '</p>' : '') +
        '<p class="desc">' + esc(k.description) + '</p>' + (k.needs && k.description.indexOf(k.needs) < 0 ? '<p class="hint">' + esc(k.needs) + '</p>' : '') + '</div>';
    }
    // a step is chosen by its button; the first row takes focus so the keyboard lands inside the new step
    const first = body.querySelector('button[data-value]');
    if (first && bookPath.length) first.focus({preventScroll: true});
  }
  $('bookBody').addEventListener('click', e => {
    const b = e.target.closest('button[data-value]');
    if (!b) return;
    bookPath.push({value: b.dataset.value, label: b.dataset.label});
    bookRender();
  });
  WG.windowHooks['win-book'] = {
    open: function () { bookPath.length = 0; bookRender(); },
    back: function () { if (!bookPath.length) return false; bookPath.pop(); bookRender(); return true; },
  };
})();
