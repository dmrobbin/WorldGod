/* Log: the story of the character, newest first, in days. A kind filter and a search narrow it; Load earlier reads the next page from the
   engine's cursor ("next"). Everything comes from /api/player/log. The first page is re-read while the window is open (and nothing has been
   loaded earlier), so a new line shows at once. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const LIMIT = 60;          // the engine's most lines in one answer
  let days = [];             // loaded so far, newest first: [{label, lines: [{clock, kind, group, text}]}]
  let next = null;           // the cursor for Load earlier
  let more = false;
  let pages = 0;             // how many pages are loaded; live refresh only while there is just the first
  let emptyText = '';        // the engine's words for an empty log (or an empty search)
  let seq = 0;               // a slow answer for an old filter is dropped
  let timer = null;
  let fallenNote = null;     // the character's fallen note, when the log carries one (read with the first page)

  function lineHtml(l) {
    return '<li class="log-line"><span class="num log-clock">' + esc(l.clock) + '</span><span class="log-text">' + esc(l.text) + '</span></li>';
  }
  function dayHtml(d) {
    return '<section class="log-day"><h3 class="cmd-group-t">' + esc(d.label) + '</h3><ol class="log-lines">' + d.lines.map(lineHtml).join('') + '</ol></section>';
  }
  function lineCount() { return days.reduce((a, d) => a + d.lines.length, 0); }
  function filtered() { return $('logQ').value.trim() !== '' || $('logKind').value !== 'all'; }

  function draw(failure) {
    const box = $('logDays');
    if (failure && !days.length) {
      box.innerHTML = WG.empty('The log could not be read', failure) + '<p><button type="button" class="btn sm" data-retry>Try again</button></p>';
    } else if (!days.length) {
      box.innerHTML = WG.empty(filtered() ? 'Nothing matches' : 'Nothing has happened yet', emptyText || 'Choose something to do and it is written here.');
    } else {
      box.innerHTML = days.map(dayHtml).join('');
    }
    if (fallenNote) box.insertAdjacentHTML('afterbegin', WG.fallenCard(fallenNote));
    $('logCount').textContent = days.length ? lineCount() + (lineCount() === 1 ? ' line' : ' lines') + (more ? ', with earlier ones to load' : '') : '';
    $('logMore').hidden = !more;
    $('logMore').disabled = false;
  }

  function url(before) {
    const q = $('logQ').value.trim();
    return '/api/player/log?player=' + WG.PLAYER + '&kind=' + encodeURIComponent($('logKind').value) +
      (q ? '&q=' + encodeURIComponent(q) : '') + '&limit=' + LIMIT + (before != null ? '&before=' + encodeURIComponent(before) : '');
  }

  // Newer pages come first, so an older page appends; a day split across two pages joins its earlier half.
  function merge(list) {
    list.forEach(d => {
      const last = days[days.length - 1];
      if (last && last.label === d.label) last.lines = last.lines.concat(d.lines);
      else days.push({label: d.label, lines: d.lines.slice()});
    });
  }

  // earlier: false reads the first page again (a new filter, a refresh); true reads the page before the last one loaded.
  async function load(earlier) {
    const n = ++seq;
    if (!earlier) $('logMsg').textContent = '';
    const j = await WG.getRetry(url(earlier ? next : null));
    if (n !== seq) return;
    if (!j || !j.ok) {
      const text = (j && j.error) || 'Try again in a moment.';
      if (days.length) {   // keep what is loaded; say why the earlier lines did not come
        $('logMsg').textContent = text;
        $('logMsg').className = 'msg bad';
        $('logMore').disabled = false;
      } else {
        draw(text);
      }
      return;
    }
    if (!earlier) { days = []; pages = 0; fallenNote = j.fallen || null; }
    merge(j.days || []);
    pages += 1;
    more = !!j.more;
    next = j.next == null ? null : j.next;
    emptyText = j.empty || '';
    $('logMsg').textContent = '';
    WG.keepFocus($('logDays'), () => draw(null));
  }

  $('logKind').addEventListener('change', () => load(false));
  $('logQ').addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(() => load(false), 250); });
  $('logMore').addEventListener('click', async () => {
    $('logMore').disabled = true;
    await load(true);
  });
  $('logDays').addEventListener('click', e => { if (e.target.closest('button[data-retry]')) load(false); });

  WG.windowHooks['win-log'] = {open: function () { load(false); }};
  WG.screens.log = {onState: function () {
    if (WG.top() && WG.top().id === 'win-log' && pages <= 1) return load(false);
  }};
})();
