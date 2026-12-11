/* Help: a searchable glossary of the game's words, the Keys this page answers to, and how-to guides. A word opens on its own card, with
   "See also" links to the words it is tied to. Everything comes from /api/player/help (q filters; term opens a word). */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let term = '';            // the word open on its own card, or '' for the list
  let timer = null;

  function termCard(t) {
    return '<div class="help-term">' +
      '<p><button type="button" class="btn sm" data-back data-fkey="help-back">All of help</button></p>' +
      '<h3 class="window-head" id="helpTermH" tabindex="-1">' + esc(t.label) + '</h3>' +
      '<p>' + esc(t.text || '') + '</p>' +
      (t.see && t.see.length
        ? '<p class="lab">See also</p><div class="row-line">' + t.see.map(s =>
            '<button type="button" class="btn sm" data-term="' + esc(s.id) + '" data-fkey="see-' + esc(s.id) + '">' + esc(s.label) + '</button>').join('') + '</div>'
        : '') +
      '</div>';
  }
  function keysTable(keys) {
    return '<table class="cmp keys"><caption class="vh">Keys this page answers to</caption>' +
      '<thead><tr><th scope="col">Key</th><th scope="col">What it does</th></tr></thead><tbody>' +
      keys.map(k => '<tr><th scope="row"><kbd>' + esc(k.keys) + '</kbd></th><td>' + esc(k.does) + '</td></tr>').join('') + '</tbody></table>';
  }
  // Every command a player has, from the engine (help.commands, filtered by the search there). A command with no written help shows its name only.
  function commandsHtml(j) {
    const list = j.commands || [];
    if (!list.length) return '';
    const head = 'Commands' + (j.commands_total != null && j.commands_total !== list.length ? ' (' + list.length + ' of ' + j.commands_total + ')' : '');
    return '<h3 class="cmd-group-t">' + esc(head) + '</h3><ul class="rows">' + list.map(c =>
      '<li class="row-plain stack"><span class="t"><b>' + esc(c.verb) + '</b>' + (c.written && c.help ? '<small>' + esc(c.help) + '</small>' : '') + '</span></li>').join('') + '</ul>';
  }
  function listView(j, q) {
    // The engine filters the words but not the keys or the how-to guides, so a search filters those here (all are shown when there is no search).
    const keys = (j.keys || []).filter(k => !q || (k.keys + ' ' + k.does).toLowerCase().indexOf(q) >= 0);
    const howto = (j.howto || []).filter(h => !q || (h.label + ' ' + (h.steps || []).join(' ')).toLowerCase().indexOf(q) >= 0);
    const terms = j.terms || [];
    const commands = commandsHtml(j);
    if (!keys.length && !howto.length && !terms.length && !commands) {
      return WG.empty('Nothing in help matches', j.empty || 'Try one word, such as rank or party.');
    }
    return (keys.length ? '<h3 class="cmd-group-t">Keys</h3>' + keysTable(keys) : '') +
      (howto.length ? '<h3 class="cmd-group-t">How to</h3>' + howto.map(h =>
        '<details class="howto"><summary>' + esc(h.label) + '</summary><ol>' + (h.steps || []).map(s => '<li>' + esc(s) + '</li>').join('') + '</ol></details>').join('') : '') +
      commands +
      (terms.length ? '<h3 class="cmd-group-t">Words' + (j.count != null && j.total != null && j.count !== j.total ? ' (' + j.count + ' of ' + j.total + ')' : '') + '</h3>' +
        '<ul class="rows scroll">' + terms.map(t =>
          '<li><button type="button" class="row-btn no-icon" data-term="' + esc(t.id) + '" data-fkey="w-' + esc(t.id) + '"><span class="t"><b>' + esc(t.label) +
          '</b><small>' + esc(t.text || '') + '</small></span><span class="go"><span class="txt">Open</span>' + WG.icon('next') + '</span></button></li>').join('') + '</ul>' : '');
  }

  async function load(focusTerm) {
    const n = ++seq;
    const q = $('helpQ').value.trim();
    const path = '/api/player/help?player=' + WG.PLAYER + (q ? '&q=' + encodeURIComponent(q) : '') + (term ? '&term=' + encodeURIComponent(term) : '');
    const j = await WG.getRetry(path);
    if (n !== seq) return;
    if (!j || !j.ok) {
      $('helpBody').innerHTML = WG.empty('Help could not be read', (j && j.error) || 'Try again in a moment.') +
        '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
      return;
    }
    WG.keepFocus($('helpBody'), () => {
      $('helpBody').innerHTML = j.term && term ? termCard(j.term) : listView(j, q.toLowerCase());
    });
    if (focusTerm) { const h = $('helpTermH'); if (h) h.focus({preventScroll: true}); }
  }

  $('helpBody').addEventListener('click', e => {
    if (e.target.closest('button[data-retry]')) { load(); return; }
    if (e.target.closest('button[data-back]')) { term = ''; load(); return; }
    const t = e.target.closest('button[data-term]');
    if (t) { term = t.dataset.term; load(true); }
  });
  $('helpQ').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => { term = ''; load(); }, 250); });

  WG.windowHooks['win-help'] = {open: function () { term = ''; load(); }};
  WG.windowHooks['win-help'].back = function () { if (!term) return false; term = ''; load(); return true; };
})();
