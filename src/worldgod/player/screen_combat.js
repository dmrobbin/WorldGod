/* The fight screen, and a dungeon room's question (docs/COMBAT_FEEL.md). A fight runs on the server and waits only on the player's turn; its structured events
   (combat._Tape) come from /api/combat/state?since=&fight= and this page queues them and plays them at its own pace: the line-up, then each action (the one acting is
   lit, a card says what happened, a number floats on the target and its bar drops), a log grouped by round, a summary line at each round's end, and a conclusion.
   The player's own turn opens the command window only when every queued event has been shown. Every fight opens on the VS screen (your side, the foes, then Fight; a wild
   fight's System lines sit above it) and ends on the conclusion screen (the server's `outro`). The screen stays up after the end until the conclusion is closed. The page polls fast while a fight is on screen, and slowly the rest of the time
   (ambient), so a fight that starts while the player is looking elsewhere, or after a reload, is never left waiting unseen. The popover is screen_combat_tip.js. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  const ROOM_CHOICES = {
    encounter: {fight: 'Fight', retreat: 'Retreat'},
    boss: {fight: 'Fight', retreat: 'Retreat'},
    camp: {use: 'Use the camp kit', skip: 'Keep the camp kit'},
    chests: {open: 'Open the chests', skip: 'Leave the chests'},
    loot: {need: 'Need', greed: 'Greed', pass: 'Pass', continue: 'Continue'},
    move: {retreat: 'Retreat'},
  };
  const STATUS = {slow: ['Slowed', 'bad'], poison: ['Poisoned', 'bad'], weaken: ['Weakened', 'bad'], bleed: ['Bleeding', 'bad'], burn: ['Burning', 'bad'], stagger: ['Staggered', 'bad'], petrify: ['Petrified', 'bad'], asleep: ['Asleep', 'bad'], steady: ['Steady', 'good'],
    silence: ['Silenced', 'bad'], blind: ['Blinded', 'bad'], fear: ['Afraid', 'bad'], root: ['Rooted', 'bad'], charm: ['Charmed', 'bad'], vulnerable: ['Vulnerable', 'bad'], mark: ['Marked', 'bad'],
    haste: ['Hasted', 'good'], shield: ['Shielded', 'good'], regenerate: ['Regenerating', 'good'], guard: ['Guarding', 'good'], taunt: ['Taunting', 'good'],
    attack_up: ['Attack up', 'good'], crit_up: ['Crit up', 'good'], dodge_up: ['Dodge up', 'good'], hit_up: ['Hit up', 'good'], armour_up: ['Armour up', 'good'], ward_up: ['Ward up', 'good'], block_up: ['Block up', 'good'],
    attack_down: ['Attack down', 'bad'], rise: ['Will rise', 'good'], airborne: ['In the air', 'good'], set: ['Set', 'good'], hidden: ['Hidden', 'good'], last_stand: ['Last stand', 'good'], act_twice: ['Acts twice', 'good'], act_first: ['Acts first', 'good'], act_last: ['Acts last', 'bad'], act_sooner: ['Acts sooner', 'good'], skills_free: ['Skills cost no mana', 'good'], envenom: ['Skills poison', 'good'], feint: ['Next skill cannot miss and crits', 'good'], crit_sure: ['Ranged skills crit', 'good'], cover: ['Covering the front row', 'good'], hail: ['Skills hit every foe', 'good'], bullseye: ['Ranged skills cannot miss', 'good'], penance: ['Penance', 'bad'], spears: ['Spearing the front row', 'good'], block_double: ['Block chance doubled', 'good'], duel: ['In a duel', 'good'], act_later: ['Acts later', 'bad'], crit_down: ['Crit down', 'bad'], dodge_down: ['Dodge down', 'bad'], hit_down: ['Hit down', 'bad'], armour_down: ['Armour down', 'bad'], ward_down: ['Ward down', 'bad'], block_down: ['Block down', 'bad'],
    freeze: ['Frozen', 'bad'], shock: ['Shocked', 'bad'], thrift_up: ['Spells cheaper', 'good'], thrift_down: ['Spells dearer', 'bad'], resist_up: ['Resist up', 'good'], resist_down: ['Resist down', 'bad'], spell_free: ['Next spell free', 'good'], spell_dear: ['Next spell dearer', 'bad'],
    spell_swift: ['Next spell instant', 'good'], infuse: ['Infused', 'good'], evasive: ['Evasive', 'good'], next_hit_less: ['Next hit softened', 'good'], thorns: ['Aura', 'good'],
    burn_on_hit: ['Attacks burn', 'good'], shock_on_hit: ['Attacks shock', 'good'], burn_on_struck: ['Burns attackers', 'good'], shock_on_struck: ['Shocks attackers', 'good'], slow_on_struck: ['Slows attackers', 'good'], storm: ['Storm', 'good'],
    spell_wall: ['Spell wall', 'good'], invulnerable: ['Invulnerable', 'good'], burden: ['Attacks shared', 'good'], counter: ['Counter', 'good'],
    discord: ['Confused', 'bad'], puppet: ['Controlled', 'bad'], decoy: ['Decoy', 'good'], immune: ['Immune', 'good']};
  const stName = s => (STATUS[s] || [String(s).charAt(0).toUpperCase() + String(s).slice(1), 'bad'])[0];
  const stKind = s => (STATUS[s] || [0, 'bad'])[1];
  // a stat status says how much and what it covers ("20% more, spells only"): the chip's hover and the card's line. Other statuses have nothing to add.
  // a fighter's stacks (Combo 2/5, Bloodlust 7/10): the server sends a list of {name, n, max} for a fighter that can build any, and nothing for the rest
  const stName2 = s => s.name.charAt(0).toUpperCase() + s.name.slice(1).replace(/_/g, ' ');
  const STAT_WORDS = /^(attack|crit|dodge|hit|armour|ward|block|thrift|resist)_(up|down)$/;
  const SCOPE_WORDS = {blow: 'basic attacks', skill: 'skills', spell: 'spells', melee: 'melee', ranged: 'ranged'};
  let RULES = {};   // the fight's control numbers (the lineup carries them), so a status can say what it costs
  const ruleShare = (key, dflt) => Math.round((RULES[key] !== undefined ? RULES[key] : dflt / 100) * 100);
  const stDetail = s => {
    if (s.status === 'guard') return (s.for ? 'covers ' + dn(s.for) : 'covers every ally') + (s.chance && s.chance < 1 ? ', ' + Math.round(s.chance * 100) + '% of the time' : '');
    if (s.status === 'set') return s.every ? 'strikes every foe that acts' : 'strikes the first foe to act';
    if (s.status === 'airborne') return 'out of reach; lands in ' + s.turns + (s.turns === 1 ? ' turn' : ' turns');
    const pc = Math.round((s.amount || 0) * 100);
    if (s.status === 'infuse') return 'attacks and skills deal ' + (s.type === 'weakest' ? 'the element the foe resists least' : s.type) + ' damage, +' + pc + '%';
    if (s.status === 'spell_dear') return 'the next spell costs ' + pc + '% more mana';
    if (s.status === 'next_hit_less') return 'the next attack taken does ' + pc + '% less';
    if (s.status === 'thorns') return 'a melee attacker takes ' + (s.type || 'fire') + ' damage';
    if (s.status === 'shock') return pc + '% a turn to lose the turn';
    if (s.status === 'stagger') return 'acts last, deals ' + ruleShare('stagger_damage', 25) + '% less';
    if (s.status === 'fear') return 'attack or defend only, deals ' + ruleShare('fear_damage', 15) + '% less';
    if (s.status === 'petrify') return 'loses the turn, takes ' + ruleShare('petrify_taken', 30) + '% less';
    if (s.status === 'steady') return 'cannot be petrified, frozen, shocked or charmed';
    if (/_on_(hit|struck)$/.test(s.status)) return pc >= 100 ? 'always' : pc + '% of the time';
    if (s.amount === undefined || !STAT_WORDS.test(s.status)) return '';
    const share = /^(attack|armour|ward|thrift|resist)_/.test(s.status), n = Math.round(s.amount * 100);
    const scope = (s.applies_to || []).concat(s.delivery || []).map(k => SCOPE_WORDS[k] || k).concat((s.types || []).map(t => t + ' damage'));
    return (s.status.endsWith('_up') ? '+' : '-') + n + (share ? '%' : ' points') + (scope.length ? ', ' + scope.join(' and ') + ' only' : '');
  };
  const UNIT = {slow: 2400, normal: 1500, fast: 750};       // how long a plain action stays on screen, by the speed setting
  const SKULL = '<svg class="skull" viewBox="0 0 16 16" role="img" aria-label="Level: far beyond you" focusable="false"><path d="M3 7 L5 2 H11 L13 7 V10 L11 11 V14 H5 V11 L3 10 Z"/><path d="M5.5 7 H7 V9 H5.5 Z M9 7 H10.5 V9 H9 Z M8 10 V11 M7 12 V14 M9 12 V14"/></svg>';
  const rmMedia = window.matchMedia('(prefers-reduced-motion: reduce)');
  const reduced = () => rmMedia.matches;

  // ---- What the page keeps ---------------------------------------------------------------------------------------------
  let pollTimer = null, pollMode = 'off';       // off | ambient | fast
  let inflight = false;
  let phase = 'idle';                           // idle | opening (the VS screen) | fight (playing, deciding) | outro (the conclusion) | room (a dungeon room's question)
  let fightNo = null, cursor = -1;              // which fight the page's cursor belongs to, and the last event it has been sent
  let queue = [], history = [], F = {}, orderKeys = [], acted = new Set(), activeKey = null, round = 0, info = {};
  let waitView = null, acting = false;          // the turn or room the server is waiting on; an answer is on its way
  let playTimer = null, paused = false, decision = false, finished = false, skipping = false, seenFirst = false;
  let target = null, pendingAbility = null, logRound = null, endEvent = null, startCycle = -1, decisionKey = '', logOpen = false;   // logOpen: the full fight log is expanded under the Last line
  let ME = null;
  let pop = null, popPrefs = {tab: 'usable', sort: 'rank'};   // the Skills or Items list that is open (screen: the command bar), and the page and sort the player last chose
  let outroData = null, outroTries = 0;         // the server's conclusion for the fight on screen (`outro`), and how often the page has waited for it

  const hasCharacter = () => !!(WG.state && WG.state.character);
  const mine = k => k === ME;
  const speedNow = () => (WG.prefs && WG.prefs().fight) || 'normal';
  const lvHtml = f => f.far_above ? SKULL : f.level ? 'Lv ' + f.level : '';
  const lvText = f => f.far_above ? 'Level: far beyond you' : f.level ? 'Level ' + f.level : '';
  const look = f => (f && f.look ? f.look.charAt(0).toUpperCase() + f.look.slice(1) + '.' : '');
  const standing = side => Object.values(F).filter(f => f.side === side && !f.down);
  // a foe's name gets a letter when two share it (the engine names its room monsters alike)
  function dn(key) {
    const f = F[key]; if (!f) return key;
    const same = Object.values(F).filter(x => x.name === f.name && x.side === f.side);
    return same.length > 1 ? f.name + ' ' + String.fromCharCode(65 + same.findIndex(x => x.key === key)) : f.name;
  }

  // a foe's name with its monster line after it, small and muted ("Hatchling (Serpent line)"), where the page has room for it: the line-up. Not in every log line, which would only crowd them.
  const dnx = f => esc(dn(f.key)) + (f.line ? ' <small class="muted">(' + esc(f.line) + ')</small>' : '');

  // ---- Polling ---------------------------------------------------------------------------------------------------------
  function setTimer(m) {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = null; pollMode = m;
    if (m === 'ambient') pollTimer = setInterval(poll, 2000);
    else if (m === 'fast') pollTimer = setInterval(poll, 400);
  }
  const engaged = () => phase !== 'idle';
  function settleTimer() { setTimer(engaged() ? 'fast' : (hasCharacter() ? 'ambient' : 'off')); }
  async function poll() {
    if (inflight) return;
    inflight = true;
    let v;
    try { v = await WG.get('/api/combat/state?player=' + WG.PLAYER + '&since=' + cursor + (fightNo != null ? '&fight=' + fightNo : '')); } catch (error) { inflight = false; return; }
    inflight = false;
    applyView(v);
  }
  function applyView(v) {
    if (!hasCharacter()) return;
    if ('instance' in v && WG.state && JSON.stringify(WG.state.instance || null) !== JSON.stringify(v.instance || null)) { WG.state.instance = v.instance || null; WG.renderGoal(); }   // inside a dungeon: the header names it and the room
    ME = WG.state.character.id;
    if (v.fight != null && 'events' in v) {
      if (v.fight !== fightNo) {
        // A different fight from the one the cursor is in. A fight already over when the page first looks (a reload) is not replayed.
        if (fightNo == null && !seenFirst && v.events_over) { fightNo = v.fight; cursor = v.cursor; seenFirst = true; return; }
        if ((phase === 'fight' && finished) || phase === 'outro') { seenFirst = true; waitView = v.waiting ? v : null; return; }   // the conclusion is still up: the next fight waits for it
        newFight(v.fight);
      }
      seenFirst = true;
      if (v.events.length) { queue.push.apply(queue, v.events); cursor = v.cursor; }
      if (v.outro) outroData = v.outro;
    } else if (!('events' in v)) seenFirst = true;
    if (!acting) waitView = v.waiting ? v : null;
    if (phase === 'room' && movedOn && !waitView && !queue.length && !acting && !(v.instance && v.instance.playing)) { movedOn = false; show('idle'); return; }   // the run is over: no more rooms to choose
    if (phase === 'room' && WG.loot.isOpen() && !waitView && !queue.length && !acting) { WG.loot.hide(); show('idle'); return; }   // the run has nothing more to ask about the loot
    if ((phase === 'fight' && finished) || phase === 'outro') return;
    const room = waitView && waitView.kind === 'room';
    if (!engaged()) {
      if (queue.length) openFight();            // a fight that was fought (a companion's blow may have ended it) is shown before the next room's question, however quick it was
      else if (room) showRoom();
      else if (waitView) openFight();
      else return;
    } else if (phase === 'room' && (queue.length || (!room && waitView))) openFight();
    if (phase === 'room') { if (room) drawRoom(); return; }
    if (phase === 'opening') return;   // waits for the Fight button
    pump();
  }

  // ---- A new fight -----------------------------------------------------------------------------------------------------
  function newFight(no) {
    clearTimeout(playTimer); playTimer = null;
    queue = []; history = []; F = {}; orderKeys = []; acted = new Set(); activeKey = null; round = 0; info = {};
    paused = false; decision = false; finished = false; skipping = false; target = null; pendingAbility = null; logRound = null; endEvent = null; decisionKey = ''; outroData = null;
    fightNo = no; cursor = -1; closePop(false); popPrefs = {tab: 'usable', sort: 'rank'}; logOpen = false;
    $('foeList').innerHTML = ''; $('sideList').innerHTML = ''; $('combatOrder').innerHTML = ''; $('combatLog').innerHTML = ''; setLast('', ''); drawLogOpen();
    $('combatError').textContent = ''; $('combatCommands').innerHTML = ''; $('combatMsg').textContent = '';
    $('cmdHead').textContent = 'Command'; $('combatRound').textContent = 'Line-up';
    WG.fxTip.close();
  }
  function goal(tag, text) { WG.goalOverride = text; WG.goalOverrideTag = tag; WG.renderGoal(); }
  function show(p) {
    phase = p;
    if (p !== 'fight') closePop(false);
    if (p !== 'room') WG.loot.hide();
    const was = WG.combatActive;
    WG.combatActive = p !== 'idle';
    WG.combatView = p === 'idle' ? null : {kind: p === 'room' ? 'room' : 'turn'};
    $('fxOpen').hidden = p !== 'opening';
    $('fxOutro').hidden = p !== 'outro';
    $('fxFight').hidden = !(p === 'fight' || p === 'room' || p === 'outro');
    const solo = p === 'room', out = p === 'outro';   // a room's question shows only the command window; the conclusion keeps the fight's whole log below it
    ['fxTop', 'battleBoxes'].forEach(id => { $(id).hidden = solo || out; });
    if (p !== 'fight') logOpen = false;
    $('fxLogWin').hidden = solo || (!out && !logOpen); $('fxCmd').hidden = out; drawLogOpen();
    $('fxGrid').classList.toggle('solo', solo); $('fxGrid').classList.toggle('logonly', out);
    if (p === 'idle') { WG.goalOverride = null; WG.goalOverrideTag = null; WG.combatVitals = null; WG.fxTip.close(); }
    WG.layout(); WG.renderGoal(); WG.renderVitals();
    settleTimer();
    if (p === 'idle' && WG.pendingRunCard) { const card = WG.pendingRunCard; WG.pendingRunCard = null; WG.showRunCard(card); }   // a dungeon run's card that waited for the recap
    if (was !== WG.combatActive && p !== 'idle') {   // on a phone the fight sits below the goal and the character card: bring it up so the player does not have to look for it
      const phone = window.matchMedia('(max-width: 760px)').matches;
      window.scrollTo({top: phone ? Math.max(0, $('view-combat').getBoundingClientRect().top + window.scrollY - 8) : 0, behavior: 'instant'});
    }
  }
  function openFight() {
    startCycle = WG.state && WG.state.last_cycle ? WG.state.last_cycle.cycle : -1;
    const first = queue.find(e => e.type === 'lineup');
    if (first && !history.length) { drawOpening(first); show('opening'); goal('Next', first.kind === 'wild' ? (first.where ? 'Something found you in ' + first.where + ': begin the fight' : 'Something is on the road: begin the fight') : 'The fight is about to begin'); $('fxOpenFight').focus({preventScroll: true}); return; }
    show('fight'); goal('Watch', 'The fight is starting'); updateControls();
  }
  // the VS screen: one box for each fighter. A foe far beyond you shows the skull for its level and no rank (the server leaves both out).
  function drawOpening(e) {
    const wild = e.kind === 'wild' && e.scene && e.scene.length;
    $('fxOpen').className = 'window fx-vs ' + (wild ? 'hot alert' : 'cool');
    $('fxVsSrc').hidden = !wild;
    $('fxOpenT').textContent = wild ? (e.where ? 'Something found you in ' + e.where : 'Something on the road') : e.where ? 'Fight in ' + e.where : 'Fight';
    $('fxScene').innerHTML = wild ? e.scene.map(t => '<p class="scene">' + esc(t) + '</p>').join('') : '';
    const named = f => { const same = e.fighters.filter(x => x.name === f.name && x.side === f.side); return same.length > 1 ? f.name + ' ' + String.fromCharCode(65 + same.indexOf(f)) : f.name; };
    const box = f => '<li class="vs-box side-' + f.side + (f.art ? ' has-art' : '') + '">' + WG.art(f.art, 64) + '<span class="vs-name">' + esc(named(f)) + (f.key === ME ? ' <span class="tag">You</span>' : '') + '</span>' + (f.line ? '<span class="vs-line">' + esc(f.line) + '</span>' : '') +
      '<span class="vs-meta">' + (f.rank ? '<span>Rank ' + esc(f.rank) + '</span>' : '') + (lvHtml(f) ? '<span>' + lvHtml(f) + '</span>' : '') + (f.far_above ? '<span>Far beyond you</span>' : '') + (f.row === 'back' ? '<span>Back row</span>' : '') + '</span>' +
      (f.side === 'foes' && f.look ? '<span class="vs-look">' + esc(look(f)) + '</span>' : '') +
      ((f.marks || []).length ? '<ul class="vs-marks" aria-label="Mutations">' + f.marks.map(m => '<li><b>' + esc(m.label) + '</b>' + (m.exclusive ? ' <em class="vs-excl">Exclusive</em>' : '') + (m.text ? ' <span>' + esc(m.text) + '</span>' : '') + '</li>').join('') + '</ul>' : '') + '</li>';
    $('vsParty').innerHTML = e.fighters.filter(f => f.side === 'party').sort((a, b) => (b.key === ME) - (a.key === ME)).map(box).join('');   // you first
    $('vsFoes').innerHTML = e.fighters.filter(f => f.side === 'foes').map(box).join('');
    syncVitals(e.fighters.find(f => f.key === ME));   // the bars start from the line-up, not from a state the server may already have settled
  }
  $('fxOpenFight').addEventListener('click', () => { show('fight'); goal('Watch', 'The fight is starting'); updateControls(); pump(); $('cmdHead').focus({preventScroll: true}); });

  // ---- A dungeon room's question ----------------------------------------------------------------------------------------
  let roomKey = '', movedOn = false, lastRoomKind = '';   // movedOn: a "which way" answer is in, and the run is walking on (the map stays up until it asks again or ends)
  function showRoom() { decision = false; roomKey = ''; $('combatCommands').innerHTML = ''; $('combatError').textContent = ''; $('cmdHead').textContent = 'Dungeon'; show('room'); goal('Next', 'Your choice in the dungeon'); }
  function drawRoom() {
    const p = waitView.prompt, table = ROOM_CHOICES[p.room_kind] || {};
    const key = JSON.stringify([p.id, p.options]);
    if (key === roomKey) return;
    roomKey = key;
    if (p.room_kind === 'loot') {   // a chest's loot is a pop-up of its own (screen_loot.js); the room screen behind it just says what is going on
      $('cmdHead').textContent = 'Dungeon'; $('combatCommands').innerHTML = '';
      $('combatMsg').textContent = 'A chest is open: the party is dividing the loot.';
      WG.loot.show(p, choice => sendCombat({kind: 'room', choice: choice}));
      return;
    }
    WG.loot.hide();   // the run has gone on to another question
    $('fxGrid').classList.toggle('mapped', p.room_kind === 'move');
    lastRoomKind = p.room_kind; movedOn = false;
    if (p.room_kind === 'move') { drawMove(p); return; }
    $('cmdHead').textContent = p.title || 'Dungeon';   // a trial words its rooms (trials.py): "Her trial: the first test", "Her warden"
    const foeText = (p.foes || []).length && (p.lines || []).some(Boolean) ? p.foes.map((n, i) => n + (p.lines[i] ? ' (' + p.lines[i] + ')' : '')).reduce((a, n, i, all) => a + (i === 0 ? '' : i === all.length - 1 ? ' and ' : ', ') + n, '') : p.label;   // each foe with its monster line
    $('combatMsg').textContent = p.message || (p.note ? p.note + ' ' : '') + foeText + ': ' + p.question.charAt(0).toUpperCase() + p.question.slice(1) + '?';   // a run may say the whole line itself (a trial's rest)
    WG.keepFocus($('combatCommands'), () => {
      $('combatCommands').innerHTML = '<div class="indexed"><ul class="rows">' + p.options.map(o => {
        const words = (p.option_text || {})[o];   // [label, detail] where the run words an answer (a trial's retreat says what it costs)
        return row(o === 'retreat' ? 'exit' : 'sword', words ? words[0] : table[o] || o, words ? words[1] : '', '', 'data-room="' + esc(o) + '"', '', 'room-' + o);
      }).join('') + '</ul></div>';
    });
    $('cmdHead').focus({preventScroll: true});
  }

  // "Which way?": the dungeon's map (screen_dmap.js), what the last room did, and the same choices as a list. Retreat is only offered at the start room.
  function drawMove(p) {
    $('cmdHead').textContent = 'Dungeon map';
    const lab = !!p.labyrinth;   // a floor of the Depths: you may go back to the rest area from any room that is not sealed
    $('combatMsg').textContent = lab ? (p.retreat ? 'Choose a room, or go back to the rest area. What you cleared stays clear until the floor refills.' : 'Which way? This room is sealed: there is no way back to the rest area from here.')
      : p.retreat ? 'You are at the start. Choose a room, or retreat to leave the dungeon.' : 'Which way? To leave the dungeon, walk back to the start and retreat there.';
    const rows = WG.dmap.exits(p).map(e => row(e.end ? 'skull' : e.state === 'unknown' || e.state === 'sign' ? 'next' : 'back', e.text, e.detail, '', 'data-room="' + esc(e.id) + '"', '', 'room-' + e.id)).join('') +
      (p.retreat ? (lab ? row('exit', 'Back to the rest area', 'Leave the floor. The rooms you cleared stay clear today.', '', 'data-room="retreat"', '', 'room-retreat')
        : row('exit', 'Retreat', 'Walk out of the dungeon with your treasure and your life.', '', 'data-room="retreat"', '', 'room-retreat')) : '');
    const news = (p.news || []).map(t => '<li>' + esc(t) + '</li>').join('');
    WG.keepFocus($('combatCommands'), () => {
      $('combatCommands').innerHTML = '<div class="dm-card">' + (news ? '<ul class="dm-news" aria-label="What just happened in this room">' + news + '</ul>' : '') +
        WG.dmap.svg(p) + WG.dmap.legend + WG.dmap.suggestions(p) + '</div><div class="indexed dm-ways"><ul class="rows">' + rows + '</ul></div>';
      WG.dmap.fit($('combatCommands'));
    });
    $('cmdHead').focus({preventScroll: true});
  }
  // a lit room on the map is a button too
  $('combatCommands').addEventListener('click', e => {
    const g = e.target.closest('.dm-room.go'); if (g && !acting) sendCombat({kind: 'room', choice: g.dataset.room});
  });
  $('combatCommands').addEventListener('keydown', e => {
    const g = e.target.closest && e.target.closest('.dm-room.go');
    if (g && (e.key === 'Enter' || e.key === ' ') && !acting) { e.preventDefault(); sendCombat({kind: 'room', choice: g.dataset.room}); }
  });
  $('combatCommands').addEventListener('mouseover', e => {   // the list and the map are one thing: pointing at one lights the other
    const t = e.target.closest('[data-room]'); if (!t) return;
    document.querySelectorAll('#combatCommands .dm-room.hl').forEach(x => x.classList.remove('hl'));
    const g = document.querySelector('#combatCommands .dm-room[data-room="' + t.dataset.room + '"]'); if (g) g.classList.add('hl');
  });

  // ---- Words for events ------------------------------------------------------------------------------------------------
  // Damage and healing are shown as whole numbers (the engine's are tenths: 19.4 is 19); a sliver is "<1", never a misleading 0.
  const whole = q => { const r = Math.round(q); return q > 0 && r < 1 ? '<1' : String(r); };
  function resultParts(t) {
    const p = [];
    if (t.result === 'crit') p.push('<b class="n">' + whole(t.amount) + '</b> damage, critical');
    else if (t.result === 'hit') p.push('<b class="n">' + whole(t.amount) + '</b> damage');
    else if (t.result === 'miss') p.push('missed');
    else if (t.result === 'dodge') p.push('dodged');
    else if (t.result === 'heal') p.push(t.healed ? 'healed <b class="n">' + whole(t.healed) + '</b>' : 'no effect');
    (t.statuses || []).forEach(s => p.push(stName(s.status).toLowerCase() + ' for ' + s.turns + ' turns'));
    if (t.fell) p.push('<b>falls</b>');
    if (t.revived) p.push('<b>rises</b>');
    return p;
  }
  function verbLine(e) {
    const a = dn(e.actor);
    if (e.action === 'blow') return a + ' strikes ';
    if (e.action === 'ability') return a + ' uses ' + e.label + ' on ';
    if (e.action === 'brace') return a + ' braces';
    if (e.action === 'airborne') return a + ' is in the air';
    if (e.action === 'frozen') return a + ' is frozen solid and loses the turn';
    if (e.action === 'shocked') return a + ' is shocked and loses the turn';
    if (e.reaction === 'storm') return a + "'s " + e.label + ' strikes ';   // a storm cast earlier, at the start of the caster's turn
    if (e.reaction === 'set') return a + "'s " + e.label + ' catches ';   // a Set strike, made before a foe acts
    if (e.landing) return a + ' comes down with ' + e.label + ' on ';
    if (e.action === 'petrified') return a + ' is turned to stone and loses the turn';
    if (e.action === 'asleep') return a + ' is asleep and loses the turn';
    if (e.action === 'charmed') return a + ' is charmed and loses the turn';
    if (e.action === 'potion') return a + ' drinks a healing potion';
    if (e.action === 'retreat_failed') return a + ' is rooted and cannot retreat';
    if (e.action === 'flee_failed') return a + ' tries to break away, but ' + (e.label ? dn(e.id) : 'a foe') + ' cuts off the retreat';
    return a + ' retreats';
  }
  // what a Retreat is worth, from the seat's options: "About 60% to break away." (the chance is a share between 0 and 1)
  const fleeText = o => o.retreat_chance != null ? 'About ' + Math.round(o.retreat_chance * 100) + '% to break away.' : '';
  const logSentence = e => verbLine(e) + (e.targets.length && (e.action === 'blow' || e.action === 'ability') ? e.targets.map(t => dn(t.key) + ': ' + resultParts(t).join(', ')).join('; ') : '') + '.';
  // the sentence keeps its <b> marks and nothing else of the text: names and labels are escaped first
  const safeSentence = e => esc(logSentence(e)).replace(/&lt;(\/?)b( class=&quot;n&quot;)?&gt;/g, '<$1b$2>');

  // ---- What a foe has said it will do ----------------------------------------------------------------------------------
  // A foe's `intent` is set by an intent event and cleared by that foe's next turn. The fighters it is aimed at are marked, and Brace says what it would save.
  const range = (lo, hi) => lo === hi ? String(lo) : lo + ' to ' + hi;
  const listNames = keys => { const n = keys.map(dn); return n.length < 2 ? n.join('') : n.slice(0, -1).join(', ') + ' and ' + n[n.length - 1]; };
  function intentText(e) {
    const who = dn(e.actor), at = e.targets.length ? listNames(e.targets) : '';
    if (e.action === 'blow') return who + ' rears back to strike ' + at + '.';
    return who + (at ? ' gathers ' + e.label + ' against ' + at : ' prepares ' + e.label) + '.';
  }
  const intentShort = e => (e.action === 'blow' ? 'an attack' : e.label) + (e.targets.length ? ' at ' + listNames(e.targets) : '');
  const aimedAt = key => Object.values(F).filter(f => f.side === 'foes' && !f.down && f.intent && f.intent.targets.indexOf(key) >= 0);
  // for the fighter, what each foe aiming at them would do, as plain words: "Brood Mother's blow: about 9 to 15, braced about 5 to 7"
  function incoming(key) {
    return aimedAt(key).map(f => {
      const r = (f.intent.estimates || []).find(x => x.key === key);
      return dn(f.key) + "'s " + (f.intent.action === 'blow' ? 'attack' : f.intent.label) + (r ? ': about ' + range(r.lo, r.hi) + ', braced about ' + range(r.braced_lo, r.braced_hi) : '');
    });
  }

  // ---- Boxes -----------------------------------------------------------------------------------------------------------
  // A card is a button (the foes' are the target picker). A foe's: name and a Target tag, "line · Lv N" in small caps, a 20-segment condition bar, a state line (the condition and its statuses) and, last,
  // what it means to do next. A fighter on your side: name and a tag (Acting, or what it is and its level), then "HP / MP · row or status" as words.
  // the chips on a fighter's card: its stacks (Combo 2/5) and each status it holds, one chip for each record, so two scopes of one stat read as two ("Attack up +20%, spells only")
  // the four new control chips are a name and the turns left; what they mean is on the chip's hover and in the card's popover (keyboard focus on the card opens it)
  const NAME_ONLY = new Set(['stagger', 'fear', 'petrify', 'steady']);
  const stInline = s => NAME_ONLY.has(s.status) ? '' : stDetail(s);
  const chipsHtml = (f, stat) => (f.stacks || []).map(s => '<span class="fx-st good" aria-label="' + esc(stName2(s)) + ', ' + s.n + ' of ' + s.max + '">' + esc(stName2(s)) + ' <b>' + s.n + '/' + s.max + '</b></span>').join('') +
    stat.map(s => '<span class="fx-st ' + stKind(s.status) + '" title="' + esc(stDetail(s)) + '" aria-label="' + esc(stName(s.status) + (stDetail(s) ? ' ' + stDetail(s) : '')) + ', ' + s.turns + ' turns left">' + esc(stName(s.status)) + (stInline(s) ? ' ' + esc(stInline(s)) : '') + ' <b>' + s.turns + '</b></span>').join('');
  const COMPACT_ABOVE = 6;
  function buildBox(f) {
    const foe = f.side === 'foes';
    const li = document.createElement('li');
    li.className = 'unit side-' + f.side + (f.art ? ' has-art' : '') + ' enter'; li.dataset.key = f.key;
    li.innerHTML = '<button type="button" class="unit-btn" data-key="' + esc(f.key) + '" data-pop="unit:' + esc(f.key) + '">' + WG.art(f.art, 64) + '<span class="top"><b></b><span class="tags"></span></span>' +
      (foe ? '<span class="sub"><small class="ln"></small><span class="lv"></span></span><span class="seg c20 foe" role="meter" aria-valuemin="0" aria-valuemax="100"><span></span></span>' : '') +
      '<span class="float-layer" aria-hidden="true"></span>' +
      (foe ? '<span class="foe-lore" hidden></span><span class="foe-marks" hidden></span>' +
        '<span class="fx-state"><span class="state num"></span><span class="fx-chips"></span></span><span class="fx-next"></span>'
        : '<span class="sub"><small class="ln"></small><span class="lv"></span></span><span class="pstate num"></span>' +
          '<span class="vit"><span class="seg c20 hp" role="meter" aria-valuemin="0" aria-valuemax="100"><span></span></span><span class="seg c20 mp" role="meter" aria-valuemin="0" aria-valuemax="100"><span></span></span></span>' +
          '<span class="calc" role="group" aria-label="Numbers now"></span><span class="fx-chips"></span>') + '</button>';
    return li;
  }
  // what a fighter on your side is, small, beside the name: the species or class for you, the monster line for a creature (the line-up does not say more), and the level
  const whatIs = f => f.kind || (mine(f.key) ? WG.kindText(WG.state.character) : (f.line || ''));
  const sideKind = f => { const k = whatIs(f); return k + (f.level ? (k ? ' · ' : '') + 'Lv ' + f.level : ''); };
  // the figures an ally fights with, as the engine reads them now (the tape's `calc`: buffs and debuffs in): [label, key, name, unit]. One is lit when it is not what the line-up said.
  const CALC = [['Atk', 'attack', 'Attack', ''], ['Def', 'armour', 'Armour', ''], ['Ward', 'ward', 'Ward', ''], ['Dodge', 'dodge', 'Dodge', '%'], ['Crit', 'crit', 'Critical chance', '%'],
    ['Speed', 'speed', 'Speed', ''], ['Hit', 'hit', 'Chance to hit', '%']];
  const num1 = v => String(Math.round(v * 10) / 10);
  function calcHtml(f) {
    const c = f.calc; if (!c) return '';
    const b = f.calc0 || c;
    return CALC.map(x => {
      const v = c[x[1]], d = v == null || b[x[1]] == null ? 0 : Math.round((v - b[x[1]]) * 10) / 10;
      return '<span class="cs' + (d > 0 ? ' up' : d < 0 ? ' down' : '') + '" title="' + esc(x[2]) + '"><i>' + x[0] + '</i><b class="num">' + (v == null ? '-' : num1(v) + x[3]) + '</b>' +
        (d ? '<span class="vh">, ' + (d > 0 ? 'up' : 'down') + ' from ' + num1(b[x[1]]) + x[3] + '</span>' : '') + '</span>';
    }).join('');
  }
  function segOf(seg, lit, pct, label) {
    seg.firstElementChild.style.setProperty('--v', lit * 5 + '%');
    seg.setAttribute('aria-valuenow', pct); seg.setAttribute('aria-label', label);
  }
  function updateBox(f) {
    const li = document.querySelector('#view-combat .unit[data-key="' + f.key + '"]'); if (!li) return;
    const foe = f.side === 'foes';
    const pct = foe ? Math.round((f.fraction || 0) * 100) : (f.max_hp > 0 ? Math.round(Math.max(0, f.hp) / f.max_hp * 100) : 0);
    li.classList.toggle('down', !!f.down); li.classList.toggle('active', activeKey === f.key);
    li.querySelector('.top b').textContent = dn(f.key);
    const aimers = aimedAt(f.key);
    li.classList.toggle('aimed', aimers.length > 0);
    const can = li.classList.contains('can-target'), picked = can && li.classList.contains('sel');   // a foe card is the target picker: pressed means it is the target
    const ub = li.querySelector('.unit-btn'); if (can) ub.setAttribute('aria-pressed', String(picked)); else ub.removeAttribute('aria-pressed');
    const stat = (f.status || []);
    if (foe) {
      li.querySelector('.tags').innerHTML = (picked ? WG.tag('Target', 'foe') : '') + (f.down ? WG.tag('Down', 'dim') : '');
      const ln = li.querySelector('.sub .ln'); ln.textContent = f.line || ''; ln.hidden = !f.line;   // the monster line it belongs to, small, before the level
      li.querySelector('.lv').innerHTML = lvHtml(f);
      li.querySelector('.state').textContent = f.condition;
      const lore = li.querySelector('.foe-lore'); lore.hidden = !f.look; lore.textContent = look(f);
      const marks = li.querySelector('.foe-marks'); marks.hidden = !(f.marks || []).length; marks.textContent = (f.marks || []).length ? 'Mutations: ' + f.marks.map(m => m.label + (m.exclusive ? ' (Exclusive)' : '')).join(', ') : '';
      const seg = li.querySelector('.seg');   // twenty segments: a foe that stands keeps at least one
      const lit = f.down ? 0 : Math.max(1, Math.round(pct / 5));
      seg.firstElementChild.style.setProperty('--v', lit * 5 + '%');
      seg.setAttribute('aria-valuenow', pct); seg.setAttribute('aria-label', dn(f.key) + ' condition'); seg.setAttribute('aria-valuetext', f.condition);
      li.querySelector('.fx-chips').innerHTML = chipsHtml(f, stat);
      li.querySelector('.fx-next').innerHTML = f.intent && !f.down ? '<span class="fx-intent" aria-label="Next: ' + esc(intentShort(f.intent)) + '"><i>Next</i> ' + esc(f.intent.action === 'blow' ? 'Attack' : f.intent.label) +
        (f.intent.targets.length ? ' <span class="to">&rarr; ' + esc(listNames(f.intent.targets)) + '</span>' : '') + '</span>' : '';
    } else {
      const acting = activeKey === f.key;
      li.querySelector('.tags').innerHTML = (acting ? WG.tag('Acting', 'now') : '') + (aimers.length ? WG.tag('Aimed at', 'foe') : '') + (f.down ? WG.tag('Down', 'dim') : '');
      // what it is, small, under the name: a person's class or a creature's stage (and its line), then the level and rank
      const kd = whatIs(f), ln = li.querySelector('.sub .ln');
      ln.textContent = kd + (f.line && f.line !== kd ? (kd ? ' \u00b7 ' : '') + f.line : ''); ln.hidden = !ln.textContent;
      li.querySelector('.sub .lv').textContent = (f.level ? 'Lv ' + f.level : '') + (f.rank ? (f.level ? ' \u00b7 ' : '') + 'Rank ' + f.rank : '');
      const hpPct = f.max_hp > 0 ? Math.round(Math.max(0, f.hp) / f.max_hp * 100) : 0, mpPct = f.mp_max > 0 ? Math.round(Math.max(0, f.mp) / f.mp_max * 100) : 0;
      segOf(li.querySelector('.seg.hp'), f.down ? 0 : Math.max(1, Math.round(hpPct / 5)), hpPct, dn(f.key) + ' hit points');
      const mpSeg = li.querySelector('.seg.mp'); mpSeg.hidden = !f.mp_max; if (f.mp_max) segOf(mpSeg, Math.round(mpPct / 5), mpPct, dn(f.key) + ' mana');
      li.querySelector('.calc').innerHTML = calcHtml(f);
      const back = Object.values(F).some(x => x.side === 'party' && x.row === 'back');
      const tail = f.down ? 'down' : back ? (f.row === 'back' ? 'back row' : 'front row') : '';
      li.querySelector('.fx-chips').innerHTML = chipsHtml(f, stat);
      li.querySelector('.pstate').textContent = Math.max(0, Math.round(f.hp)) + ' / ' + Math.round(f.max_hp) + ' HP' + (f.mp_max ? ' · ' + Math.round(f.mp) + ' / ' + Math.round(f.mp_max) + ' MP' : '') + (tail ? ' · ' + tail : '');
    }
    ub.setAttribute('aria-label', dn(f.key) + (mine(f.key) ? ' (you)' : '') + (f.row === 'back' ? ', back row' : '') + (foe ? '' : ', ' + sideKind(f)) + ', ' + (foe ? f.condition : Math.round(f.hp) + ' of ' + Math.round(f.max_hp) + ' hit points' + (f.mp_max ? ', ' + Math.round(f.mp) + ' of ' + Math.round(f.mp_max) + ' mana' : '')) +
      (stat.length ? ', ' + stat.map(s => stName(s.status) + ' ' + s.turns + ' turns').join(', ') : '') +
      (f.intent && !f.down ? '. Next: ' + intentShort(f.intent) : '') + (aimers.length ? '. Aimed at by ' + aimers.map(a => dn(a.key)).join(' and ') : '') + (can && !picked ? '. Choose as target' : ''));
  }
  // The Status card and the character panel show your HP and MP as of the event on screen (the server writes them to the person only when the fight ends).
  function syncVitals(f) {
    const me = f || F[ME];
    WG.combatVitals = me ? {hp: me.hp, max: me.max_hp, mp: me.mp_max ? me.mp : null} : null;
    WG.renderVitals(); WG.drawStatus();
  }
  // the Foes window's count, and on your turn the way to pick a target
  function foesNote() { $('foesN').textContent = '· ' + standing('foes').length + ' standing' + (decision && waitView && waitView.kind === 'turn' && foeKeys().length > 1 && !pendingAbility ? ' · click one to target it' : ''); }
  function refreshAll() {
    Object.values(F).forEach(updateBox);
    foesNote(); $('sideN').textContent = '· ' + standing('party').length + ' standing';
    syncVitals();
    WG.fxTip.sync();
  }
  function floatOn(key, text, cls) {
    const li = document.querySelector('#view-combat .unit[data-key="' + key + '"]'); if (!li) return;
    const el = document.createElement('span'); el.className = 'float ' + cls; el.textContent = text;   // the strip lays them side by side: none sits on another, or on the condition word
    li.querySelector('.float-layer').appendChild(el);
    setTimeout(() => el.remove(), reduced() ? Math.max(900, dwell(null) * 0.8) : 1500);
  }
  function hitFlash(key, crit, fell) {
    const li = document.querySelector('#view-combat .unit[data-key="' + key + '"]'); if (!li) return;
    const c = fell ? 'fell' : crit ? 'crit-hit' : 'hit';
    li.classList.remove('hit', 'crit-hit', 'fell'); void li.offsetWidth; li.classList.add(c);
    setTimeout(() => li.classList.remove('hit', 'crit-hit'), 1200);
  }

  // ---- The strip -------------------------------------------------------------------------------------------------------
  // One chip a fighter in turn order. Those who have acted are dimmed; the one acting now is amber ("now" is the one thing amber means here) and says so; a foe's chip has a red edge.
  function renderStrip() {
    const keys = orderKeys.length ? orderKeys : Object.keys(F);
    const strip = $('combatOrder');
    strip.innerHTML = keys.map(k => {
      const f = F[k]; if (!f) return '';
      const now = activeKey === k, done = acted.has(k) && !now;
      return '<li data-key="' + esc(k) + '" class="side-' + f.side + (now ? ' is-now' : '') + (done ? ' is-done' : '') + (f.down ? ' is-fallen' : '') + '"' + (now ? ' aria-current="step"' : '') + '>' +
        '<span class="nm">' + esc(dn(k)) + '</span>' + (now ? '<span class="nw"> · now</span>' : '') +
        '<span class="vh">' + (f.side === 'foes' ? ', foe' : mine(k) ? ', you' : ', your side') + (done ? ', has acted' : '') + (f.down ? ', down' : '') + '</span></li>';
    }).join('');
    const now = strip.querySelector('.is-now');   // keep the one acting in view inside the strip (the strip scrolls; the page does not)
    if (now) strip.scrollLeft = Math.max(0, now.offsetLeft - (strip.clientWidth - now.offsetWidth) / 2);
  }

  // ---- The log ---------------------------------------------------------------------------------------------------------
  function newRound(n, label) {
    const sec = document.createElement('section'); sec.dataset.round = n;
    sec.innerHTML = '<h4><span class="rl"></span><span class="sum"></span></h4><ol></ol>';
    sec.querySelector('.rl').textContent = label || 'Round ' + n;
    $('combatLog').appendChild(sec); logRound = sec;
  }
  function addLog(html, cls) {
    if (!logRound) newRound(0, 'Before the first attack');
    const li = document.createElement('li'); li.className = cls || ''; li.innerHTML = html;
    logRound.querySelector('ol').appendChild(li);
    $('combatLog').scrollTop = $('combatLog').scrollHeight;
  }

  // ---- The last line --------------------------------------------------------------------------------------------------
  // One line holds the latest thing that happened (a live region: a screen reader hears each new one); the fight log button under it opens the whole round-by-round history.
  let lastHtml = '', lastCls = '';
  function setLast(html, cls) {
    lastHtml = html; lastCls = cls || '';
    $('fxLastText').innerHTML = html;
    $('fxLast').className = 'fx-last' + (cls ? ' ' + cls : '');
  }
  const turnLine = e => (mine(e.actor) ? '<span class="mk">You</span>' : '') + safeSentence(e);
  function drawLogOpen() {
    $('fxLogBtn').setAttribute('aria-expanded', String(logOpen));
    $('fxLogBtn').classList.toggle('on', logOpen);
  }
  // Open or close the full log in place (L, or the button). Opening puts the keys on it (it scrolls); closing from inside it puts them back on the button.
  function toggleLog(open) {
    if (phase !== 'fight') return;
    const was = logOpen; logOpen = open == null ? !logOpen : !!open;
    $('fxLogWin').hidden = !logOpen; drawLogOpen();
    if (logOpen && !was) { const l = $('combatLog'); l.scrollTop = l.scrollHeight; l.focus({preventScroll: false}); }
    if (!logOpen && was && $('fxLogWin').contains(document.activeElement)) $('fxLogBtn').focus({preventScroll: true});
    if (pop) placePop();
  }
  $('fxLogBtn').addEventListener('click', () => toggleLog());
  document.addEventListener('keydown', e => {
    if (e.key.toLowerCase() !== 'l' || e.defaultPrevented || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || phase !== 'fight' || $('view-combat').hidden || document.querySelector('dialog[open]')) return;
    const t = e.target; if (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable)) return;
    e.preventDefault(); toggleLog();
  });

  // ---- Applying one event ----------------------------------------------------------------------------------------------
  function dwell(e) {
    const u = UNIT[speedNow()] || UNIT.normal;
    if (!e) return u;
    if (e.type === 'lineup') return u * 1.2;   // the VS screen has already shown who is here
    if (e.type === 'round_start') return u * 0.6;
    if (e.type === 'tick') return u * 0.7;
    if (e.type === 'intent') return u * 0.15;   // a forecast, not a turn: the tag on the foe changes and the show goes straight on
    if (e.type === 'round_end') return u * 1.1;
    if (e.type === 'end') return u * 1.5;
    const strong = (e.targets || []).some(t => t.result === 'crit' || t.fell);
    return u * (strong ? 1.6 : 1);
  }
  function apply(e, instant) {
    if (e.calc && e.type !== 'lineup') Object.keys(e.calc).forEach(k => { if (F[k]) F[k].calc = e.calc[k]; });   // an ally's numbers changed (a buff, a debuff, a foe that fell)
    if (e.type === 'lineup') {
      info = {kind: e.kind, where: e.where, scene: e.scene || []};
      RULES = e.rules || {};
      F = {}; e.fighters.forEach(f => { F[f.key] = Object.assign({down: false, intent: null}, f, {status: f.status || [], calc0: f.calc}); });
      orderKeys = e.fighters.map(f => f.key); activeKey = null; acted = new Set();
      $('foeList').innerHTML = ''; $('sideList').innerHTML = '';
      ['foes', 'party'].forEach(side => {   // two rows a side when anyone stands in the back, each with its label (docs/EQUIPMENT_G11.md, 3.5). The front rows face each other across the middle: the foes' back row is on top, your back row at the bottom
        const list = $(side === 'foes' ? 'foeList' : 'sideList'), mine = e.fighters.filter(f => f.side === side);
        const back = mine.filter(f => f.row === 'back'), front = mine.filter(f => f.row !== 'back');
        list.classList.toggle('has-rows', back.length > 0);
        list.classList.toggle('compact', mine.length > COMPACT_ABOVE);   // a side of more than six is drawn small, so a party of ten and its foes stay on the page
        const label = t => { const li = document.createElement('li'); li.className = 'row-label'; li.textContent = t; return li; };
        const frontRow = () => { if (back.length) list.appendChild(label('Front row' + (front.length ? '' : ' (empty)'))); front.forEach(f => list.appendChild(buildBox(f))); };
        const backRow = () => { if (back.length) { list.appendChild(label('Back row')); back.forEach(f => list.appendChild(buildBox(f))); } };
        if (side === 'foes') { backRow(); frontRow(); } else { frontRow(); backRow(); }
      });
      $('fxTitle').textContent = e.where ? 'Fight in ' + e.where : e.kind === 'wild' ? 'Fight on the road' : 'Fight';
      refreshAll(); renderStrip();
      const said = '<b>Line-up.</b> ' + e.fighters.filter(f => f.side === 'party').map(f => esc(dn(f.key))).join(', ') + ' against ' + e.fighters.filter(f => f.side === 'foes').map(dnx).join(', ') + '.';
      setLast(said, '');
      (info.scene || []).forEach(t => addLog('<b>' + esc(t) + '</b>', 'scene'));
      addLog(said);
      $('combatRound').textContent = 'Line-up';
    } else if (e.type === 'round_start') {
      round = e.round; orderKeys = e.order; acted = new Set(); activeKey = null;
      newRound(e.round); $('combatRound').textContent = 'Round ' + e.round;
      setLast('<b>Round ' + e.round + '</b> begins. Order: ' + e.order.map(k => esc(dn(k))).join(', ') + '.', '');
      refreshAll(); renderStrip();
    } else if (e.type === 'intent') {
      // What a foe means to do next is a forecast, not something that happened: it sits on the foe as a small "Next" tag (updateBox), is said again on the
      // player's turn ("aiming at you", and what Brace would save) and in the foe's pop-up. It is not a row in the log and not a card of its own, so the log
      // holds only what was done, one row for each turn.
      const f = F[e.actor]; if (f) f.intent = e;
      refreshAll();
    } else if (e.type === 'turn') {
      const lost = F[e.actor] && F[e.actor].intent && (e.action === 'petrified' || e.action === 'asleep' || e.action === 'frozen' || e.action === 'shocked' || e.action === 'charmed');   // what it meant to do comes to nothing
      if (F[e.actor]) F[e.actor].intent = null;
      activeKey = e.actor; acted.add(e.actor);
      e.targets.forEach(t => {
        const f = F[t.key]; if (!f) return;
        if (f.side === 'foes') { f.fraction = t.fraction; f.condition = t.condition; if (t.condition === 'down') f.down = true; }
        else { f.hp = t.hp_after; if (t.hp_after <= 0) f.down = true; }
        f.status = t.status_after || [];
        if (t.revived) f.down = false;   // raised: on its feet again
        if (t.stacks_after) f.stacks = t.stacks_after;
      });
      const a = F[e.actor], aa = e.actor_after;
      if (a && aa) {
        if (a.side === 'party') { a.hp = aa.hp; a.mp = aa.mp; } else { a.condition = aa.condition; a.fraction = aa.fraction; }
        if (e.targets.every(t => t.key !== e.actor)) a.status = aa.status || [];   // the actor's own statuses count down
        if (aa.stacks) a.stacks = aa.stacks;
      }
      refreshAll(); renderStrip();
      const crit = e.targets.some(t => t.result === 'crit'), fell = e.targets.some(t => t.fell);
      setLast(turnLine(e) + (lost ? ' What it meant to do comes to nothing.' : ''), (crit ? 'crit' : '') + (fell ? ' fall' : ''));
      addLog(turnLine(e), 'side-' + e.side + (mine(e.actor) ? ' you' : '') + (crit ? ' crit' : ''));
      if (!instant) e.targets.forEach(t => {
        const ally = t.side === 'party';
        if (t.result === 'crit') floatOn(t.key, '-' + whole(t.amount), 'crit');
        else if (t.amount) floatOn(t.key, '-' + whole(t.amount), ally ? 'ally' : '');
        else if (t.result === 'miss') floatOn(t.key, 'Miss', 'miss');
        else if (t.result === 'dodge') floatOn(t.key, 'Dodge', 'miss');
        else if (t.healed) floatOn(t.key, '+' + whole(t.healed), 'heal');
        (t.statuses || []).forEach(s => floatOn(t.key, stName(s.status) + ' ' + s.turns, 'status'));
        if (t.fell) floatOn(t.key, ally ? 'Falls' : 'Down', 'fall');
        if (t.revived) floatOn(t.key, 'Rises', 'heal');
        if (t.amount) hitFlash(t.key, t.result === 'crit', t.fell);
      });
    } else if (e.type === 'tick') {
      const f = F[e.actor]; activeKey = e.actor;
      if (f) { if (f.side === 'party') f.hp = e.hp_after; else { f.fraction = e.fraction; f.condition = e.condition; } if (e.fell) f.down = true; }
      refreshAll(); renderStrip();
      const said = e.heal ? esc(dn(e.actor)) + ' recovers <b>' + whole(e.amount) + '</b> from ' + esc(e.status) + '.' : esc(dn(e.actor)) + ' takes <b>' + whole(e.amount) + '</b> from ' + esc(e.status) + '.';
      setLast(said, '');
      addLog(said, 'side-' + e.side + ' tick');
      if (!instant) floatOn(e.actor, (e.heal ? '+' : '-') + whole(e.amount), e.heal ? 'heal' : 'ally');
    } else if (e.type === 'round_end') {
      activeKey = null; renderStrip(); refreshAll();
      const dealt = Math.round(e.damage.party), took = Math.round(e.damage.foes);
      if (logRound) logRound.querySelector('.sum').textContent = 'You dealt ' + dealt + ', took ' + took;
      setLast('<b>Round ' + e.round + ' over.</b> You dealt ' + dealt + ' and took ' + took + '.', '');
    } else if (e.type === 'end') {
      activeKey = null; renderStrip(); refreshAll();
      const won = e.winner === 'party';
      setLast('<b>' + (won ? 'Victory' : e.winner === 'fled' ? 'You got away' : e.winner === 'foes' ? 'Defeated' : 'No winner') + '.</b> ' + (won ? 'Every foe is down, after ' + e.rounds + ' round' + (e.rounds === 1 ? '' : 's') + '.' : e.winner === 'fled' ? 'The fight is left behind.' : ''), won ? 'win' : 'fall');
      addLog('<b>' + (won ? 'Victory.' : e.winner === 'fled' ? 'The party got away.' : 'The fight is over.') + '</b>', 'side-party');
      $('combatRound').textContent = won ? 'Won in ' + e.rounds + ' round' + (e.rounds === 1 ? '' : 's') : e.winner === 'fled' ? 'Left' : 'Over';
    }
  }

  // ---- The loop --------------------------------------------------------------------------------------------------------
  // step() shows the next queued event and, unless paused or skipping, schedules the one after it. With nothing queued it is the player's turn if the server is waiting on
  // one (the command window opens only now: every event before it has been shown), and otherwise it waits for the next poll to bring more.
  function pump() { if (phase !== 'fight' || playTimer || paused || decision || finished) { updateControls(); return; } step(false); }
  // Show the next event. Returns false when there was nothing to show.
  function showNext(instant) {
    if (!queue.length) return false;
    const e = queue.shift();
    history.push(e); apply(e, instant);
    if (e.type === 'end') { finish(e, instant); return true; }
    if (!instant && !paused) playTimer = setTimeout(() => step(false), dwell(e));
    return true;
  }
  function step(instant) {
    clearTimeout(playTimer); playTimer = null;
    if (phase !== 'fight' || finished || decision) return;
    instant = instant || skipping;
    if (!queue.length) { atRest(); return; }
    while (showNext(instant) && instant && !finished && queue.length) { /* skipping: the rest at once */ }
    if (finished) return;
    if (instant && !queue.length) { atRest(); return; }
    updateControls(); if (!decision) showWatching();
  }
  function atRest() {
    if (waitView && waitView.kind === 'turn' && !acting) { playerTurn(); return; }
    updateControls(); showWatching();
  }
  function skipToMe() {
    clearTimeout(playTimer); playTimer = null; skipping = true; paused = false;
    step(true);
  }
  function showWatching() {
    if (finished || decision) return;
    const n = queue.filter(e => e.type === 'turn' || e.type === 'tick').length;
    $('cmdHead').textContent = 'Command';
    $('combatMsg').textContent = waitView && waitView.kind === 'turn'
      ? (n === 0 ? 'Your turn is next.' : 'Your turn comes after ' + n + ' more action' + (n === 1 ? '' : 's') + '.')
      : acting ? 'Choice sent.' : 'The others are acting.';
    $('combatCommands').innerHTML = '<p class="hint" style="padding:var(--s2) var(--s4)">Next or Space moves on at once. Skip to my turn plays the rest quickly.</p>';
    goal('Watch', round ? 'Round ' + round + ': the fight is playing' : 'The fight is starting');
  }
  function updateControls() {
    const dis = decision || finished;
    const set = (id, off, why) => { const b = $(id); b.setAttribute('aria-disabled', off ? 'true' : 'false'); b.title = off ? why : ''; };
    set('fxNext', dis, decision ? 'It is your turn: choose an action' : 'The fight is over');
    set('fxSkip', dis, decision ? 'It is already your turn' : 'The fight is over');
    set('fxPause', dis, decision ? 'Waiting for you' : 'The fight is over');
    $('fxPause').textContent = paused ? 'Play' : 'Pause'; $('fxPause').setAttribute('aria-pressed', paused ? 'true' : 'false');
    document.querySelectorAll('input[name="fxSpeed"]').forEach(r => { r.checked = r.value === speedNow(); });
  }
  const off = id => $(id).getAttribute('aria-disabled') === 'true';
  $('fxNext').addEventListener('click', () => { if (off('fxNext')) return; clearTimeout(playTimer); playTimer = null; step(false); });
  $('fxSkip').addEventListener('click', () => { if (off('fxSkip')) return; skipToMe(); });
  $('fxPause').addEventListener('click', () => {
    if (off('fxPause')) return;
    paused = !paused; updateControls();
    if (paused) { clearTimeout(playTimer); playTimer = null; } else step(false);
  });
  document.querySelectorAll('input[name="fxSpeed"]').forEach(r => r.addEventListener('change', () => { if (WG.setPref) WG.setPref('fight', r.value); }));
  document.addEventListener('keydown', e => {
    if (e.code !== 'Space' || e.repeat || phase !== 'fight' || $('view-combat').hidden) return;
    const t = e.target; if (t && /^(BUTTON|INPUT|SELECT|TEXTAREA|A|SUMMARY)$/.test(t.tagName)) return;
    if (t && t.getAttribute && t.getAttribute('role') === 'region') return;   // the log scrolls with the keys
    if (off('fxNext')) return;
    e.preventDefault(); clearTimeout(playTimer); playTimer = null; step(false);
  });

  // ---- The player's turn -----------------------------------------------------------------------------------------------
  const estText = (e, area) => !e ? '' : e.lo == null ? 'Hit about ' + e.hit + '%' :
    'Hit about ' + e.hit + '% · damage about ' + (e.lo === e.hi ? e.lo : e.lo + ' to ' + e.hi) + (area ? ' each' : '');
  const row = (icon, label, small, go, attrs, disabledReason, key) =>
    '<li><button type="button" class="row-btn" data-fkey="' + esc(key) + '" ' + attrs +
    (disabledReason ? ' aria-disabled="true" aria-describedby="r-' + esc(key) + '"' : '') + '>' + WG.icon(icon) +
    '<span class="t"><b>' + esc(label) + '</b>' + (small ? '<small data-est>' + esc(small) + '</small>' : '') +
    (disabledReason ? '<small class="reason" id="r-' + esc(key) + '">' + esc(disabledReason) + '</small>' : '') + '</span>' +
    '<span class="go">' + esc(go || '') + '</span></button></li>';
  function potionCount() {
    const n = WG.state && WG.state.numbers;
    const c = n && (n.consumables || []).find(x => x.id === 'healing_potion');
    if (c) return c.count;
    return waitView && waitView.options && waitView.options.potions != null ? waitView.options.potions : null;
  }
  const foeKeys = () => (waitView.targets || []).map(t => t.key);
  function playerTurn() {
    const key = [waitView.round, waitView.actor].join('|');
    if (decision && key === decisionKey) return;
    decision = true; decisionKey = key; skipping = false; clearTimeout(playTimer); playTimer = null; pendingAbility = null; closePop(false);
    const keys = foeKeys(), foes = standing('foes').filter(f => keys.indexOf(f.key) >= 0);
    if (!target || keys.indexOf(target) < 0) target = foes.length ? foes.slice().sort((a, b) => (a.fraction || 0) - (b.fraction || 0))[0].key : (keys[0] || null);
    activeKey = waitView.actor; renderStrip(); refreshAll(); syncTargets();
    goal('Next', 'Your turn, ' + dn(waitView.actor) + ': choose a target and an action');
    $('cmdHead').textContent = 'Command · ' + dn(waitView.actor);
    drawCommands(); updateControls();
    if (!$('fxLogWin').contains(document.activeElement)) $('cmdHead').focus({preventScroll: true});   // not out of the log the player is reading (the turn is still announced)
    // (no scrolling to the command bar: it is stuck to the bottom of the screen, so it is always in view)
  }
  function syncTargets() {
    const keys = decision && waitView && waitView.kind === 'turn' ? foeKeys() : [];
    document.querySelectorAll('#view-combat .unit').forEach(li => {
      const f = F[li.dataset.key]; const can = !!f && f.side === 'foes' && !f.down && keys.indexOf(f.key) >= 0;
      li.classList.toggle('can-target', can); li.classList.toggle('sel', can && li.dataset.key === target);
      if (f) updateBox(f);
    });
    foesNote();
  }
  // whether the player's fighter is afraid now: the fighter's statuses, or the server saying so in a reason it gives (an ability it greyed out for fear)
  const afraidNow = () => {
    if (!waitView) return false;
    const f = F[waitView.actor];
    return !!(f && (f.status || []).some(s => s.status === 'fear')) || (waitView.abilities || []).some(a => /^Afraid/.test(a.reason || ''));
  };
  function msgLine() {
    const t = target && F[target];
    const warn = aimedAt(ME).length ? ' ' + esc(listNames(aimedAt(ME).map(f => f.key))) + (aimedAt(ME).length === 1 ? ' is' : ' are') + ' aiming at you.' : '';
    $('combatMsg').innerHTML = pendingAbility ? 'Choose who ' + esc(pendingAbility.label) + ' is used on, or cancel.'
      : 'Your turn, ' + esc(dn(waitView.actor)) + '. ' + (afraidNow() ? esc(dn(waitView.actor)) + ' is afraid: attack or defend only. ' : '') + 'Target: <b>' + esc(t ? dn(t.key) : 'none') + '</b>' + (t ? ' (' + esc(t.condition) + ')' : '') + ((waitView.options || {}).retreat ? '' : '. ' + ((waitView.options || {}).retreat_why || 'There is no retreat from this fight').replace(/\.$/, '')) + (warn ? '.' + warn : '');
  }
  // ---- The command bar --------------------------------------------------------------------------------------------------
  // The foes are the target picker (their cards: click one, or Enter or Space on it). Under them the command bar says who is targeted and offers five choices, each with a
  // second line that says what it is worth: Strike (A), Skills (K), Items (I), Brace (G), Retreat (R). Skills and Items open a list above the bar (below).
  // A short estimate for a button's second line and a list row: "Hit 71% · 6 to 8".
  const estShort = (e, area) => !e ? '' : e.lo == null ? 'Hit ' + e.hit + '%' : 'Hit ' + e.hit + '% · ' + (e.lo === e.hi ? e.lo : e.lo + ' to ' + e.hi) + (area ? ' each' : '');
  const estFor = a => a.estimate ? (a.area ? a.estimate[Object.keys(a.estimate)[0]] : a.estimate[target]) : null;
  const strikeSub = () => foeKeys().length ? estShort(((waitView.estimates || {}).blow || {})[target]) : 'No one to strike';
  const braceSub = () => { const n = incoming(waitView.actor).length; return n ? 'Halves what lands · ' + n + ' aimed at you' : 'Guard until your next turn'; };
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many || one + 's');
  const targetName = () => { const t = target && F[target]; return t ? dn(t.key) : 'none'; };
  function cmdButton(c) {
    return '<button type="button" class="cb-cmd' + (c.off ? ' off' : '') + '" data-cmd="' + c.id + '" data-fkey="cmd-' + c.id + '" ' + (c.pop || '') +
      (c.menu ? ' aria-haspopup="dialog" aria-expanded="false"' : '') + (c.off ? ' aria-disabled="true"' : '') + ' aria-keyshortcuts="' + c.key + '">' + WG.icon(c.icon) +
      '<span class="cb-t"><b>' + c.label + ' <kbd aria-hidden="true">' + c.key + '</kbd></b><small data-sub>' + esc(c.sub) + '</small></span></button>';
  }
  function drawCommands() {
    const box = $('combatCommands'), v = waitView, can = v.options || {}, keys = foeKeys();
    msgLine();
    if (pendingAbility) {
      const hpText = key => { const f = F[key]; return !f ? '' : f.side === 'foes' ? f.condition : Math.max(0, Math.round(f.hp)) + ' / ' + Math.round(f.max_hp) + ' HP'; };
      box.innerHTML = '<div class="indexed"><button type="button" class="btn quiet sm" data-cancel-ability style="margin:var(--s3) var(--s4)">' + WG.icon('back') + ' Cancel <kbd>Esc</kbd></button>' +
        '<h4 class="cmd-group-t">Use ' + esc(pendingAbility.label) + ' on</h4><ul class="rows">' +
        pendingAbility.targets.map(key => row('bolt', 'Use ' + pendingAbility.label + ' on ' + dn(key), hpText(key), '', 'data-ability-target="' + esc(key) + '"', '', 'at-' + key)).join('') +
        '</ul></div>';
      return;
    }
    const left = potionCount(), scrolls = (v.scrolls || []).length;
    const itemsSub = (can.potion ? (left != null ? plural(left, 'potion') + ' left' : 'Potions ready') : (left === 0 || can.potions === 0 ? 'No potions' : 'No one is hurt')) + (scrolls ? ' · ' + plural(scrolls, 'scroll') : '');
    box.innerHTML = '<div class="cmdbar" role="group" aria-label="Commands">' +
      '<div class="cb-target"><span class="lab">Target</span><b data-target-name>' + esc(targetName()) + '</b></div>' +
      cmdButton({id: 'strike', label: 'Strike', key: 'A', icon: 'sword', sub: strikeSub(), off: !keys.length, pop: 'data-pop="blow" data-pop-touch="no"'}) +
      cmdButton({id: 'skills', label: 'Skills', key: 'K', icon: 'bolt', sub: afraidNow() ? 'Afraid' : skillRows().filter(r => r.active && !r.off).length + ' usable', menu: true}) +
      cmdButton({id: 'items', label: 'Items', key: 'I', icon: 'flask', sub: itemsSub, menu: true}) +
      cmdButton({id: 'brace', label: 'Brace', key: 'G', icon: 'shield', sub: braceSub(), pop: 'data-pop="brace" data-pop-touch="no"'}) +
      cmdButton({id: 'retreat', label: 'Retreat', key: 'R', icon: can.retreat ? 'exit' : 'lock', off: !can.retreat, pop: 'data-pop="retreat"' + (can.retreat ? ' data-pop-touch="no"' : ''),
        sub: can.retreat ? fleeText(can).replace(/\.$/, '') : (can.retreat_why || 'There is no retreat from this fight.')}) +
      '</div>';
    WG.fxTip.sync();
  }
  // A new target: the name, the line and the estimates change in place (nothing is redrawn under a finger).
  function retarget(key) {
    target = key; syncTargets(); msgLine();
    const nm = document.querySelector('#fxCmd [data-target-name]'); if (nm) nm.textContent = targetName();
    const sub = document.querySelector('#fxCmd [data-cmd="strike"] [data-sub]'); if (sub) sub.textContent = strikeSub();
    if (pop) renderPop();
    WG.fxTip.sync();
  }
  $('battleBoxes').addEventListener('click', e => {
    const b = e.target.closest('.unit-btn'); if (!b || !decision || pendingAbility) return;
    const f = F[b.dataset.key]; if (!f || f.side !== 'foes' || f.down || foeKeys().indexOf(f.key) < 0) return;
    if (f.key !== target) retarget(f.key);
  });

  // ---- Skills and Items: a list above the bar -----------------------------------------------------------------------------
  // Skills: every move the fighter has, on three pages (Usable now, Can't use now, Passive) and, inside a page, under a heading for where it comes from (an adventurer: each class it was learned
  // in, the current class first, then Spells, then Scrolls; a monster: its species, each mutation source, then Scrolls), sorted within each heading; each row says what it would do to the
  // current target. What cannot be used now keeps the engine's reason, on its own page. What is always on is on the Passive page.
  // Items: a potion for each fighter it could help, and the scrolls carried. Nothing here has rules of its own: the server sends the source, the rank and the reasons.
  const PAGES = [['usable', 'Usable'], ['cant', "Can't use now"], ['passive', 'Passive']];
  const onPage = (r, id) => id === 'passive' ? r.passive : id === 'cant' ? r.active && r.off : r.active && !r.off;
  const HIGH_RANK = /^(E|D|C|B|A|Advanced|Epic)$/;
  const kindOf = a => a.heal != null ? 'Heal' : a.estimate ? (Object.values(a.estimate).some(x => x && x.lo != null) ? 'Damage' : 'Debuff') : (a.targets || []).length ? 'Support' : '';
  function activeRow(a, i, scroll) {
    const none = !(a.targets || []).length, why = !a.usable ? (a.reason || 'Cannot use now') : (none ? 'No one in reach' : '');
    const e = estFor(a), only = (a.targets || []).length === 1 && a.targets[0] === waitView.actor;
    return {active: true, a: a, scroll: !!scroll, rid: (scroll ? 's:' : 'a:') + a.id, src: scroll ? 'scroll' : (a.source || (a.spell ? 'spell' : WG.isMonster() ? 'species' : 'class')),
      label: scroll ? 'Scroll of ' + a.label : a.label, from: scroll ? 'Scroll' : (a.from || ''), rank: a.rank || (scroll ? 'Scroll' : ''), order: a.rank_order || 0, mp: scroll ? 0 : (a.mp || 0),
      cost: scroll ? '× ' + a.qty : a.mp + ' MP', text: [kindOf(a), (a.description || '').replace(/\s*Costs [\d.]+ mana\.?$/, '')].filter(Boolean).join(' · '),
      est: why ? '' : e ? estShort(e, a.area) : a.heal != null ? 'Heals about ' + a.heal : only ? 'On you' : '', off: !!why, why: why};
  }
  function skillRows() {
    const v = waitView, out = [];
    (v.abilities || []).forEach((a, i) => out.push(activeRow(a, i, false)));
    (v.scrolls || []).forEach((a, i) => out.push(activeRow(a, i, true)));
    (v.passives || []).forEach(p => out.push({active: false, passive: true, rid: 'p:' + p.id, src: p.source || 'class', label: p.label, from: p.from || '', rank: p.rank || '', order: p.rank_order || 0, mp: 0, cost: '',
      text: 'Passive · ' + (p.text || ''), est: 'Always on', off: true, why: ''}));
    return out;
  }
  function itemRows() {
    const v = waitView, can = v.options || {}, left = potionCount(), out = [];
    const hp = key => { const f = F[key]; return !f ? '' : Math.max(0, Math.round(f.hp)) + ' / ' + Math.round(f.max_hp) + ' HP'; };
    if (can.potion) (can.potion_targets || []).forEach(key => out.push({item: 'potion', key: key, rid: 'i:' + key, icon: 'flask', label: key === v.actor ? 'Drink a potion' : 'Give ' + dn(key) + ' a potion',
      text: 'Heals a hurt fighter · ' + hp(key), est: left != null ? left + ' left' : '', cost: '', off: false, why: ''}));
    else out.push({item: 'potion', rid: 'i:none', icon: 'flask', label: 'Drink a potion', text: 'Heals a hurt fighter', est: '', cost: '', off: true, why: (left === 0 || can.potions === 0) ? 'No potions' : 'No one is hurt'});
    (v.scrolls || []).forEach((a, i) => { const r = activeRow(a, i, true); r.icon = 'scroll'; r.rank = undefined; out.push(r); });
    return out;
  }
  const byRank = (x, y) => y.order - x.order || x.label.localeCompare(y.label);
  const SORTS = {rank: byRank, mana: (x, y) => x.mp - y.mp || byRank(x, y), name: (x, y) => x.label.localeCompare(y.label)};
  // The heading a row sits under: its class (an adventurer) or species / mutation source (a monster), Spells, Scrolls; no source known is Other. `first` is the order the headings come in.
  function groupOf(r) {
    if (r.src === 'scroll') return {id: 'scroll', label: 'Scrolls', first: 3};
    if (r.src === 'spell') return {id: 'spell', label: 'Spells', first: 2};
    if (!r.from) return {id: 'other', label: 'Other', first: 4};
    const mine = WG.state && WG.state.character && WG.state.character.cls;   // (the server names a class as its title-cased id)
    return {id: r.src + ':' + r.from, label: r.from, first: r.src === 'mutation' ? 1 : 0, current: r.src === 'class' && !!mine && r.from.toLowerCase().replace(/ /g, '_') === mine};
  }
  // The page's rows under their headings, in order: [{label, rows}], and the same rows in one list (what a click's data-n points at).
  function popGroups(rows, f) {
    const by = new Map();
    rows.forEach(r => { const g = groupOf(r); if (!by.has(g.id)) by.set(g.id, Object.assign({rows: [], best: 0}, g)); const x = by.get(g.id); x.rows.push(r); x.best = Math.max(x.best, r.order || 0); });
    return [...by.values()].sort((a, b) => a.first - b.first || (b.current ? 1 : 0) - (a.current ? 1 : 0) || b.best - a.best || a.label.localeCompare(b.label)).map(g => ({label: g.label, rows: g.rows.sort(f)}));
  }
  function popRows() {
    if (pop.mode === 'items') { pop.groups = null; return itemRows(); }
    const f = SORTS[popPrefs.sort] || byRank;
    pop.groups = popGroups(skillRows().filter(r => onPage(r, popPrefs.tab)), f);
    return pop.groups.reduce((all, g) => all.concat(g.rows), []);
  }
  function popRowHtml(r, n, heading) {   // `heading` is the group the row sits under: its source is not said again beside the name
    const chip = r.rank === undefined ? '<span class="cp-rank ico">' + WG.icon(r.icon) + '</span>' :
      '<span class="cp-rank' + (HIGH_RANK.test(r.rank) ? ' hi' : '') + '"' + (r.rank ? ' aria-label="Rank ' + esc(r.rank) + '"' : '') + '>' + esc(r.rank) + '</span>';
    return '<button type="button" class="cp-row' + (r.off ? ' off' : '') + (r.passive ? ' passive' : '') + '" data-n="' + n + '" data-rid="' + esc(r.rid) + '"' + (r.off ? ' aria-disabled="true"' : '') + '>' + chip +
      '<span class="cp-main"><span><b>' + esc(r.label) + '</b>' + (r.from && r.from !== heading ? ' <span class="lab">' + esc(r.from) + '</span>' : '') + '</span><small>' + esc(r.text) + '</small></span>' +
      '<span class="cp-side"><span class="cp-est' + (r.why ? ' bad' : '') + '">' + esc(r.why || r.est) + '</span>' + (r.cost ? '<span class="cp-cost">' + esc(r.cost) + '</span>' : '') + '</span></button>';
  }
  function renderPop() {
    if (!pop) return;
    const skills = pop.mode === 'skills', kind = WG.isMonster() ? 'monster' : 'human';
    const focused = document.activeElement && document.activeElement.closest && document.activeElement.closest('#cpList') ? document.activeElement.dataset.rid : null;
    pop.rows = popRows();
    $('cpTitle').textContent = skills ? 'Skills · on ' + targetName() : 'Items';
    $('cpSortWrap').hidden = !skills; $('cpTabs').hidden = !skills;
    $('cpSort').value = popPrefs.sort;
    const all = skills ? skillRows() : [], count = id => all.filter(r => onPage(r, id)).length;
    if (skills) {
      $('cpTabs').innerHTML = PAGES.map(([id, label]) => {
        const on = popPrefs.tab === id;
        return '<button type="button" class="cp-tab" role="tab" data-tab="' + id + '" aria-selected="' + on + '" tabindex="' + (on ? 0 : -1) + '">' + label + ' ' + count(id) + '</button>';
      }).join('');
    }
    const longest = pop.rows.reduce((m, r) => Math.max(m, r.rank ? String(r.rank).length : 0), 2);
    $('cpList').style.setProperty('--chipn', longest);
    let n = 0;
    $('cpList').innerHTML = pop.rows.length ? (pop.groups ? pop.groups.map(g => '<h4 class="cmd-group-t cp-group">' + esc(g.label) + '</h4>' + g.rows.map(r => popRowHtml(r, n++, g.label)).join('')).join('') : pop.rows.map((r, i) => popRowHtml(r, i)).join(''))
      : '<p class="cp-empty">' + esc(skills ? emptyLine(all, count, kind) : 'Nothing to use.') + '</p>';
    const offLine = skills && waitView ? Number(waitView.off_line) || 0 : 0;   // skills of another line are off and not listed (G13): one quiet line says so
    $('cpOff').hidden = !offLine;
    $('cpOff').textContent = offLine ? (offLine === 1 ? '1 skill from another line is off.' : offLine + ' skills from other lines are off.') + ' See Skills (K).' : '';
    $('cpFoot').textContent = !skills ? 'Click an item to use it · Esc closes' : popPrefs.tab === 'cant' ? "These can't be used right now; each says why · Esc closes" : popPrefs.tab === 'passive' ? 'Always on; nothing to click · Esc closes'
      : 'Click a skill to use it on ' + targetName() + ' · Up and Down move · Esc closes';
    placePop();
    if (focused) { const again = [...$('cpList').querySelectorAll('.cp-row')].find(b => b.dataset.rid === focused); if (again) again.focus({preventScroll: true}); }
  }
  function emptyLine(all, count, kind) {
    if (popPrefs.tab === 'usable' && afraidNow() && all.length) return 'You are afraid: only Strike or Brace this turn.';
    if (popPrefs.tab === 'usable') return !all.length ? 'You know no skills yet.' : count('cant') ? "Nothing you can use right now. See Can't use now (" + count('cant') + ').' : 'Nothing you can use right now.';
    if (popPrefs.tab === 'cant') return 'Nothing is off right now.';
    return kind === 'monster' ? 'No passive skills, and no part you have grown gives one.' : 'You have no passive skills yet.';
  }
  // Above the bar, level with the button that opened it; if there is no room above, the roomier side (the list scrolls inside).
  function placePop() {
    if (!pop) return;
    const p = $('cmdPop'), bar = document.querySelector('#combatCommands .cmdbar'), list = $('cpList');
    if (!bar) { closePop(false); return; }
    const r = bar.getBoundingClientRect(), o = pop.opener && document.body.contains(pop.opener) ? pop.opener.getBoundingClientRect() : r;
    const vw = document.documentElement.clientWidth, vh = window.innerHeight, edge = 8, gap = 6, w = Math.min(640, vw - 2 * edge);
    p.style.width = w + 'px'; p.style.left = Math.round(Math.min(Math.max(edge, o.left + o.width / 2 - w / 2), vw - w - edge)) + 'px';
    list.style.maxHeight = '340px'; p.style.top = '0px';
    let h = p.offsetHeight; const above = r.top - gap - edge, below = vh - r.bottom - gap - edge;
    const fit = room => { if (h > room) { list.style.maxHeight = Math.max(96, 340 - (h - room)) + 'px'; h = p.offsetHeight; } };
    if (h <= above || above >= below) { fit(above); p.style.top = Math.round(Math.max(edge, r.top - gap - h)) + 'px'; }
    else { fit(below); p.style.top = Math.round(r.bottom + gap) + 'px'; }
  }
  function openPop(mode) {
    if (!decision || acting || pendingAbility || !waitView || waitView.kind !== 'turn') return;
    if (pop && pop.opener) pop.opener.setAttribute('aria-expanded', 'false');
    const opener = document.querySelector('#combatCommands [data-cmd="' + mode + '"]');
    pop = {mode: mode, opener: opener, rows: [], groups: null};
    if (mode === 'skills') { const own = skillRows(); if (!own.some(r => onPage(r, popPrefs.tab))) popPrefs.tab = 'usable'; }   // the page last used is empty now: open on Usable
    if (opener) opener.setAttribute('aria-expanded', 'true');
    WG.fxTip.close();
    $('cmdPop').hidden = false; renderPop();
    const first = $('cpList').querySelector('.cp-row:not(.off)') || $('cpList').querySelector('.cp-row') || $('cpClose');
    first.focus({preventScroll: true});
  }
  function closePop(restore) {
    if (!pop) return;
    const o = pop.opener; pop = null;
    $('cmdPop').hidden = true;
    if (o) { o.setAttribute('aria-expanded', 'false'); if (restore && document.body.contains(o)) o.focus({preventScroll: true}); }
  }
  const togglePop = mode => { if (pop && pop.mode === mode) closePop(true); else openPop(mode); };
  $('cpClose').addEventListener('click', () => closePop(true));
  $('cpSort').addEventListener('change', e => { popPrefs.sort = e.target.value; renderPop(); });
  $('cpTabs').addEventListener('click', e => {
    const b = e.target.closest('[data-tab]'); if (!b) return;
    popPrefs.tab = b.dataset.tab; renderPop();
    const again = $('cpTabs').querySelector('[data-tab="' + popPrefs.tab + '"]'); if (again) again.focus({preventScroll: true});
  });
  $('cpTabs').addEventListener('keydown', e => {   // a tablist: Left and Right (and Home, End) move between the pages and open the one they land on
    const ids = PAGES.map(p => p[0]), at = ids.indexOf(popPrefs.tab);
    const to = e.key === 'ArrowRight' ? (at + 1) % ids.length : e.key === 'ArrowLeft' ? (at + ids.length - 1) % ids.length : e.key === 'Home' ? 0 : e.key === 'End' ? ids.length - 1 : -1;
    if (to < 0) return;
    e.preventDefault(); e.stopPropagation();
    popPrefs.tab = ids[to]; renderPop();
    const again = $('cpTabs').querySelector('[data-tab="' + popPrefs.tab + '"]'); if (again) again.focus({preventScroll: true});
  });
  $('cpList').addEventListener('click', e => {
    const b = e.target.closest('.cp-row'); if (!b || !pop || b.getAttribute('aria-disabled') === 'true' || acting) return;
    const r = pop.rows[Number(b.dataset.n)]; if (!r) return;
    closePop(false);
    if (r.item === 'potion') sendCombat({kind: 'potion', target: r.key});
    else chooseAbility(r.a, r.scroll);
  });
  $('cmdPop').addEventListener('keydown', e => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closePop(true); return; }
    if (e.key === 'Tab') {   // Tab out of either end of the list puts it away and puts focus back on the button that opened it (the list is at the end of the page, so focus would otherwise wander off)
      const f = [...$('cmdPop').querySelectorAll('select, button')].filter(x => x.offsetParent !== null && x.tabIndex >= 0);
      if (f.length && ((!e.shiftKey && document.activeElement === f[f.length - 1]) || (e.shiftKey && document.activeElement === f[0]))) { e.preventDefault(); closePop(true); }
      return;
    }
    if (['ArrowDown', 'ArrowUp', 'Home', 'End'].indexOf(e.key) < 0 || e.target.tagName === 'SELECT') return;
    const rows = [...$('cpList').querySelectorAll('.cp-row')]; if (!rows.length) return;
    const at = rows.indexOf(document.activeElement);
    const next = e.key === 'Home' ? 0 : e.key === 'End' ? rows.length - 1 : e.key === 'ArrowDown' ? Math.min(rows.length - 1, at + 1) : Math.max(0, at < 0 ? 0 : at - 1);
    e.preventDefault(); rows[next].focus({preventScroll: false});
  });
  $('cmdPop').addEventListener('focusout', e => {   // focus went to something else on the page (not the opener buttons, not a foe card, which keep it open): put it away, leaving focus where it went
    const to = e.relatedTarget;
    if (pop && to && !$('cmdPop').contains(to) && !(to.closest && to.closest('.cb-cmd, #battleBoxes .unit-btn'))) closePop(false);
  });
  document.addEventListener('pointerdown', e => {   // a click anywhere else puts the list away (a foe's card keeps it: the target changes and the list answers)
    if (!pop || e.target.closest('#cmdPop, .cb-cmd, #battleBoxes .unit-btn')) return;
    closePop(false);
  });
  window.addEventListener('scroll', () => placePop(), true);
  window.addEventListener('resize', () => placePop());

  function runCmd(c) {
    const can = waitView.options || {};
    if (c === 'strike') { if (foeKeys().length) sendCombat({kind: 'blow', target: target}); }
    else if (c === 'skills' || c === 'items') togglePop(c);
    else if (c === 'brace') sendCombat({kind: 'brace'});
    else if (c === 'retreat') { if (can.retreat) sendCombat({kind: 'retreat'}); }
  }
  // The letters work on your turn, and not while you are typing.
  document.addEventListener('keydown', e => {
    if (e.defaultPrevented || e.repeat || e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || e.key.length !== 1) return;
    if (phase !== 'fight' || !decision || acting || pendingAbility || !waitView || waitView.kind !== 'turn' || $('view-combat').hidden || document.querySelector('dialog[open]')) return;
    const t = e.target; if (t && (/^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable)) return;
    const c = {a: 'strike', k: 'skills', i: 'items', g: 'brace', r: 'retreat'}[e.key.toLowerCase()]; if (!c) return;
    e.preventDefault(); runCmd(c);
  });
  function chooseAbility(a, scroll) {
    const kind = scroll ? 'scroll' : 'ability', named = t => scroll ? {kind: kind, scroll: a.id, target: t} : {kind: kind, ability: a.id, target: t};
    const targets = a.targets || [];
    // an ability that hits every foe or ally it reaches, or is for the actor alone, needs no target picked; one that harms a foe uses the target chosen above
    if (a.area || (targets.length === 1 && targets[0] === waitView.actor)) { sendCombat(named(targets[0])); return; }
    if (targets.indexOf(target) >= 0 && targets.every(k => foeKeys().indexOf(k) >= 0)) { sendCombat(named(target)); return; }
    pendingAbility = Object.assign({}, a, {scroll: !!scroll}); msgLine();
    WG.keepFocus($('combatCommands'), drawCommands);
    const c = $('combatCommands').querySelector('[data-cancel-ability]'); if (c) c.focus({preventScroll: true});
  }
  function cancelAbility() {
    const was = pendingAbility; pendingAbility = null; drawCommands(); syncTargets();
    const first = $('combatCommands').querySelector('[data-cmd="' + (was && was.scroll ? 'items' : 'skills') + '"]') || $('combatCommands').querySelector('.cb-cmd:not([aria-disabled="true"])'); if (first) first.focus({preventScroll: true});
  }
  $('combatCommands').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    if (b.hasAttribute('data-cancel-ability')) { cancelAbility(); return; }
    if (b.getAttribute('aria-disabled') === 'true') return;
    const d = b.dataset;
    if (d.room != null) sendCombat({kind: 'room', choice: d.room});
    else if (d.abilityTarget != null) sendCombat(pendingAbility.scroll ? {kind: 'scroll', scroll: pendingAbility.id, target: d.abilityTarget} : {kind: 'ability', ability: pendingAbility.id, target: d.abilityTarget});
    else if (d.cmd != null) runCmd(d.cmd);
  });
  async function sendCombat(action) {
    if (acting) return;
    closePop(false);
    $('combatError').textContent = '';
    acting = true;
    document.querySelectorAll('#fxCmd button').forEach(b => { b.disabled = true; });
    WG.fxTip.close();
    const j = await WG.post('/api/combat/act', {player: WG.PLAYER, action: action});
    acting = false;
    if (!j.ok) {
      $('combatError').textContent = j.error === 'The game did not answer. Is the studio still running?' ? 'That choice did not reach the game. Try again.' : j.error;
      document.querySelectorAll('#fxCmd button').forEach(b => { b.disabled = false; });
      if (WG.loot.isOpen()) WG.loot.retry(j.error);   // the answer did not get through: the pop-up asks again
      return;
    }
    if (action.kind === 'potion') WG.refresh();   // the count and the numbers changed
    if (action.kind === 'room') {
      // the room's question is answered: a fight follows (its events come with the next poll) or the run goes on without one
      roomKey = ''; waitView = null;
      if (lastRoomKind === 'move' && action.choice !== 'retreat') {   // the party walks on: the map stays up (dimmed) until the run asks again, fights, or ends
        movedOn = true; $('combatMsg').textContent = 'Moving...';
        const next = j.combat; if (next && next.waiting) applyView(next); else poll();
        return;
      }
      if (WG.loot.isOpen()) { poll(); return; }   // a loot answer: the pop-up stays until the run asks its next question (the result, the next chest) or has none
      if (action.choice === 'fight') { $('combatMsg').textContent = 'Choice sent. The fight is starting.'; $('combatCommands').innerHTML = ''; }
      else { show('idle'); }
      poll();
      return;
    }
    decision = false; waitView = null; decisionKey = ''; pendingAbility = null;
    syncTargets(); showWatching(); poll(); step(false);
  }

  // ---- The end: the closing card, then the conclusion ------------------------------------------------------------------
  // The conclusion's numbers come from the server (combat.outro_of, in /api/combat/state as `outro`), worked out from the fight's own events; this page adds nothing up.
  // It is shown when the last event has played (and at once after Skip); if the server has not yet said what the fight paid, it waits a moment for that.
  function finish(e, instant) {
    finished = true; endEvent = e; decision = false; skipping = false; clearTimeout(playTimer); playTimer = null;
    updateControls();
    outroTries = 0;
    setTimeout(showOutro, instant || reduced() ? 0 : dwell(e));
  }
  // (whole, above: for the eye only, the sim keeps its fractions)
  // "1 gem", "4 iron": a one is singular (a raw resource is named by its plural or mass id: gems, herbs, brood parts; a made item has a capitalised label and is left alone), and a quantity is a whole number of at least 1.
  const oneOf = label => { const s = String(label); if (s !== s.toLowerCase()) return s; return /ies$/i.test(s) ? s.slice(0, -3) + 'y' : /(ss|us|is)$/i.test(s) ? s : /s$/i.test(s) ? s.slice(0, -1) : s; };
  const itemLine = i => { const n = Math.max(1, Math.round(i.qty)); return '<b>' + n + '</b> ' + esc(n === 1 ? oneOf(i.label) : i.label); };
  const num = x => String(Math.round(x));
  const RESULT = {victory: 'Victory', defeat: 'Defeat', fled: 'Fled', draw: 'No winner'};
  function showOutro() {
    if (phase !== 'fight' || !endEvent) return;
    const o = outroData;
    if ((!o || o.pending) && outroTries < 14) { outroTries++; poll(); setTimeout(showOutro, 350); return; }   // what the fight paid is still being settled
    const res = o ? o.result : (endEvent.winner === 'party' ? 'victory' : endEvent.winner === 'fled' ? 'fled' : endEvent.winner === 'foes' ? 'defeat' : 'draw');
    const rounds = o ? o.rounds : endEvent.rounds;
    const sub = res === 'victory' ? 'Every foe is down after ' + rounds + ' round' + (rounds === 1 ? '' : 's') + '.' : res === 'fled' ? 'You got away after ' + rounds + ' round' + (rounds === 1 ? '' : 's') + '.' :
      res === 'defeat' ? 'Your side was beaten in ' + rounds + ' round' + (rounds === 1 ? '' : 's') + '.' : 'The fight ended with no winner.';
    const when = o && o.xp_when === 'run_end' ? 'paid when the run ends' : '';
    let h = '<div class="oc-body"><div class="oc-head"><span class="oc-res ' + res + '">' + RESULT[res] + '</span><span class="oc-sub">' + esc(sub) + '</span></div>';
    if (!o) {
      h += '<p class="oc-sec none">The fight is over. Its numbers did not come through.</p>';
    } else {
      h += '<dl class="oc-stats"><div><dt>Rounds</dt><dd>' + o.rounds + '</dd></div>' +
        '<div><dt>XP</dt><dd>' + whole(o.xp) + (o.xp_bonus_text ? '<small class="oc-bonus">' + esc(o.xp_bonus_text) + '</small>' : '') + (when ? '<small>' + esc(when) + '</small>' : '') + '</dd></div>' +
        '<div><dt>Gold</dt><dd>' + whole(o.coin) + '</dd></div>' +
        '<div><dt>Items</dt><dd>' + o.items.length + '</dd></div></dl>';
      h += '<table class="oc-table"><caption class="vh">What each of your side did</caption><thead><tr><th scope="col">Fighter</th><th class="n" scope="col">Dealt</th><th class="n" scope="col">Taken</th><th class="n" scope="col">Healed</th></tr></thead><tbody>' +
        o.fighters.map(r => '<tr><th scope="row">' + esc(r.name) + (r.key === o.you ? ' <span class="tag">You</span>' : '') + (r.fell ? ' <span class="tag foe">Fell</span>' : '') +
          (r.finished.length ? '<small>Brought down ' + esc(r.finished.map(x => x.name + (x.line ? ' · ' + x.line : '') + ' (round ' + x.round + ')').join(', ')) + '</small>' : '') + '</th><td class="n">' + num(r.dealt) + '</td><td class="n">' + num(r.taken) + '</td><td class="n">' + num(r.healed) + '</td></tr>').join('') + '</tbody></table>';
      h += '<div class="oc-sec"><h4>Found</h4>' + (o.items.length ? '<ul>' + o.items.map(i => '<li>' + itemLine(i) + '</li>').join('') + '</ul>' : '<p class="none">Nothing was found.</p>') + '</div>';
      if (o.levels.length) h += '<div class="oc-sec"><h4>Level up</h4><ul>' + o.levels.map(n => '<li class="oc-lv">Reached level ' + n + (when ? ' (' + esc(when) + ')' : '') + '</li>').join('') + '</ul></div>';
    }
    h += '</div>';
    $('fxOutroBody').innerHTML = h;
    $('fxOutroRes').textContent = RESULT[res];
    show('outro');
    goal('Done', res === 'victory' ? 'Victory. Continue to go on.' : 'The fight is over. Continue to go on.');
    $('fxClose').focus({preventScroll: true});
  }
  function closeRecap() {
    finished = false; endEvent = null; outroData = null;
    show('idle');
    WG.refresh();
    $('main').focus({preventScroll: true});
    poll();   // a room's question or the next fight may already be waiting
  }
  $('fxClose').addEventListener('click', closeRecap);

  // ---- The popover's words ---------------------------------------------------------------------------------------------
  WG.fxTip.provider = function (ref) {
    const kind = ref.split(':')[0], arg = ref.slice(kind.length + 1);
    if (kind === 'unit') {
      const f = F[arg]; if (!f) return null; const foe = f.side === 'foes';
      let h = '<div class="h">' + esc(dn(f.key)) + (f.line ? ' <small class="tip-line">' + esc(f.line) + '</small>' : '') + (mine(f.key) ? ' <span class="tag">You</span>' : '') + (f.down ? ' <span class="tag dim">Down</span>' : '') + '</div>';
      h += '<p class="m">' + (f.far_above ? SKULL + ' ' : '') + esc(lvText(f)) + (lvText(f) ? ' · ' : '') + (foe ? esc(f.condition) : Math.round(f.hp) + ' / ' + Math.round(f.max_hp) + ' hit points') + '</p>';
      if (foe) { if (f.look) h += '<p>' + esc(look(f)) + '</p>'; if ((f.marks || []).length) h += '<div class="k">Mutations</div><p>' + f.marks.map(m => '<b>' + esc(m.label) + '</b>' + (m.exclusive ? ' (Exclusive)' : '') + (m.slot ? ' (' + esc(m.slot.toLowerCase()) + ')' : '') + (m.text ? ': ' + esc(m.text) : '')).join('<br>') + '</p>'; if (f.intent && !f.down) h += '<div class="k">Next move</div><p>' + esc(intentText(f.intent)) + '</p>' + (f.intent.estimates || []).map(r => '<p class="m">' + esc(dn(r.key)) + ': about ' + range(r.lo, r.hi) + ', braced about ' + range(r.braced_lo, r.braced_hi) + '.</p>').join(''); }
      else { h += '<p>' + Math.round(f.mp) + ' / ' + Math.round(f.mp_max) + ' mana</p>';
        if (f.calc) h += '<p>' + CALC.filter(x => f.calc[x[1]] != null).map(x => esc(x[2]) + ' ' + num1(f.calc[x[1]]) + x[3]).join(' \u00b7 ') + '</p>'; const inc = incoming(f.key); if (inc.length) h += '<div class="k">Aimed at</div><p>' + inc.map(esc).join('<br>') + '</p>'; }
      if ((f.stacks || []).length) h += '<p>' + f.stacks.map(s => esc(stName2(s)) + ': ' + s.n + ' of ' + s.max).join('<br>') + '</p>';
      if ((f.status || []).length) h += '<p>' + f.status.map(x => esc(stName(x.status)) + (stDetail(x) ? ' ' + esc(stDetail(x)) : '') + ': ' + x.turns + ' turn' + (x.turns === 1 ? '' : 's') + ' left').join('<br>') + '</p>';
      else h += '<p class="m">No status effects.</p>';
      return h;
    }
    if (!waitView || waitView.kind !== 'turn') return null;
    const est = waitView.estimates || {}, t = target && F[target];
    const against = a => '<div class="k">' + (a ? 'Against every standing foe' : 'Against ' + esc(t ? dn(t.key) : 'your target')) + '</div>';
    const tail = '<p class="m">An estimate. The real hit and damage are rolled when you act.</p>';
    if (kind === 'blow') {
      const e = (est.blow || {})[target];
      return '<div class="h">Strike</div><p class="m">Costs nothing</p><p>A basic attack with what you hold.</p>' + (e ? against(false) + '<p>' + esc(estText(e)) + '</p>' + (e.crit ? '<p class="m">About ' + e.crit + '% of attacks that land are critical.</p>' : '') + tail : '');
    }
    if (kind === 'abil') {
      const a = (waitView.abilities || [])[+arg]; if (!a) return null;
      let h = '<div class="h">' + esc(a.label) + '</div><p class="m">' + (a.mp ? a.mp + ' mana' : 'Costs nothing') + '</p>' + (a.description ? '<p>' + esc(a.description) + '</p>' : '');
      if (!a.usable) return h + '<p class="bad">Unavailable: ' + esc(a.reason || 'cannot use it now') + '</p>';
      if (a.estimate) {
        const e = a.area ? a.estimate[Object.keys(a.estimate)[0]] : a.estimate[target];
        if (e) h += against(a.area) + '<p>' + esc(estText(e, a.area)) + '</p>' + (e.crit && e.lo != null ? '<p class="m">About ' + e.crit + '% of attacks that land are critical.</p>' : '') + tail;
      } else if (a.heal != null) h += '<p>Heals about ' + a.heal + '.</p>' + tail;
      return h;
    }
    if (kind === 'scr') {
      const a = (waitView.scrolls || [])[+arg]; if (!a) return null;
      let h = '<div class="h">Scroll of ' + esc(a.label) + '</div><p class="m">Costs no mana. Used up when read; ' + a.qty + ' carried.</p>' + (a.description ? '<p>' + esc(a.description) + '</p>' : '') +
        '<p class="m">Anyone can read a scroll, and it teaches nothing. It uses your own strength.</p>';
      if (!a.usable) return h + '<p class="bad">Unavailable: ' + esc(a.reason || 'cannot use it now') + '</p>';
      if (a.estimate) {
        const e = a.area ? a.estimate[Object.keys(a.estimate)[0]] : a.estimate[target];
        if (e) h += against(a.area) + '<p>' + esc(estText(e, a.area)) + '</p>' + tail;
      } else if (a.heal != null) h += '<p>Heals about ' + a.heal + '.</p>' + tail;
      return h;
    }
    if (kind === 'brace') {
      const inc = incoming(waitView.actor);
      return '<div class="h">Brace</div><p>Guard until your next turn: an attack or ability that lands on you does half the damage (a shield still soaks first).</p>' +
        (inc.length ? '<div class="k">Coming at you</div><p>' + inc.map(esc).join('<br>') + '</p><p class="m">Estimates: the real damage is rolled when it lands.</p>' : '<p class="m">No foe has said what it will do to you.</p>');
    }
    if (kind === 'potion') return '<div class="h">Healing potion</div><p>Heal yourself or an ally who is hurt.</p>' + (potionCount() != null ? '<p class="m">' + potionCount() + ' left.</p>' : '');
    if (kind === 'retreat') { const o = waitView.options || {}; return '<div class="h">Retreat</div><p>' + (o.retreat ? 'Try to break away. If you get clear, the fight is over for you and the party; if not, the turn is spent. ' + fleeText(o) : (o.retreat_why || 'There is no retreat from this fight.')) + '</p>'; }
    return null;
  };

  WG.screens.combat = {
    // the page is advancing the world: poll fast until it answers
    startWatch: function () { setTimer('fast'); },
    stopWatch: function () { settleTimer(); },   // a fight on screen stays: it goes when its recap is closed
    // Esc inside a fight cancels an ability waiting for its target; a fight itself cannot be closed (its recap is)
    escape: function () { if (pop) { closePop(true); return true; } if (pendingAbility) { cancelAbility(); return true; } if (logOpen && phase === 'fight') { toggleLog(false); return true; } return false; },
    onState: function (state) {
      if (!state.character) { if (pollMode !== 'off') { setTimer('off'); if (engaged()) show('idle'); } return; }
      if (pollMode === 'off') { setTimer('ambient'); poll(); }
    },
  };
})();
