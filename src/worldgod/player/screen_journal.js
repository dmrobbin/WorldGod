/* Journal: what to do next (Now) and what has been heard (Heard). Both come from /api/player/journal, which also carries the crafted pieces
   the Pack's Orders window shows. Every step is a button that is taken the way any next step is (WG.doStep); a note (info) is only text.
   The journal is read once per refresh and shared: WG.journal, with WG.journalSubs redrawing each window that shows it. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  let seq = 0;               // a slow answer for an old read is dropped
  WG.journal = null;         // the last good answer, or null
  WG.journalError = null;    // the last failure's text, or null
  WG.journalSubs = [];       // redraw functions for the windows that show the journal

  function errorHtml() {
    return WG.empty('The journal could not be read', WG.journalError || 'Try again in a moment.') +
      '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
  }

  function goalRow(g, i) {
    const s = g.step;
    const note = !s ? '' : s.kind === 'info' ? '<small class="muted">' + esc(s.label) + '</small>' : '<small>' + esc(s.label) + '</small>';
    return '<li class="row-plain stack"><span class="t"><span class="row-head">' + (i === 0 ? WG.tag('Next', 'goal') : '') +
      (g.tag ? WG.tag(g.tag, 'sys') + ' ' : '') + '<b>' + esc(g.text) + '</b></span>' + note + '</span>' +
      '<div class="row-line">' + WG.stepButton(s, 'g-' + g.id + '-' + i) + '</div></li>';
  }
  function heardRow(h, i) {
    if (h.kind === 'news') return '<li class="row-plain stack"><span class="t"><small class="lab">News</small><span>' + esc(h.text) + '</span></span></li>';
    const s = h.step;
    const info = s && s.kind === 'info' ? '<small class="muted">' + esc(s.label) + '</small>' : '';
    return '<li class="row-plain stack"><span class="t"><b>' + esc(h.text) + '</b>' +
      '<small>' + (h.rank ? 'Rank ' + esc(h.rank) + (h.can_enter ? ' · can enter now' : '') : (h.can_enter ? 'Can enter now' : '')) + '</small>' + info + '</span>' +
      '<div class="row-line">' + WG.stepButton(s, 'h-' + h.id + '-' + i) + '</div></li>';
  }

  function drawNow() {
    const box = $('journalNow');
    WG.keepFocus(box, () => {
      if (WG.journalError) { box.innerHTML = errorHtml(); return; }
      const j = WG.journal;
      if (!j) { box.innerHTML = '<p class="hint">Loading...</p>'; return; }
      box.innerHTML = j.goals && j.goals.length
        ? '<ul class="rows">' + j.goals.map(goalRow).join('') + '</ul>'
        : WG.empty('Busy for now', 'What you are doing is on the goal bar. Your next goal comes back when you are free.');
      if (j.fallen) box.insertAdjacentHTML('afterbegin', WG.fallenCard(j.fallen));
    });
  }
  function drawHeard() {
    const box = $('journalHeard');
    WG.keepFocus(box, () => {
      if (WG.journalError) { box.innerHTML = errorHtml(); return; }
      const j = WG.journal;
      if (!j) { box.innerHTML = '<p class="hint">Loading...</p>'; return; }
      box.innerHTML = j.heard && j.heard.length
        ? '<ul class="rows scroll">' + j.heard.map(heardRow).join('') + '</ul>'
        : WG.empty('Nothing heard yet', (j.empty && j.empty.heard) || 'Read the notice board at the guild hall, or listen at an inn.');
    });
  }
  // The Quests tab: the jobs taken from the guild board with their progress, and the last few that ended (quests.journal_rows). Taking and turning in are done at the guild hall's Quest board.
  let giving = null;   // the System quest whose Give up is waiting on its confirmation
  function giveUp(q) {
    if (q.source !== 'system' || q.status !== 'active' || q.mandatory) return '';
    if (giving !== q.id) return '<div class="row-line"><button type="button" class="btn sm" data-sq-giveup="' + esc(q.id) + '" data-fkey="sq-giveup-' + esc(q.id) + '">Give up</button></div>';
    return '<div class="qb-confirm" role="alertdialog" aria-label="Give up ' + esc(q.name) + '"><p class="tw-short"><b>Give up ' + esc(q.name) + '?</b> ' + esc(q.penalty_text || 'It costs nothing.') + '</p>' +
      '<div class="qb-btns"><button type="button" class="btn danger" data-sq-yes="' + esc(q.id) + '" data-fkey="sq-giveup-yes">Give up</button><button type="button" class="btn" data-sq-no data-fkey="sq-giveup-no">Keep the quest</button></div></div>';
  }
  function questRow(q) {
    const ended = q.status !== 'active';
    const word = {done: 'Done', failed: 'Failed', abandoned: 'Given up'}[q.status] || '';
    const goals = q.goals.map(g => '<li class="' + (g.done ? 'done' : '') + '"><span class="qb-tick" aria-hidden="true">' + (g.done ? '\u2713' : '') + '</span><span>' + esc(g.text) + '</span><b class="n">' + esc(Math.min(g.have, g.need)) + ' / ' + esc(g.need) + '</b></li>').join('');
    const left = !ended && q.time_left ? esc(q.time_left.label) + ' left' : !ended ? 'No time limit' : esc(q.note ? q.note.charAt(0).toUpperCase() + q.note.slice(1) : '');
    return '<li class="row-plain stack"><span class="t"><span class="row-head">' + (q.source === 'system' ? WG.tag('System', 'sys') + ' ' : '') + '<b>' + esc(q.name) + '</b> ' + (ended ? WG.tag(word, q.status === 'done' ? 'done' : q.status === 'failed' ? 'foe' : 'dim') + (q.source === 'system' && !q.seen ? ' ' + WG.tag('Not read yet', 'sys') : '') : q.ready ? WG.tag('Ready to turn in', 'goal') : '') + '</span>' +
      (q.source === 'system' && !ended && q.text ? '<small class="muted jq-text">' + esc(q.text) + '</small>' : '') +
      '<ul class="qb-goals">' + goals + '</ul><small class="muted">' + esc(q.reward.words.join(' \u00b7 ')) + (left ? ' \u00b7 ' + left : '') + (q.source === 'system' && !ended && q.condition_text ? ' \u00b7 ' + esc(q.condition_text.replace(/\.$/, '')) : '') + (q.deposit && !ended ? ' \u00b7 deposit ' + esc(WG.trimNumber(q.deposit)) + ' coin' : '') + (q.fine && !ended ? ' \u00b7 fine ' + esc(WG.trimNumber(q.fine)) + ' coin' : '') + '</small>' + giveUp(q) + '</span></li>';
  }
  function drawQuests() {
    const box = $('journalQuests');
    WG.keepFocus(box, () => {
      if (WG.journalError) { box.innerHTML = errorHtml(); return; }
      const j = WG.journal;
      if (!j) { box.innerHTML = '<p class="hint">Loading...</p>'; return; }
      const sys = (j.quests || []).filter(q => q.source === 'system'), guild = (j.quests || []).filter(q => q.source !== 'system');
      const group = (title, rows) => rows.length ? '<h3 class="lab jq-group">' + title + '</h3><ul class="rows">' + rows.map(questRow).join('') + '</ul>' : '';
      box.innerHTML = j.quests && j.quests.length
        ? '<div class="scroll jq-scroll">' + (sys.length ? group('System quests', sys) + group('Guild quests', guild) : '<ul class="rows">' + guild.map(questRow).join('') + '</ul>') + '</div>'
        : WG.empty('No quests yet', 'Read the quest board at the adventurers\' guild hall.');
    });
  }
  WG.journalSubs.push(drawNow, drawHeard, drawQuests);

  // One read for the whole page. A failed read is tried again once (WG.getRetry), then shown with a Try again button.
  WG.loadJournal = async function () {
    const n = ++seq;
    const j = await WG.getRetry('/api/player/journal?player=' + WG.PLAYER);
    if (n !== seq) return;
    if (j && j.ok) { WG.journal = j; WG.journalError = null; }
    else { WG.journalError = (j && j.error) || 'The game did not answer.'; }
    WG.journalSubs.forEach(fn => fn());
    if (WG.renderMenubar) WG.renderMenubar();   // the Orders badge on Pack depends on this read
  };

  // Next steps are taken from here, on either window.
  function takeStep(e) {
    const retry = e.target.closest('button[data-retry]');
    if (retry) { WG.loadJournal(); return; }
    const b = e.target.closest('button[data-step]');
    if (!b || b.getAttribute('aria-busy') === 'true') return;
    b.setAttribute('aria-busy', 'true');
    WG.doStep(JSON.parse(b.dataset.step)).finally(() => b.removeAttribute('aria-busy'));
  }
  $('journalNow').addEventListener('click', takeStep);
  $('journalHeard').addEventListener('click', takeStep);
  $('journalQuests').addEventListener('click', e => {
    const b = e.target.closest('button');
    if (b && b.dataset.sqGiveup) { giving = b.dataset.sqGiveup; drawQuests(); return; }
    if (b && b.dataset.sqNo !== undefined) { giving = null; drawQuests(); return; }
    if (b && b.dataset.sqYes) {
      const id = b.dataset.sqYes; giving = null; b.disabled = true;
      WG.interactNow('system_quest_abandon', null, {quest: id}).then(r => { if (!r.ok) WG.toast('Could not give it up', r.error || ''); return WG.refresh(); }).then(() => WG.loadJournal());
      return;
    }
    takeStep(e);
  });

  WG.windowHooks['win-journal-now'] = {open: function () { WG.loadJournal(); }};
  WG.windowHooks['win-journal-heard'] = {open: function () { WG.loadJournal(); }};
  WG.windowHooks['win-journal-quests'] = {open: function () { WG.loadJournal(); }};
  // Refreshed with the rest of the page: a goal done or a rumour heard shows at once while a Journal window is open.
  WG.screens.journal = {onState: async function () {
    if (!WG.state || WG.mode() !== 'play') { WG.journal = null; WG.journalError = null; WG.journalSubs.forEach(fn => fn()); return; }
    await WG.loadJournal();
  }};
})();
