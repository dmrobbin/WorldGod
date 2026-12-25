/* The Depths: where a player's monster begins (docs/LABYRINTHS.md, L3). The Main screen of a monster underground: the floor it is on, the rest area's words, today's floor (how
   much is cleared and when it refills), the warden with its stage, level and rank shown before the monster commits, sleep and rest, and whether it is ready to evolve. Everything
   comes from state.depths (depths.view); this file draws it and sends the choices (POST /api/player/depths, then the one timed loop that every run goes through). When the
   monster has beaten the last warden the same view shows the emergence screen, and Continue (POST /api/player/depths/told) lets it out. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let sure = false;   // the warden's confirmation is showing
  let flow = null;    // the evolution being chosen: {choices, to, picks: [part ids], plan, busy}

  function msg(text, kind) { const m = $('depthsMsg'); if (m) { m.textContent = text || ''; m.className = 'msg' + (kind ? ' ' + kind : ''); } }

  function drawWhere(d) {
    const chips = d.floors.map(f => {
      const word = f.state === 'here' ? 'you are here' : f.state === 'locked' ? 'locked' : f.beaten ? 'warden beaten' : 'reached';
      const inner = '<b>' + esc(f.rank) + '</b><small>' + esc(word) + '</small>';
      const cls = 'dp-floor is-' + esc(f.state) + (f.beaten ? ' is-beaten' : '');
      if (f.state === 'reached') {
        return '<li class="' + cls + '"><button type="button" class="dp-floor-go" data-dp-travel="' + esc(f.rank) + '"' + (f.eligible ? '' : ' aria-disabled="true"') + ' title="' + esc(f.eligible ? f.label : f.reason) + '">' + inner +
          '<small class="dp-walk">' + esc(f.walk) + ' walk</small></button></li>';
      }
      if (f.state === 'locked') return '<li class="' + cls + '" title="Not reached yet: beat the warden above it to open the way">' + inner + '</li>';
      return '<li class="' + cls + '" aria-current="location">' + inner + '</li>';
    }).join('');
    $('depthsWhere').innerHTML = '<span class="where-facts"><b>The Depths</b> · ' + esc(d.rest.name) + '</span><ol class="dp-floors" aria-label="The floors of the Depths">' + chips + '</ol>';
  }

  function drawStatus(s) {
    const c = s.character, n = WG.liveNumbers(s.numbers);
    const toNext = n.xp.to_next == null ? 'Top level' : Math.round(n.xp.to_next * 10) / 10 + ' xp to level ' + (n.level + 1);
    const sp = c.species || {};
    $('depthsStatus').innerHTML =
      '<p class="status-foot"><span><b class="num">' + esc(sp.biomass != null ? sp.biomass : 0) + (sp.need != null ? '/' + esc(Number(sp.need)) : '') + '</b> bio-mass</span><span class="muted">' + esc(toNext) + '</span></p>' + carried(s.depths);
  }

  // what the monster carries into its next fight (a poison, a blessing, a warden studied) and an egg it keeps: shown on the main screen so nothing surprises the player
  function carried(d) {
    const x = d && d.explore;
    if (!x || (!(x.effects || []).length && !x.egg)) return '';
    return '<div class="dp-fx" aria-label="What you carry">' +
      (x.effects || []).map(e => '<p class="dp-fx-row" title="' + esc(e.text) + '"><span class="tag ' + (/^(Lingering|Sluggish|Drained|Tainted)/.test(e.label) ? 'foe' : 'done') + '">' + esc(e.label || 'Effect') + '</span> <small>' + esc(e.text) + '</small></p>').join('') +
      (x.egg ? '<p class="dp-fx-row"><span class="tag dim">' + esc(x.egg.label) + '</span> <small>' + esc(x.egg.text) + '</small></p>' : '') + '</div>';
  }

  function drawRest(d) {
    $('depthsRest').innerHTML =
      (d.wake ? '<div class="dp-sys"><p class="src lab">' + WG.icon('alert') + ' System</p><p>' + esc(d.wake) + '</p></div>' : '') +
      '<p>' + esc(d.rest.text) + '</p>';
  }

  function button(label, attrs, disabled, why, primary) {
    return '<button type="button" class="btn' + (primary ? ' primary' : '') + '" ' + attrs + (disabled ? ' aria-disabled="true"' : '') + (why ? ' title="' + esc(why) + '"' : '') + '>' + esc(label) + '</button>';
  }

  function drawFloor(d) {
    const t = d.today, a = d.actions.floor;
    $('depthsFloor').innerHTML =
      '<p><b>' + esc(t.theme) + '</b> <span class="muted">· foes at level ' + esc(t.foe_level) + '</span></p>' +
      '<dl class="facts"><dt>Cleared today</dt><dd>' + esc(t.cleared) + ' of ' + esc(t.rooms) + ' rooms</dd>' +
      '<dt>Refills</dt><dd>at ' + esc(t.refills) + ', with a new layout</dd>' +
      '<dt>A full run</dt><dd>about ' + esc(t.run) + '</dd></dl>' +
      '<p class="hint">Grow strong and ascend. You can go back to the rest area from any room that is not sealed, and the rooms you cleared stay clear until the floor refills.</p>' +
      '<div class="acts">' + button(t.cleared ? 'Go back down' : 'Enter the Dungeon', 'data-dp-go="floor"', !a.eligible, a.reason, true) + '</div>' +
      (!a.eligible && a.reason ? '<p class="reason">' + esc(a.reason) + '</p>' : '');
  }

  const cap1 = t => t ? t.charAt(0).toUpperCase() + t.slice(1) : '';

  // a creature as a card names it: its name, its line when the name does not say it, its rank and level
  function foeRow(f) {
    return '<li><b>' + esc(f.name) + '</b>' + (f.line ? ' <small class="dp-line">\u00b7 ' + esc(f.line) + '</small>' : '') + ' <span class="tag dim">rank ' + esc(f.rank) + '</span> <span class="tag dim">level ' + esc(f.level) + '</span></li>';
  }

  // what Explore found and waits on: a System card with the creatures, a few facts and the choices (each with its hint, or the reason it cannot be taken)
  function drawCard(c) {
    return '<div class="dp-sys dp-card" role="group" aria-label="' + esc(c.title) + '"><p class="src lab">' + WG.icon('alert') + ' System</p><p><b>' + esc(c.title) + '</b></p><p>' + esc(c.text) + '</p>' +
      ((c.foes || []).length ? '<ul class="dp-foes">' + c.foes.map(foeRow).join('') + '</ul>' : '') +
      ((c.facts || []).length ? '<dl class="facts">' + c.facts.map(f => '<dt>' + esc(f[0]) + '</dt><dd>' + esc(f[1]) + '</dd>').join('') + '</dl>' : '') +
      '<ul class="dp-choices">' + c.choices.map(ch => '<li class="dp-choice">' + button(ch.label, 'data-dp-choose="' + esc(ch.id) + '"', !ch.eligible, ch.reason, true) + /* '<small>' + esc(ch.hint) + '</small>' + */
        (!ch.eligible && ch.reason ? '<p class="reason">' + esc(cap1(ch.reason)) + '.</p>' : '') + '</li>').join('') + '</ul></div>';
  }

  // the short card of what came of it: a hunt's win, a loss, a flight, or a result that was not a fight
  function drawResult(r) {
    const line = r.line_label ? ' <small class="dp-line">\u00b7 ' + esc(r.line_label) + '</small>' : '';   // the monster line, when the foe's own name does not say it
    const fought = r.outcome !== 'done';
    const text = r.outcome === 'won' ? 'You brought down the ' + r.foe : r.outcome === 'fled' ? 'You broke off the fight with the ' + r.foe : r.outcome === 'fell' ? 'The ' + r.foe + ' beat you' : '';
    const tail = r.outcome === 'won' ? ' (rank ' + r.rank + ', level ' + r.level + ').' : r.outcome === 'fled' ? ' and came back. Nothing was lost.' : r.outcome === 'fell' ? '.' : '';
    const got = (r.outcome === 'won' || r.xp || r.biomass);
    return '<div class="dp-result" role="status"><p class="src lab">' + esc(r.title || 'Last hunt') + '</p>' +
      (r.outcome === 'done' && r.text ? '<p>' + esc(r.text) + '</p>' : '') +
      (fought && text ? '<p>' + esc(text) + line + esc(tail) + '</p>' : '') +
      (r.outcome === 'won' && r.text ? '<p class="hint">' + esc(r.text) + '</p>' : '') +
      (r.lines || []).map(l => '<p class="hint">' + esc(l) + '</p>').join('') +
      (got ? '<dl class="facts"><dt>Experience</dt><dd>+' + esc(r.xp) + (r.bonus_text ? ' <small class="dp-bonus">(' + esc(r.bonus_text) + ')</small>' : '') + '</dd><dt>Bio-mass</dt><dd>+' + esc(r.biomass) + '</dd></dl>' : '') +
      (r.pack && r.pack.length ? '<p class="hint">' + r.pack.map(m => m.died ? esc(m.name) + ' fell and did not get up.' : r.outcome === 'won' ? esc(m.name) + ' earned ' + esc(m.xp) + ' experience.' : '').filter(Boolean).join(' ') + '</p>' : '') +
      '<div class="acts"><button type="button" class="btn" data-dp-hunt-read="1">Go on</button></div></div>';
  }

  function drawHunt(d) {
    const x = d.explore, r = d.hunt_result;
    $('depthsHunt').innerHTML = (x.card ? drawCard(x.card) : '') + (r ? drawResult(r) : '') +
      (x.card ? '' :
        (x.text ? '<p>' + esc(x.text) + '</p>' : '') +
        /* the search and what it may find, and the note on fleeing: the button says it
        '<dl class="facts"><dt>The search</dt><dd>about ' + esc(x.search) + '</dd><dt>You may find</dt><dd>a creature to hunt, a stranger\u2019s quarrel, a nest, a trap, a place worth robbing, or nothing at all</dd></dl>' +
        '<p class="hint">' + esc(x.flee) + ' You can explore as often as you like: it only costs time.</p>' + */
        '<div class="acts">' + button('Explore', 'data-dp-go="explore"', !x.eligible, x.reason, false) + '</div>' +
        (!x.eligible && x.reason ? '<p class="reason">' + esc(cap1(x.reason)) + '.</p>' : ''));
  }

  function drawWarden(d) {
    const w = d.warden, a = d.actions.warden;
    const wline = w.line_label ? ' <small class="dp-line">\u00b7 ' + esc(w.line_label) + '</small>' : '';   // the monster line, when the stage's own name does not say it
    if (w.beaten) {
      const next = d.floors.find(f => f.rank === w.next_rank);
      $('depthsWarden').innerHTML =
        '<p class="dp-warden"><b>' + esc(w.stage_label) + '</b>' + wline + ' <span class="tag done">beaten</span> <span class="tag dim">rank ' + esc(w.rank) + '</span> <span class="tag dim">level ' + esc(w.level) + '</span></p>' +
        '<p class="hint">You beat this warden. The way down is open, and there is no need to face the warden again.</p>' +
        (next && next.state === 'reached' ? '<div class="acts">' + button('Walk to the ' + next.rank + ' rest area (' + next.walk + ')', 'data-dp-travel="' + esc(next.rank) + '"', !next.eligible, next.reason, false) + '</div>' : '');
      return;
    }
    $('depthsWarden').innerHTML =
      '<p class="dp-warden"><b>' + esc(w.stage_label) + '</b>' + wline + ' <span class="tag dim">rank ' + esc(w.rank) + '</span> <span class="tag dim">level ' + esc(w.level) + '</span></p>' +
      '<p class="hint">The warden keeps the way down. Beat it and ' + esc(w.leads_to.replace(/^The /, 'the ')) + ' opens. It has no allies' + (d.pack && d.pack.size ? ', and your pack fights beside you' : '') + ', you cannot leave once the door shuts, and a loss is a fall: your fate goes to the wheel. You may try as often as you live to.</p>' +
      (sure
        ? '<div class="dp-sure" role="group" aria-label="Face the warden"><p><b>Face the ' + esc(w.stage_label) + '</b>' + wline + ' (rank ' + esc(w.rank) + ', level ' + esc(w.level) + ')?</p><div class="acts">' +
          button('Face it', 'data-dp-go="warden"', !a.eligible, a.reason, true) + button('Not yet', 'data-dp-no="1"', false, '', false) + '</div></div>'
        : '<div class="acts">' + button('Face the warden', 'data-dp-sure="1"', !a.eligible, a.reason, false) + '</div>') +
      (!a.eligible && a.reason ? '<p class="reason">' + esc(a.reason) + '</p>' : '');
  }

  function drawSleep(s, d) {
    const menu = s.menu || [];
    const bed = menu.find(m => m.action === 'sleep_at_depths');
    const rest = menu.find(m => m.action === 'rest_open');
    const rf = d.actions.rest_refill;
    const cap = t => t ? t.charAt(0).toUpperCase() + t.slice(1) + (/[.!?]$/.test(t) ? '' : '.') : '';
    const row = (label, attr, ok, why) => '<div class="dp-act">' + button(label, attr, !ok, why, false) + (!ok && why ? '<p class="reason">' + esc(cap(why)) + '</p>' : '') + '</div>';
    $('depthsSleep').innerHTML =
      '<p class="hint">The rest area is safe. An hour here gives back a quarter of your hit points and mana. A night gives back everything, and the floors refill when the day turns, at 00:00.</p>' +
      '<div class="acts">' +
      row('Rest an hour', 'data-dp-rest="1"', !!(rest && rest.eligible), rest && !rest.eligible ? rest.reason : '') +
      row(bed ? bed.verb : 'Sleep here', 'data-dp-sleep="1"', !!(bed && bed.eligible), bed && !bed.eligible ? bed.reason : '') +
      row(rf.label, 'data-dp-refill="1"', rf.eligible, rf.reason) + '</div>';
  }

  function drawEvolve(d) {
    const e = d.evolve;
    const why = e.evolving ? 'You are changing: the day is not over.' : e.ready && !e.available ? e.reason : !e.ready ? 'You are not ready to evolve yet.' : '';
    $('depthsEvolve').innerHTML =
      '<p>' + (e.ready ? '<span class="tag done">Ready</span> ' : '') + esc(e.evolving ? 'Your body is changing. You wake when the day is over.' : e.text) + '</p>' +
      '<div class="acts">' + button('Evolve', 'data-dp-evolve="1"', !e.available, why, e.available) + '</div>' +
      (!e.available && why && e.ready ? '<p class="reason">' + esc(why) + '</p>' : '') +
      '<p class="hint">Evolving takes a day: you choose the path and the ' + esc(e.count) + ' parts you grow before it begins, and you wake as what you have become. Bio-mass you hold beyond the stage\u2019s cost can buy extra parts. The Species window lists what each path still needs.</p>';
  }

  // --- the evolution: path, parts, summary, the day, the wake-up report -------------------------------------------------------------------------------

  const sign = n => (n > 0 ? '+' : n < 0 ? '−' : '') + Math.abs(n);

  function marks(o) {
    return (o.extra ? WG.tag('Extra · ' + o.price + ' bio-mass', 'done') + ' ' : '') + (o.exclusive ? WG.tag('Exclusive', 'goal') + ' ' : '') + (o.graft ? WG.tag('Graft', 'done') + ' ' : '') + (o.general ? WG.tag('General', 'dim') + ' ' : '') +
      (o.upgrade ? WG.tag('Improves ' + o.upgrade) + ' ' : '') + (o.replaces ? WG.tag('Replaces ' + o.replaces, 'foe') + ' ' : '') +
      (!o.upgrade && !o.replaces && !o.graft && o.slot ? WG.tag('Fills empty ' + String(o.slot).toLowerCase(), 'done') + ' ' : '');
  }

  function partLine(o, grouped) {
    return '<b>' + esc(o.label) + '</b> <small class="muted">' + (grouped ? '' : esc(o.slot) + ' · ') + 'tier ' + esc(o.tier) + '</small> ' + marks(o) + (o.text ? '<small class="dp-ptext">' + esc(o.text) + '</small>' : '');
  }

  // what a group of choices is for, on the body of the plan: "Now: Beak peck" (with a pick already made in that slot, the part that pick leaves), or "Empty now"
  function nowText(o) {
    const b = flow && flow.plan && flow.plan.body;
    const s = b && !o.graft ? b.slots.find(x => x.slot === o.slot_key) : null;
    if (!s) return '';
    const cur = s.pick || s.part;
    return cur ? 'Now: ' + cur.label : 'Empty now';
  }

  // the parts the picks would take out of the body: "You lose Beak peck from your head (its effect). Razor beak grows in its place."
  function lostList(p) {
    const b = p.body;
    return b ? b.slots.filter(s => s.pick && s.pick.kind === 'swap' && s.part).map(s =>
      'You lose ' + s.part.label + ' from your ' + s.label.toLowerCase() + (s.part.text ? ' (' + s.part.text.replace(/\.$/, '') + ')' : '') + '. ' + s.pick.label + ' grows in its place.') : [];
  }
  const lostBox = list => list.length ? '<div class="bf-lost" role="status">' + list.map(t => '<p>' + esc(t) + '</p>').join('') + '</div>' : '';

  // the body as it will be, drawn over what it is now: the figure, a legend, and the grafts the picks add
  function bodyCard(p) {
    const b = p.body;
    if (!b || !window.WG.bodyFigure) return '';
    return '<section class="bf-plan" aria-label="Your body after evolving"><div class="bf-plan-h"><span class="lab">Your body after evolving</span>' +
      '<span class="bf-legend"><span class="is-new">New</span><span class="is-up">Improved</span><span class="is-swap">Replaced</span></span></div>' +
      WG.bodyFigure({category: b.category, kindLabel: b.category_label, rank: b.rating, name: b.name, totals: b.totals, slots: b.slots, plan: true, label: 'Your body after evolving'}) +
      (b.grafts.length ? '<ul class="bf-grafts-plan" aria-label="Grafts">' + b.grafts.map(g => '<li class="is-new"><b>+ ' + esc(g.label) + '</b> <span class="bf-tier">T' + esc(g.tier) + '</span> <small>Graft: opens ' + esc(String(g.opens || 'a slot').toLowerCase()) + '</small></li>').join('') + '</ul>' : '') +
      '</section>';
  }

  function skillLine(k) {
    return '<li><span><b>' + esc(k.label) + '</b> <small class="muted">' + esc(WG.pretty(k.kind || 'skill')) + '</small></span>' + (k.description ? '<small>' + esc(k.description) + '</small>' : '') + '</li>';
  }

  const bio = n => String(Math.round(n * 10) / 10);

  // the bio-mass of an evolution as rows: what the stage cost, each extra part and its price, the total spent and what is left to carry over. `cost` is {stage, extras: [{label, price}], left}.
  function costRows(c, cost) {
    const rows = [];
    const total = cost.stage + cost.extras.reduce((a, x) => a + x.price, 0);
    if (cost.stage) rows.push(['Stage cost', bio(cost.stage) + ' bio-mass']);
    cost.extras.forEach((x, i) => rows.push(['Extra part ' + (i + 1), x.label + ': ' + bio(x.price) + ' bio-mass']));
    if (total) rows.push(['Bio-mass spent', bio(total)]);
    rows.push(['Bio-mass left', bio(cost.left) + (cost.carried ? ' (carried over)' : ' (you carry it over)')]);
    return rows;
  }

  // one stat of the review: the stat now, parts the monster holds included, to the stat after. "from_parts" is what the change in parts adds or takes away; the split is shown only when a part is involved.
  function statChange(x) {
    const parts = x.from_parts || 0, stage = x.delta, total = Math.round((stage + parts) * 10) / 10;
    const now = Math.round((x.before + (x.parts_before || 0)) * 10) / 10, after = Math.round((x.after + (x.parts_after || 0)) * 10) / 10;
    let why = '';
    if (parts && stage) why = sign(total) + ': ' + sign(stage) + ' stage, ' + sign(parts) + ' from parts';
    else if (parts) why = sign(parts) + ' from parts';
    else why = sign(stage);
    return x.stat + ' ' + now + ' → ' + after + ' (' + why + ')';
  }

  function changesHtml(c, wake, cost) {
    const stats = c.stats.filter(x => (x.total !== undefined ? x.total : x.delta) !== 0);
    const rows = [];
    rows.push(['Stage', c.from.stage_label + ' (' + c.from.rating + ') → ' + c.to.stage_label + ' (' + c.to.rating + ')' + (c.line_changed ? ' · ' + c.to.line_label + ' line' : '')]);
    if (cost) costRows(c, cost).forEach(r => rows.push(r));
    else if (c.biomass_spent) rows.push(['Bio-mass spent', String(c.biomass_spent)]);
    rows.push(['Stats', stats.length ? stats.map(statChange).join(', ') : 'none change on this path']);
    if (c.growth) rows.push(['Growth', WG.growthStrip(c.growth, c.growth_before), true]);   // html: the grade chips
    if (c.armour) rows.push(['Armour', sign(c.armour)]);
    if (wake) {
      rows.push(['Hit points', wake.hp.before + ' → ' + wake.hp.after]);
      rows.push(['Mana', wake.mp.before + ' → ' + wake.mp.after]);
    }
    if (c.slots_opened.length) rows.push(['New body slots', c.slots_opened.join(', ')]);
    if (c.slots_closed.length) rows.push(['Slots you no longer have', c.slots_closed.join(', ')]);
    if (c.parts_moved.length) rows.push(['Parts that moved', c.parts_moved.map(m => m.part + ': ' + m.from + ' → ' + m.to).join('; ')]);
    if ((c.parts_stray || []).length) rows.push(['Parts with no slot now', c.parts_stray.map(m => m.part + ' (was ' + m.slot + ')').join('; ') + '. They still work in a fight.']);
    return '<dl class="facts" aria-label="What changes">' + rows.map(r => '<dt>' + esc(r[0]) + '</dt><dd>' + (r[2] ? r[1] : esc(r[1])) + '</dd>').join('') + '</dl>' +
      '<h4 class="cmd-group-t">Parts you grow</h4>' + (c.parts.length ? '<ul class="dp-grown">' + c.parts.map(o => '<li>' + partLine(o) + '</li>').join('') + '</ul>' : '<p class="hint">No part can be grown on this path.</p>') +
      '<h4 class="cmd-group-t">Skills you gain</h4>' + (c.skills_gained.length ? '<ul class="cc-abilities">' + c.skills_gained.map(skillLine).join('') + '</ul>' : '<p class="hint">None.</p>') +
      (c.skills_lost.length ? '<h4 class="cmd-group-t">Skills you lose</h4><ul class="cc-abilities">' + c.skills_lost.map(skillLine).join('') + '</ul>' : '');
  }

  function flowHead(title, sub) {
    return '<h3 class="window-head" id="flowTitle" tabindex="-1">' + esc(title) + '</h3>' + (sub ? '<p class="dp-flow-sub">' + sub + '</p>' : '');
  }

  function bodyNote(b) {
    if (!b || !(b.opened.length || b.closed.length || b.moved.length || b.stray.length)) return '';
    const bits = [];
    if (b.opened.length) bits.push('opens ' + b.opened.join(', '));
    if (b.closed.length) bits.push('closes ' + b.closed.join(', '));
    if (b.moved.length) bits.push(b.moved.map(m => m.part + ' moves to ' + m.to).join(', '));
    if (b.stray.length) bits.push(b.stray.map(m => m.part).join(', ') + ' would have no slot, and still work');
    return '<p class="muted"><span class="lab">Body</span> ' + esc(bits.join('; ')) + '.</p>';
  }

  function drawPaths(d) {
    const box = $('depthsFlow');
    box.innerHTML = '<div class="window hot"><div class="in"><div class="window-body">' + flowHead('Evolve: choose your path', 'Each path is a different body. Your parts stay, and you choose what you grow next.') +
      '<ul class="sp-choices dp-paths">' + flow.choices.map(c => {
        const growth = Object.keys(c.growth || {}).map(k => k + ' +' + c.growth[k]).join(', ');
        return '<li class="sp-choice is-ready"><div class="sp-head"><b>' + esc(c.label) + '</b> <small class="muted">rank ' + esc(c.rating) + (c.branch ? ' · a branch into another line' : '') + '</small></div>' +
          (c.description ? '<p class="muted">' + esc(c.description) + '</p>' : '') + (growth ? '<p class="muted"><span class="lab">Grows</span> ' + esc(growth) + '</p>' : '') + bodyNote(c.body) +
          ((c.grants || []).length ? '<ul class="cc-abilities">' + c.grants.map(skillLine).join('') + '</ul>' : '') +
          '<div class="acts"><button type="button" class="btn primary" data-dp-path="' + esc(c.to) + '">Take this path</button></div></li>';
      }).join('') + '</ul><div class="acts"><button type="button" class="btn" data-dp-cancel="1">Not now</button></div></div></div></div>';
  }

  // a list of parts grouped by the body slot they go in, in the order given
  function groupsOf(list) {
    const groups = [];
    for (const o of list) {
      let g = groups.find(x => x.slot === o.slot);
      if (!g) { g = {slot: o.slot, rows: []}; groups.push(g); }
      g.rows.push(o);
    }
    return groups;
  }

  function drawPicks() {
    const p = flow.plan, box = $('depthsFlow');
    const done = p.done;
    const x = p.extra || {}, boughtNow = p.picks.filter(o => o.extra).length;
    const buying = done && flow.buying && x.can_buy, review = done && !buying && (flow.review || !x.open);
    const extraItems = p.picks.slice(p.of).map((o, j) => '<li class="is-made is-extra"><span>' + partLine(o) + '</span><span class="dp-xacts"><button type="button" class="btn sm" data-dp-undo="' + (p.of + j) + '">Change</button>' +
      '<button type="button" class="btn sm" data-dp-xremove="' + (p.of + j) + '">Remove</button></span></li>').join('') +
      (buying ? '<li class="is-open is-next is-extra"><span class="muted">Extra part ' + (boughtNow + 1) + ' (choosing) · ' + esc(bio(x.price)) + ' bio-mass</span></li>' : '');
    const side = '<aside class="dp-picks" aria-label="Your picks"><h4 class="cmd-group-t">Your picks</h4><ol>' +
      Array.from({length: p.of}, (_, i) => p.picks[i]
        ? '<li class="is-made"><span>' + partLine(p.picks[i]) + '</span><button type="button" class="btn sm" data-dp-undo="' + i + '">Change</button></li>'
        : '<li class="is-open ' + (i === p.picks.length && !done ? 'is-next' : '') + '"><span class="muted">Part ' + (i + 1) + (i === p.picks.length && !done ? ' (choosing)' : '') + '</span></li>').join('') + extraItems + '</ol>' +
      (x.open && done ? '<p class="muted dp-bio"><span class="lab">Bio-mass</span> ' + esc(bio(x.have)) + ' left after the stage' + (x.stage_cost ? ' (' + esc(bio(x.stage_cost)) + ')' : '') + (x.spent ? ' and the extras (' + esc(bio(x.spent)) + ')' : '') + '</p>' : '') + '</aside>';
    const head = flowHead('Evolve into ' + p.to.label + ' (' + p.to.rating + ')', review ? 'Check what you chose, then evolve.' : buying ? 'Extra part <b>' + (boughtNow + 1) + '</b>: ' + esc(bio(x.price)) + ' bio-mass (you have ' + esc(bio(x.have)) + ')' : done ? 'Your ' + p.of + ' parts are chosen.' : 'Part <b>' + p.step + '</b> of ' + p.of + ': You can feel your body changing as you evolve');
    const buyRow = () => {
      const why = x.can_buy ? '' : x.reason;
      return '<div class="dp-buy"><div class="acts"><button type="button" class="btn" data-dp-buy="1"' + (x.can_buy ? '' : ' aria-disabled="true" title="' + esc(why) + '"') + '>Buy another part: ' + (x.price == null ? 'not offered' : esc(bio(x.price)) + ' bio-mass') + ' (you have ' + esc(bio(x.have)) + ')</button>' +
        '<button type="button" class="btn primary" data-dp-done="1">Done</button><button type="button" class="btn" data-dp-back="1">Back</button><button type="button" class="btn" data-dp-cancel="1">Not now</button></div>' +
        (why ? '<p class="reason">' + esc(cap1(why)) + '.</p>' : '') + '</div>';
    };
    const lost = lostList(p);
    const costBox = {stage: x.stage_cost || 0, extras: p.picks.filter(o => o.extra).map(o => ({label: o.label, price: o.price})), left: x.have != null ? x.have : 0};
    const optionsList = (list, extra) => groupsOf(list).map(g => '<section class="dp-slot" aria-label="' + esc(g.slot) + '"><h4 class="cmd-group-t">' + esc(g.slot) +
      (nowText(g.rows[0]) ? ' <small class="muted dp-now">' + esc(nowText(g.rows[0])) + '</small>' : '') + '</h4><ul class="dp-opts">' +
      g.rows.map(o => '<li><button type="button" class="dp-opt' + (o.exclusive ? ' is-exclusive' : '') + '" data-dp-pick="' + esc(o.id) + '" data-fkey="pick-' + esc(o.id) + '">' + partLine(o, true) + '</button></li>').join('') +
      '</ul></section>').join('') + '<div class="acts">' + (extra ? '<button type="button" class="btn" data-dp-nobuy="1">Not this one</button>' : '<button type="button" class="btn" data-dp-back="1">Back</button>') + '<button type="button" class="btn" data-dp-cancel="1">Not now</button></div>';
    const main = buying
      ? '<div class="dp-options">' + optionsList(x.options || [], true) + '</div>'
      : done && !review
      ? '<div class="dp-summary"><div class="dp-sys"><p class="src lab">' + WG.icon('alert') + ' System</p><p>You have <b>' + esc(bio(x.have)) + '</b> bio-mass to spare after the stage' + (boughtNow ? ' and ' + boughtNow + ' extra part' + (boughtNow === 1 ? '' : 's') : '') +
        '. Spare bio-mass buys parts beyond the ' + esc(p.of) + ', and what you do not spend stays with you.</p></div>' + buyRow() + '</div>'
      : done
      ? '<div class="dp-summary"><div class="dp-sys"><p class="src lab">' + WG.icon('alert') + ' System</p><p>Evolving takes a day. You will sleep through it, the floors refill as usual, and you wake as ' + esc(p.to.label) + '.</p></div>' +
        changesHtml(p.changes, null, costBox) + lostBox(lost) + '<div class="acts"><button type="button" class="btn primary" data-dp-confirm="1"' + (flow.busy ? ' aria-busy="true"' : '') + '>' +
        (lost.length ? 'Evolve, losing ' + lost.length + ' part' + (lost.length === 1 ? '' : 's') : 'Evolve and sleep through the day') + '</button>' +
        '<button type="button" class="btn" data-dp-back="1">Back</button><button type="button" class="btn" data-dp-cancel="1">Not now</button></div></div>'
      : '<div class="dp-options">' + optionsList(p.options, false) + '</div>';
    const fig = bodyCard(p);
    box.innerHTML = '<div class="window hot"><div class="in"><div class="window-body">' + head + '<div class="dp-flow-grid' + (fig ? ' has-body' : '') + '">' + main +
      (fig ? '<div class="dp-side">' + fig + (review ? '' : lostBox(lost)) + side + '</div>' : side) + '</div></div></div></div>';
  }

  function drawFlow() {
    const d = WG.state && WG.state.depths;
    $('depthsGrid').hidden = true; $('depthsEmerge').hidden = true;
    const box = $('depthsFlow'); box.hidden = false;
    if (!flow.to) drawPaths(d); else if (flow.plan) drawPicks();
    const h = $('flowTitle'); if (h) h.focus({preventScroll: true});
    window.scrollTo(0, 0);
  }

  function leaveFlow() {
    flow = null;
    $('depthsFlow').hidden = true;
    WG.drawDepths();
  }

  async function loadPlan() {
    const j = await WG.post('/api/player/evolve/plan', {player: WG.PLAYER, to: flow.to, picks: flow.picks, extra: !!flow.buying});
    if (!j.ok) { msg(j.error, 'bad'); await WG.refresh(); leaveFlow(); return; }
    flow.plan = j; flow.picks = j.picks.map(x => x.id);
    if (flow.buying && !(j.extra && j.extra.can_buy)) flow.buying = false;
    drawFlow();
  }

  // a plan for these picks without drawing it: null when the server will not have them (an extra that can no longer be paid for, a part that is no longer open)
  async function tryPicks(picks) {
    const j = await WG.post('/api/player/evolve/plan', {player: WG.PLAYER, to: flow.to, picks: picks, extra: false});
    return j.ok ? j : null;
  }

  WG.startEvolve = async function () {
    const d = WG.state && WG.state.depths;
    if (!d || !d.evolve || !d.evolve.available) { msg(d && d.evolve && d.evolve.reason ? d.evolve.reason : 'You are not ready to evolve yet.', 'bad'); return; }
    msg('');
    if (WG.stack && WG.stack.length) WG.closeAll();   // from a goal on another screen: back to the Main screen, where the pick screens are
    flow = {choices: d.evolve.choices, to: d.evolve.choices.length === 1 ? d.evolve.choices[0].to : null, picks: [], plan: null};
    if (flow.to) return loadPlan();
    drawFlow();
  };

  async function confirmEvolve() {
    if (flow.busy) return;
    flow.busy = true;
    const body = {to: flow.to, picks: flow.picks};
    flow = null;
    $('depthsFlow').hidden = true; WG.drawDepths();
    return WG.sleepAt('depths', {evolve: body});
  }

  function drawReport(d) {
    const r = d.evolve.report;
    $('depthsGrid').hidden = true; $('depthsEmerge').hidden = true;
    const box = $('depthsFlow'); box.hidden = false;
    box.innerHTML = '<div class="window hot"><div class="in"><p class="src lab">' + WG.icon('alert') + ' System</p><div class="window-body">' +
      '<h3 class="window-head" id="flowTitle" tabindex="-1">You wake as ' + esc(r.to.stage_label) + '</h3>' + (r.text ? '<p>' + esc(r.text) + '</p>' : '') +
      changesHtml(r, r, r.stage_cost != null ? {stage: r.stage_cost, extras: r.extras || [], left: r.biomass_left, carried: true} : null) + '<div class="acts"><button type="button" class="btn primary" data-dp-woke="1">Go on</button></div></div></div></div>';
    const h = $('flowTitle'); if (h && !WG.combatActive) h.focus({preventScroll: true});
  }

  function drawMutations() {
    const box = $('depthsMutations');
    if (box && WG.screens.mutations) box.innerHTML = WG.screens.mutations.mainCard();
  }

  function drawPack(d) {
    const box = $('depthsPack');
    if (box && WG.screens.mpack) box.innerHTML = WG.screens.mpack.mainCard(d.pack);
  }

  function drawEmerge(d) {
    $('depthsGrid').hidden = true;
    $('depthsEmerge').hidden = false;
    $('depthsEmerge').innerHTML = '<div class="window hot"><div class="in"><p class="src lab">' + WG.icon('alert') + ' System</p><div class="window-body">' +
      '<h3 class="window-head" id="emergeTitle" tabindex="-1">' + esc(d.title) + '</h3><p>' + esc(d.text) + '</p>' +
      '<p class="hint">The surface is not built yet: this is where your life above the Depths will begin. The game has been saved.</p>' +
      '<div class="acts"><button type="button" class="btn primary" data-dp-told="1">Go on</button></div></div></div></div>';
    const h = $('emergeTitle'); if (h && !WG.combatActive) h.focus({preventScroll: true});
  }

  WG.drawDepths = function () {
    const s = WG.state, d = s && s.depths;
    if (!d || !s.character || !$('view-depths')) return;
    if (d.emerged) { WG.keepFocus($('view-depths'), () => drawEmerge(d)); return; }
    if (flow && d.evolve.available) return;   // the pick screens own the view until the player leaves them or confirms
    if (d.evolve.report) { drawReport(d); return; }
    flow = null;
    $('depthsFlow').hidden = true;
    $('depthsGrid').hidden = false; $('depthsEmerge').hidden = true;
    WG.keepFocus($('view-depths'), () => { drawWhere(d); drawStatus(s); drawRest(d); drawFloor(d); drawHunt(d); drawWarden(d); drawSleep(s, d); drawEvolve(d); drawMutations(); drawPack(d); });
  };

  // Going down: the engine queues the run, and the one timed loop plays it (the rooms, the fights and the result card are the dungeon's own).
  WG.depthsGo = async function (what) {
    if (what === 'sleep') return WG.sleepAt('depths');
    if (what === 'evolve') return WG.startEvolve();
    if (what === 'look') { const box = $('depthsHunt'); if (box) box.scrollIntoView({block: 'center'}); return; }   // a goal: what Explore found waits on a choice
    const to = what.indexOf('travel:') === 0 ? what.slice(7) : '';
    const pick = what.indexOf('choose:') === 0 ? what.slice(7) : '';
    if (pick) what = 'choose';
    const j = await WG.post('/api/player/depths', {player: WG.PLAYER, what: to ? 'travel' : what, to: to || pick});
    if (!j.ok) { msg(j.error, 'bad'); return j; }
    sure = false;
    if (to) { msg('You set out for the ' + to + ' rest area.', 'good'); return WG.runTimed(null, null, 'Walking to the ' + to + ' rest area'); }
    if (what === 'hunt') { msg('You go looking for a foe.', 'good'); return WG.runTimed(null, null, 'Hunting'); }
    if (what === 'explore') { msg('You go exploring.', 'good'); return WG.runTimed(null, null, 'Exploring'); }
    if (what === 'choose') { msg('', ''); return WG.runTimed(null, null, 'Exploring'); }
    msg(what === 'warden' ? 'You go to face the warden.' : 'You enter the dungeon.', 'good');
    return WG.runTimed(null, null, what === 'warden' ? 'Facing the warden' : 'Going down');
  };

  $('view-depths').addEventListener('click', async e => {
    const b = e.target.closest('button');
    if (!b) return;
    if (b.getAttribute('aria-disabled') === 'true') { const why = b.getAttribute('title'); if (why) msg(why, 'bad'); return; }
    if (b.dataset.dpGo) { b.setAttribute('aria-busy', 'true'); await WG.depthsGo(b.dataset.dpGo); b.removeAttribute('aria-busy'); return; }
    if (b.dataset.dpChoose) { b.setAttribute('aria-busy', 'true'); await WG.depthsGo('choose:' + b.dataset.dpChoose); b.removeAttribute('aria-busy'); return; }
    if (b.dataset.dpTravel) { b.setAttribute('aria-busy', 'true'); await WG.depthsGo('travel:' + b.dataset.dpTravel); b.removeAttribute('aria-busy'); return; }
    if (b.dataset.dpHuntRead) {
      b.setAttribute('aria-busy', 'true');
      await WG.post('/api/player/depths/told', {player: WG.PLAYER, what: 'hunt'});
      await WG.refresh();
      return;
    }
    if (b.dataset.dpSure) { sure = true; WG.drawDepths(); const f = document.querySelector('#depthsWarden [data-dp-go]'); if (f) f.focus(); return; }
    if (b.dataset.dpNo) { sure = false; WG.drawDepths(); return; }
    if (b.dataset.dpEvolve) { WG.startEvolve(); return; }
    if (b.dataset.dpPath) { flow.to = b.dataset.dpPath; flow.picks = []; await loadPlan(); return; }
    if (b.dataset.dpPick) { flow.picks.push(b.dataset.dpPick); flow.buying = false; await loadPlan(); return; }
    if (b.dataset.dpUndo !== undefined) {   // change a part: it and every part after it are given back (an extra's price is refunded)
      const at = Number(b.dataset.dpUndo), extra = at >= flow.plan.of;
      flow.picks = flow.picks.slice(0, at); flow.review = false; flow.buying = extra; await loadPlan(); return;
    }
    if (b.dataset.dpXremove !== undefined) {   // remove one extra part: it is refunded and the extras after it are priced again; if one of them no longer fits, they go too
      const at = Number(b.dataset.dpXremove), without = flow.picks.filter((_, i) => i !== at);
      flow.review = false; flow.buying = false;
      flow.picks = (await tryPicks(without)) ? without : flow.picks.slice(0, at);
      await loadPlan(); return;
    }
    if (b.dataset.dpBuy) { flow.buying = true; await loadPlan(); return; }
    if (b.dataset.dpNobuy) { flow.buying = false; await loadPlan(); return; }
    if (b.dataset.dpDone) { flow.review = true; drawFlow(); return; }
    if (b.dataset.dpBack) {
      if (flow.review && flow.plan && flow.plan.extra && flow.plan.extra.open) { flow.review = false; drawFlow(); }
      else if (flow.picks.length) { flow.picks.pop(); flow.buying = false; await loadPlan(); }
      else if (flow.choices.length > 1) { flow.to = null; flow.plan = null; drawFlow(); }
      else leaveFlow();
      return;
    }
    if (b.dataset.dpCancel) { leaveFlow(); return; }
    if (b.dataset.dpConfirm) { await confirmEvolve(); return; }
    if (b.dataset.dpWoke) {
      b.setAttribute('aria-busy', 'true');
      await WG.post('/api/player/evolve/told', {player: WG.PLAYER});
      await WG.refresh();
      return;
    }
    if (b.dataset.dpRest) { WG.actTimed('rest_open', null, 'Resting'); return; }
    if (b.dataset.dpSleep) { WG.sleepAt('depths'); return; }
    if (b.dataset.dpRefill) { WG.sleepAt('depths', {rest_until: 'refill'}); return; }
    if (b.dataset.dpTold) {
      b.setAttribute('aria-busy', 'true');
      await WG.post('/api/player/depths/told', {player: WG.PLAYER});
      await WG.refresh();
      return;
    }
    if (b.dataset.mutationsOpen !== undefined) WG.open('win-mutations', b);
    if (b.dataset.packOpen !== undefined) WG.open('win-mpack', b);
  });

  WG.screens.depths = {onState: function () { if (WG.drawDepths) WG.drawDepths(); }};
})();
