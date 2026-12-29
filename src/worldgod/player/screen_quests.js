/* Quest board: the jobs the adventurers' guild posts for the character's rank (Posted), and the ones they have taken (Active), with the last few that ended. Everything comes from
   /api/player/quests (session.quests_view, quests.py); the page chooses and sends. Take, Give up and Turn in are the menu's own instant actions (quest_accept, quest_abandon, quest_turn_in)
   with the quest as their choice, so the engine's rules decide and a refusal is said here with its reason and changes nothing. Giving up asks once, and says what it costs. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  let data = null, failure = null, tab = 'posted', sel = null, seq = 0, busy = false, confirming = null;
  let note = {text: '', kind: ''};

  const money = n => WG.trimNumber(n);
  const cap = s => s ? s.charAt(0).toUpperCase() + s.slice(1) : s;
  const all = () => data ? data.posted.concat(data.active, data.closed) : [];
  const quest = id => all().find(q => q.id === id);
  const list = () => !data ? [] : tab === 'posted' ? data.posted : data.active.concat(data.closed);

  function rewardLine(q) {
    return q.reward.words.length ? q.reward.words.join(' \u00b7 ') : 'No reward';
  }
  function terms(q) {
    const bits = [];
    if (q.limit) bits.push(q.limit + ' to do it');
    if (q.deposit) bits.push('deposit ' + money(q.deposit) + ' coin');
    if (q.fine) bits.push('fine ' + money(q.fine) + ' coin');
    if (q.condition_text) bits.push('lost if your party is wiped out');
    return bits;
  }
  function progress(q) {
    const got = q.goals.reduce((a, g) => a + Math.min(g.have, g.need), 0), need = q.goals.reduce((a, g) => a + g.need, 0);
    return {got: got, need: need};
  }
  const stateWord = q => ({done: 'Done', failed: 'Failed', abandoned: 'Given up'}[q.status] || '');

  function rowHtml(q) {
    const on = sel === q.id, ended = !!stateWord(q), p = progress(q);
    const right = ended ? '<b class="qb-' + q.status + '">' + esc(stateWord(q)) + '</b>' : tab === 'active'
      ? '<b>' + (q.ready ? 'Ready' : p.got + ' of ' + p.need) + '</b><small class="muted">' + (q.time_left ? esc(q.time_left.label) + ' left' : 'no time limit') + '</small>'
      : '<b>' + esc(q.reward.coin ? money(q.reward.coin) + ' coin' : 'No coin') + '</b><small class="muted">' + esc(q.reward.xp ? q.reward.xp + ' xp' : '') + '</small>';
    const sub = q.goals.map(g => g.text).join(' \u00b7 ');
    const extra = !ended && tab === 'posted' ? terms(q) : [];
    return '<li class="cw-row qb-row' + (on ? ' on' : '') + (ended ? ' off' : '') + '"><button type="button" class="cw-name" data-quest="' + esc(q.id) + '" data-fkey="qb-' + esc(q.id) + '" aria-pressed="' + (on ? 'true' : 'false') + '" aria-describedby="qbDetail">' +
      '<b>' + esc(q.name) + '</b><small>' + esc(sub) + '</small>' + (extra.length ? '<small class="muted">' + esc(extra.join(' \u00b7 ')) + '</small>' : '') +
      '</button><span class="cw-right">' + right + '</span></li>';
  }
  function listHtml() {
    const rows = list();
    if (!rows.length) {
      return tab === 'posted'
        ? WG.empty('Nothing posted for your rank', 'The board changes in ' + esc(data.refreshes_in) + '. A notice is left off when the guild or the realm could not pay it.')
        : WG.empty('No quests taken', 'Take one from the Posted tab.');
    }
    if (tab === 'active' && data.active.length && data.closed.length) {
      const a = data.active.map(rowHtml).join(''), c = data.closed.map(rowHtml).join('');
      return '<ul class="cw-list" role="list">' + a + '</ul><p class="lab qb-ended-h">Recently ended</p><ul class="cw-list" role="list">' + c + '</ul>';
    }
    return '<ul class="cw-list" role="list">' + rows.map(rowHtml).join('') + '</ul>';
  }
  function goalsHtml(q) {
    return '<ul class="qb-goals" aria-label="Goals">' + q.goals.map(g => {
      const counted = q.status === 'active' || q.status === 'done' || q.status === 'failed' || q.status === 'abandoned';
      return '<li class="' + (g.done ? 'done' : '') + '"><span class="qb-tick" aria-hidden="true">' + (g.done ? '\u2713' : '') + '</span><span>' + esc(g.text) + '</span>' +
        (counted ? '<b class="n">' + esc(Math.min(g.have, g.need)) + ' / ' + esc(g.need) + '</b>' : '<b class="n">' + esc(g.need) + '</b>') + '</li>';
    }).join('') + '</ul>';
  }
  function termsHtml(q) {
    const rows = [];
    rows.push('<dt>Reward</dt><dd><b>' + esc(rewardLine(q)) + '</b><small class="muted"> from ' + esc(q.reward.payer) + '</small></dd>');
    rows.push('<dt>Time</dt><dd>' + (q.status === 'active' && q.time_left ? '<b>' + esc(q.time_left.label) + '</b> left of ' + esc(q.limit) : q.limit ? esc(q.limit) + ' from the moment you take it' : 'No time limit') + '</dd>');
    if (q.deposit) rows.push('<dt>Deposit</dt><dd>' + esc(money(q.deposit)) + ' coin' + (q.status === 'active' ? ' held by the guild' : ', put down when you take it') + '</dd>');
    if (q.fine) rows.push('<dt>Fine</dt><dd>' + esc(money(q.fine)) + ' coin if it fails or you give up</dd>');
    if (q.condition_text) rows.push('<dt>Fails if</dt><dd>' + esc(q.condition_text.replace(/^Fails if /, '').replace(/\.$/, '')) + '</dd>');
    return '<dl class="cw-terms qb-terms">' + rows.join('') + '</dl>';
  }
  function actionsHtml(q) {
    if (q.status === 'offered') {
      const ok = q.accept.ok && !busy;
      return (q.accept.ok ? '' : '<p class="tw-short" role="alert">' + esc(cap(q.accept.reason)) + '.</p>') +
        '<div class="tw-acts cw-confirm"><button type="button" class="btn primary" id="qbAccept" data-fkey="qb-accept"' + (ok ? '' : ' disabled') + '>Take this quest' + (q.deposit ? ' \u00b7 ' + esc(money(q.deposit)) + ' coin deposit' : '') + '</button></div>';
    }
    if (q.status !== 'active') return q.note ? '<p class="muted">' + esc(cap(q.note)) + '.</p>' : '';
    const blocked = !!q.turn_in;   // why it cannot be handed in yet, when it cannot
    const lose = [];
    if (q.deposit) lose.push('your deposit of ' + money(q.deposit) + ' coin');
    if (q.fine) lose.push('a fine of ' + money(q.fine) + ' coin');
    const warning = lose.length ? 'Giving up loses ' + lose.join(' and pay ') + '.' : 'Giving up costs nothing but the job: the reward goes back to the guild.';
    const give = confirming === q.id
      ? '<div class="qb-confirm" role="alertdialog" aria-label="Give up ' + esc(q.name) + '"><p class="tw-short"><b>Give up ' + esc(q.name) + '?</b> ' + esc(warning) + '</p><div class="qb-btns"><button type="button" class="btn danger" id="qbGiveUpYes" data-fkey="qb-giveup-yes">' + (lose.length ? 'Give up and lose it' : 'Give up') + '</button><button type="button" class="btn" id="qbGiveUpNo" data-fkey="qb-giveup-no">Keep the quest</button></div></div>'
      : '<button type="button" class="btn sm" id="qbGiveUp" data-fkey="qb-giveup"' + (busy ? ' disabled' : '') + '>Give up</button>' + (lose.length ? '<small class="muted qb-warn">' + esc(warning) + '</small>' : '');
    return (blocked ? '<p class="muted">' + esc(cap(q.turn_in)) + '.</p>' : '') +
      '<div class="tw-acts cw-confirm"><button type="button" class="btn primary" id="qbTurnIn" data-fkey="qb-turnin"' + (blocked || busy ? ' disabled' : '') + '>Turn in \u00b7 ' + esc(rewardLine(q)) + '</button></div>' +
      '<div class="qb-give">' + give + '</div>';
  }
  function detailHtml() {
    const q = sel ? quest(sel) : null;
    if (!q) return '<h3 class="cmd-group-t">Details</h3><div class="tw-detail-in"><p class="hint">' + (tab === 'posted' ? 'Choose a quest to see what it asks and pays.' : 'Choose a quest to see how far along it is.') + '</p></div>';
    return '<h3 class="cmd-group-t">' + esc(q.name) + '</h3><div class="tw-detail-in"><p class="muted">' + esc(q.text) + '</p>' + goalsHtml(q) + termsHtml(q) + (q.penalty_text && q.status !== 'done' ? '<p class="muted qb-pen">' + esc(q.penalty_text) + '</p>' : '') + actionsHtml(q) + '</div>';
  }
  function tabsHtml() {
    const one = (k, title, n) => '<button type="button" role="tab" id="qbTab-' + k + '" class="tw-tab" data-tab="' + k + '" data-fkey="qtab-' + k + '" aria-selected="' + (tab === k ? 'true' : 'false') + '" aria-controls="qbPane" tabindex="' + (tab === k ? '0' : '-1') + '">' +
      esc(title) + (n ? ' <span class="in-basket">' + n + '</span>' : '') + '</button>';
    return '<div class="tw-tabs" role="tablist" aria-label="Posted or active quests">' + one('posted', 'Posted', data.posted.length) + one('active', 'Active', data.active.length) + '</div>';
  }
  function draw() {
    const box = $('quests');
    if (failure) { box.innerHTML = '<div class="window-body">' + WG.empty('The board could not be read', failure) + '<p><button type="button" class="btn sm" data-retry>Try again</button></p></div>'; return; }
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    if (data.refusal) { box.innerHTML = '<div class="window-body">' + WG.empty('No quests to read', cap(data.refusal) + '.') + '</div>'; return; }
    box.innerHTML = '<div class="tw-top"><p class="tw-purse"><span class="who"><b>' + esc(data.guild) + '</b> \u00b7 notices change in ' + esc(data.refreshes_in) + '</span><span>You carry <b>' + esc(money(data.coin)) + ' coin</b></span></p>' +
      (note.text ? '<p class="tw-note ' + note.kind + '" role="' + (note.kind === 'bad' ? 'alert' : 'status') + '">' + esc(note.text) + '</p>' : '') + tabsHtml() + '</div>' +
      '<div class="tw-body"><div class="tw-main" role="tabpanel" id="qbPane" aria-labelledby="qbTab-' + tab + '"><p class="muted tw-hint">' +
      (tab === 'posted' ? 'Take up to ' + esc(data.max_active) + ' quests at a time. The reward is set aside by the guild when you take one.' : 'Turn a finished quest in here, at the board. A delivery is taken from your pack then.') + '</p>' + listHtml() +
      '</div><aside class="tw-side"><section class="tw-detail" id="qbDetail" aria-live="polite">' + detailHtml() + '</section></aside></div>';
  }
  function redraw() {
    const scroller = $('quests').closest('.panel-body'), top = scroller ? scroller.scrollTop : 0;
    WG.keepFocus($('quests'), draw);
    if (scroller && top) scroller.scrollTop = top;
  }

  async function load() {
    const mine = ++seq;
    let j;
    try { j = await WG.get('/api/player/quests?player=' + WG.PLAYER); } catch (error) { j = {ok: false, error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (!j.ok) { failure = j.error || 'It could not be read.'; data = null; } else { failure = null; data = j; }
    if (data && sel && !quest(sel)) sel = null;
    if (data && !sel && list().length) sel = list()[0].id;
    redraw();
  }

  async function send(action, id, ok) {
    if (busy) return false;
    busy = true; confirming = null; redraw();
    const r = await WG.interactNow(action, null, {quest: id});
    busy = false;
    if (r.ok) { note = {text: ok(r), kind: 'good'}; }
    else note = {text: cap((r.error || 'That could not be done').replace(/[.\s]*$/, '')) + '. Nothing changed.', kind: 'bad'};
    await load();
    const next = document.querySelector('#quests .cw-name'); if (next) next.focus({preventScroll: true});
    return r.ok;
  }

  const box = $('quests');
  box.addEventListener('click', e => {
    const t = e.target.closest('button');
    if (!t) return;
    if (t.dataset.retry !== undefined) { failure = null; data = null; draw(); load(); return; }
    if (t.dataset.tab) { tab = t.dataset.tab; sel = null; confirming = null; note = {text: '', kind: ''}; if (data && list().length) sel = list()[0].id; redraw(); return; }
    if (t.dataset.quest) { sel = t.dataset.quest; confirming = null; redraw(); return; }
    const q = sel ? quest(sel) : null;
    if (t.id === 'qbAccept' && q) send('quest_accept', q.id, r => cap(r.text)).then(ok => { if (ok) { tab = 'active'; sel = q.id; redraw(); } });
    else if (t.id === 'qbTurnIn' && q) send('quest_turn_in', q.id, r => cap(r.text));
    else if (t.id === 'qbGiveUp' && q) { confirming = q.id; redraw(); const y = $('qbGiveUpNo'); if (y) y.focus(); }
    else if (t.id === 'qbGiveUpNo') { confirming = null; redraw(); }
    else if (t.id === 'qbGiveUpYes' && q) send('quest_abandon', q.id, r => cap(r.text));
  });
  box.addEventListener('keydown', e => {
    if (e.key === 'Escape' && confirming) { confirming = null; e.stopPropagation(); redraw(); return; }
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(e.key)) return;
    const names = Array.from(box.querySelectorAll('button[data-quest]')), at = names.indexOf(document.activeElement);
    if (at < 0) return;
    e.preventDefault();
    const next = e.key === 'ArrowDown' ? Math.min(names.length - 1, at + 1) : e.key === 'ArrowUp' ? Math.max(0, at - 1) : e.key === 'Home' ? 0 : names.length - 1;
    names[next].focus(); names[next].scrollIntoView({block: 'nearest'});
  });

  WG.openQuests = function (entry, opener) { WG.open('win-quests', opener); };
  WG.windowHooks['win-quests'] = {open: function () {
    data = null; failure = null; sel = null; confirming = null; busy = false; note = {text: '', kind: ''};
    draw();
    return load();
  }};
  WG.screens.quests = {onState: function () { if (WG.top() && WG.top().id === 'win-quests' && !busy) return load(); }};
})();
