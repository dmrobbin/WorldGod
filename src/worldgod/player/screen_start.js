/* Session and character creation: a new game (POST /api/session/newgame), the picker (GET /api/player/options), the welcome line of a new game, the first-hour lines said at creation,
   and the note of a fallen character with the way on. The picker is two panes under the tabs: a tree on the left (caste > family > class for a character, family > line > species for a
   monster) and the detail of the pick on the right, each scrolling on its own; the name, a one-line summary of the pick and the Create button sit in a bar under both, so they are
   never scrolled out of reach. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let cards = [];            // the class cards, as the engine gave them
  let defaultId = 'fighter';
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

  // ---- The picker: a tree on the left (caste > family > class, or family > line > species), the detail of the pick on the right, the name and Create in a bar under both ----
  // The tree is an ARIA tree: Up and Down move through what is in view, Right opens a branch or goes in, Left closes it or goes out, Home and End go to the ends, Enter or Space opens a
  // branch or picks a leaf. One item is in the tab order (the roving tabindex); the tab order of the screen is the tree, the detail, the name, Create.
  const KINDS = {
    human: {box: 'cClassBox', tree: 'cClasses', word: 'class'},
    monster: {box: 'cMonsterBox', tree: 'cMonsters', word: 'species'},
  };
  const picked = {human: '', monster: ''};   // the id picked in each tab
  const opened = {human: new Set(), monster: new Set()};   // the branches that are open
  const lastFocus = {human: '', monster: ''};   // the item that holds the tab stop
  const ofKind = k => k === 'monster' ? monsters : cards;
  const byId = (k, id) => ofKind(k).find(x => x.id === id) || null;
  const sortLabel = (a, b) => String(a.label).localeCompare(String(b.label));

  // the leaves of a tab in their branches: [{key, label, kids: [{key, label, kids: [leaf rows]}]}]
  // the game's player text is British: the caste id stays `laborer`, the words say Labourer
  const casteText = c => c === 'laborer' ? 'Labourer' : WG.pretty(c || 'other');
  function groups(k) {
    const top = {};
    ofKind(k).forEach(x => {
      const a = k === 'monster' ? {key: x.family || 'other', label: WG.pretty(x.family || 'other')} : {key: x.caste || 'other', label: casteText(x.caste)};
      const b = k === 'monster' ? {key: x.id, label: lineBranch(x)} : {key: x.family || 'other', label: WG.pretty(x.family || 'other')};
      const g1 = top[a.key] = top[a.key] || {key: a.key, label: a.label, kids: {}};
      const g2 = g1.kids[b.key] = g1.kids[b.key] || {key: a.key + '/' + b.key, label: b.label, leaves: []};
      g2.leaves.push(x);
    });
    const order = k === 'human' ? ['combat', 'noble', 'laborer'] : [];
    return Object.values(top).sort((p, q) => (order.indexOf(p.key) + 1 || 99) - (order.indexOf(q.key) + 1 || 99) || sortLabel(p, q)).map(g1 => ({
      key: g1.key, label: g1.label, kids: Object.values(g1.kids).sort(sortLabel).map(g2 => ({key: g2.key, label: g2.label, leaves: g2.leaves.sort(sortLabel)}))}));
  }
  // The line's branch: its own label ("Marrow Brood", "Cat", "Ant Larva").
  function lineBranch(x) {
    return String(x.line_label || x.label);
  }
  const countOf = g => g.leaves ? g.leaves.length : g.kids.reduce((n, x) => n + countOf(x), 0);
  // the branches (as keys) that lead to a leaf
  function trail(k, id) {
    for (const g1 of groups(k)) for (const g2 of g1.kids) if (g2.leaves.some(x => x.id === id)) return [g1.key, g2.key];
    return [];
  }
  function leafFact(k, x) { return (x.strengths || []).length ? 'Strengths: ' + x.strengths.join(', ') : ''; }
  function leafTag(k, x) { return k === 'monster' ? x.rating + ' · ' + (x.categories || []).join(', ') : (x.role || ''); }

  function branchHtml(g, level, k, inner) {
    const on = opened[k].has(g.key);
    return '<li role="treeitem" class="tr-item" aria-level="' + level + '" aria-expanded="' + on + '" data-branch="' + esc(g.key) + '" tabindex="-1" aria-label="' + esc(g.label + ', ' + countOf(g)) + '">' +
      '<div class="tr-row tr-branch"><span class="tr-caret" aria-hidden="true"></span><span class="tr-name">' + esc(g.label) + '</span><span class="tr-count">' + countOf(g) + '</span></div>' +
      '<ul role="group"' + (on ? '' : ' hidden') + '>' + inner + '</ul></li>';
  }
  function leafHtml(x, k) {
    const fact = leafFact(k, x), tag = leafTag(k, x);
    return '<li role="treeitem" class="tr-item" aria-level="3" aria-selected="' + (x.id === picked[k]) + '" data-leaf="' + esc(x.id) + '" tabindex="-1">' +
      '<div class="tr-row tr-leaf"><span class="tr-dot" aria-hidden="true"></span><span class="tr-main"><b class="tr-name">' + esc(x.label) + '</b>' + (tag ? '<span class="tag dim">' + esc(tag) + '</span>' : '') + '</span>' +
      (fact ? '<small class="tr-fact">' + esc(fact) + '</small>' : '') + '</div></li>';
  }
  function drawTree(k) {
    const el = $(KINDS[k].tree);
    trail(k, picked[k]).forEach(key => opened[k].add(key));
    el.innerHTML = '<ul role="presentation" class="tr-root">' + groups(k).map(g1 => branchHtml(g1, 1, k, g1.kids.map(g2 => branchHtml(g2, 2, k, g2.leaves.map(x => leafHtml(x, k)).join(''))).join(''))).join('') + '</ul>';
    setStop(k, lastFocus[k] && el.querySelector(itemSel(lastFocus[k])) ? lastFocus[k] : 'leaf:' + picked[k]);
  }
  const itemSel = ref => ref.indexOf('leaf:') === 0 ? '[data-leaf="' + ref.slice(5) + '"]' : '[data-branch="' + ref + '"]';
  const refOf = li => li.dataset.leaf ? 'leaf:' + li.dataset.leaf : li.dataset.branch;
  // the items in view: not inside a closed branch
  const visibleItems = el => [...el.querySelectorAll('[role=treeitem]')].filter(li => !li.parentElement.closest('ul[hidden]'));
  function setStop(k, ref) {
    const el = $(KINDS[k].tree);
    let want = el.querySelector(itemSel(ref));
    if (!want || want.parentElement.closest('ul[hidden]')) want = visibleItems(el)[0];
    el.querySelectorAll('[role=treeitem]').forEach(li => { li.tabIndex = li === want ? 0 : -1; });
    if (want) lastFocus[k] = refOf(want);
    return want;
  }
  function toggle(k, li, force) {
    const key = li.dataset.branch, on = force === undefined ? !opened[k].has(key) : force;
    if (on) opened[k].add(key); else opened[k].delete(key);
    li.setAttribute('aria-expanded', String(on));
    li.querySelector(':scope > ul').hidden = !on;
  }

  // ---- The detail of the pick ----
  function classDetail(c) {
    const facts = [];
    if ((c.strengths || []).length) facts.push('<dt>Strengths</dt><dd>' + esc(c.strengths.join(', ')) + '</dd>');
    if (c.growth) facts.push('<dt>Growth</dt><dd>' + WG.growthStrip(c.growth) + '</dd>');
    if ((c.kit_detail || []).length) facts.push('<dt>Starting kit</dt><dd><ul class="cc-kit">' + c.kit_detail.map(x => '<li>' + esc(x.label) +
      (x.family || x.hands >= 2 ? ' <small class="muted">· ' + esc([x.family, x.hands >= 2 ? 'two-handed' : ''].filter(Boolean).join(', ')) + '</small>' : '') +
      (x.trait ? ' <small class="muted">· ' + esc(x.trait) + '</small>' : '') + '</li>').join('') + '</ul></dd>');
    else if ((c.kit || []).length) facts.push('<dt>Starting kit</dt><dd>' + esc(c.kit.join(', ')) + '</dd>');
    if ((c.wears || []).length) facts.push('<dt>Trained in</dt><dd>' + esc(c.wears.join(', ')) + (untrained ? '<br><small class="muted">' + esc(untrained) + '</small>' : '') + '</dd>');
    const abilities = c.abilities || [];
    return '<div class="cc-dh"><h3>' + esc(c.label || c.id) + '</h3><span class="lab">' + esc(casteText(c.caste) + ' / ' + WG.pretty(c.family || '')) + (c.role ? ' · ' + esc(c.role) : '') + '</span></div>' +
      (c.description ? '<p class="cc-desc">' + esc(c.description) + '</p>' : '') +
      (facts.length ? '<dl class="facts cc-facts">' + facts.join('') + '</dl>' : '') +
      (abilities.length ? '<span class="lab cc-lab">Abilities</span><ul class="cc-abilities">' + abilities.map(abilityHtml).join('') + '</ul>' : '') +
      '<div class="class-tree" data-tree="' + esc(c.id) + '"></div>';
  }
  function partsHtml(groups) {
    const total = groups.reduce((n, g) => n + g.parts.length, 0);
    return '<details class="cc-parts"><summary>Parts it can grow (' + total + ')</summary><dl class="facts cc-facts">' + groups.map(g =>
      '<dt>' + esc(g.label) + '</dt><dd>' + g.parts.map(p => '<span class="cc-part' + (p.exclusive ? ' is-excl' : '') + '" title="' + esc((p.text || '') + ' (tier ' + p.tier + (p.exclusive ? ', only its own stage' : '') + ')') + '">' + esc(p.label) + '</span>').join(', ') + '</dd>').join('') + '</dl></details>';
  }
  function monsterDetail(m) {
    const facts = [];
    if ((m.categories || []).length) facts.push('<dt>What it is</dt><dd>' + esc(m.categories.join(', ')) + '</dd>');
    if ((m.strengths || []).length) facts.push('<dt>Strengths</dt><dd>' + esc(m.strengths.join(', ')) + '</dd>');
    if (m.growth) facts.push('<dt>Growth</dt><dd>' + WG.growthStrip(m.growth) + '</dd>');
    if ((m.slots || []).length) facts.push('<dt>Body</dt><dd>' + esc(m.slots.map(s => s.label).join(', ')) + '</dd>');
    if ((m.ends || []).length) facts.push('<dt>It can become</dt><dd>' + esc(m.ends.join(', ')) + '</dd>');
    const abilities = m.abilities || [];
    return '<div class="cc-dh' + (m.art ? ' has-art' : '') + '">' + WG.art(m.art, 128) + '<div><h3>' + esc(m.label) + '</h3><span class="lab">' + esc(m.line_kind || m.line_label) + ' · rank ' + esc(m.rating) + '</span></div></div>' +
      (m.description ? '<p class="cc-desc">' + esc(m.description) + '</p>' : '') +
      (facts.length ? '<dl class="facts cc-facts">' + facts.join('') + '</dl>' : '') +
      (abilities.length ? '<span class="lab cc-lab">Skills</span><ul class="cc-abilities">' + abilities.map(abilityHtml).join('') + '</ul>' : '') +
      ((m.parts || []).length ? partsHtml(m.parts) : '') +
      '<div class="class-tree" data-tree="' + esc(m.id) + '"></div>';
  }
  function drawDetail() {
    const x = byId(kind, picked[kind]), box = $('cDetail');
    if (!x) { box.innerHTML = '<p class="hint">Pick one from the list.</p>'; $('cSummary').textContent = ''; return; }
    box.innerHTML = kind === 'monster' ? monsterDetail(x) : classDetail(x);
    const el = box.querySelector('.class-tree');
    if (el && x.tree && WG.classTree) WG.classTree.mount(el, x.tree, kind === 'monster' ?
      {title: 'What ' + x.label + ' can become', detailOnSelect: true, words: MONSTER_WORDS, tiers: MONSTER_TIERS} : {title: 'Where ' + (x.label || x.id) + ' leads', detailOnSelect: true});
    box.scrollTop = 0;
    $('cSummary').textContent = kind === 'monster' ? [x.label, x.line_kind || x.line_label, x.rating].filter(Boolean).join(' · ') : [x.label, casteText(x.caste) + ' / ' + WG.pretty(x.family || '')].join(' · ');
  }
  function pick(k, id) {
    if (!byId(k, id)) return;
    picked[k] = id;
    const el = $(KINDS[k].tree);
    el.querySelectorAll('[data-leaf]').forEach(li => li.setAttribute('aria-selected', String(li.dataset.leaf === id)));
    setStop(k, 'leaf:' + id);
    if (k === kind) drawDetail();
  }

  // The tree's keys.
  function onTreeKey(k, e) {
    const li = e.target.closest('[role=treeitem]');
    if (!li || e.altKey || e.ctrlKey || e.metaKey) return;
    const el = $(KINDS[k].tree), items = visibleItems(el), i = items.indexOf(li);
    const go = to => { if (!to) return; e.preventDefault(); lastFocus[k] = refOf(to); setStop(k, refOf(to)); to.focus(); };
    const isBranch = !!li.dataset.branch, isOpen = li.getAttribute('aria-expanded') === 'true';
    if (e.key === 'ArrowDown') go(items[i + 1]);
    else if (e.key === 'ArrowUp') go(items[i - 1]);
    else if (e.key === 'Home') go(items[0]);
    else if (e.key === 'End') go(items[items.length - 1]);
    else if (e.key === 'ArrowRight' && isBranch) { e.preventDefault(); if (!isOpen) toggle(k, li, true); else go(visibleItems(el)[i + 1]); }
    else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      if (isBranch && isOpen) toggle(k, li, false);
      else go(li.parentElement.closest('[role=treeitem]'));
    } else if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      if (isBranch) toggle(k, li); else pick(k, li.dataset.leaf);
    }
  }
  Object.keys(KINDS).forEach(k => {
    const el = $(KINDS[k].tree);
    el.addEventListener('keydown', e => onTreeKey(k, e));
    el.addEventListener('click', e => {
      const li = e.target.closest('[role=treeitem]');
      if (!li || !e.target.closest('.tr-row')) return;
      setStop(k, refOf(li));
      if (li.dataset.branch) toggle(k, li); else pick(k, li.dataset.leaf);
    });
  });
  // Picking from outside the tree (a test, a link): open the way to it and pick it.
  WG.createPick = function (k, id) {
    if (!byId(k, id)) return false;
    if (k !== kind) setKind(k);
    opened[k].clear();
    trail(k, id).forEach(key => opened[k].add(key));
    drawTree(k);
    pick(k, id);
    return true;
  };

  // The two things to create: a character (a class) or a monster (a species). The name box, the hint and the button follow the choice; the name kept is whatever was typed.
  function setKind(k) {
    kind = k;
    $('cKinds').querySelectorAll('[role=tab]').forEach(b => { const on = b.dataset.kind === k; b.setAttribute('aria-selected', String(on)); b.tabIndex = on ? 0 : -1; });
    $('cClassBox').hidden = k !== 'human';
    $('cMonsterBox').hidden = k !== 'monster';
    $('cHint').textContent = k === 'monster' ? 'Choose what you begin as. You start at the bottom of the Depths, and grow by fighting and evolving.' : 'Choose your starting class: combat, labourer or noble. You can learn others later.';
    $('cMake').textContent = k === 'monster' ? 'Create monster' : 'Create character';
    const name = $('cName');
    if (k === 'monster' && name.value === 'Adventurer') name.value = '';
    if (k === 'human' && !name.value) name.value = 'Adventurer';
    name.placeholder = k === 'monster' ? 'Name your monster' : '';
    if (!$(KINDS[k].tree).children.length) drawTree(k);
    drawDetail();
  }
  $('cKinds').addEventListener('click', e => { const b = e.target.closest('[data-kind]'); if (b) setKind(b.dataset.kind); });
  $('cKinds').addEventListener('keydown', e => {
    if (e.key !== 'ArrowLeft' && e.key !== 'ArrowRight') return;
    e.preventDefault();
    const to = kind === 'human' ? 'monster' : 'human';
    setKind(to);
    $('cKinds').querySelector('[data-kind="' + to + '"]').focus();
  });
  // The starting class is preselected, so the default is the first thing the player sees: its branch is the one open.
  function drawCards() {
    picked.human = byId('human', picked.human) ? picked.human : defaultId;
    opened.human.clear();
    drawTree('human');
    if (kind === 'human') drawDetail();
  }
  function takeMonsters(j) {
    monsters = (j.monsters && j.monsters.monsters) || []; monsterDefault = (j.monsters && j.monsters.default) || '';
    picked.monster = byId('monster', picked.monster) ? picked.monster : monsterDefault;
    opened.monster.clear();
    $(KINDS.monster.tree).innerHTML = '';
    $('cKindMonster').hidden = !monsters.length;
    if (kind === 'monster') { if (monsters.length) { drawTree('monster'); drawDetail(); } else setKind('human'); }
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
    const id = picked[kind];
    if (!id || !byId(kind, id)) { $('createMsg').textContent = monster ? 'Choose what to begin as first.' : 'Choose a class first.'; $('createMsg').className = 'msg cc-msg bad'; return; }
    $('cMake').disabled = true;
    const j = await WG.post('/api/player/create', {player: WG.PLAYER, spec: monster ? {name: $('cName').value, monster: id} : {name: $('cName').value || 'Adventurer', classes: [id]}});
    $('cMake').disabled = false;
    $('createMsg').textContent = j.ok ? 'Created. Choose an action.' : j.error;
    $('createMsg').className = 'msg cc-msg ' + (j.ok ? 'good' : 'bad');
    if (!j.ok) return;
    ((j.character && j.character.first_hour) || []).forEach(line => WG.toast('A note for you', line));
    await WG.refresh();
  });
  $('cName').addEventListener('keydown', e => { if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); $('cMake').click(); } });
  $('startRetry').addEventListener('click', async () => {
    $('sessionMsg').textContent = 'Checking...';
    await WG.refresh();
  });

  // The saved games to load only show before a session starts. screen_saves.js
  // fills the list; hiding it stops that list from refreshing.
  function showLoad(on) {
    $('startSaves').hidden = !on;
    if (!WG.saves) return;
    if (on) WG.saves.startList($('startSavesList'));
    else WG.saves.startHide();
  }

  WG.screens.start = {
    // the page could not reach the game at all
    fail: function (message) {
      WG.state = null;
      $('sessionMsg').textContent = message;
      $('sessionMsg').className = 'msg bad';
      $('startActions').hidden = false;
      showLoad(false);
      WG.layoutState();
      $('hudSub').textContent = 'No answer';
      WG.setGoal('Next', 'Check that the studio is running, then check again');
    },
    onState: async function (state) {
      if (!state.started) {
        $('sessionMsg').textContent = 'No session yet. Start a new game, or start one in the studio.';
        $('sessionMsg').className = 'msg';
        $('startActions').hidden = false;
        showLoad(true);
        return;
      }
      $('sessionMsg').textContent = typeof state.cycle === 'number' ? WG.clockOf(state.cycle) + '.' : 'A session is running.';
      $('sessionMsg').className = 'msg';
      $('startActions').hidden = true;
      showLoad(false);
      if (!state.character) {
        const fallen = state.fallen_note && state.fallen_note.name ? state.fallen_note : null;
        $('fallenBox').hidden = !fallen;
        $('fallenBox').innerHTML = fallen ? WG.fallenCard(fallen,
          '<button type="button" class="btn primary" data-newgame>Start a new game</button>' +
          '<button type="button" class="btn" data-make>Make a new character</button>') : '';
        $('cIntro').hidden = !intro;
        $('cIntro').textContent = intro;
        $('createMsg').textContent = state.fallen ? 'Your character has fallen. Create another to continue.' : '';
        $('createMsg').className = 'msg cc-msg';
        if (!cards.length) await loadClasses();
      }
    },
  };
})();
