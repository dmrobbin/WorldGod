/* The cards: one dialog for everything that must be read before it is done. A class (a lesson at the guild desk, or an offer from the realm),
   signing on at the guild (its preview), and a commission at a workshop or smithy (the piece, the option and the essence to work with).
   Each shows what happens before anything changes. The dialog is a native <dialog>, so focus stays inside it while it is open.
   An offer is not decided by Esc; every other card is closed by Esc with nothing changed. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let current = null;   // {kind, ...}: what the dialog is asking; yes() and no() answer it

  function cap(s) { s = String(s || ''); return s.charAt(0).toUpperCase() + s.slice(1); }
  // The class card: the same facts for a lesson and for an offer (the engine's preview).
  function classCard(p) {
    const rows = [];
    rows.push('<p><b>' + esc(cap(p.label)) + '</b>' + (p.description ? ' <span class="muted">' + esc(p.description) + '</span>' : '') + '</p>');
    rows.push('<p class="class-level">Back to <b>level ' + esc(p.level_after) + '</b>' +
      (p.level_now > p.level_after ? ', from level ' + esc(p.level_now) + '. Your level resets.' : '. You are already at this level or below.') + '</p>');
    rows.push('<p>You keep ' + esc(p.stats_kept) + ' percent of your stats.' +
      (p.gear_stowed ? ' ' + esc(p.gear_stowed) + ' worn piece' + (p.gear_stowed === 1 ? ' is' : 's are') + ' put away.' : '') + '</p>');
    if (p.trained_in && p.trained_in.length) rows.push('<p class="muted">Trained in ' + esc(p.trained_in.join(', ')) + '.</p>');
    if (p.gear_line) rows.push('<p class="reason">' + esc(p.gear_line) + '</p>');
    if (p.blessing === 'kept') rows.push('<p>Your blessing is kept.</p>');
    else if (p.blessing === 'abandoned') rows.push('<p class="reason">Your blessing is lost.</p>');
    const gained = p.verbs_gained || [], lost = p.verbs_lost || [];
    if (gained.length) rows.push('<p class="class-verbs"><b>You gain</b> ' + gained.map(v => esc(v.label || v.action)).join(', ') + '.</p>');
    if (lost.length) rows.push('<p class="class-verbs reason"><b>You lose</b> ' + lost.map(v => esc(v.label || v.action)).join(', ') + '.</p>');
    if (!gained.length && !lost.length && p.archetype) rows.push('<p>Your choices change to those of ' + esc(WG.pretty(p.archetype)) + '.</p>');
    if (p.tree) rows.push('<div class="class-tree" id="classTree"></div>');   // drawn by treeOf() once the card is on the page
    return '<div class="class-card">' + rows.join('') + '</div>';
  }
  // The tree this class grows in (the server's progression.class_tree, sent as the preview's `tree`): your class marked, what you qualify for marked.
  function treeOf(p) {
    const box = $('classTree');
    if (box && p.tree && WG.classTree) WG.classTree.mount(box, p.tree, {title: 'Where ' + cap(p.label) + ' sits'});
  }
  function setMsg(text, kind) {
    const m = $('classMsg');
    m.textContent = text || '';
    m.className = 'msg ' + (kind || '');
  }
  function setButtons(yes, no, busy) {
    $('classYes').textContent = yes;
    $('classNo').textContent = no;
    $('classYes').disabled = !!busy;
    $('classNo').disabled = !!busy;
  }
  function show(title, body, yes, no) {
    $('classTitle').textContent = title;
    $('classBody').innerHTML = body;
    setMsg('', '');
    setButtons(yes, no, false);
    const dlg = $('classDialog');
    if (!dlg.open) dlg.showModal();
    $('classTitle').focus();
  }
  function close() {
    const dlg = $('classDialog');
    if (dlg.open) dlg.close();
    dlg.classList.remove('danger');
    current = null;
  }

  // A lesson: the card first, then the lesson starts when the character says so. Decline changes nothing.
  WG.reviewLearn = function (entry) {
    if (!entry || !entry.preview) return;
    const p = entry.preview;
    const mins = entry.time && entry.time.beats != null ? WG.minutesText(entry.time.beats) : '';
    current = {kind: 'learn', yes: () => { close(); return WG.actTimed('learn_class', entry.target == null ? null : entry.target, 'Learning'); }};
    show('Learn ' + p.label + ' at the guild desk',
      classCard(p) + '<p class="class-note">Lessons take ' + esc(mins || 'a while') + '. Nothing changes until the lessons are over; ' +
      'you can still choose not to go ahead.</p>',
      'Start the lessons', 'Keep my class');
    treeOf(p);
  };

  // Signing on at the guild: the preview says what it gives and what it costs before the character signs.
  // What signing on costs and gives, from the engine's card (the same words for the counter's card and the offer).
  function givesList(p) {
    const gives = (p.gives || []).map(g => '<li>' + esc(g) + '</li>').join('');
    return '<p>You get:</p>' + (gives ? '<ul class="class-gives">' + gives + '</ul>' : '');
  }
  function signOnBody(p) {
    const fee = Number(p.fee) > 0 ? 'It costs ' + esc(WG.trimNumber(p.fee)) + ' coin.' : 'It is free.';
    const gives = (p.gives || []).map(g => '<li>' + esc(g) + '</li>').join('');
    return '<p>' + fee + ' You get:</p>' + (gives ? '<ul class="class-gives">' + gives + '</ul>' : '');
  }
  WG.reviewSignOn = function (entry) {
    const p = entry.preview || {title: 'Sign on with the guild', fee: 0, gives: []};
    current = {kind: 'signon', yes: () => { close(); return WG.interactNow('sign_on_guild', null); }};
    show(p.title || 'Sign on with the guild', signOnBody(p) + '<p class="class-note">You can sign on once here. Dungeons need it.</p>',
      'Sign on', 'Not now');
  };
  // The guild's offer to sign on, when an unsigned character stands in its hall: neutral, the card and the two answers. "Not now" holds it
  // back until they leave and come back (the engine lapses it).
  function openSignOnOffer(offer) {
    const choices = offer.choices || [];
    const yes = choices.find(c => c.answer === true), no = choices.find(c => c.answer === false);
    const p = offer.preview || {title: offer.label, fee: 0, gives: []};
    current = {kind: 'offer', offer: offer, yes: () => answer(true), no: () => answer(false),
      yesLabel: yes ? yes.label : 'Sign on', noLabel: no ? no.label : 'Not now'};
    show(p.title || offer.label || 'Sign on with the guild',
      '<p class="class-note">' + esc(offer.from && offer.from.name ? offer.from.name : 'The guild') + '</p>' +
      '<p>' + esc(offer.text || '') + '</p>' + '<div class="class-card">' + givesList(p) + '</div>' +
      '<p class="class-note">Not now keeps this until you leave the hall and come back.</p>',
      current.yesLabel, current.noLabel);
  }

  // A hunt: what the search may find, before the character sets out (the engine's preview). The fight is not begun until they say so, and
  // the fight is one they can leave on their turn, for nothing.
  function lookWords(s) { return String(s || '').replace(/^looks\s+/i, ''); }
  function nameList(items) { return (items || []).map(i => '<li>' + esc(cap(i)) + '</li>').join(''); }
  WG.reviewHunt = function (entry) {
    const p = entry.preview || {};
    const mins = entry.time && entry.time.beats != null ? WG.minutesText(entry.time.beats) : '';
    const meet = nameList(p.may_meet), leave = nameList(p.may_leave);
    current = {kind: 'hunt', yes: () => { close(); return WG.actTimed('hunt_wild', entry.target == null ? null : entry.target, 'Hunting ' + (entry.target_name || '')); }};
    show(p.title || 'Hunt', '<div class="class-card">' +
      '<p class="class-look">Looks <b>' + esc(lookWords(p.look)) + '</b>.</p>' +
      (meet ? '<p>You may meet</p><ul class="class-gives">' + meet + '</ul>' : '') +
      (leave ? '<p>You may find</p><ul class="class-gives">' + leave + '</ul>' : '') +
      '</div>' +
      '<p class="class-note">The search takes ' + esc(mins || 'a while') + ' from the gate and back. ' + esc(p.flee || '') + '</p>',
      'Set out', 'Not now');
  };

  // A commission (enchant or enhance): choose the piece, and for an enchantment the option and the essence; the price and the wait are
  // shown first. The work completes on its own; the piece is collected from the crafter afterwards.
  function opt(v, t, sel) { return '<option value="' + esc(v) + '"' + (sel ? ' selected' : '') + '>' + esc(t) + '</option>'; }
  WG.openPicker = function (entry) {
    const pk = entry.picker || {pieces: [], essences: []};
    const enchant = pk.job === 'enchant';
    const who = entry.target_name || (entry.target ? WG.personName(entry.target) : '') || 'the crafter';
    if (!pk.pieces.length) { WG.toast('Nothing to work on', 'You carry no piece that can be worked on here.', 'err'); return; }
    if (enchant && !(pk.essences || []).length) { WG.toast('No essence', 'An enchantment needs brood essence to imbue it with.', 'err'); return; }
    const pieces = pk.pieces.map((x, i) => opt(x.id, enchant ? x.label : x.label + ' (+' + x.enhancement + ' now, ' + WG.trimNumber(x.cost) + ' coin)', i === 0)).join('');
    const essences = (pk.essences || []).map((x, i) => opt(x.grade, 'Grade ' + x.grade + ' essence · ' + x.count + ' carried', i === 0)).join('');
    const body = '<p class="class-note">' + esc(enchant ? 'Enchanting' : 'Enhancing') + ' with ' + esc(who) + '. ' + esc((entry.cost && entry.cost.label) || '') + '.</p>' +
      '<label class="class-field">Piece<select id="pickPiece">' + pieces + '</select></label>' +
      (enchant ? '<label class="class-field">Enchantment<select id="pickOption"></select></label>' +
        '<p id="pickOptionInfo" class="class-note"></p>' +
        '<label class="class-field">Essence<select id="pickEssence">' + essences + '</select></label>' : '');
    current = {kind: 'picker', yes: async () => {
      const choices = {piece: $('pickPiece').value};
      if (enchant) { choices.option = $('pickOption').value; choices.essence = $('pickEssence').value; }
      setButtons(enchant ? 'Commission' : 'Commission', 'Keep', true);
      const r = await WG.interactNow(entry.action, entry.target == null ? null : entry.target, choices);
      if (!r.ok) { setMsg(r.error || 'That could not be commissioned.', 'bad'); setButtons('Commission', 'Keep', false); return; }
      close();
    }};
    show((enchant ? 'Enchant' : 'Enhance') + ' with ' + who, body, 'Commission', 'Keep');
    if (enchant) {
      const fillOptions = () => {
        const piece = pk.pieces.find(x => x.id === $('pickPiece').value) || pk.pieces[0];
        $('pickOption').innerHTML = piece.options.map((o, i) => opt(o.id, o.label + ' · ' + o.rarity + ' · ' + WG.trimNumber(o.cost) + ' coin · ' +
          Math.round(o.success * 100) + '% to succeed', i === 0)).join('');
        const first = piece.options[0];
        $('pickOptionInfo').textContent = first ? first.description : '';
      };
      $('pickPiece').addEventListener('change', fillOptions);
      $('pickOption').addEventListener('change', () => {
        const piece = pk.pieces.find(x => x.id === $('pickPiece').value) || pk.pieces[0];
        const o = piece.options.find(x => x.id === $('pickOption').value);
        $('pickOptionInfo').textContent = o ? o.description : '';
      });
      fillOptions();
    }
  };
  // The one entry point the place rows use: the card for the row's action.
  WG.openCard = function (entry) {
    if (!entry) return;
    if (entry.action === 'learn_class') WG.reviewLearn(entry);
    else if (entry.action === 'sign_on_guild') WG.reviewSignOn(entry);
    else if (entry.action === 'commission_enchant' || entry.action === 'commission_enhance') WG.openPicker(entry);
    else if (entry.action === 'hunt_wild') WG.reviewHunt(entry);
  };

  // An offer: say yes or no. Esc does not answer it; the character decides.
  // An elder in a hunt: danger words, not a class card. Press on (the character is held a few minutes, then the fight) or turn back (free).
  function openHuntOffer(offer) {
    const choices = offer.choices || [];
    const yes = choices.find(c => c.answer === true), no = choices.find(c => c.answer === false);
    current = {kind: 'offer', offer: offer, yes: () => answer(true), no: () => answer(false),
      yesLabel: yes ? yes.label : 'Press on', noLabel: no ? no.label : 'Turn back'};
    show(offer.label || 'Something stronger', '<p class="class-danger">Looks <b>' + esc(lookWords(offer.look)) + '</b>.</p>' +
      '<p>' + esc(offer.text || '') + '</p>' +
      '<p class="class-note">Turning back costs nothing. Pressing on holds your character for a few minutes, and the fight follows.</p>',
      current.yesLabel, current.noLabel);
    dlg.classList.add('danger');
  }
  function openOffer(offer) {
    if (offer.kind === 'hunt') return openHuntOffer(offer);
    if (offer.kind === 'sign_on') return openSignOnOffer(offer);
    const p = offer.preview || {label: offer.label, level_now: 0, level_after: 0};
    const from = offer.from && offer.from.name ? offer.from.name : 'The realm';
    current = {kind: 'offer', offer: offer, yes: () => answer(true), no: () => answer(false)};
    show(from + ' offers to name you ' + cap(offer.label),
      '<p>' + esc(offer.text || '') + '</p>' + classCard(p) +
      '<p class="class-note">Accepting takes effect now. Declining keeps your class as it is.</p>',
      'Accept ' + offer.label, 'Decline');
    treeOf(p);
  }
  async function answer(accept) {
    if (!current || current.kind !== 'offer') return;
    const offer = current.offer, yesLabel = current.yesLabel || ('Accept ' + offer.label), noLabel = current.noLabel || 'Decline';
    setButtons(accept ? 'Accepting' : 'Declining', noLabel, true);
    setMsg('', '');
    const j = await WG.post('/api/player/offer', {player: WG.PLAYER, offer: offer.id, accept: accept});
    if (!j.ok) {
      setMsg(j.error || 'That could not be answered.', 'bad');
      setButtons(yesLabel, noLabel, false);
      return;
    }
    close();
    const text = (j.events || []).map(ev => ev.text || '').filter(Boolean).join(' ');
    if (offer.kind === 'hunt') {   // an elder: pressing on holds the character a few minutes, and the time runs on into the fight
      WG.toast(accept ? 'Pressing on' : 'Turning back', text || (accept ? 'The fight is closing in.' : 'You come back to the gate. Nothing is lost.'));
      await WG.refresh();
      if (accept) await WG.runTimed(null, null, 'Closing in on…');
      return;
    }
    if (offer.kind === 'sign_on') {   // the guild's card: its own words, and "Not now" is only for this visit
      WG.toast(accept ? 'Signed on' : 'Not now', text || (accept ? 'You are signed on with the guild.' : 'You can sign on the next time you visit the hall.'));
      await WG.refresh();
      return;
    }
    WG.toast(accept ? 'Accepted' : 'Declined', text || (accept ? 'You are now ' + offer.label + '.' : 'You keep your class.'));
    await WG.refresh();
  }

  const dlg = $('classDialog');
  function escaped() {
    if (current && current.kind === 'offer') { setMsg('Accept or decline first. Esc does not answer for you.', 'bad'); return; }
    close();
  }
  dlg.addEventListener('cancel', e => { e.preventDefault(); escaped(); });
  // Keys stop here, so Esc never reaches the window stack behind the dialog.
  dlg.addEventListener('keydown', e => {
    if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); escaped(); }
  });
  $('classNo').addEventListener('click', () => {
    if (!current) return;
    if (current.kind === 'offer') answer(false); else close();
  });
  $('classYes').addEventListener('click', () => {
    if (current && current.yes) current.yes();
  });

  // The offer waits until it is answered: on arrival it opens; a dialog already on screen is not replaced; an answer made elsewhere closes it.
  WG.screens.offers = {onState: function (state) {
    const waiting = (state && state.offers) || [];
    if (current && current.kind === 'offer' && !waiting.some(o => o.id === current.offer.id)) close();
    if (waiting.length && !dlg.open && state.character) openOffer(waiting[0]);
  }};
})();
