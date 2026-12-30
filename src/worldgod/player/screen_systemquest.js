/* The System quest notice. The System gives a quest straight to the character (quests.py, T38): either an offer to Accept or Decline, or (mandatory) a quest it has assigned, which the
   player acknowledges; and when a System quest ends, a window that says so (Quest complete with what it paid and took, or Quest failed with why and the fine), read with Continue. The server
   keeps each until it is answered, so it survives a reload, and the next waits behind it in the order they happened: the page reads `state.system_quest` (the oldest one, with how many wait)
   and lays it out; nothing is decided here. It is a native <dialog> in the style of the Level Up card, and waits its turn the same way: never over a fight, a run's card,
   a fall, a level-up or another card (and a level-up waits for it: the quest's window first, then the level). Accept and Decline are the menu's own instant actions (system_quest_accept,
   system_quest_decline), and Acknowledge and Continue are system_quest_seen, with the quest as their choice. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let shown = null;       // the id on screen (so a second state read does not redraw it under the player's eyes)
  let busy = false;
  let note = '';

  const money = n => WG.trimNumber(n);
  const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;

  function goalsHtml(q) {
    return '<ul class="qb-goals" aria-label="Goals">' + q.goals.map(g => {
      const counted = g.kind !== 'reach';
      return '<li class="' + (g.done ? 'done' : '') + '"><span class="qb-tick" aria-hidden="true">' + (g.done ? '\u2713' : '') + '</span><span>' + esc(g.text) + '</span>' +
        (counted ? '<b class="n">' + esc(Math.min(g.have, g.need)) + ' / ' + esc(g.need) + '</b>' : '<b class="n">' + esc(g.need) + '</b>') + '</li>';
    }).join('') + '</ul>';
  }

  function endedHtml(q) {
    const done = q.kind === 'complete';
    const got = q.reward.words.length ? '<ul class="sq-got" aria-label="Rewards received">' + q.reward.words.map(w => '<li><b>' + esc(w) + '</b></li>').join('') + '</ul>' : '<p class="muted sq-line">No reward.</p>';
    return '<div class="lv-head">' +
      '<p class="lab lv-sys">System</p>' +
      '<h2 id="sysQuestTitle" class="lv-title" tabindex="-1">' + (done ? 'Quest complete' : 'Quest failed') + '</h2>' +
      '<p class="lv-who"><b>' + esc(q.name) + '</b>' + esc(q.waiting > 1 ? ' \u00b7 ' + (q.waiting - 1) + ' more waiting' : '') + '</p>' +
    '</div>' +
    '<h3 class="lab">Goals</h3>' + goalsHtml(q) +
    (done ? '<h3 class="lab">Rewards received</h3>' + got + (q.handed && q.handed.length ? '<p class="muted sq-line">Handed over: ' + esc(q.handed.join(', ')) + '</p>' : '') +
            (q.lines && q.lines.length ? q.lines.map(l => '<p class="sq-said">' + esc(l) + '</p>').join('') : '')
          : '<h3 class="lab">What happened</h3><p><b>' + esc(q.why || 'It ended.') + '.</b></p>' +
            (q.fine_paid ? '<p class="qb-warn sq-line">A fine of ' + esc(money(q.fine_paid)) + ' coin was taken from your purse.</p>' : '<p class="muted sq-line">No fine was taken.</p>')) +
    (note ? '<p class="tw-short" role="alert">' + esc(note) + '</p>' : '');
  }

  function castOutHtml(q) {   // a goddess cast the character out of her trial (quests.notice kind cast_out): what happened and when she will hear the rite again
    return '<div class="lv-head">' +
      '<p class="lab lv-sys">System</p>' +
      '<h2 id="sysQuestTitle" class="lv-title" tabindex="-1">Cast out</h2>' +
      '<p class="lv-who"><b>' + esc(q.name) + '</b>' + esc(q.waiting > 1 ? ' \u00b7 ' + (q.waiting - 1) + ' more waiting' : '') + '</p>' +
    '</div>' +
    '<h3 class="lab">What happened</h3><p><b>' + esc(q.cast_out || 'She has cast you out.') + '</b></p>' +
    (note ? '<p class="tw-short" role="alert">' + esc(note) + '</p>' : '');
  }

  function html(q) {
    if (q.kind === 'complete' || q.kind === 'failed') return endedHtml(q);
    if (q.kind === 'cast_out') return castOutHtml(q);
    const assigned = q.kind === 'assigned';
    const waiting = q.waiting > 1 ? ' \u00b7 ' + (q.waiting - 1) + ' more waiting' : '';
    return '<div class="lv-head">' +
      '<p class="lab lv-sys">System</p>' +
      '<h2 id="sysQuestTitle" class="lv-title" tabindex="-1">' + esc(q.name) + '</h2>' +
      '<p class="lv-who">' + (assigned ? 'The System has given you a quest' : 'The System offers you a quest') + esc(waiting) + '</p>' +
    '</div>' +
    (q.text ? '<p>' + esc(q.text) + '</p>' : '') +
    '<h3 class="lab">Goals</h3>' + goalsHtml(q) +
    '<h3 class="lab">Reward</h3>' + (q.reward.words.length ? '<ul class="sq-got" aria-label="Reward">' + q.reward.words.map(w => '<li><b>' + esc(w) + '</b></li>').join('') + '</ul>' : '<p><b>None</b></p>') +
    (q.limit_text ? '<p class="muted sq-line">' + esc(q.limit_text) + '</p>' : '') +
    (q.condition_text ? '<p class="muted sq-line">' + esc(q.condition_text) + '</p>' : '') +
    (q.penalty_text ? '<p class="qb-warn sq-line">' + esc(q.penalty_text) + '</p>' : '') +
    (assigned ? '<p class="muted sq-line">You cannot decline or give up this quest.</p>' : '') +
    (note ? '<p class="tw-short" role="alert">' + esc(note) + '</p>' : '');
  }

  function footHtml(q) {
    if (q.kind === 'complete' || q.kind === 'failed' || q.kind === 'cast_out') return '<button type="button" class="btn primary" id="sysQuestOk" data-fkey="sq-continue">Continue</button>';
    if (q.kind === 'assigned') return '<button type="button" class="btn primary" id="sysQuestOk" data-fkey="sq-ack">Acknowledge</button>';
    return '<div class="sq-btns"><button type="button" class="btn" id="sysQuestNo" data-fkey="sq-decline">Decline</button>' +
      '<button type="button" class="btn primary" id="sysQuestYes" data-fkey="sq-accept">Accept</button></div>';
  }

  // Whether something else has the player's attention: a fight or a room question (and its recap), a card, a skip under way.
  function blocked() {
    const betweenRooms = WG.combatView && WG.combatView.kind === 'room';
    if ((WG.combatActive || WG.skipBusy) && !betweenRooms) return true;
    if (WG.pendingRunCard || (WG.state && WG.state.fall)) return true;
    return ['runDialog', 'classDialog', 'loadDialog', 'fallDialog', 'levelDialog'].some(id => { const d = $(id); return d && d.open; });
  }

  function draw(q) {
    $('sysQuestBody').innerHTML = html(q);
    $('sysQuestFoot').innerHTML = footHtml(q);
  }

  WG.trySystemQuest = function () {
    const q = WG.state && WG.state.system_quest;
    const dlg = $('sysQuestDialog');
    if (!q || !dlg || dlg.open || busy || blocked() || WG.mode() !== 'play') return;
    shown = q.id; note = '';
    draw(q);
    $('sysQuestBody').scrollTop = 0;
    dlg.showModal();
    const first = $(q.kind === 'offer' ? 'sysQuestYes' : 'sysQuestOk'); if (first) first.focus();
  };

  async function answer(action) {
    const q = WG.state && WG.state.system_quest;
    if (!q || q.id !== shown || busy) return;
    busy = true;
    const r = await WG.interactNow(action, null, {quest: q.id});
    busy = false;
    if (!r.ok) { note = cap((r.error || 'That could not be done').replace(/[.\s]*$/, '')) + '.'; draw(q); return; }
    shown = null;
    $('sysQuestDialog').close();
    await WG.refresh();
    WG.trySystemQuest();   // the next one waiting, if any
  }

  $('sysQuestFoot').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.id === 'sysQuestYes') answer('system_quest_accept');
    else if (b.id === 'sysQuestOk') answer('system_quest_seen');
    else if (b.id === 'sysQuestNo') answer('system_quest_decline');
  });
  // Esc does not answer for the player: the offer waits, and the card is the only way to the answer.
  $('sysQuestDialog').addEventListener('cancel', e => e.preventDefault());
  ['runDialog', 'classDialog', 'loadDialog', 'levelDialog'].forEach(id => { const d = $(id); if (d) d.addEventListener('close', () => setTimeout(WG.trySystemQuest, 0)); });
  setInterval(WG.trySystemQuest, 700);

  WG.screens.systemquest = {onState: function () { WG.trySystemQuest(); }};
})();
