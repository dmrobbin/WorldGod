/* Dungeons: choose a dungeon, who goes with you and the run's choices; and the rooms of your last run. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const tabs = WG.tabs($('dungeonTabs'));
  const MANY = 10;                       // from this many companions up, a find box appears
  let data = null;                       // the last /api/player/dungeons answer
  const chosenCompanions = new Set();    // survives a refresh and a filter
  let chosenDungeon = null;

  function partyNote() {
    const p = data && data.party;
    const n = chosenCompanions.size + 1;
    return (p ? 'A party needs ' + p.min + ' to ' + p.max + ' members, you included. ' : '') + n + ' chosen.';
  }
  function drawDungeons() {
    const d = data;
    const firstOk = d.dungeons.findIndex(x => x.can_enter);
    if (!d.dungeons.some(x => x.id === chosenDungeon && x.can_enter)) chosenDungeon = firstOk >= 0 ? d.dungeons[firstOk].id : null;
    $('dungeonList').innerHTML = d.dungeons.length ? d.dungeons.map(x =>
      '<label class="choice"><input type="radio" name="dungeon" data-fkey="d:' + esc(x.id) + '" value="' + esc(x.id) + '"' + (x.id === chosenDungeon ? ' checked' : '') + (x.can_enter ? '' : ' disabled') + '>' +
      '<span class="t"><b>' + esc(WG.pretty(x.theme)) + ' · strength ' + x.strength + '</b><small>rank ' + esc(x.rank) + '</small>' +
      (x.can_enter ? '' : '<small class="reason">' + esc(x.why_not) + '</small>') + '</span></label>').join('')
      : WG.empty('No open dungeon is known here', 'Dungeons appear over time. Advance some beats, then check again.');
    $('dungeonList').classList.toggle('scroll', d.dungeons.length > 0);
  }
  function drawCompanions() {
    const d = data;
    const f = $('companionFilter').value.trim().toLowerCase();
    $('companionFilterWrap').hidden = d.companions.length < MANY;
    $('companionCount').textContent = d.companions.length ? '(' + d.companions.length + ' here)' : '';
    const shown = d.companions.filter(c => !f || (c.name + ' ' + c.cls).toLowerCase().indexOf(f) >= 0);
    $('companionList').innerHTML = d.companions.length
      ? (shown.length ? shown.map(c => '<label class="choice"><input type="checkbox" data-fkey="c:' + esc(c.id) + '" value="' + esc(c.id) + '"' + (chosenCompanions.has(c.id) ? ' checked' : '') + '>' +
        '<span class="t"><b>' + esc(c.name) + '</b><small>' + esc(c.cls) + '</small></span></label>').join('')
        : '<p class="row-plain muted">No one matches. Clear the search to see everyone.</p>')
      : WG.empty('No one here can go with you', 'Companions are combat-caste people in the same region as you.');
    $('companionList').classList.toggle('scroll', d.companions.length > 0);
  }
  function drawEnter() {
    const known = data.dungeons.length > 0;
    const open = data.dungeons.some(x => x.can_enter);
    const b = $('enterBtn');
    b.setAttribute('aria-disabled', open ? 'false' : 'true');
    b.setAttribute('aria-describedby', 'enterReason');
    $('enterReason').hidden = false;
    $('enterReason').className = open ? 'hint' : 'reason';
    $('enterReason').textContent = !known ? 'No open dungeon is known here.'
      : !open ? 'None of these is open to your rank yet.' : partyNote();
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
    WG.keepFocus($('panel-go'), () => { drawDungeons(); drawCompanions(); });
    fillSelect('chChests', data.choices.chests);
    fillSelect('chCamp', data.choices.camp);
    fillSelect('chLoot', data.choices.loot);
    drawEnter();
  }
  $('dungeonList').addEventListener('change', e => { if (e.target.name === 'dungeon') chosenDungeon = e.target.value; });
  $('companionList').addEventListener('change', e => {
    if (e.target.type !== 'checkbox') return;
    if (e.target.checked) chosenCompanions.add(e.target.value); else chosenCompanions.delete(e.target.value);
    drawEnter();
  });
  $('companionFilter').addEventListener('input', drawCompanions);

  $('enterBtn').addEventListener('click', async () => {
    if ($('enterBtn').getAttribute('aria-disabled') === 'true') return;
    const dungeon = document.querySelector('input[name=dungeon]:checked');
    if (!dungeon) { $('enterMsg').textContent = 'Choose a dungeon first.'; $('enterMsg').className = 'msg bad'; return; }
    const companions = Array.from(chosenCompanions);
    const choices = {chests: $('chChests').value, camp: $('chCamp').value, loot: $('chLoot').value};
    const j = await WG.post('/api/player/enter', {player: WG.PLAYER, dungeon: dungeon.value, companions: companions, choices: choices});
    $('enterMsg').textContent = j.ok ? 'Entering with ' + (companions.length + 1) + ' in the party. The next beat takes you in.' : j.error;
    $('enterMsg').className = 'msg ' + (j.ok ? 'good' : 'bad');
  });

  // ---- The rooms of the last run ----------------------------------------------------------------------------------
  function roomLine(r) {
    const kind = esc(r.label || r.kind);
    let what = '';
    if (r.outcome) what += ' · ' + esc(r.outcome);
    if (r.fight) what += ' · vs ' + esc(r.fight.foe) + ', ' + esc(r.fight.rounds) + ' rounds';
    if (r.chests) what += ' · chests ' + (r.chests.opened ? 'opened' : 'skipped');
    if (r.camp) what += ' · camp ' + (r.camp.choice === 'use' ? (r.camp.kit_used ? 'kit used' : 'no kit') : 'skipped');
    if (r.damage) what += ' · trap, ' + esc(r.damage) + ' damage';
    if (r.coin) what += ' · ' + esc(r.coin) + ' coin';
    const retreat = r.kind === 'encounter' || r.kind === 'boss' ? (r.can_retreat ? ' (retreat possible here)' : ' (no retreat here)') : '';
    const hp = (r.party_hp || []).map(m => esc(m.name) + ' ' + Math.max(0, Math.round(m.hp))).join(', ');
    return '<li class="row-plain"><span><strong>' + (r.index + 1) + '. ' + kind + '</strong>' + what + retreat +
      (hp ? '<br><span class="muted">Party: ' + hp + '</span>' : '') + '</span></li>';
  }
  async function loadRuns() {
    let j;
    try { j = await WG.get('/api/player/rooms?player=' + WG.PLAYER); } catch (error) { return; }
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
