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

  function abilityHtml(a) {
    return '<li><span><b>' + esc(a.label) + '</b> <small class="muted">' + esc(WG.pretty(a.kind)) + ' · level ' + esc(a.level) + '</small></span>' +
      (a.description ? '<small>' + esc(a.description) + '</small>' : '') + (a.needs && (a.description || '').indexOf(a.needs) < 0 ? '<small class="needs">' + esc(a.needs) + '</small>' : '') + '</li>';
  }
  function cardHtml(c) {
    const facts = [];
    if ((c.strengths || []).length) facts.push('<dt>Strengths</dt><dd>' + esc(c.strengths.join(', ')) + '</dd>');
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
  async function loadClasses() {
    const j = await WG.get('/api/player/options');
    cards = j.classes || []; untrained = j.untrained || '';
    if (j.default) defaultId = j.default;
    drawCards();
  }

  // A new game: a fresh world on the config's defaults, then the creation screen. Its welcome line (if written) shows above the cards.
  async function newGame() {
    const j = await WG.post('/api/session/newgame', {});
    if (!j.ok) { WG.toast('The game did not start', j.error || 'Try again in a moment.', 'err'); return; }
    intro = j.intro || '';
    if (j.classes && (j.classes.classes || []).length) { cards = j.classes.classes; defaultId = j.classes.default || defaultId; untrained = j.classes.untrained || ''; drawCards(); }
    await WG.refresh();
  }
  WG.openCreate = function () { $('cName').focus(); return {ok: true, text: ''}; };

  $('newGame').addEventListener('click', newGame);
  $('fallenBox').addEventListener('click', e => {
    if (e.target.closest('button[data-newgame]')) newGame();
    if (e.target.closest('button[data-make]')) WG.openCreate();
  });
  $('cMake').addEventListener('click', async () => {
    const pick = document.querySelector('input[name="cClass"]:checked');
    if (!pick) { $('createMsg').textContent = 'Choose a class first.'; $('createMsg').className = 'msg bad'; return; }
    $('cMake').disabled = true;
    const j = await WG.post('/api/player/create', {player: WG.PLAYER, spec: {name: $('cName').value || 'Adventurer', classes: [pick.value]}});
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
