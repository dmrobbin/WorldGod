/* Class: a human's class window. The class and the level reached in it, how its stats grow, what it is trained in, the classes it leads to with what each still needs,
   and the whole tree with the character's place in it. Everything comes from /api/player/class (session.class_view); the page works nothing out. A monster has the
   Species window in this place. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  let seq = 0;
  let data = null;
  const TIER = {basic: 'Basic', advanced: 'Advanced', epic: 'Epic'};

  function stepHtml(s) {
    return '<li class="sp-choice' + (s.ready ? ' is-ready' : '') + '"><div class="sp-head"><b>' + esc(s.label) + '</b> <small class="muted">' + esc(TIER[s.tier] || s.tier) + '</small> ' +
      (s.ready ? WG.tag('Ready', 'done') : WG.tag('Not yet', 'dim')) + '</div>' +
      (s.description ? '<p class="muted">' + esc(s.description) + '</p>' : '') +
      '<ul class="sp-needs" aria-label="What ' + esc(s.label) + ' needs">' + s.needs.map(n => '<li class="' + (n.met ? 'met' : 'unmet') + '"><span class="mk" aria-hidden="true">' + (n.met ? '✓' : '·') + '</span> ' + esc(n.text) +
        (n.have != null && !n.met ? ' <span class="muted">(you have ' + esc(n.have) + ')</span>' : '') + '<span class="vh">' + (n.met ? ' (met)' : ' (not yet)') + '</span></li>').join('') + '</ul>' +
      (s.growth ? '<p class="muted"><span class="lab">Growth</span> ' + WG.growthStrip(s.growth) + '</p>' : '') + '</li>';
  }

  // The oath sworn at the Sacred Rite (sacred.oath_view), or nothing: who it is to, and her favour as a word and a number on its scale.
  function oathHtml(o) {
    if (!o) return '';
    const n = Number(o.favour) || 0;
    const signed = (n > 0 ? '+' : '') + n.toFixed(0);
    return '<div class="window-body"><h3 class="cmd-group-t">Oath</h3><dl class="facts" aria-label="Oath">' +
      '<dt>Sworn to</dt><dd>' + esc(o.goddess) + ' <span class="muted">(' + esc(WG.pretty(o.side)) + ')</span></dd>' +
      '<dt>Her favour</dt><dd>' + esc(o.word) + ', ' + esc(signed) + ' <span class="muted">of ' + esc(o.cap) + ' either way</span></dd></dl>' +
      '<p class="muted">Acts of her side raise her favour; acts of the other side lower it twice as much. It drifts back toward nothing a day at a time.</p></div>';
  }

  function draw() {
    const box = $('yourClass');
    if (!data) { box.innerHTML = '<div class="window-body"><p class="hint">Loading...</p></div>'; return; }
    const d = data;
    const families = (d.families && d.families.length ? d.families : [d.family]).filter(Boolean).map(WG.pretty).join(' and ');
    const facts = [['Tier', TIER[d.tier] || d.tier], [d.families && d.families.length > 1 ? 'Families' : 'Family', families], ['Level in this class', String(d.class_level)],
                   ['Trained in', (d.trained_in || []).join(', ')]].filter(f => f[1] !== '' && f[1] != null);
    box.innerHTML =
      '<div class="window-body"><p><strong>' + esc(d.label) + '</strong>, level ' + esc(d.level) + '.</p>' +
      (d.description ? '<p class="muted">' + esc(d.description) + '</p>' : '') +
      (d.growth ? '<p><span class="lab">Growth</span> ' + WG.growthStrip(d.growth) + '</p>' : '') +
      '<dl class="facts" aria-label="Class">' + facts.map(f => '<dt>' + esc(f[0]) + '</dt><dd>' + esc(f[1]) + '</dd>').join('') + '</dl></div>' +
      oathHtml(d.oath) +
      '<div class="window-body"><h3 class="cmd-group-t">Where this class leads</h3>' +
      (d.steps.length ? '<ul class="sp-choices">' + d.steps.map(stepHtml).join('') + '</ul>' + (d.steps.some(s => s.ready) ? '<p class="msg good" role="status">A class is open to you. Learn it at the guild hall or a trainer.</p>' : '')
        : '<p class="hint">Nothing further. This is the last class of its line.</p>') + '</div>' +
      '<div class="window-body" id="yourClassTree"></div>';
    const el = $('yourClassTree');
    if (d.tree && WG.classTree) WG.classTree.mount(el, d.tree, {title: 'Where ' + d.label + ' sits'});
  }

  async function load() {
    if (WG.isMonster()) return;
    const mine = ++seq;
    let j;
    try { j = await WG.get('/api/player/class?player=' + WG.PLAYER); } catch (error) { j = {error: 'The game did not answer. Is the studio still running?'}; }
    if (mine !== seq) return;
    if (j.error) { $('yourClass').innerHTML = '<div class="window-body">' + WG.empty('Your class could not be read', j.error) + '</div>'; return; }
    data = j;
    WG.keepFocus($('yourClass'), draw);
  }

  WG.windowHooks['win-class'] = {open: function () { data = null; draw(); return load(); }};
  WG.screens.yourclass = {onState: function () { if (WG.top() && WG.top().id === 'win-class') return load(); }};
})();
