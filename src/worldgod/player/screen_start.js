/* Session and character creation: a new game (POST /api/session/newgame), the class cards (GET /api/player/options) with each class's
   starting abilities, the welcome line of a new game, the first-hour lines said at creation, and the note of a fallen character with the way on. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let cards = [];            // the class cards, as the engine gave them
  let defaultId = 'swordsman';
  let untrained = '';        // the one line for what a class is not trained in
  let intro = '';            // the welcome line of a new game (empty until it is written)
  let monsters = [];         // the monster cards (monster_player.cards): the lines a player may begin as, each from its first stage
  let monsterDefault = '';
  let kind = 'human';        // what the player is creating: 'human' (a class) or 'monster' (a species)
  const MONSTER_WORDS = {tree: 'Evolution tree', details: 'Stage details', start: 'The first stage', here: 'You are here', hereLong: 'This is your stage now.', current: 'your stage now', none: 'No further stages.'};
  const MONSTER_TIERS = {basic: 'First stage', advanced: 'Evolution', epic: 'Later stage'};

  function abilityHtml(a) {
    return '<li><span><b>' + esc(a.label) + '</b> <small class="muted">' + esc(WG.pretty(a.kind)) + ' · level ' + esc(a.level) + '</small></span>' +
      (a.description ? '<small>' + esc(a.description) + '</small>' : '') + (a.needs && (a.description || '').indexOf(a.needs) < 0 ? '<small class="needs">' + esc(a.needs) + '</small>' : '') + '</li>';
  }
  function cardHtml(c) {
    const facts = [];
    if ((c.strengths || []).length) facts.push('<dt>Strengths</dt><dd>' + esc(c.strengths.join(', ')) + '</dd>');
    if (c.growth) facts.push('<dt>Growth</dt><dd>' + WG.growthStrip(c.growth) + '</dd>');
    if ((c.kit_detail || []).length) facts.push('<dt>Starting kit</dt><dd><ul class="cc-kit">' + c.kit_detail.map(k => '<li>' + esc(k.label) +
      (k.family || k.hands >= 2 ? ' <small class="muted">· ' + esc([k.family, k.hands >= 2 ? 'two-handed' : ''].filter(Boolean).join(', ')) + '</small>' : '') +
      (k.trait ? ' <small class="muted">· ' + esc(k.trait) + '</small>' : '') + '</li>').join('') + '</ul></dd>');
    else if ((c.kit || []).length) facts.push('<dt>Starting kit</dt><dd>' + esc(c.kit.join(', ')) + '</dd>');
    if ((c.wears || []).length) facts.push('<dt>Trained in</dt><dd>' + esc(c.wears.join(', ')) + (untrained ? '<br><small class="muted">' + esc(untrained) + '</small>' : '') + '</dd>');
    const abilities = c.abilities || [];
    return '<div class="class-row"><label class="choice class-card"><input type="radio" name="cClass" value="' + esc(c.id) + '"' + (c.id === defaultId ? ' checked' : '') + '>' +
      '<span class="t"><span class="cc-head"><b>' + esc(c.label || c.id) + '</b>' + (c.role ? '<small class="muted">' + esc(c.role) + '</small>' : '') + '</span>' +
      (c.description ? '<small class="cc-desc">' + esc(c.description) + '</small>' : '') +
      (facts.length ? '<dl class="facts cc-facts">' + facts.join('') + '</dl>' : '') +
      (abilities.length ? '<span class="lab cc-lab">Abilities</span><ul class="cc-abilities">' + abilities.map(abilityHtml).join('') + '</ul>' : '') +
      '</span></label><div class="class-tree" data-tree="' + esc(c.id) + '"></div></div>';
  }
  // A monster's card: the first stage it begins as, what it is, the body it starts with, its skills, the parts it can grow, and where it leads.
  function partsHtml(groups) {
    const total = groups.reduce((n, g) => n + g.parts.length, 0);
    return '<details class="cc-parts"><summary>Parts it can grow (' + total + ')</summary><dl class="facts cc-facts">' + groups.map(g =>
      '<dt>' + esc(g.label) + '</dt><dd>' + g.parts.map(p => '<span class="cc-part' + (p.exclusive ? ' is-excl' : '') + '" title="' + esc((p.text || '') + ' (tier ' + p.tier + (p.exclusive ? ', only its own stage' : '') + ')') + '">' + esc(p.label) + '</span>').join(', ') + '</dd>').join('') + '</dl></details>';
  }
  function monsterHtml(m) {
    const facts = [];
    if ((m.categories || []).length) facts.push('<dt>What it is</dt><dd>' + esc(m.categories.join(', ')) + '</dd>');
    if ((m.strengths || []).length) facts.push('<dt>Strengths</dt><dd>' + esc(m.strengths.join(', ')) + '</dd>');
    if (m.growth) facts.push('<dt>Growth</dt><dd>' + WG.growthStrip(m.growth) + '</dd>');
    if ((m.slots || []).length) facts.push('<dt>Body</dt><dd>' + esc(m.slots.map(s => s.label).join(', ')) + '</dd>');
    if ((m.ends || []).length) facts.push('<dt>It can become</dt><dd>' + esc(m.ends.join(', ')) + '</dd>');
    const abilities = m.abilities || [];
    return '<div class="class-row"><label class="choice class-card"><input type="radio" name="cMonster" value="' + esc(m.id) + '"' + (m.id === monsterDefault ? ' checked' : '') + '>' +
      '<span class="t"><span class="cc-head"><b>' + esc(m.label) + '</b><small class="muted">' + esc(m.line_label) + ' · rank ' + esc(m.rating) + '</small></span>' +
      (m.description ? '<small class="cc-desc">' + esc(m.description) + '</small>' : '') +
      (facts.length ? '<dl class="facts cc-facts">' + facts.join('') + '</dl>' : '') +
      (abilities.length ? '<span class="lab cc-lab">Skills</span><ul class="cc-abilities">' + abilities.map(abilityHtml).join('') + '</ul>' : '') +
      ((m.parts || []).length ? partsHtml(m.parts) : '') +
      '</span></label><div class="class-tree" data-tree="' + esc(m.id) + '"></div></div>';
  }
  function drawMonsters() {
    const first = monsters.filter(m => m.id === monsterDefault), rest = monsters.filter(m => m.id !== monsterDefault);
    $('cMonsters').innerHTML = first.concat(rest).map(monsterHtml).join('');
    monsters.forEach(m => {
      const el = $('cMonsters').querySelector('.class-tree[data-tree="' + m.id + '"]');
      if (el && m.tree && WG.classTree) WG.classTree.mount(el, m.tree, {title: 'What ' + m.label + ' can become', detailOnSelect: true, words: MONSTER_WORDS, tiers: MONSTER_TIERS});
    });
  }
  // The two things to create: a character (a class) or a monster (a species). The name box, the hint and the button follow the choice; the name kept is whatever was typed.
  function setKind(k) {
    kind = k;
    $('cKinds').querySelectorAll('[role=tab]').forEach(b => { const on = b.dataset.kind === k; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; });
    $('cClassBox').hidden = k !== 'human';
    $('cMonsterBox').hidden = k !== 'monster';
    $('cHint').textContent = k === 'monster' ? 'Choose what you begin as. You start at the bottom of the Depths, and grow by fighting and evolving.' : 'Choose your starting class. You can learn others later.';
    $('cMake').textContent = k === 'monster' ? 'Create monster' : 'Create character';
    const name = $('cName');
    if (k === 'monster' && name.value === 'Adventurer') name.value = '';
    if (k === 'human' && !name.value) name.value = 'Adventurer';
    name.placeholder = k === 'monster' ? 'Name your monster' : '';
    if (k === 'monster' && !$('cMonsters').children.length) drawMonsters();
  }
  $('cKinds').addEventListener('click', e => { const b = e.target.closest('[data-kind]'); if (b) setKind(b.dataset.kind); });
  $('cKinds').addEventListener('keydown', e => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    const to = kind === 'human' ? 'monster' : 'human';
    setKind(to);
    $('cKinds').querySelector('[data-kind="' + to + '"]').focus();
  });
  // The starting class comes first and is preselected, so the default is the first thing the player sees.
  function drawCards() {
    const first = cards.filter(c => c.id === defaultId), rest = cards.filter(c => c.id !== defaultId);
    $('cClasses').innerHTML = first.concat(rest).map(cardHtml).join('');
    drawTrees();
  }
  // Where each class leads (the card's `tree`, built by the server's progression.class_tree): drawn once beside its card, so picking a class moves nothing.
  function drawTrees() {
    cards.forEach(c => {
      const el = $('cClasses').querySelector('.class-tree[data-tree="' + c.id + '"]');
      if (el && c.tree && WG.classTree) WG.classTree.mount(el, c.tree, {title: 'Where ' + (c.label || c.id) + ' leads', detailOnSelect: true});
    });
  }
  function takeMonsters(j) {
    monsters = (j.monsters && j.monsters.monsters) || []; monsterDefault = (j.monsters && j.monsters.default) || '';
    $('cMonsters').innerHTML = '';
    $('cKindMonster').hidden = !monsters.length;
    if (kind === 'monster') { if (monsters.length) drawMonsters(); else setKind('human'); }
  }
  async function loadClasses() {
    const j = await WG.get('/api/player/options');
    cards = j.classes || []; untrained = j.untrained || '';
    if (j.default) defaultId = j.default;
    takeMonsters(j);
    drawCards();
  }

  // A new game: a fresh world on the config's defaults, then the creation screen. Its welcome line (if written) shows above the cards.
  async function newGame() {
    const j = await WG.post('/api/session/newgame', {});
    if (!j.ok) { WG.toast('The game did not start', j.error || 'Try again in a moment.', 'err'); return; }
    intro = j.intro || '';
    if (j.classes && (j.classes.classes || []).length) { cards = j.classes.classes; defaultId = j.classes.default || defaultId; untrained = j.classes.untrained || ''; takeMonsters(j.classes); drawCards(); }
    await WG.refresh();
  }
  WG.openCreate = function () { $('cName').focus(); return {ok: true, text: ''}; };

  $('newGame').addEventListener('click', newGame);
  $('fallenBox').addEventListener('click', e => {
    if (e.target.closest('button[data-newgame]')) newGame();
    if (e.target.closest('button[data-make]')) WG.openCreate();
  });
  $('cMake').addEventListener('click', async () => {
    const monster = kind === 'monster';
    const pick = document.querySelector(monster ? 'input[name="cMonster"]:checked' : 'input[name="cClass"]:checked');
    if (!pick) { $('createMsg').textContent = monster ? 'Choose what to begin as first.' : 'Choose a class first.'; $('createMsg').className = 'msg bad'; return; }
    $('cMake').disabled = true;
    const j = await WG.post('/api/player/create', {player: WG.PLAYER, spec: monster ? {name: $('cName').value, monster: pick.value} : {name: $('cName').value || 'Adventurer', classes: [pick.value]}});
    $('cMake').disabled = false;
    $('createMsg').textContent = j.ok ? 'Created. Choose an action.' : j.error;
    $('createMsg').className = 'msg ' + (j.ok ? 'good' : 'bad');
    if (!j.ok) return;
    ((j.character && j.character.first_hour) || []).forEach(line => WG.toast('A note for you', line));
    await WG.refresh();
  });
  $('startRetry').addEventListener('click', async () => {
    $('sessionMsg').textContent = 'Checking...';
    await WG.refresh();
  });

  WG.screens.start = {
    // the page could not reach the game at all
    fail: function (message) {
      WG.state = null;
      $('sessionMsg').textContent = message;
      $('sessionMsg').className = 'msg bad';
      $('startActions').hidden = false;
      WG.layoutState();
      $('placeName').textContent = 'No answer';
      WG.setGoal('Next', 'Check that the studio is running, then check again');
    },
    onState: async function (state) {
      if (!state.started) {
        $('sessionMsg').textContent = 'No session yet. Start a new game, or start one in the studio.';
        $('sessionMsg').className = 'msg';
        $('startActions').hidden = false;
        return;
      }
      $('sessionMsg').textContent = typeof state.cycle === 'number' ? WG.clockOf(state.cycle) + '.' : 'A session is running.';
      $('sessionMsg').className = 'msg';
      $('startActions').hidden = true;
      if (!state.character) {
        const fallen = state.fallen_note && state.fallen_note.name ? state.fallen_note : null;
        $('fallenBox').hidden = !fallen;
        $('fallenBox').innerHTML = fallen ? WG.fallenCard(fallen,
          '<button type="button" class="btn primary" data-newgame>Start a new game</button>' +
          '<button type="button" class="btn" data-make>Make a new character</button>') : '';
        $('cIntro').hidden = !intro;
        $('cIntro').textContent = intro;
        $('createMsg').textContent = state.fallen ? 'Your character has fallen. Create another to continue.' : '';
        $('createMsg').className = 'msg';
        if (!cards.length) await loadClasses();
      }
    },
  };
})();
