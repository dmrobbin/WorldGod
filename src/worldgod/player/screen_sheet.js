/* The character sheet (Status). The player always sees their own numbers: all of them come from the state's "numbers" block
   (playerview.numbers). Nothing here is derived on the page. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const STAT_NAMES = {STR: 'Strength', DEX: 'Dexterity', CON: 'Constitution', INT: 'Intelligence', WIS: 'Wisdom', CHA: 'Charisma'};
  const COMBAT = [
    ['attack', 'Attack'], ['armour', 'Armour'], ['ward', 'Ward'], ['speed', 'Speed'], ['might', 'Might'],
  ];

  function pct(share) { return (Math.round(share * 1000) / 10) + '%'; }
  function num(v) { return esc(v); }
  // A levy estimate under one coin reads "under 1", not "~0".
  function levyAmount(estimate) {
    const e = Number(estimate) || 0;
    return e < 0.5 ? 'under 1' : '~' + esc(Math.round(e));
  }

  WG.screens.sheet = {
    onState: function (state) {
      const c = state.character, n = state.numbers;
      if (!c || !n) { $('sheet').innerHTML = ''; return; }
      const xpSpan = n.xp.next == null ? null : n.xp.next - n.xp.level_start;
      const resist = Object.keys(n.combat.resist || {});
      $('sheet').innerHTML =
        '<div class="window-body">' +
        '<p><strong>' + esc(c.name) + '</strong>, ' + esc(n.species || WG.pretty(n.class)) + ', level ' + num(n.level) + ', rank ' + num(n.rank) + '.</p>' +
        '<dl class="facts" aria-label="Character">' +
        '<dt>Power</dt><dd class="num">' + num(n.power) + '</dd>' +
        '<dt>Coin</dt><dd class="num">' + esc(WG.purse(n.coin)) +
          (state.pending_levy && state.pending_levy.arrives ? ' <span class="muted">(levy due: ' + levyAmount(state.pending_levy.estimate) +
            ' coin at ' + esc(state.pending_levy.arrives) + ')</span>' : '') + '</dd>' +
        '<dt>Hit points</dt><dd class="num">' + num(Math.round(n.hp.now)) + ' / ' + num(Math.round(n.hp.max)) + '</dd>' +
        '<dt>Mana</dt><dd class="num">' + num(Math.round(n.mp.now)) + ' / ' + num(Math.round(n.mp.max)) +
          (n.mp.reserved ? ' <span class="muted">(' + num(n.mp.reserved) + ' held back by passives)</span>' : '') + '</dd>' +
        '<dt>Experience</dt><dd class="num">' + num(Math.round(n.xp.now)) + (xpSpan == null ? ' (top level)' :
          ' <span class="muted">(' + num(Math.ceil(n.xp.to_next)) + ' to level ' + num(n.level + 1) + ')</span>') + '</dd>' +
        '</dl></div>' +
        '<div class="window-body"><h3 class="cmd-group-t">Stats</h3>' +
        '<table class="stats"><thead><tr><th scope="col">Stat</th><th scope="col">Growth</th><th scope="col">Base</th><th scope="col">Effective</th></tr></thead><tbody>' +
        Object.keys(STAT_NAMES).map(k => '<tr><th scope="row">' + esc(STAT_NAMES[k]) + ' <span class="muted">' + k + '</span></th><td>' + WG.growthTag(n.stats[k]) + '</td>' +
          '<td class="num">' + num(n.stats[k].base) + '</td><td class="num">' + num(n.stats[k].effective) + '</td></tr>').join('') +
        '</tbody></table></div>' +
        // Equipment has its own window now (screen_equip.js). Here: what the next rank needs, and the conditions that hold on the character.
        (n.rank_next ? '<div class="window-body"><h3 class="cmd-group-t">Next rank</h3><p>Rank ' + num(n.rank_next.rank) + ' needs:</p>' +
          '<ul class="rows">' + (n.rank_next.needs || []).map(x => '<li class="row-plain stack"><span class="t">' + esc(x) + '</span></li>').join('') + '</ul></div>' : '') +
        ((n.conditions || []).length ? '<div class="window-body"><h3 class="cmd-group-t">Conditions</h3><ul class="rows">' +
          n.conditions.map(c => '<li class="row-plain stack"><span class="t"><b>' + esc(c.label) + '</b><small>' + esc(c.blurb) + '</small></span></li>').join('') +
          '</ul></div>' : '') +
        '<div class="window-body"><h3 class="cmd-group-t">Combat</h3>' +
        '<dl class="facts" aria-label="Combat values">' +
        COMBAT.map(c2 => '<dt>' + esc(c2[1]) + '</dt><dd class="num">' + num(n.combat[c2[0]]) + '</dd>').join('') +
        '<dt>Dodge</dt><dd class="num">' + pct(n.combat.dodge) + '</dd>' +
        '<dt>Critical chance</dt><dd class="num">' + pct(n.combat.crit_chance) + '</dd>' +
        '<dt>Critical damage</dt><dd class="num">' + num(n.combat.crit_damage) + '&times;</dd>' +
        '</dl>' +
        (resist.length ? '<h3 class="cmd-group-t">Resistances</h3><dl class="facts" aria-label="Resistances">' +
          resist.map(t => '<dt>' + esc(WG.pretty(t)) + '</dt><dd class="num">' + pct(n.combat.resist[t]) + '</dd>').join('') + '</dl>' : '') +
        '</div>';
    },
  };
})();
