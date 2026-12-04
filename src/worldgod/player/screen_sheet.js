/* The character sheet (Status). It shows what the state endpoint reports about the character. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;

  WG.screens.sheet = {
    onState: function (state) {
      const c = state.character;
      if (!c) { $('sheet').innerHTML = ''; return; }
      $('sheet').innerHTML =
        '<div class="window-body"><p><strong>' + esc(c.name) + '</strong>, ' + esc(c.cls) + ', level ' + esc(c.level) + ' in ' + esc(c.region) +
        '. Power ' + esc(c.power) + ', coin ' + esc(c.wealth) + '.</p></div>' +
        '<dl class="facts" aria-label="Character">' +
        '<dt>Name</dt><dd>' + esc(c.name) + '</dd>' +
        '<dt>Class</dt><dd>' + esc(c.cls) + '</dd>' +
        '<dt>Level</dt><dd class="num">' + esc(c.level) + '</dd>' +
        '<dt>Region</dt><dd>' + esc(c.region) + '</dd>' +
        '<dt>Power</dt><dd class="num">' + esc(c.power) + '</dd>' +
        '<dt>Coin</dt><dd class="num">' + esc(c.wealth) + '</dd></dl>' +
        '<div class="window-body"><p class="hint">Stats, derived values and equipment are shown here once the game reports them to this page.</p></div>';
    },
  };
})();
