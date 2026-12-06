/* People met: everyone the character has stood with, filtered by where they are (here, in the party, elsewhere) and by a search. Each row says
   who they are and where they were last seen; "Go to where you last saw them" is a walk (WG.doStep). Someone who has fallen is dimmed and has
   no step. Everything comes from /api/player/people. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const LIMIT = 60;          // the engine's most rows in one answer
  let where = '';           // '' is everyone
  let seq = 0;
  let timer = null;

  function row(p) {
    const tags = [];
    if (p.fallen) tags.push(WG.tag('Fallen', 'foe'));
    else if (p.in_party) tags.push(WG.tag('In your party', 'done'));
    else if (p.here) tags.push(WG.tag('Here', 'dim'));
    const role = [WG.pretty(p.role || ''), p.rank ? 'rank ' + p.rank : '', p.level ? 'level ' + p.level : ''].filter(Boolean).join(' · ');
    const seen = p.last_seen
      ? 'Last seen ' + (p.last_seen.where || 'somewhere') + (p.last_seen.when ? ', ' + p.last_seen.when : '')
      : 'No sighting written down';
    const step = p.fallen ? null : p.step;
    const button = step
      ? '<button type="button" class="btn sm" data-step="' + esc(JSON.stringify(step)) + '" data-fkey="pm-' + esc(p.id) + '" title="' + esc(step.label || '') +
        '" aria-label="' + esc('Go to where you last saw ' + p.name) + '">Go to where you last saw them</button>'
      : '';
    return '<li class="row-plain stack' + (p.fallen ? ' dim' : '') + '"><span class="t"><span class="row-head"><b>' + esc(p.name) + '</b>' +
      tags.join('') + '</span>' +
      (role ? '<small>' + esc(role) + '</small>' : '') +
      (p.look ? '<small>' + esc(p.look) + '</small>' : '') +
      (p.condition ? '<small>' + esc(typeof p.condition === 'string' ? p.condition : p.condition.label || '') + '</small>' : '') +
      '<small>' + esc(seen) + '</small></span>' +
      (button ? '<div class="row-line">' + button + '</div>' : '') + '</li>';
  }
  function errorHtml(message) {
    return WG.empty('The people met could not be read', message || 'Try again in a moment.') +
      '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
  }

  async function load() {
    const n = ++seq;
    const q = $('metQ').value.trim();
    const path = '/api/player/people?player=' + WG.PLAYER + (where ? '&where=' + where : '') + (q ? '&q=' + encodeURIComponent(q) : '') + '&limit=' + LIMIT;
    const j = await WG.getRetry(path);
    if (n !== seq) return;
    if (!j || !j.ok) { $('metRows').innerHTML = errorHtml(j && j.error); $('metCount').textContent = ''; return; }
    WG.keepFocus($('metRows'), () => {
      $('metRows').innerHTML = j.rows && j.rows.length
        ? '<ul class="rows scroll">' + j.rows.map(row).join('') + '</ul>'
        : (!where && !q ? WG.empty('You have not met anyone yet', j.empty || 'People you stand with are written here.')
                        : WG.empty('No one matches', 'Clear the search, or choose All, to see everyone you have met.'));
    });
    $('metCount').textContent = j.rows && j.rows.length
      ? j.rows.length + ' of ' + (j.total != null ? j.total : j.count) + (j.more ? '. Showing the first ' + LIMIT + '; search to narrow it.' : '.')
      : '';
    $('metWhere').querySelectorAll('button[data-where]').forEach(b => b.setAttribute('aria-pressed', b.dataset.where === where ? 'true' : 'false'));
  }

  $('metWhere').addEventListener('click', e => {
    const b = e.target.closest('button[data-where]');
    if (!b || b.dataset.where === where) return;
    where = b.dataset.where;
    load();
  });
  $('metQ').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(load, 250); });
  $('metRows').addEventListener('click', e => {
    if (e.target.closest('button[data-retry]')) { load(); return; }
    const b = e.target.closest('button[data-step]');
    if (!b || b.getAttribute('aria-busy') === 'true') return;
    b.setAttribute('aria-busy', 'true');
    WG.doStep(JSON.parse(b.dataset.step)).then(r => {
      const msg = $('metMsg');
      msg.textContent = r && r.ok && r.text ? r.text : (r && r.error) || '';
      msg.className = 'msg ' + (r && r.ok ? 'good' : 'bad');
    }).finally(() => b.removeAttribute('aria-busy'));
  });

  WG.windowHooks['win-met'] = {open: function () { load(); }};
  WG.screens.met = {onState: function () { if (WG.top() && WG.top().id === 'win-met') return load(); }};
})();
