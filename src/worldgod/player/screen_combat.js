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
  const STATUS = {slow: ['Slowed', 'bad'], poison: ['Poisoned', 'bad'], weaken: ['Weakened', 'bad'], bleed: ['Bleeding', 'bad'], burn: ['Burning', 'bad'], stun: ['Stunned', 'bad'],
    silence: ['Silenced', 'bad'], blind: ['Blinded', 'bad'], fear: ['Afraid', 'bad'], root: ['Rooted', 'bad'], charm: ['Charmed', 'bad'], vulnerable: ['Vulnerable', 'bad'], mark: ['Marked', 'bad'],
    haste: ['Hasted', 'good'], shield: ['Shielded', 'good'], regenerate: ['Regenerating', 'good'], guard: ['Guarding', 'good'], taunt: ['Taunting', 'good']};
  const stName = s => (STATUS[s] || [String(s).charAt(0).toUpperCase() + String(s).slice(1), 'bad'])[0];
  const stKind = s => (STATUS[s] || [0, 'bad'])[1];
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
  let target = null, pendingAbility = null, logRound = null, endEvent = null, startCycle = -1, decisionKey = '';
  let ME = null;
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
    fightNo = no; cursor = -1;
    $('foeList').innerHTML = ''; $('sideList').innerHTML = ''; $('combatOrder').innerHTML = ''; $('combatLog').innerHTML = ''; $('fxCardBody').textContent = ''; recent = [];
    $('fxSum').textContent = ''; $('combatError').textContent = ''; $('combatCommands').innerHTML = ''; $('combatMsg').textContent = '';
    $('cmdHead').textContent = 'Command'; $('combatRound').textContent = 'Line-up';
    $('fxCard').className = 'window cool fx-card';
    WG.fxTip.close();
  }
  function goal(tag, text) { WG.goalOverride = text; WG.goalOverrideTag = tag; WG.renderGoal(); }
  function show(p) {
    phase = p;
    if (p !== 'room') WG.loot.hide();
    const was = WG.combatActive;
    WG.combatActive = p !== 'idle';
    WG.combatView = p === 'idle' ? null : {kind: p === 'room' ? 'room' : 'turn'};
    $('fxOpen').hidden = p !== 'opening';
    $('fxOutro').hidden = p !== 'outro';
    $('fxFight').hidden = !(p === 'fight' || p === 'room' || p === 'outro');
    const solo = p === 'room', out = p === 'outro';   // a room's question shows only the command window; the conclusion keeps the fight's log below it
    ['fxTop', 'fxSum', 'battleBoxes', 'fxCard'].forEach(id => { $(id).hidden = solo || out; });
    $('fxLogWin').hidden = solo; $('fxCmd').hidden = out;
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
    const box = f => '<li class="vs-box side-' + f.side + '"><span class="vs-name">' + esc(named(f)) + (f.key === ME ? ' <span class="tag">You</span>' : '') + '</span>' + (f.line ? '<span class="vs-line">' + esc(f.line) + '</span>' : '') +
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
    $('cmdHead').textContent = 'Dungeon';
    const foeText = (p.foes || []).length && (p.lines || []).some(Boolean) ? p.foes.map((n, i) => n + (p.lines[i] ? ' (' + p.lines[i] + ')' : '')).reduce((a, n, i, all) => a + (i === 0 ? '' : i === all.length - 1 ? ' and ' : ', ') + n, '') : p.label;   // each foe with its monster line
    $('combatMsg').textContent = foeText + ': ' + p.question.charAt(0).toUpperCase() + p.question.slice(1) + '?';
    WG.keepFocus($('combatCommands'), () => {
      $('combatCommands').innerHTML = '<div class="indexed"><ul class="rows">' + p.options.map(o =>
        row(o === 'retreat' ? 'exit' : 'sword', table[o] || o, '', '', 'data-room="' + esc(o) + '"', '', 'room-' + o)).join('') + '</ul></div>';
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
    return p;
  }
  function verbLine(e) {
    const a = dn(e.actor);
    if (e.action === 'blow') return a + ' strikes ';
    if (e.action === 'ability') return a + ' uses ' + e.label + ' on ';
    if (e.action === 'brace') return a + ' braces';
    if (e.action === 'stunned') return a + ' is stunned and loses the turn';
    if (e.action === 'afraid') return a + ' is afraid and braces';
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
  const intentShort = e => (e.action === 'blow' ? 'a blow' : e.label) + (e.targets.length ? ' at ' + listNames(e.targets) : '');
  const aimedAt = key => Object.values(F).filter(f => f.side === 'foes' && !f.down && f.intent && f.intent.targets.indexOf(key) >= 0);
  // for the fighter, what each foe aiming at them would do, as plain words: "Brood Mother's blow: about 9 to 15, braced about 5 to 7"
  function incoming(key) {
    return aimedAt(key).map(f => {
      const r = (f.intent.estimates || []).find(x => x.key === key);
      return dn(f.key) + "'s " + (f.intent.action === 'blow' ? 'blow' : f.intent.label) + (r ? ': about ' + range(r.lo, r.hi) + ', braced about ' + range(r.braced_lo, r.braced_hi) : '');
    });
  }

  // ---- Boxes -----------------------------------------------------------------------------------------------------------
  function buildBox(f) {
    const li = document.createElement('li');
    li.className = 'unit side-' + f.side + ' enter'; li.dataset.key = f.key;
    li.innerHTML = '<button type="button" class="unit-btn" data-key="' + esc(f.key) + '" data-pop="unit:' + esc(f.key) + '"><span class="top"><b></b><small class="ln"></small><span class="lv"></span><span class="tags"></span><span class="state num"></span></span>' +
      '<span class="float-layer" aria-hidden="true"></span><span class="foe-lore" hidden></span><span class="foe-marks" hidden></span><span class="seg ' + (f.side === 'foes' ? 'foe' : 'hp') + '" role="meter" aria-valuemin="0" aria-valuemax="100"><span></span></span>' +
      '<span class="mp-row" hidden><span class="lab">MP</span><span class="seg mp" role="meter" aria-valuemin="0" aria-valuemax="100"><span></span></span><span class="num"></span></span><span class="fx-chips"></span></button>';
    return li;
  }
  function updateBox(f) {
    const li = document.querySelector('#view-combat .unit[data-key="' + f.key + '"]'); if (!li) return;
    const foe = f.side === 'foes';
    const pct = foe ? Math.round((f.fraction || 0) * 100) : (f.max_hp > 0 ? Math.round(Math.max(0, f.hp) / f.max_hp * 100) : 0);
    li.classList.toggle('down', !!f.down); li.classList.toggle('active', activeKey === f.key);
    li.querySelector('.top b').textContent = dn(f.key);
    const ln = li.querySelector('.top .ln'); ln.textContent = f.line || ''; ln.hidden = !f.line;   // the monster line it belongs to, small beside the name
    li.querySelector('.lv').innerHTML = lvHtml(f);
    const aimers = aimedAt(f.key);
    li.classList.toggle('aimed', aimers.length > 0);
    li.querySelector('.tags').innerHTML = (mine(f.key) ? WG.tag('You') : '') + (activeKey === f.key ? WG.tag('Acting', 'now') : '') + (aimers.length ? WG.tag('Aimed at', 'foe') : '') + (f.down ? WG.tag('Down', 'dim') : '');
    li.querySelector('.state').textContent = foe ? f.condition : Math.max(0, Math.round(f.hp)) + ' / ' + Math.round(f.max_hp);
    const lore = li.querySelector('.foe-lore'); lore.hidden = !(foe && f.look); lore.textContent = look(f);
    const marks = li.querySelector('.foe-marks'); marks.hidden = !(foe && (f.marks || []).length); marks.textContent = (f.marks || []).length ? 'Mutations: ' + f.marks.map(m => m.label + (m.exclusive ? ' (Exclusive)' : '')).join(', ') : '';
    const seg = li.querySelector('.seg:not(.mp)');
    seg.firstElementChild.style.setProperty('--v', pct + '%');
    seg.setAttribute('aria-valuenow', pct);
    seg.setAttribute('aria-label', dn(f.key) + (foe ? ' condition' : ' hit points'));
    if (foe) seg.setAttribute('aria-valuetext', f.condition);
    const row = li.querySelector('.mp-row');
    row.hidden = foe || !f.mp_max;
    if (!row.hidden) {
      const mp = row.querySelector('.seg.mp'), pctMp = Math.round(Math.max(0, f.mp) / f.mp_max * 100);
      mp.firstElementChild.style.setProperty('--v', pctMp + '%');
      mp.setAttribute('aria-valuenow', pctMp); mp.setAttribute('aria-label', dn(f.key) + ' mana'); mp.setAttribute('aria-valuetext', Math.round(f.mp) + ' of ' + Math.round(f.mp_max) + ' mana');
      row.querySelector('.num').textContent = Math.round(f.mp) + ' / ' + Math.round(f.mp_max);
    }
    li.querySelector('.fx-chips').innerHTML = (f.intent && !f.down ? '<span class="fx-intent" aria-label="Next: ' + esc(intentShort(f.intent)) + '"><i>Next</i> ' + esc(f.intent.action === 'blow' ? 'Blow' : f.intent.label) +
      (f.intent.targets.length ? ' <span class="to">&rarr; ' + esc(listNames(f.intent.targets)) + '</span>' : '') + '</span>' : '') + (f.status || []).map(s => '<span class="fx-st ' + stKind(s.status) + '" aria-label="' + esc(stName(s.status)) + ', ' + s.turns + ' turns left">' + esc(stName(s.status)) + ' <b>' + s.turns + '</b></span>').join('');
    li.querySelector('.unit-btn').setAttribute('aria-label', dn(f.key) + (f.row === 'back' ? ', back row' : '') + ', ' + (foe ? f.condition : Math.round(f.hp) + ' of ' + Math.round(f.max_hp) + ' hit points' + (!foe && f.mp_max ? ', ' + Math.round(f.mp) + ' of ' + Math.round(f.mp_max) + ' mana' : '')) +
      ((f.status || []).length ? ', ' + f.status.map(s => stName(s.status) + ' ' + s.turns + ' turns').join(', ') : '') +
      (f.intent && !f.down ? '. Next: ' + intentShort(f.intent) : '') + (aimers.length ? '. Aimed at by ' + aimers.map(a => dn(a.key)).join(' and ') : '') + (li.classList.contains('can-target') ? '. Choose as target' : ''));
  }
  // The Status card and the character panel show your HP and MP as of the event on screen (the server writes them to the person only when the fight ends).
  function syncVitals(f) {
    const me = f || F[ME];
    WG.combatVitals = me ? {hp: me.hp, max: me.max_hp, mp: me.mp_max ? me.mp : null} : null;
    WG.renderVitals(); WG.drawStatus();
  }
  function refreshAll() {
    Object.values(F).forEach(updateBox);
    $('foesN').textContent = standing('foes').length + ' standing'; $('sideN').textContent = standing('party').length + ' standing';
    $('foesTitle').closest('section').style.setProperty('--n', Object.values(F).filter(f => f.side === 'foes').length || 1);    // each window's share of the row is its fighters
    $('sideTitle').closest('section').style.setProperty('--n', Object.values(F).filter(f => f.side === 'party').length || 1);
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
  function renderStrip() {
    const keys = orderKeys.length ? orderKeys : Object.keys(F);
    const strip = $('combatOrder');
    strip.innerHTML = keys.map((k, i) => {
      const f = F[k]; if (!f) return '';
      const now = activeKey === k, done = acted.has(k) && !now;
      return '<li data-key="' + esc(k) + '" class="side-' + f.side + (now ? ' is-now' : '') + (done ? ' is-done' : '') + (f.down ? ' is-fallen' : '') + '"' + (now ? ' aria-current="step"' : '') + '>' +
        '<span class="ix">' + String(i + 1).padStart(2, '0') + (now ? ' · NOW' : '') + '</span><span class="nm">' + esc(mine(k) ? dn(k) + ' (you)' : dn(k)) + '</span>' +
        '<span class="sd">' + (f.side === 'foes' ? 'Foe' : 'Your side') + (done ? ' · done' : '') + (f.down ? ' · down' : '') + '</span></li>';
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
    if (!logRound) newRound(0, 'Before the first blow');
    const li = document.createElement('li'); li.className = cls || ''; li.innerHTML = html;
    logRound.querySelector('ol').appendChild(li);
    $('combatLog').scrollTop = $('combatLog').scrollHeight;
  }

  // ---- The action card -------------------------------------------------------------------------------------------------
  // "What just happened" holds the last five things shown, newest first: each turn is one row (who, what, the result on each target).
  const RECENT = 5;
  let recent = [];
  function drawCard() {
    const c = $('fxCard'), now = recent[0];
    c.className = 'window cool fx-card' + (now && now.cls ? ' ' + now.cls : ''); void c.offsetWidth;
    $('fxCardBody').innerHTML = '<ol class="fx-recent">' + recent.map((r, i) => '<li class="ev' + (i === 0 ? ' now' : '') + '">' + r.html + '</li>').join('') + '</ol>';
  }
  function setCard(html, cls) { recent.unshift({html: html, cls: cls}); recent.length = Math.min(recent.length, RECENT); drawCard(); }
  function cardTurn(e) {
    const crit = e.targets.some(t => t.result === 'crit'), fell = e.targets.some(t => t.fell);
    const named = e.action === 'blow' || e.action === 'ability';
    const what = named ? esc(dn(e.actor)) + (e.action === 'blow' ? ' strikes ' : ' uses <b>' + esc(e.label) + '</b> on ') + e.targets.map(t => esc(dn(t.key))).join(' and ') : esc(logSentence(e).replace(/<[^>]*>/g, '').replace(/\.$/, ''));
    const res = e.targets.map(t => '<li style="border-left-color:' + (t.side === 'foes' ? 'var(--danger)' : 'var(--accent)') + '"><b>' + esc(dn(t.key)) + '</b> ' +
      (t.amount ? '<span class="amt dmg">' + whole(t.amount) + '</span><span>damage' + (t.result === 'crit' ? ', <b style="color:var(--accent)">critical hit</b>' : '') + '</span>' :
       t.result === 'miss' ? '<span class="amt miss">Missed</span>' : t.result === 'dodge' ? '<span class="amt miss">Dodged</span>' : t.healed ? '<span class="amt heal">+' + whole(t.healed) + '</span><span>healed</span>' : '') +
      (t.statuses || []).map(s => '<span class="fx-st ' + stKind(s.status) + '">' + esc(stName(s.status)) + ' <b>' + s.turns + '</b> turns</span>').join(' ') +
      (t.fell ? ' <span class="tag foe">' + (t.side === 'foes' ? 'Down' : 'Falls') + '</span>' : '') + '</li>').join('');
    setCard('<span class="who"><span class="lab side-' + e.side + '-card">' + (e.side === 'foes' ? 'Foe' : mine(e.actor) ? 'You' : 'Your side') + '</span>' + (crit ? '<span class="tag">Critical</span>' : '') + '</span>' +
      '<span class="what">' + what + '</span>' + (res ? '<ul class="res">' + res + '</ul>' : ''), (crit ? 'crit' : '') + (fell ? ' fall' : ''));
  }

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
    if (e.type === 'lineup') {
      info = {kind: e.kind, where: e.where, scene: e.scene || []};
      F = {}; e.fighters.forEach(f => { F[f.key] = Object.assign({down: false, intent: null}, f, {status: f.status || []}); });
      orderKeys = e.fighters.map(f => f.key); activeKey = null; acted = new Set();
      $('foeList').innerHTML = ''; $('sideList').innerHTML = '';
      ['foes', 'party'].forEach(side => {   // two rows a side when anyone stands in the back: the front row first, each with its label (docs/EQUIPMENT_G11.md, 3.5)
        const list = $(side === 'foes' ? 'foeList' : 'sideList'), mine = e.fighters.filter(f => f.side === side);
        const back = mine.filter(f => f.row === 'back'), front = mine.filter(f => f.row !== 'back');
        list.classList.toggle('has-rows', back.length > 0);
        const label = t => { const li = document.createElement('li'); li.className = 'row-label'; li.textContent = t; return li; };
        if (back.length) list.appendChild(label('Front row' + (front.length ? '' : ' (empty)')));
        front.forEach(f => list.appendChild(buildBox(f)));
        if (back.length) { list.appendChild(label('Back row')); back.forEach(f => list.appendChild(buildBox(f))); }
      });
      $('fxTitle').firstChild.textContent = (e.where ? 'Fight in ' + e.where : e.kind === 'wild' ? 'Fight on the road' : 'Fight') + ' ';
      refreshAll(); renderStrip();
      setCard('<span class="who"><span class="lab">Line-up</span></span><span class="what">' + e.fighters.filter(f => f.side === 'party').map(f => esc(dn(f.key))).join(', ') + ' against ' + e.fighters.filter(f => f.side === 'foes').map(dnx).join(', ') + '.</span>' +
        '<span class="hint">Turn order: ' + e.fighters.map(f => esc(dn(f.key))).join(', ') + '.</span>', '');
      (info.scene || []).forEach(t => addLog('<b>' + esc(t) + '</b>', 'scene'));
      addLog('<b>Line-up.</b> ' + e.fighters.filter(f => f.side === 'party').map(f => esc(dn(f.key))).join(', ') + ' against ' + e.fighters.filter(f => f.side === 'foes').map(dnx).join(', ') + '.');
      $('combatRound').textContent = 'Line-up';
    } else if (e.type === 'round_start') {
      round = e.round; orderKeys = e.order; acted = new Set(); activeKey = null;
      newRound(e.round); $('combatRound').textContent = 'Round ' + e.round; $('fxSum').textContent = '';
      setCard('<span class="who"><span class="lab">Round ' + e.round + '</span></span><span class="what">A new round begins.</span><span class="hint">Order: ' + e.order.map(k => esc(dn(k))).join(', ') + '.</span>', '');
      refreshAll(); renderStrip();
    } else if (e.type === 'intent') {
      // What a foe means to do next is a forecast, not something that happened: it sits on the foe as a small "Next" tag (updateBox), is said again on the
      // player's turn ("aiming at you", and what Brace would save) and in the foe's pop-up. It is not a row in the log and not a card of its own, so the log
      // holds only what was done, one row for each turn.
      const f = F[e.actor]; if (f) f.intent = e;
      refreshAll();
    } else if (e.type === 'turn') {
      const lost = F[e.actor] && F[e.actor].intent && (e.action === 'stunned' || e.action === 'afraid');   // what it meant to do comes to nothing
      if (F[e.actor]) F[e.actor].intent = null;
      activeKey = e.actor; acted.add(e.actor);
      e.targets.forEach(t => {
        const f = F[t.key]; if (!f) return;
        if (f.side === 'foes') { f.fraction = t.fraction; f.condition = t.condition; if (t.condition === 'down') f.down = true; }
        else { f.hp = t.hp_after; if (t.hp_after <= 0) f.down = true; }
        f.status = t.status_after || [];
      });
      const a = F[e.actor], aa = e.actor_after;
      if (a && aa) {
        if (a.side === 'party') { a.hp = aa.hp; a.mp = aa.mp; } else { a.condition = aa.condition; a.fraction = aa.fraction; }
        if (e.targets.every(t => t.key !== e.actor)) a.status = aa.status || [];   // the actor's own statuses count down
      }
      refreshAll(); renderStrip(); cardTurn(e);
      if (lost) { recent[0].html += '<span class="hint">What it meant to do comes to nothing.</span>'; drawCard(); }
      addLog((mine(e.actor) ? '<span class="mk">You</span>' : '') + safeSentence(e), 'side-' + e.side + (mine(e.actor) ? ' you' : '') + (e.targets.some(t => t.result === 'crit') ? ' crit' : ''));
      if (!instant) e.targets.forEach(t => {
        const ally = t.side === 'party';
        if (t.result === 'crit') floatOn(t.key, '-' + whole(t.amount), 'crit');
        else if (t.amount) floatOn(t.key, '-' + whole(t.amount), ally ? 'ally' : '');
        else if (t.result === 'miss') floatOn(t.key, 'Miss', 'miss');
        else if (t.result === 'dodge') floatOn(t.key, 'Dodge', 'miss');
        else if (t.healed) floatOn(t.key, '+' + whole(t.healed), 'heal');
        (t.statuses || []).forEach(s => floatOn(t.key, stName(s.status) + ' ' + s.turns, 'status'));
        if (t.fell) floatOn(t.key, ally ? 'Falls' : 'Down', 'fall');
        if (t.amount) hitFlash(t.key, t.result === 'crit', t.fell);
      });
    } else if (e.type === 'tick') {
      const f = F[e.actor]; activeKey = e.actor;
      if (f) { if (f.side === 'party') f.hp = e.hp_after; else { f.fraction = e.fraction; f.condition = e.condition; } if (e.fell) f.down = true; }
      refreshAll(); renderStrip();
      const said = e.heal ? esc(dn(e.actor)) + ' recovers <b>' + whole(e.amount) + '</b> from ' + esc(e.status) + '.' : esc(dn(e.actor)) + ' takes <b>' + whole(e.amount) + '</b> from ' + esc(e.status) + '.';
      setCard('<span class="who"><span class="lab">' + (e.heal ? 'Recovery' : 'Over time') + '</span></span><span class="what">' + said + '</span>', '');
      addLog(said, 'side-' + e.side + ' tick');
      if (!instant) floatOn(e.actor, (e.heal ? '+' : '-') + whole(e.amount), e.heal ? 'heal' : 'ally');
    } else if (e.type === 'round_end') {
      activeKey = null; renderStrip(); refreshAll();
      const dealt = Math.round(e.damage.party), took = Math.round(e.damage.foes);
      $('fxSum').innerHTML = 'Round ' + e.round + ': you dealt <b>' + dealt + '</b>, took <b>' + took + '</b>.';
      if (logRound) logRound.querySelector('.sum').textContent = 'You dealt ' + dealt + ', took ' + took;
      setCard('<span class="who"><span class="lab">Round ' + e.round + ' over</span></span><span class="what">You dealt ' + dealt + ' and took ' + took + '.</span>', '');
    } else if (e.type === 'end') {
      activeKey = null; renderStrip(); refreshAll();
      const won = e.winner === 'party';
      setCard('<span class="who"><span class="big">' + (won ? 'Victory' : e.winner === 'fled' ? 'You got away' : e.winner === 'foes' ? 'Defeated' : 'No winner') + '</span></span>' +
        '<span class="what">' + (won ? 'Every foe is down, after ' + e.rounds + ' round' + (e.rounds === 1 ? '' : 's') + '.' : e.winner === 'fled' ? 'The fight is left behind.' : '') + '</span>', won ? 'win' : 'fall');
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
    decision = true; decisionKey = key; skipping = false; clearTimeout(playTimer); playTimer = null; pendingAbility = null;
    const keys = foeKeys(), foes = standing('foes').filter(f => keys.indexOf(f.key) >= 0);
    if (!target || keys.indexOf(target) < 0) target = foes.length ? foes.slice().sort((a, b) => (a.fraction || 0) - (b.fraction || 0))[0].key : (keys[0] || null);
    activeKey = waitView.actor; renderStrip(); refreshAll(); syncTargets();
    goal('Next', 'Your turn, ' + dn(waitView.actor) + ': choose a target and an action');
    $('cmdHead').textContent = 'Command · ' + dn(waitView.actor);
    drawCommands(); updateControls();
    $('cmdHead').focus({preventScroll: true});
    const r = $('fxCmd').getBoundingClientRect(), phone = window.matchMedia('(max-width: 760px)').matches;
    if (phone) {   // on a phone the command window is well below the strip and the boxes: bring it up for the player's turn
      if (r.top > window.innerHeight * 0.6 || r.top < 0) $('fxCmd').scrollIntoView({block: 'start', behavior: reduced() ? 'instant' : 'smooth'});
    } else if (r.bottom > window.innerHeight || r.top < 0) {   // on a desktop it sits under the fighters and the card: show all of it if it fits (the fighters stay in view above it)
      $('fxCmd').scrollIntoView({block: r.height > window.innerHeight ? 'start' : 'end', behavior: reduced() ? 'instant' : 'smooth'});
    }
  }
  function syncTargets() {
    const keys = decision && waitView && waitView.kind === 'turn' ? foeKeys() : [];
    document.querySelectorAll('#view-combat .unit').forEach(li => {
      const f = F[li.dataset.key]; const can = !!f && f.side === 'foes' && !f.down && keys.indexOf(f.key) >= 0;
      li.classList.toggle('can-target', can); li.classList.toggle('sel', can && li.dataset.key === target);
      if (f) updateBox(f);
    });
  }
  function msgLine() {
    const t = target && F[target];
    const warn = aimedAt(ME).length ? ' ' + esc(listNames(aimedAt(ME).map(f => f.key))) + (aimedAt(ME).length === 1 ? ' is' : ' are') + ' aiming at you.' : '';
    $('combatMsg').innerHTML = pendingAbility ? 'Choose who ' + esc(pendingAbility.label) + ' is used on, or cancel.'
      : 'Your turn, ' + esc(dn(waitView.actor)) + '. Target: <b>' + esc(t ? dn(t.key) : 'none') + '</b>' + (t ? ' (' + esc(t.condition) + ')' : '') + ((waitView.options || {}).retreat ? '' : '. ' + ((waitView.options || {}).retreat_why || 'There is no retreat from this fight').replace(/\.$/, '')) + (warn ? '.' + warn : '');
  }
  // Brace's line: plain, or, when a foe has said it is aiming at this fighter, what that would do and what bracing would leave of it
  function braceNote() {
    const inc = incoming(waitView.actor);
    return inc.length ? 'Halves what lands until your next turn. Coming: ' + inc.join('; ') + '.' : 'Guard until your next turn.';
  }
  function drawCommands() {
    const box = $('combatCommands'), v = waitView, can = v.options || {}, est = v.estimates || {}, keys = foeKeys();
    msgLine();
    const hpText = key => { const f = F[key]; return !f ? '' : f.side === 'foes' ? f.condition : Math.max(0, Math.round(f.hp)) + ' / ' + Math.round(f.max_hp) + ' HP'; };
    if (pendingAbility) {
      box.innerHTML = '<div class="indexed"><button type="button" class="btn quiet sm" data-cancel-ability style="margin:var(--s3) var(--s4)">' + WG.icon('back') + ' Cancel <kbd>Esc</kbd></button>' +
        '<h4 class="cmd-group-t">Use ' + esc(pendingAbility.label) + ' on</h4><ul class="rows">' +
        pendingAbility.targets.map(key => row('bolt', 'Use ' + pendingAbility.label + ' on ' + dn(key), hpText(key), '', 'data-ability-target="' + esc(key) + '"', '', 'at-' + key)).join('') +
        '</ul></div>';
      return;
    }
    const chips = keys.length ? '<fieldset class="fx-target"><legend>Target</legend>' + keys.map(k => { const f = F[k]; return !f ? '' :
      '<label data-pop="unit:' + esc(k) + '"><input type="radio" name="fxTgt" value="' + esc(k) + '"' + (k === target ? ' checked' : '') + '><b>' + esc(dn(k)) + '</b><span>' + esc(f.condition) +
      ((f.status || []).length ? ' · ' + esc(f.status.map(s => stName(s.status)).join(', ')) : '') + '</span></label>'; }).join('') + '</fieldset>' : '';
    const strike = keys.length ? row('sword', 'Strike', estText((est.blow || {})[target]), '', 'data-strike="1" data-pop="blow" data-pop-touch="no"', '', 'strike') : '<li class="row-plain dim">No one to strike.</li>';
    const abilRow = (a, i) => {
      const none = !(a.targets || []).length;
      const why = !a.usable ? (a.reason || 'Cannot use now') : (none ? 'No one in reach' : '');
      const foeSide = (a.targets || []).length && a.targets.every(k => keys.indexOf(k) >= 0);
      const e = a.estimate ? (a.area ? a.estimate[Object.keys(a.estimate)[0]] : a.estimate[target]) : null;
      const small = [a.description || '', e ? estText(e, a.area) : (a.heal != null ? 'Heals about ' + a.heal : '')].filter(Boolean).join(' ');
      return row(a.spell ? 'book' : 'bolt', a.label, small, a.mp + ' MP', 'data-ability="' + i + '" data-pop="abil:' + i + '"' + (why ? '' : ' data-pop-touch="no"') + (foeSide ? ' data-foe-side="1"' : ''), why, 'a-' + i);
    };
    const all = v.abilities || [];   // spells have a column of their own, the Spell book; Abilities lists skills only
    const abil = all.map((a, i) => a.spell ? '' : abilRow(a, i)).join(''), book = all.map((a, i) => a.spell ? abilRow(a, i) : '').join('');
    const scrolls = (v.scrolls || []).map((a, i) => {   // each scroll carried: cast once, at no mana, by anyone; shown with the Items
      const none = !(a.targets || []).length, why = !a.usable ? (a.reason || 'Cannot use now') : (none ? 'No one in reach' : '');
      const e = a.estimate ? (a.area ? a.estimate[Object.keys(a.estimate)[0]] : a.estimate[target]) : null;
      const small = ['Scroll, used up when read.', e ? estText(e, a.area) : (a.heal != null ? 'Heals about ' + a.heal : '')].filter(Boolean).join(' ');
      return row('scroll', 'Scroll of ' + a.label, small, '× ' + a.qty, 'data-scroll="' + i + '" data-pop="scr:' + i + '"' + (why ? '' : ' data-pop-touch="no"'), why, 's-' + i);
    }).join('');
    const left = potionCount();
    const potions = can.potion
      ? (can.potion_targets || []).map(key => row('flask', key === v.actor ? 'Drink a potion' : 'Give ' + dn(key) + ' a potion',
          left != null ? left + ' left' : '', '', 'data-potion="' + esc(key) + '" data-pop="potion" data-pop-touch="no"', '', 'p-' + key)).join('')
      : row('flask', 'Drink a potion', '', '', 'data-none="1" data-pop="potion"', (left === 0 || can.potions === 0) ? 'No potions' : 'No one is hurt', 'p-none');
    // the groups are columns across the window on a desktop (each lists its options downwards) and one stack on a phone
    const col = (title, rows) => '<section class="cmd-col"><h4 class="cmd-group-t">' + title + '</h4><ul class="rows">' + rows + '</ul></section>';
    const hasAbil = !!abil, hasBook = !!book;
    box.innerHTML = '<div class="indexed">' + chips + '<div class="cmd-cols' + (hasAbil ? ' has-abil' : '') + (hasBook ? ' has-book' : '') + '">' +
      col('Attack', strike) + (hasAbil ? col('Abilities', abil) : '') + (hasBook ? col('Spell book', book) : '') + col('Items', potions + scrolls) +
      col('Guard or flee', row('shield', 'Brace', braceNote(), '', 'data-brace="1" data-pop="brace" data-pop-touch="no"', '', 'brace') +
        row(can.retreat ? 'exit' : 'lock', 'Retreat', can.retreat ? fleeText(can) : '', '', 'data-retreat="1" data-pop="retreat"' + (can.retreat ? ' data-pop-touch="no"' : ''), can.retreat ? '' : (can.retreat_why || 'There is no retreat from this fight.'), 'retreat')) +
      '</div></div>';
    WG.fxTip.sync();
  }
  // A new target: the line and the estimates change in place (nothing is redrawn under a finger).
  function retarget(key) {
    target = key; syncTargets(); msgLine();
    const strike = document.querySelector('#fxCmd [data-strike] [data-est]');
    if (strike) strike.textContent = estText(((waitView.estimates || {}).blow || {})[target]);
    document.querySelectorAll('#fxCmd [data-ability]').forEach(b => {
      const a = (waitView.abilities || [])[Number(b.dataset.ability)], s = b.querySelector('[data-est]');
      if (!a || !s || !a.estimate || a.area) return;
      s.textContent = [a.description || '', estText(a.estimate[target])].filter(Boolean).join(' ');
    });
    document.querySelectorAll('#fxCmd [data-scroll]').forEach(b => {
      const a = (waitView.scrolls || [])[Number(b.dataset.scroll)], s = b.querySelector('[data-est]');
      if (!a || !s || !a.estimate || a.area) return;
      s.textContent = ['Scroll, used up when read.', estText(a.estimate[target])].join(' ');
    });
    WG.fxTip.sync();
  }
  document.addEventListener('change', e => { if (e.target.name === 'fxTgt' && decision) retarget(e.target.value); });
  $('battleBoxes').addEventListener('click', e => {
    const b = e.target.closest('.unit-btn'); if (!b || !decision || pendingAbility) return;
    const f = F[b.dataset.key]; if (!f || f.side !== 'foes' || f.down || foeKeys().indexOf(f.key) < 0) return;
    const r = [...document.querySelectorAll('#fxCmd input[name="fxTgt"]')].find(x => x.value === f.key);   // through the radio, so the window updates in place
    if (r && !r.checked) { r.checked = true; r.dispatchEvent(new Event('change', {bubbles: true})); }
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
    pendingAbility = null; drawCommands();
    const first = $('combatCommands').querySelector('button.row-btn:not([aria-disabled="true"])'); if (first) first.focus({preventScroll: true});
  }
  $('combatCommands').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b || b.disabled) return;
    if (b.hasAttribute('data-cancel-ability')) { cancelAbility(); return; }
    if (b.getAttribute('aria-disabled') === 'true') return;
    const d = b.dataset;
    if (d.room != null) sendCombat({kind: 'room', choice: d.room});
    else if (d.abilityTarget != null) sendCombat(pendingAbility.scroll ? {kind: 'scroll', scroll: pendingAbility.id, target: d.abilityTarget} : {kind: 'ability', ability: pendingAbility.id, target: d.abilityTarget});
    else if (d.strike != null) sendCombat({kind: 'blow', target: target});
    else if (d.ability != null) chooseAbility((waitView.abilities || [])[Number(d.ability)]);
    else if (d.scroll != null) chooseAbility((waitView.scrolls || [])[Number(d.scroll)], true);
    else if (d.potion != null) sendCombat({kind: 'potion', target: d.potion});
    else if (d.brace != null) sendCombat({kind: 'brace'});
    else if (d.retreat != null) sendCombat({kind: 'retreat'});
  });
  async function sendCombat(action) {
    if (acting) return;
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
      else { h += '<p>' + Math.round(f.mp) + ' / ' + Math.round(f.mp_max) + ' mana</p>'; const inc = incoming(f.key); if (inc.length) h += '<div class="k">Aimed at</div><p>' + inc.map(esc).join('<br>') + '</p>'; }
      if ((f.status || []).length) h += '<p>' + f.status.map(x => esc(stName(x.status)) + ': ' + x.turns + ' turn' + (x.turns === 1 ? '' : 's') + ' left').join('<br>') + '</p>';
      else h += '<p class="m">No status effects.</p>';
      return h;
    }
    if (!waitView || waitView.kind !== 'turn') return null;
    const est = waitView.estimates || {}, t = target && F[target];
    const against = a => '<div class="k">' + (a ? 'Against every standing foe' : 'Against ' + esc(t ? dn(t.key) : 'your target')) + '</div>';
    const tail = '<p class="m">An estimate. The real hit and damage are rolled when you act.</p>';
    if (kind === 'blow') {
      const e = (est.blow || {})[target];
      return '<div class="h">Strike</div><p class="m">Costs nothing</p><p>A plain blow with what you hold.</p>' + (e ? against(false) + '<p>' + esc(estText(e)) + '</p>' + (e.crit ? '<p class="m">About ' + e.crit + '% of blows that land are critical.</p>' : '') + tail : '');
    }
    if (kind === 'abil') {
      const a = (waitView.abilities || [])[+arg]; if (!a) return null;
      let h = '<div class="h">' + esc(a.label) + '</div><p class="m">' + (a.mp ? a.mp + ' mana' : 'Costs nothing') + '</p>' + (a.description ? '<p>' + esc(a.description) + '</p>' : '');
      if (!a.usable) return h + '<p class="bad">Unavailable: ' + esc(a.reason || 'cannot use it now') + '</p>';
      if (a.estimate) {
        const e = a.area ? a.estimate[Object.keys(a.estimate)[0]] : a.estimate[target];
        if (e) h += against(a.area) + '<p>' + esc(estText(e, a.area)) + '</p>' + (e.crit && e.lo != null ? '<p class="m">About ' + e.crit + '% of blows that land are critical.</p>' : '') + tail;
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
      return '<div class="h">Brace</div><p>Guard until your next turn: a blow or ability that lands on you does half the damage (a shield still soaks first).</p>' +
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
    escape: function () { if (pendingAbility) { cancelAbility(); return true; } return false; },
    onState: function (state) {
      if (!state.character) { if (pollMode !== 'off') { setTimer('off'); if (engaged()) show('idle'); } return; }
      if (pollMode === 'off') { setTimer('ambient'); poll(); }
    },
  };
})();
