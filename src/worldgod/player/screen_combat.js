/* Combat, and a dungeon room's question. The D1 layout: the turn strip across the top, the command window for the active
   character, and the boxes for both sides. The fight runs on the server and waits on the player's turn; this script polls
   /api/combat/state while the page is advancing the world (fast), and slowly the rest of the time (ambient), so a fight
   that starts while the player is looking elsewhere, or after a reload, is never left waiting unseen. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  const ROOM_CHOICES = {
    encounter: {fight: 'Fight', retreat: 'Retreat'},
    boss: {fight: 'Fight', retreat: 'Retreat'},
    camp: {use: 'Use the camp kit', skip: 'Keep the camp kit'},
    chests: {open: 'Open the chests', skip: 'Leave the chests'},
  };
  let timer = null, mode = 'off';     // off | ambient | fast (the page is advancing) | resume (a fight found by the ambient poll)
  let inflight = false, idle = 0, missing = 0;
  let combatSig = '';                 // what the choices were last drawn for: a poll redraws them only when this changes, so a click lands
  let turnView = null, turnNames = {}, turnMessage = '', turnKey = '';   // the turn on screen, kept to redraw its choices
  let pendingAbility = null;          // an ability waiting for its target
  let fightLog = [], fightSeen = new Set();   // what the beats of this fight said, so far: a fight spans several beats

  const hasCharacter = () => !!(WG.state && WG.state.character);
  function setTimer(m) {
    if (timer) clearInterval(timer);
    timer = null; mode = m;
    if (m === 'ambient') timer = setInterval(poll, 2000);
    else if (m === 'fast' || m === 'resume') timer = setInterval(poll, 400);
  }
  function active(on, v) {
    const was = WG.combatView ? WG.combatView.kind : null;
    const changed = WG.combatActive !== on || was !== (on ? v.kind : null);
    WG.combatActive = on;
    WG.combatView = on ? v : null;
    if (!on) { WG.goalOverride = null; WG.combatVitals = null; fightLog = []; fightSeen = new Set(); }
    if (changed) { WG.renderGoal(); WG.renderVitals(); WG.layout(); }
  }
  function reset() {
    combatSig = ''; turnKey = ''; pendingAbility = null; turnView = null;
    $('combatError').textContent = '';
  }
  // A fight runs over several beats, and the log shows only the last one. So each beat's events are kept here while the fight lasts.
  // Lines from an answer to a choice are marked live. When the beat's log brings the same line, the live one is kept and not repeated.
  function collectFight() {
    const lc = WG.state && WG.state.last_cycle;
    if (lc && lc.events) lc.events.forEach(e => {
      const key = lc.cycle + '|' + e.text;
      if (fightSeen.has(key)) return;
      fightSeen.add(key);
      const live = fightLog.find(x => x.live && x.text === e.text);
      if (live) live.live = false; else fightLog.push({text: e.text});
    });
    drawLog();
  }
  function drawLog() {
    $('combatLog').innerHTML = fightLog.map(e => '<li><span>' + esc(e.text) + '</span></li>').join('') ||
      '<li class="muted">Nothing yet. Each choice shows here as the fight goes on.</li>';
  }
  function addLive(events) {
    (events || []).forEach(e => fightLog.push({text: e.text, live: true}));
    drawLog();
  }
  // The healing potions the character carries: from the state's numbers (refreshed after each drink), or the turn's own count.
  function potionCount() {
    const n = WG.state && WG.state.numbers;
    const c = n && (n.consumables || []).find(x => x.id === 'healing_potion');
    if (c) return c.count;
    return turnView && turnView.options && turnView.options.potions != null ? turnView.options.potions : null;
  }

  // ---- Sending a choice ---------------------------------------------------------------------------------------------
  async function sendCombat(action) {
    $('combatError').textContent = '';
    document.querySelectorAll('#view-combat button').forEach(b => { b.disabled = true; });
    const j = await WG.post('/api/combat/act', {player: WG.PLAYER, action: action});
    if (!j.ok) {
      $('combatError').textContent = j.error === 'The game did not answer. Is the studio still running?' ? 'That choice did not reach the game. Try again.' : j.error;
      combatSig = '';   // the next poll draws the choices again
      return;
    }
    addLive(j.events);
    combatSig = '';     // whatever comes next is drawn fresh, with its buttons enabled
    if (action.kind === 'potion') WG.refresh();   // the count and the numbers changed
    if (j.waiting && j.combat && j.combat.waiting) {
      applyView(j.combat);   // the fight is back at this player's turn: draw it now
    } else {
      $('combatMsg').textContent = j.fight_over ? 'The fight is over.' : 'Choice sent. Waiting for the fight to go on.';
      if (j.fight_over) poll();
    }
  }

  // ---- The turn's choices -------------------------------------------------------------------------------------------
  // They are drawn again only when the turn changes (see poll). An ability with more than one target waits in
  // pendingAbility until a target is picked, or until it is cancelled.
  function showTurnMessage() {
    $('combatMsg').textContent = pendingAbility ? 'Choose who ' + pendingAbility.label + ' is used on, or cancel.' : turnMessage;
  }
  const row = (icon, label, small, go, attrs, disabledReason, key) =>
    '<li><button type="button" class="row-btn" data-fkey="' + esc(key) + '" ' + attrs +
    (disabledReason ? ' aria-disabled="true" aria-describedby="r-' + esc(key) + '"' : '') + '>' + WG.icon(icon) +
    '<span class="t"><b>' + esc(label) + '</b>' + (small ? '<small>' + esc(small) + '</small>' : '') +
    (disabledReason ? '<small class="reason" id="r-' + esc(key) + '">' + esc(disabledReason) + '</small>' : '') + '</span>' +
    '<span class="go">' + esc(go || '') + '</span></button></li>';

  function drawCommands() {
    const box = $('combatCommands');
    const v = turnView;
    const can = v.options || {};
    // your own side shows its hit points; a foe shows how hurt it looks (the engine sends a word and a bar, not its hit points)
    const hpText = key => { const f = (v.fighters || []).find(x => x.key === key); return !f ? '' : f.condition !== undefined ? f.condition : Math.max(0, Math.round(f.hp)) + ' / ' + Math.round(f.max_hp) + ' HP'; };
    if (pendingAbility) {
      box.innerHTML = '<div class="indexed"><button type="button" class="btn quiet sm" data-cancel-ability style="margin:var(--s3) var(--s4)">' + WG.icon('back') + ' Cancel <kbd>Esc</kbd></button>' +
        '<h4 class="cmd-group-t">Use ' + esc(pendingAbility.label) + ' on</h4><ul class="rows">' +
        pendingAbility.targets.map(key => row('bolt', 'Use ' + pendingAbility.label + ' on ' + (turnNames[key] || key), hpText(key), '', 'data-ability-target="' + esc(key) + '"', '', 'at-' + key)).join('') +
        '</ul></div>';
      return;
    }
    const attack = (v.targets || []).map(t => row('sword', 'Strike ' + t.name, hpText(t.key), '', 'data-target="' + esc(t.key) + '"', '', 't-' + t.key)).join('');
    const abil = (v.abilities || []).map((a, i) => {
      const none = !(a.targets || []).length;
      const why = !a.usable ? 'Cannot use now' : (none ? 'No one in reach' : '');
      return row('bolt', a.label, a.description || '', a.mp + ' MP', 'data-ability="' + i + '"', why, 'a-' + i);
    }).join('');
    const left = potionCount();
    const potions = can.potion
      ? (can.potion_targets || []).map(key => row('flask', key === v.actor ? 'Drink a potion' : 'Give ' + (turnNames[key] || key) + ' a potion',
          left != null ? left + ' left' : '', '', 'data-potion="' + esc(key) + '"', '', 'p-' + key)).join('')
      : row('flask', 'Drink a potion', '', '', 'data-none="1"', (left === 0 || can.potions === 0) ? 'No potions' : 'No one is hurt', 'p-none');
    box.innerHTML = '<div class="indexed">' +
      '<h4 class="cmd-group-t">Attack</h4><ul class="rows">' + (attack || '<li class="row-plain dim">No one to strike.</li>') + '</ul>' +
      ((v.abilities || []).length ? '<h4 class="cmd-group-t">Abilities</h4><ul class="rows">' + abil + '</ul>' : '') +
      '<h4 class="cmd-group-t">Items</h4><ul class="rows">' + potions + '</ul>' +
      '<h4 class="cmd-group-t">Guard or flee</h4><ul class="rows">' +
      row('shield', 'Brace', 'Guard until your next turn.', '', 'data-brace="1"', '', 'brace') +
      row(can.retreat ? 'exit' : 'lock', 'Retreat', '', '', 'data-retreat="1"', can.retreat ? '' : 'There is no retreat from this fight.', 'retreat') +
      '</ul></div>';
  }
  function chooseAbility(ability) {
    const targets = ability.targets || [];
    // an ability that hits every foe or ally it reaches, or that is for the actor alone, needs no target picked: it goes at once
    if (ability.area || (targets.length === 1 && targets[0] === turnView.actor)) {
      sendCombat({kind: 'ability', ability: ability.id, target: targets[0]});
      return;
    }
    pendingAbility = ability;
    showTurnMessage();
    WG.keepFocus($('combatCommands'), drawCommands);
    const c = $('combatCommands').querySelector('[data-cancel-ability]');
    if (c) c.focus({preventScroll: true});
  }
  function cancelAbility() {
    pendingAbility = null;
    showTurnMessage();
    drawCommands();
    const first = $('combatCommands').querySelector('button.row-btn:not([aria-disabled="true"])');
    if (first) first.focus({preventScroll: true});
  }
  $('combatCommands').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    if (b.hasAttribute('data-cancel-ability')) { cancelAbility(); return; }
    if (b.getAttribute('aria-disabled') === 'true') return;
    const d = b.dataset;
    if (d.room != null) sendCombat({kind: 'room', choice: d.room});
    else if (d.abilityTarget != null) sendCombat({kind: 'ability', ability: pendingAbility.id, target: d.abilityTarget});
    else if (d.target != null) sendCombat({kind: 'blow', target: d.target});
    else if (d.ability != null) chooseAbility((turnView.abilities || [])[Number(d.ability)]);
    else if (d.potion != null) sendCombat({kind: 'potion', target: d.potion});
    else if (d.brace != null) sendCombat({kind: 'brace'});
    else if (d.retreat != null) sendCombat({kind: 'retreat'});
  });

  // ---- The strip and the boxes -------------------------------------------------------------------------------------
  function drawBoxes(v) {
    const unit = f => {
      const foe = f.condition !== undefined;   // a foe: a bar and a word. Your own side: hit points
      const hp = foe ? 0 : Math.max(0, f.hp), pct = foe ? Math.round(f.fraction * 100) : (f.max_hp > 0 ? Math.min(100, hp / f.max_hp * 100) : 0);
      const down = foe ? f.condition === 'down' : f.hp <= 0;
      const you = f.key === v.actor;
      // a foe the character knows (from earlier fights or a guide) carries its look and notes: small text under the name
      const known = foe && f.lore ? [f.lore.look].concat(f.lore.notes || []).filter(Boolean).join(' · ') : '';
      return '<li class="unit' + (down ? ' down' : '') + (you ? ' active' : '') + '"><div class="top"><b>' + esc(f.name) + '</b>' +
        (you ? WG.tag('Acting', 'now') : '') + (down ? WG.tag('Down', 'dim') : '') +
        '<span class="state num">' + (foe ? esc(f.condition) : Math.round(hp) + ' / ' + Math.round(f.max_hp)) + '</span></div>' +
        (known ? '<p class="foe-lore"><small>' + esc(known) + '</small></p>' : '') +
        '<div class="seg ' + (f.side === 'foes' ? 'foe' : 'hp') + '" role="meter" aria-label="' + esc(f.name) + (foe ? ' condition' : ' hit points') + '" aria-valuemin="0" aria-valuemax="' + (foe ? 100 : Math.round(f.max_hp)) +
        '" aria-valuenow="' + (foe ? pct : Math.round(hp)) + '"' + (foe ? ' aria-valuetext="' + esc(f.condition) + '"' : '') + '><span style="--v:' + pct + '%"></span></div></li>';
    };
    const side = s => (v.fighters || []).filter(f => f.side === s);
    $('battleBoxes').innerHTML =
      '<section class="window foe" aria-labelledby="foesTitle"><div class="in"><h3 class="window-head" id="foesTitle">Foes <span class="r">' + side('foes').length + '</span></h3><ul>' + side('foes').map(unit).join('') + '</ul></div></section>' +
      '<section class="window cool" aria-labelledby="sideTitle"><div class="in"><h3 class="window-head" id="sideTitle">Your side <span class="r">' + side('party').length + '</span></h3><ul>' + side('party').map(unit).join('') + '</ul></div></section>';
  }
  function drawStrip(v) {
    $('combatRound').textContent = 'Round ' + v.round;
    // the round's order: those before the one acting have had their turn, those after still have theirs to come
    const now = (v.order || []).findIndex(f => f.key === v.actor);
    $('combatOrder').innerHTML = (v.order || []).map((f, i) =>
      '<li class="side-' + esc(f.side) + (i === now ? ' is-now' : (i < now ? ' is-done' : '')) + '"' + (i === now ? ' aria-current="step"' : '') + '>' +
      '<span class="ix">' + String(i + 1).padStart(2, '0') + (i === now ? ' · NOW' : '') + '</span><span class="nm">' + esc(f.name) + '</span>' +
      '<span class="sd">' + (f.side === 'foes' ? 'Foe' : 'Your side') + (i < now ? ' · done' : '') + '</span></li>').join('');
  }

  // ---- One poll ----------------------------------------------------------------------------------------------------
  // A turn-based fight is over: what the beat added that the fight's own log did not show (a hunt's "finds 1 ichor") is said once, as a toast,
  // since the log window is out of sight after a fight.
  function reportOutcome(shown) {
    const lc = WG.state && WG.state.last_cycle;
    const news = ((lc && lc.events) || []).map(e => e.text).filter(t => t && shown.indexOf(t) < 0);
    if (news.length) WG.toast('After the fight', news.join(' '), 'good');
  }
  async function poll() {
    if (inflight) return;
    inflight = true;
    let v;
    try { v = await WG.get('/api/combat/state?player=' + WG.PLAYER); } catch (error) { inflight = false; return; }
    inflight = false;
    applyView(v);
  }
  function applyView(v) {
    if (!v.waiting) {
      // between turns the fight is still running on the server, so the view holds for a moment before it clears
      if (++missing >= 3 || mode === 'ambient') {
        const was = WG.combatActive, shown = fightLog.map(e => e.text), wasTurn = !!(WG.combatView && WG.combatView.kind === 'turn');
        reset(); active(false);
        // the fight ended on the server: take the new beat now, so the log and the numbers show what the last turns did
        if (was) Promise.resolve(WG.refresh()).then(() => { if (wasTurn) reportOutcome(shown); });
      }
      if (mode === 'resume' && ++idle >= 25) WG.screens.combat.stopWatch();
      return;
    }
    missing = 0; idle = 0;
    collectFight();
    if (mode === 'ambient') setTimer('resume');   // a fight is waiting that this page did not start: watch it closely
    const room = v.kind === 'room';
    const names = {};
    (v.fighters || []).forEach(f => { names[f.key] = f.name; });
    const actor = (v.fighters || []).find(f => f.key === v.actor);
    WG.combatVitals = actor ? {hp: actor.hp, max: actor.max_hp} : null;
    WG.goalOverride = room ? 'Your choice in the dungeon' : 'Your turn in combat: ' + v.actor_name;
    active(true, v);
    WG.renderGoal(); WG.renderVitals();
    $('combatTitle').textContent = room ? 'Dungeon' : 'Combat';
    $('cmdHead').textContent = room ? 'Dungeon' : 'Command · ' + v.actor_name;
    $('battleBoxes').hidden = room;
    if (!room) { drawBoxes(v); drawStrip(v); }
    // the choices are drawn once per turn, so a poll never redraws a button under a click
    const sig = JSON.stringify([v.kind, v.round, v.actor, v.prompt ? v.prompt.id : '', v.targets || [], v.options || {}]);
    if (sig === combatSig) return;
    combatSig = sig;
    // a new turn drops any ability waiting for its target; a redraw of the same turn (after a refused choice) keeps it
    const key = [v.kind, v.round, v.actor, v.prompt ? v.prompt.id : ''].join('|');
    const newTurn = key !== turnKey;
    // a turn that follows an earlier one: the beat has moved on, so the log and the numbers are taken again
    if (newTurn && turnKey) WG.refresh();
    if (newTurn) { turnKey = key; pendingAbility = null; }
    if (room) {
      const p = v.prompt;
      const table = ROOM_CHOICES[p.room_kind] || {};
      $('combatMsg').textContent = p.label + ': ' + p.question.charAt(0).toUpperCase() + p.question.slice(1) + '?';
      WG.keepFocus($('combatCommands'), () => {
        $('combatCommands').innerHTML = '<div class="indexed"><ul class="rows">' + p.options.map(o =>
          row(o === 'retreat' ? 'exit' : 'sword', table[o] || o, '', '', 'data-room="' + esc(o) + '"', '', 'room-' + o)).join('') + '</ul></div>';
      });
    } else {
      const can = v.options || {};
      turnView = v;
      turnNames = names;
      turnMessage = 'Your turn: ' + v.actor_name + '. Choose an action' + (can.retreat ? '.' : '. There is no retreat from this fight.');
      showTurnMessage();
      WG.keepFocus($('combatCommands'), drawCommands);
    }
    if (newTurn) $('cmdHead').focus({preventScroll: true});   // a new turn: the keyboard starts at the top of its commands
  }

  WG.screens.combat = {
    // the page is advancing the world: poll fast until it answers
    startWatch: function () { reset(); missing = 0; setTimer('fast'); },
    stopWatch: function () {
      const was = WG.combatActive;
      setTimer(hasCharacter() ? 'ambient' : 'off');
      reset();
      active(false);
      if (was) $('main').focus({preventScroll: true});   // the fight's buttons are gone: keep the keyboard on the page
    },
    // Esc inside a fight cancels an ability waiting for its target; a fight itself cannot be closed
    escape: function () { if (pendingAbility) { cancelAbility(); return true; } return false; },
    onState: function (state) {
      if (!state.character) { if (mode !== 'off') { setTimer('off'); reset(); active(false); } return; }
      if (mode === 'off') { setTimer('ambient'); poll(); }
    },
  };
})();
