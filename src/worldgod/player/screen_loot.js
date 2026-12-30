/* The loot pop-up: what a chest holds, shared by the whole party (loot.py). The run waits for the player: first a claim on an item (Need, Greed or Pass),
   then, for every chest, what came of it: each member's choice and roll and who won, or how a gold chest was split. screen_combat.js shows it when the
   run's question is a loot question and sends the answer (WG.loot.show(prompt, send)); the dialog is not dismissed by Esc, as the run is waiting for an answer. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const dlg = () => $('lootDialog');
  const WORD = {need: 'Need', greed: 'Greed', pass: 'Pass'};
  const FIT = {upgrade: 'Your class can use it, and it beats what you wear there.', usable: 'Your class can use it, but it is no better than what you wear there.', forbidden: 'Your class may not use it.'};
  let sending = false;

  const names = list => list.map(m => esc(m.name) + (m.you ? ' (you)' : '')).join(', ');
  const coin = n => WG.coin(n);

  function claim(p, send) {
    const it = p.item, you = (p.members || []).find(m => m.you);
    $('lootTitle').textContent = it.epic ? 'Epic chest' : 'A chest';
    $('lootBody').innerHTML =
      '<p class="loot-where muted">' + esc(p.label) + '</p>' +
      '<div class="loot-item"><b>' + esc(it.label) + '</b><span class="muted">' + [it.grade && it.fit !== 'supplies' ? it.grade + ' grade' : '', it.category, it.slot, 'worth about ' + coin(it.value) + ' coin'].filter(Boolean).map(esc).join(' · ') + '</span>' +
      (it.fit === 'supplies' ? '<span class="loot-fit">' + esc(it.blurb || '') + '</span>' :
        '<span class="loot-fit ' + esc(it.fit) + '">' + esc(FIT[it.fit] || '') + (it.wearing ? ' You wear ' + esc(it.wearing) + '.' : it.fit === 'forbidden' || !it.slot ? '' : ' Nothing is worn there.') + '</span>') + '</div>' +
      '<p class="hint">Everyone who does not pass rolls. Any Need beats any Greed; the highest roll wins. In the party: ' + names(p.members || []) + '.</p>';
    $('lootActs').innerHTML =
      '<button type="button" class="btn primary" data-loot="need" title="You want to use it">Need</button>' +
      '<button type="button" class="btn" data-loot="greed" title="You will take it if no one needs it">Greed</button>' +
      '<button type="button" class="btn quiet" data-loot="pass" title="You do not want it">Pass</button>';
  }

  function rollRow(r, you) {
    const again = (r.again || []).length ? '<small class="muted">tie: ' + r.again.map(esc).join(', ') + '</small>' : '';
    return '<li class="loot-row' + (r.won ? ' won' : '') + (r.choice === 'pass' ? ' passed' : '') + '"><span class="who"><b>' + esc(r.name) + '</b>' + (r.id === you ? ' <span class="tag">You</span>' : '') + '</span>' +
      '<span class="ch ' + esc(r.choice) + '">' + esc(WORD[r.choice]) + '</span><span class="roll num">' + (r.roll == null ? '' : esc(r.roll)) + again + '</span>' +
      '<span class="win">' + (r.won ? 'Wins' : '') + '</span></li>';
  }

  function result(p) {
    const r = p.result, you = (WG.state && WG.state.character) ? WG.state.character.id : '';
    $('lootTitle').textContent = r.kind === 'gold' ? 'A chest of gold' : r.epic ? 'Epic chest' : 'A chest';
    let html = '<p class="loot-where muted">' + esc(p.label) + '</p>';
    if (r.kind === 'gold') {
      html += '<p class="loot-line"><b class="num">' + esc(coin(r.value)) + '</b> gold, split among those standing: <b class="num">' + esc(r.share) + '</b> each.</p>' +
        '<ul class="loot-rows">' + (r.split || []).map(s => '<li class="loot-row"><span class="who"><b>' + esc(s.name) + '</b>' + (s.id === you ? ' <span class="tag">You</span>' : '') + (s.id === r.opener ? ' <small class="muted">opened it</small>' : '') +
          '</span><span class="roll num">' + esc(coin(s.amount)) + ' coin</span></li>').join('') + '</ul>' +
        (r.opener_share !== r.share ? '<p class="hint">What does not divide goes to the one who opened the chest.</p>' : '');
    } else {
      const w = (r.rolls || []).find(x => x.won);
      html += '<div class="loot-item"><b>' + esc(r.label) + '</b><span class="muted">' + [r.grade && r.kind !== 'supplies' ? r.grade + ' grade' : '', r.kind === 'supplies' ? 'supplies' : '', 'worth about ' + coin(r.value) + ' coin'].filter(Boolean).map(esc).join(' · ') + '</span></div>' +
        '<ul class="loot-rows" aria-label="Rolls">' + (r.rolls || []).map(x => rollRow(x, you)).join('') + '</ul>' +
        '<p class="loot-line">' + (w ? '<b>' + esc(w.name) + '</b> wins it' + (r.need_won ? ' on Need' : ' on Greed') + ' with a roll of <b class="num">' + esc(w.roll) + '</b>.' : 'Everyone passed. It is left behind, and the dungeon keeps it.') + '</p>';
    }
    $('lootBody').innerHTML = html + '<p class="hint">The winners keep their shares if the party gets out of the dungeon.</p>';
    $('lootActs').innerHTML = '<button type="button" class="btn primary" data-loot="continue">Continue</button>';
  }

  WG.loot = {
    isOpen: () => dlg().open,
    show: function (p, send) {
      sending = false;
      if (p.stage === 'claim') claim(p, send); else result(p);
      dlg().dataset.send = '1';
      WG.loot.send = send;
      if (!dlg().open) dlg().showModal();
      const first = $('lootActs').querySelector('button'); if (first) first.focus();
    },
    hide: function () { if (dlg().open) dlg().close(); },
    retry: function (why) {
      sending = false;
      $('lootActs').querySelectorAll('button').forEach(x => { x.disabled = false; });
      const s = $('lootActs').querySelector('.loot-sent'); if (s) s.textContent = why || 'That did not reach the game. Try again.';
    },
  };
  $('lootActs').addEventListener('click', e => {
    const b = e.target.closest('[data-loot]');
    if (!b || sending) return;
    sending = true;
    $('lootActs').querySelectorAll('button').forEach(x => { x.disabled = true; });
    $('lootActs').insertAdjacentHTML('beforeend', '<span class="muted loot-sent" role="status">Sent…</span>');
    WG.loot.send(b.dataset.loot);
  });
  dlg().addEventListener('cancel', e => e.preventDefault());   // Esc does not answer for the player
})();
