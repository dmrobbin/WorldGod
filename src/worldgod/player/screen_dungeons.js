/* Dungeons: choose a dungeon, who goes with you and the run's choices; and the rooms of your last run.
   Every next step the engine offers is a button here, taken the way the place screen takes one (WG.doStep): an action, a walk, a wait,
   or a party to send for. A refused entry says what is missing and offers each way forward. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const tabs = WG.tabs($('dungeonTabs'));
  const MANY = 10;                       // from this many companions up, a find box appears
  let data = null;                       // the last /api/player/dungeons answer
  const chosenCompanions = new Set();
  // The entry warnings are a confirm step: the first press acknowledges them and moves focus to the button, the second goes in.
  // The acknowledgement is for one dungeon and one set of companions, so changing either asks again.
  let ackKey = null;                     // survives a refresh and a filter
  let chosenDungeon = null;
  let partySig = null;                   // the party the companions were last taken from (see loadDungeons)

  // The chosen dungeon, from the last answer: its party requirement and what stands in the way of going in.
  function chosen() { return data && data.dungeons.find(x => x.id === chosenDungeon) || null; }
  function stepText(step) { return step && step.label ? step.label : ''; }
  function said(text, kind) { $('enterMsg').textContent = text; $('enterMsg').className = 'msg ' + (kind || ''); }
  // A next step as a button, with the engine's own words. The step rides on the button as JSON; an "info" step is only words.
  function stepButton(n, cls, key) {
    if (n.kind === 'info') return '<p class="hint">' + esc(n.label) + '</p>';
    return '<button type="button" class="' + cls + '" data-fkey="' + esc(key) + '" data-step="' + esc(JSON.stringify(n)) + '">' + esc(n.label) + '</button>';
  }
  function companionState(c) {
    if (c.label) return c.label;
    return c.here ? 'here' : c.coming ? 'on the way, about ' + WG.minutesText(c.arrives_in) : 'not here';
  }

  // The DANGER lines for an enterable dungeon: a warning, not a block. One line each.
  function warningLines(x) {
    return x.warnings && x.warnings.length ? '<small class="reason warn">' + x.warnings.map(esc).join('<br>') + '</small>' : '';
  }
  function drawDungeons() {
    const d = data;
    const firstOk = d.dungeons.findIndex(x => x.can_enter);
    // Keep the player's pick (even one not yet enterable: the window says what it needs); otherwise choose one that can be entered.
    if (!d.dungeons.some(x => x.id === chosenDungeon)) chosenDungeon = firstOk >= 0 ? d.dungeons[firstOk].id : (d.dungeons[0] ? d.dungeons[0].id : null);
    if (!d.dungeons.length) {
      // Nothing heard of yet: the step the engine names is the way to hear of one (the board, the inn, or the walk to either).
      $('dungeonList').innerHTML = WG.empty('No dungeon is known to you yet', 'Hear of one from the notice board at the guild hall, or ask about rumours at an inn.') +
        (d.next_step ? '<div class="acts">' + stepButton(d.next_step, 'btn primary', 'discover') + '</div>' : '');
    } else {
      $('dungeonList').innerHTML = d.dungeons.map(x => {
        const blocked = x.can_enter ? warningLines(x) : '<small class="reason">' + esc(x.why_not) + (x.next_step ? ' ' + esc(stepText(x.next_step)) + '.' : '') + '</small>';
        return '<label class="choice"><input type="radio" name="dungeon" data-fkey="d:' + esc(x.id) + '" value="' + esc(x.id) + '"' + (x.id === chosenDungeon ? ' checked' : '') + (x.can_enter ? '' : ' aria-disabled="true"') + '>' +
          '<span class="t"><b>' + esc(WG.pretty(x.theme)) + '</b><small>rank ' + esc(x.rank) + ' · ' + esc(x.feel) + (x.where ? ' · ' + esc(x.where) : '') +
          (x.time ? ' · ' + esc(x.time.label) + ' away' : '') + (x.inside ? ' · about ' + esc(x.inside.label) + ' inside' : '') + (x.taken ? ' · taken by another party' : '') + '</small>' + blocked + '</span></label>';
      }).join('');
    }
    $('dungeonList').classList.toggle('scroll', d.dungeons.length > 0);
  }
  // The party line for the chosen dungeon: the requirement, and the next step when it is not met.
  function drawParty() {
    const c = chosen(), box = $('partyLine');
    const p = c && c.party;
    if (!p) { box.hidden = true; return; }
    box.hidden = false;
    box.className = p.ok ? 'hint' : 'reason';
    box.textContent = p.label + (!p.ok && p.next_step ? ' ' + stepText(p.next_step) + '.' : '');
  }
  // The next steps for the chosen dungeon: the walk to its mouth (or whatever stops it), and what the party still needs.
  function drawSteps() {
    const c = chosen(), box = $('dungeonActs');
    const html = [];
    if (c && !c.can_enter && c.next_step) html.push(stepButton(c.next_step, 'btn', 'dungeon-' + c.id));
    if (c && c.party && !c.party.ok && c.party.next_step) html.push(stepButton(c.party.next_step, 'btn', 'party-' + c.id));
    box.hidden = !html.length;
    WG.keepFocus(box, () => { box.innerHTML = html.join(''); });
  }
  function drawCompanions() {
    const d = data;
    const f = $('companionFilter').value.trim().toLowerCase();
    // here first, then on the way, then the rest; the engine's order within each
    const rank = c => (c.here ? 0 : c.coming ? 1 : 2);
    const ordered = d.companions.slice().sort((a, b) => rank(a) - rank(b));
    const here = d.companions.filter(c => c.here).length, coming = d.companions.filter(c => c.coming).length;
    $('companionFilterWrap').hidden = d.companions.length < MANY;
    $('companionCount').textContent = d.companions.length ? '(' + here + ' here' + (coming ? ', ' + coming + ' on the way' : '') + ')' : '';
    const shown = ordered.filter(c => !f || (c.name + ' ' + c.cls).toLowerCase().indexOf(f) >= 0);
    $('companionList').innerHTML = d.companions.length
      ? (shown.length ? shown.map(c => '<label class="choice"><input type="checkbox" data-fkey="c:' + esc(c.id) + '" value="' + esc(c.id) + '"' + (chosenCompanions.has(c.id) ? ' checked' : '') + (c.away ? ' disabled' : '') + '>' +
        '<span class="t"><b>' + esc(c.name) + '</b><small>' + esc(WG.pretty(c.cls)) + (c.rank ? ' · rank ' + esc(c.rank) : '') + ' · ' + esc(companionState(c)) + '</small>' + WG.growthStrip(c.growth) + WG.fitLine(c) + '</span></label>').join('')
        : '<p class="row-plain muted">No one matches. Clear the search to see everyone.</p>')
      : WG.empty('No one here can go with you', 'People you have met can go with you, and the guild hall keeps a roster of fighters you can choose from.');
    $('companionList').classList.toggle('scroll', d.companions.length > 0);
    const followers = d.followers || [];
    $('followersLine').textContent = followers.length
      ? 'Travelling with you: ' + followers.map(x => x.name + ' (' + x.label + ')').join(', ') + '.' : 'Going alone for now.';
  }
  function drawEnter() {
    const known = data.dungeons.length > 0;
    const c = chosen();
    const open = !!(c && c.can_enter);
    // the party counts the companions the page has chosen too; one who is not standing here is asked for when Enter is pressed
    const p = c && c.party;
    const size = chosenCompanions.size + 1;
    // too few members only warns (x.warnings); too many is a refusal
    const partyOk = !p || p.ok || size <= p.max;
    const ready = open && partyOk;
    const away = Array.from(chosenCompanions).map(id => data.companions.find(x => x.id === id)).filter(x => x && !x.here);
    const warnings = ready && c.warnings ? c.warnings : [];
    const confirm = warnings.length > 0 && ackKey !== warnKey(c);
    const b = $('enterBtn');
    b.setAttribute('aria-disabled', ready ? 'false' : 'true');
    b.setAttribute('aria-describedby', 'enterReason');
    b.textContent = warnings.length && !confirm ? 'Enter anyway' : 'Enter with this party';
    $('enterReason').hidden = false;
    // a warning is always shown in this same place, whoever is away: the companions' line comes after it
    const lines = [];
    let kind = 'reason';
    if (!known) lines.push(data.next_step ? 'You have not heard of a dungeon yet. ' + stepText(data.next_step) + '.' : 'No open dungeon is known here.');
    else if (!c) lines.push('Choose a dungeon.');
    else if (!open) lines.push(c.why_not + (c.next_step ? '. ' + stepText(c.next_step) + '.' : '.'));
    else if (!partyOk) lines.push(p.label + (p.next_step ? '. ' + stepText(p.next_step) + '.' : '.'));
    else {
      kind = 'hint';
      if (warnings.length) { lines.push(...warnings); kind = 'warn'; }
      if (away.length) lines.push(away.map(x => x.name + (x.coming ? ' is on the way, about ' + WG.minutesText(x.arrives_in) : ' is not here')).join('; ') + '. Entering offers to wait for them or to send for them.');
      else if (!warnings.length) lines.push('Party: ' + size + ' in all, you included.' + (p && !p.ok ? ' They go along with you in.' : ''));
    }
    if (confirm) lines.push('Press Enter anyway to go in.');
    $('enterReason').className = kind === 'warn' ? 'reason warn' : kind;
    $('enterReason').textContent = lines.join('\n');
    drawWaitParty();
  }
  function warnKey(c) { return c.id + '|' + Array.from(chosenCompanions).sort().join(','); }
  // Companions on their way: a button to let the time pass until the last of them arrives (stops early if anything needs you).
  function partyWaitStep() {
    if (!data) return null;
    const ids = new Set(Array.from(chosenCompanions).concat((data.followers || []).map(f => f.id)));
    const coming = data.companions.filter(x => ids.has(x.id) && x.coming && x.arrives_in > 0);
    if (!coming.length) return null;
    const beats = Math.max.apply(null, coming.map(x => x.arrives_in));
    const who = coming.length === 1 ? coming[0].name : 'your party';
    return {kind: 'wait', beats: beats, label: 'Wait for ' + who + ' · about ' + WG.minutesText(beats)};
  }
  WG.partyWaitStep = partyWaitStep;
  function drawWaitParty() {
    let box = $('waitParty');
    if (!box) {
      box = document.createElement('div');
      box.id = 'waitParty'; box.className = 'acts';
      $('enterReason').parentElement.insertAdjacentElement('afterend', box);
    }
    const step = partyWaitStep();
    box.hidden = !step;
    box.innerHTML = step ? stepButton(step, 'btn primary', 'wait-party') : '';
  }
  function fillSelect(id, list) {
    const sel = $(id), keep = sel.value, sig = list.join('|');
    if (sel.dataset.sig === sig) return;   // unchanged: leave the control alone, so an open list stays open
    sel.dataset.sig = sig;
    sel.innerHTML = list.map(o => '<option value="' + esc(o) + '">' + esc(o) + '</option>').join('');
    if (list.indexOf(keep) >= 0) sel.value = keep;
  }
  async function loadDungeons() {
    try { data = await WG.get('/api/player/dungeons?player=' + WG.PLAYER); } catch (error) { return; }
    const known = new Set(data.companions.map(c => c.id));
    Array.from(chosenCompanions).forEach(id => { if (!known.has(id)) chosenCompanions.delete(id); });
    // When the party changes (formed here, or sent for elsewhere), the companions chosen are the party: the run takes the party along.
    const sig = (data.followers || []).map(f => f.id).join('|');
    if (sig !== partySig) {
      partySig = sig;
      chosenCompanions.clear();
      (data.followers || []).forEach(f => chosenCompanions.add(f.id));
    }
    WG.keepFocus($('panel-go'), () => { drawDungeons(); drawCompanions(); drawParty(); drawSteps(); });
    fillSelect('chChests', data.choices.chests);
    fillSelect('chCamp', data.choices.camp);
    fillSelect('chLoot', data.choices.loot);
    drawEnter();
    WG.dungeonData = data;
    if (WG.drawMainDungeons) WG.drawMainDungeons();
  }
  // Open this window with a dungeon chosen (the Main screen's Dungeons card).
  WG.chooseDungeon = function (id, opener) {
    if (id) chosenDungeon = id;
    clearRefusal();
    if (data) WG.keepFocus($('panel-go'), () => { drawDungeons(); drawParty(); drawSteps(); });
    drawEnter();
    WG.open('win-dungeons', opener);
  };
  function clearRefusal() { $('enterSteps').innerHTML = ''; $('enterSteps').hidden = true; }

  $('dungeonList').addEventListener('change', e => {
    if (e.target.name !== 'dungeon') return;
    chosenDungeon = e.target.value;
    clearRefusal();
    drawParty(); drawSteps(); drawEnter();
  });
  $('companionList').addEventListener('change', e => {
    if (e.target.type !== 'checkbox') return;
    if (e.target.checked) chosenCompanions.add(e.target.value); else chosenCompanions.delete(e.target.value);
    clearRefusal();
    drawEnter();
  });
  $('companionFilter').addEventListener('input', drawCompanions);

  // Enter: the dungeon, the companions named and the run's choices. A refusal says what is missing and offers each way forward. An entry that
  // goes through lets time pass (adventure mode waits for the player) until the party is in, or until something needs them.
  async function enter(dungeonId, companions) {
    const choices = {chests: $('chChests').value, camp: $('chCamp').value, loot: $('chLoot').value};
    const j = await WG.post('/api/player/enter', {player: WG.PLAYER, dungeon: dungeonId, companions: companions, choices: choices});
    if (!j.ok) {
      const list = [];
      if (j.next_step) list.push(stepButton(j.next_step, 'btn primary', 'refuse-next'));
      if (j.alternative) list.push(stepButton({kind: 'enter', dungeon: dungeonId, companions: j.alternative.companions, label: j.alternative.label}, 'btn', 'refuse-alt'));
      $('enterSteps').innerHTML = list.join('');
      $('enterSteps').hidden = !list.length;
      // the engine's missing labels say who is on the way and how long; its one-line error says only "is not here"
      const why = (j.missing || []).map(m => m.label).filter(Boolean).join('. ');
      return {ok: false, error: why || j.error};
    }
    clearRefusal();
    said('Entering with ' + (companions.length + 1) + ' in the party.', 'good');
    return WG.runTimed(null, null, 'Going in');
  }
  // A party is sent for here (POST /api/player/party); going in is enter. Both are the page's own step (WG.doStep), so the Journal, the place
  // screen and this window take the same steps the same way.
  WG.sendForParty = async function (companions) {
    const j = await WG.post('/api/player/party', {player: WG.PLAYER, companions: companions});
    if (!j.ok) return {ok: false, error: j.error};
    await WG.refresh();
    const lines = (j.events || []).map(ev => ev.text).filter(Boolean);
    return {ok: true, text: lines.join(' ') || 'They will travel with you.'};
  };
  WG.enterDungeon = enter;
  async function takeStep(n) { return WG.doStep(n); }

  $('enterBtn').addEventListener('click', async () => {
    if ($('enterBtn').getAttribute('aria-disabled') === 'true') { said($('enterReason').textContent, 'bad'); return; }
    const dungeon = document.querySelector('input[name=dungeon]:checked');
    if (!dungeon) { said('Choose a dungeon first.', 'bad'); return; }
    const c = chosen();
    if (c && c.warnings && c.warnings.length && ackKey !== warnKey(c)) {
      ackKey = warnKey(c);
      drawEnter();
      $('enterBtn').focus();
      said('Read the warning above, then press Enter anyway to go in.', 'hint');
      return;
    }
    const r = await enter(dungeon.value, Array.from(chosenCompanions));
    if (r.ok) ackKey = null;
    said(r.ok ? (r.text || r.detail || 'The party is in.') : r.error, r.ok ? 'good' : 'bad');
  });
  // Every step button in this window (the discovery, the walks, the waits, the parties to send for, going in without someone).
  $('panel-go').addEventListener('click', async e => {
    const b = e.target.closest('button[data-step]');
    if (!b) return;
    const r = await takeStep(JSON.parse(b.dataset.step));
    said(r.ok ? (r.text || r.detail || 'Done.') : r.error, r.ok ? 'good' : 'bad');
  });
  // Who travels with the character from now on (the road and the walks), chosen in the list above.
  $('setPartyBtn').addEventListener('click', async () => {
    const j = await WG.post('/api/player/party', {player: WG.PLAYER, companions: Array.from(chosenCompanions)});
    const lines = j.ok ? (j.events || []).map(ev => ev.text).filter(Boolean) : [];
    $('partyMsg').textContent = j.ok ? (lines.join(' ') || (chosenCompanions.size ? 'They will travel with you.' : 'You will go on alone.')) : j.error;
    $('partyMsg').className = 'msg ' + (j.ok ? 'good' : 'bad');
    await WG.refresh();
  });

  // ---- The rooms of the last run ----------------------------------------------------------------------------------------
  function roomLine(r) {
    const kind = esc(r.label || r.kind);
    let what = '';
    if (r.outcome) what += ' · ' + esc(r.outcome);
    if (r.fight) what += ' · vs ' + esc(r.fight.foe) + ', ' + esc(r.fight.rounds) + ' rounds';
    if (r.chests) what += ' · chests ' + (r.chests.opened ? 'opened' : 'skipped');
    if (r.camp) what += r.camp.fresh ? ' · everyone fresh' : ' · camp ' + (r.camp.choice === 'use' ? (r.camp.kit_used ? 'kit used' : 'no kit') : 'skipped');
    if (r.damage) what += ' · trap, ' + esc(Math.round(r.damage * 10) / 10) + ' damage';
    if (r.coin) what += ' · ' + esc(WG.coin(r.coin)) + ' coin';
    const retreat = r.line !== false && (r.kind === 'encounter' || r.kind === 'boss') ? (r.can_retreat ? ' (retreat possible here)' : ' (no retreat here)') : '';
    const hp = (r.party_hp || []).map(m => esc(m.name) + ' ' + Math.max(0, Math.round(m.hp))).join(', ');
    return '<li class="row-plain"><span><strong>' + (r.line !== false ? r.index + 1 : r.index) + '. ' + kind + '</strong>' + what + retreat +
      (hp ? '<br><span class="muted">Party: ' + hp + '</span>' : '') + '</span></li>';
  }
  // "While you were away": how long the world went on without the party, and the news it made (instance.news_while_away).
  function awayHtml(a) {
    if (!a) return '';
    return '<h4 class="lab" id="awayHead">While you were away</h4>' +
      '<p class="muted">' + esc(a.label) + ' passed (' + esc(a.from) + ' to ' + esc(a.to) + ').</p>' +
      ((a.news || []).length ? '<ul class="away-news">' + a.news.map(n => '<li>' + esc(n) + '</li>').join('') + '</ul>' : '<p class="muted">Nothing of note happened.</p>');
  }
  // the note beside experience the punch-up rule multiplied ("x1.3 for beating a stronger foe"), empty when it did not apply
  const bonusHtml = s => s.xp_bonus_text ? ' <small class="run-bonus">(' + esc(s.xp_bonus_text) + ')</small>' : '';
  // The result of a run the character led: a dialog with what it paid, who fell or was hurt, and the next rank. No hit points, no power.
  function runCardHtml(s) {
    const r = s.rooms || {}, ch = s.chests || {};
    if (s.trial) {   // a goddess's trial pays nothing: how it went, and the time away
      return '<h3 class="window-head" id="runTitle">' + esc(s.title) + '</h3>' +
        '<p class="muted">' + esc(s.dungeon) + ' · ' + esc(r.cleared || 0) + ' of ' + esc(r.seen || 0) + ' rooms cleared</p>' + awayHtml(s.away);
    }
    if (s.depths) {   // a floor of the Depths: nothing is carried out and no coin is paid; experience and bio-mass are the reward
      const who = list => list && list.length ? esc(list.join(', ')) : 'Nobody';
      return '<h3 class="window-head" id="runTitle">' + esc(s.title || s.dungeon) + '</h3>' +
        '<p class="muted">' + esc(s.dungeon) + ' · ' + esc(r.cleared || 0) + ' of ' + esc(r.seen || 0) + ' rooms cleared</p>' +
        '<dl class="facts"><dt>Experience earned</dt><dd>' + esc(WG.trimNumber(s.xp || 0)) + bonusHtml(s) + '</dd>' +
        '<dt>Bio-mass</dt><dd>' + esc(WG.trimNumber(s.biomass || 0)) + '</dd>' +
        '<dt>Fell</dt><dd>' + who(s.fell) + '</dd>' +
        '<dt>Hurt</dt><dd>' + who(s.hurt) + '</dd></dl>' + awayHtml(s.away);
    }
    if (s.halls) {   // a floor of the Proving Halls, or a fight in them: experience, the little coin it pays, and the boss's prize
      const who = list => list && list.length ? esc(list.join(', ')) : 'Nobody';
      const prize = (s.halls.prize || []).map(p => esc(p.label) + (p.grade ? ' <small class="muted">grade ' + esc(p.grade) + '</small>' : '')).join(', ');
      return '<h3 class="window-head" id="runTitle">' + esc(s.title || s.dungeon) + '</h3>' +
        '<p class="muted">' + esc(WG.pretty(s.dungeon)) + (s.halls.rank ? ' · rank ' + esc(s.halls.rank) : '') + ' · ' + esc(r.cleared || 0) + ' of ' + esc(r.seen || 0) + ' rooms cleared</p>' +
        '<dl class="facts"><dt>Experience earned</dt><dd>' + esc(WG.trimNumber(s.xp || 0)) + bonusHtml(s) + '</dd>' +
        (s.halls.what === 'floor' ? '<dt>Coin</dt><dd>' + esc(WG.coin(s.coin || 0)) + '</dd><dt>Prize</dt><dd>' + (prize || (ch.items || []).length ? (prize || esc(ch.items.join(', '))) : 'None') + '</dd>' : '') +
        (s.halls.share != null && s.halls.share < 0.999 ? '<dt>This floor paid</dt><dd>' + esc(Math.round(s.halls.share * 100)) + ' percent: you have cleared it before this week</dd>' : '') +
        '<dt>Fell</dt><dd>' + who(s.fell) + '</dd>' + (s.died && s.died.length ? '<dt>Did not come back</dt><dd>' + who(s.died) + '</dd>' : '') +
        '<dt>Hurt</dt><dd>' + who(s.hurt) + '</dd></dl>' + (s.halls.complete ? '<p class="hint">You have cleared the Proving Halls.</p>' : '') + awayHtml(s.away);
    }
    const names = list => list && list.length ? esc(list.join(', ')) : 'Nobody';
    const loot = (s.loot || []).length
      ? (s.loot || []).map(l => esc(l.label) + ' x' + esc(WG.trimNumber(l.amount))).join(', ') + (s.kept ? ', carried out' : ', the market takes it')
      : 'None';
    const chests = ch.opened || ch.skipped
      ? 'Opened ' + esc(ch.opened || 0) + (ch.skipped ? ', left ' + esc(ch.skipped) + ' shut' : '') + ((ch.items || []).length ? '. Won ' + esc(ch.items.join(', ')) : '')
      : 'None';
    const rank = s.rank_progress && s.rank_progress.line ? '<p class="hint">' + esc(s.rank_progress.line) + '</p>' : '';
    return '<h3 class="window-head" id="runTitle">' + esc(s.title || s.dungeon) + '</h3>' +
      '<p class="muted">' + esc(s.dungeon) + (s.rank ? ', rank ' + esc(s.rank) : '') + ' · ' + esc(r.cleared || 0) + ' of ' + esc(r.seen || 0) + ' rooms cleared</p>' +
      '<dl class="facts"><dt>Coin</dt><dd>' + esc(WG.coin(s.coin || 0)) + ' coin</dd>' +
      '<dt>Experience earned</dt><dd>' + esc(WG.trimNumber(s.xp || 0)) + bonusHtml(s) + '</dd>' +
      '<dt>Loot</dt><dd>' + loot + '</dd>' +
      '<dt>Chests</dt><dd>' + chests + '</dd>' +
      '<dt>Fell</dt><dd>' + names(s.fell) + '</dd>' +
      (s.died && s.died.length ? '<dt>Did not come back</dt><dd>' + names(s.died) + '</dd>' : '') +
      '<dt>Hurt</dt><dd>' + names(s.hurt) + '</dd></dl>' + rank + awayHtml(s.away);
  }
  WG.showRunCard = function (s) {
    if (!s || !s.dungeon) return;
    if (WG.combatActive) { WG.pendingRunCard = s; return; }   // the fight screen is up (its recap comes first): the card shows when it is closed
    $('runBody').innerHTML = runCardHtml(s);
    if (!$('runDialog').open) $('runDialog').showModal();
    $('runClose').focus();
    runKnown = s.dungeon + '|' + s.beat;
  };
  // A run's card shows once, when the run ends in this game on this page. The first run the page is told of is only noted (a page that opens on an old run, a reload,
  // or a save that was just loaded is not an ending), and a later one that differs is new: it ended while the page was open. A run that ended in a fight is answered by
  // the rooms view, not the skip, so this is how its card is found. (It used to be remembered in localStorage by dungeon and beat, which belongs to the browser and not to
  // the game: a save loaded over a later game showed its old run's card again.)
  let runKnown;   // undefined until the page has been told of its first run; then the last run it knows of
  WG.forgetRuns = function () { runKnown = undefined; };   // the world was replaced (a save loaded): the next run it is told of is the new world's, not news
  function showRunOnce(s) {
    const key = s.dungeon + '|' + s.beat;
    if (runKnown === undefined) { runKnown = key; return; }
    if (key !== runKnown) WG.showRunCard(s);
    runKnown = key;
  }
  $('runClose').addEventListener('click', () => $('runDialog').close());

  async function loadRuns() {
    let j;
    try { j = await WG.get('/api/player/rooms?player=' + WG.PLAYER); } catch (error) { return; }
    if (j.run && j.run.summary) showRunOnce(j.run.summary);
    if (!j.run && runKnown === undefined) runKnown = null;   // told of no run yet: the first one to end is news
    if (!j.run) { $('runRooms').innerHTML = '<p class="muted">You have not been into a dungeon yet.</p>'; return; }
    const run = j.run;
    $('runRooms').innerHTML = '<p><strong>' + esc(WG.pretty(run.theme)) + '</strong>, cycle ' + esc(run.cycle) +
      ' · ' + esc(run.outcome) + ' · party: ' + esc((run.members || []).join(', ')) + '</p>' +
      '<ol class="rows" style="margin-top:var(--s2);border:1px solid var(--line)">' + (run.rooms || []).map(roomLine).join('') + '</ol>';
  }

  WG.screens.dungeons = {
    onState: async function (state) {
      if (!state.character) return;
      await Promise.all([loadDungeons(), loadRuns()]);
    },
  };
})();
