/* The fall screen. When a character is beaten down to nothing the world stops and the server sends `state.fall` (fall.py): what happened, and the
   chance that this is the end. The player chooses: "Continue your legend" spins a wheel whose end wedge is exactly that chance, or "Fade into
   history" ends the character. The wheel does not decide anything here: the server drew where it stops when the character fell, and sends the
   stop (`roll`, 0 to 1) with the answer; this page only turns the wheel to it. A reload mid-spin shows the outcome, never a second spin.
   It is a native <dialog> that fills the screen and cannot be dismissed (Esc does nothing): the answer is the only way out. It waits its turn,
   as the Level Up card does: never over a fight (and its recap), a dungeon's run card, or a skip under way. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const R = 100, C = 110;          // the wheel's radius, and its centre in a 220 x 220 box
  const SPIN_MS = 4200, TURNS = 5;
  let shown = null;                // the fall on screen
  let busy = false;                // an answer is on its way, or the wheel is turning
  let doneHandler = null;

  function odds(f) { return f.odds || (Math.round(f.percent) + ' in 100'); }
  function point(fraction) {       // a point on the rim, clockwise from the top
    const a = fraction * 2 * Math.PI;
    return [C + R * Math.sin(a), C - R * Math.cos(a)];
  }
  function wheel(f) {
    const c = Math.max(0, Math.min(1, f.chance));
    let end;
    if (c >= 1) end = '<circle cx="' + C + '" cy="' + C + '" r="' + R + '" class="fl-end"/>';
    else if (c <= 0) end = '';
    else {
      const [x, y] = point(c);
      end = '<path class="fl-end" d="M' + C + ' ' + C + ' L' + C + ' ' + (C - R) + ' A' + R + ' ' + R + ' 0 ' + (c > 0.5 ? 1 : 0) + ' 1 ' + x.toFixed(2) + ' ' + y.toFixed(2) + ' Z"/>';
    }
    let ticks = '';
    for (let i = 0; i < 24; i++) {
      const [x1, y1] = point(i / 24);
      const a = i / 24 * 2 * Math.PI, inner = i % 6 === 0 ? 0.86 : 0.93;
      ticks += '<line x1="' + x1.toFixed(2) + '" y1="' + y1.toFixed(2) + '" x2="' + (C + R * inner * Math.sin(a)).toFixed(2) + '" y2="' + (C - R * inner * Math.cos(a)).toFixed(2) + '"/>';
    }
    return '<svg class="fl-wheel" viewBox="0 -16 220 236" role="img" aria-label="A wheel. The end takes ' + esc(odds(f)) + ' of it, and your legend goes on in the rest.">' +
      '<g id="flRotor" class="fl-rotor"><circle cx="' + C + '" cy="' + C + '" r="' + R + '" class="fl-life"/>' + end +
      '<g class="fl-ticks">' + ticks + '</g><circle cx="' + C + '" cy="' + C + '" r="' + R + '" class="fl-rim"/></g>' +
      '<circle cx="' + C + '" cy="' + C + '" r="9" class="fl-hub"/>' +
      '<path class="fl-pointer" d="M' + C + ' 14 L' + (C - 10) + ' -12 L' + (C + 10) + ' -12 Z"/></svg>';
  }

  function html(f) {
    const share = Math.round(f.percent * 10) / 10;
    return '<p class="lab fl-sys">System</p>' +
      '<h2 id="fallTitle" class="fl-title" tabindex="-1">You have fallen</h2>' +
      '<p class="fl-who"><b>' + esc(f.name) + '</b> · ' + esc(f['class']) + ' · Level ' + esc(f.level) + '</p>' +
      '<p id="fallWhere" class="fl-where">' + esc(f.where) + '</p>' +
      (f.pack ? '<p class="fl-pack">' + esc(f.pack) + '</p>' : '') +
      '<div class="fl-stage">' + wheel(f) +
        '<ul class="fl-key" aria-label="What the wheel holds">' +
          '<li><span class="fl-sw end" aria-hidden="true"></span><b>The end</b> <span class="muted">' + esc(odds(f)) + ' (' + esc(share) + '%)</span></li>' +
          '<li><span class="fl-sw life" aria-hidden="true"></span><b>Your legend goes on</b> <span class="muted">the rest</span></li>' +
        '</ul></div>' +
      '<p id="flResult" class="fl-result" role="status" aria-live="polite"></p>' +
      '<div class="fl-acts" id="flActs">' +
        '<button type="button" class="btn primary fl-go" data-choice="continue"><span class="fl-b">Continue your legend</span><small>Spin the wheel. ' + esc(odds(f)) + ' that this is the end.</small></button>' +
        '<button type="button" class="btn danger fl-go" data-choice="fade"><span class="fl-b">Fade into history</span><small>' + esc(f.name) + ' dies. Their story goes into the world’s history.</small></button>' +
      '</div>';
  }

  // Whether something else has the player's attention: a fight or a room question (and its recap), a card, a skip under way.
  function blocked() {
    if (WG.combatActive || WG.pendingRunCard || WG.skipBusy) return true;
    return ['runDialog', 'classDialog', 'loadDialog', 'levelDialog', 'lootDialog'].some(id => { const d = $(id); return d && d.open; });
  }

  WG.tryFall = function () {
    const f = WG.state && WG.state.fall;
    const dlg = $('fallDialog');
    if (!f || !dlg || dlg.open || busy || blocked() || WG.mode() !== 'play') return;
    shown = f;
    $('fallBody').innerHTML = html(f);
    dlg.showModal();
    const first = dlg.querySelector('[data-choice="continue"]');
    if (first) first.focus();
  };

  function reduced() { return window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches; }

  function say(text, cls) {
    const el = $('flResult');
    if (!el) return;
    el.className = 'fl-result ' + (cls || '');
    el.textContent = text;
  }

  function finish(f, answer) {
    const acts = $('flActs');
    const name = f.name;
    const died = !!answer.died;
    const fade = answer.choice === 'fade';
    const stop = Math.round((answer.roll || 0) * 1000) / 10;
    const title = $('fallTitle');
    if (title) { title.textContent = died ? 'Your legend ends' : 'Your legend goes on'; title.classList.toggle('lived', !died); title.classList.toggle('ended', died); }
    say(died
      ? (fade ? name + ' fades into history.' : 'The wheel stopped at ' + stop + '%, inside the end. ' + name + ' fades into history.')
      : 'The wheel stopped at ' + stop + '%, outside the end. ' + name + ' lives, at one hit point.', died ? 'bad' : 'good');
    acts.innerHTML = '<button type="button" class="btn ' + (died ? 'quiet' : 'primary') + ' fl-next" id="flNext">' + 'Go on' + '</button>';
    const next = $('flNext');
    next.addEventListener('click', () => $('fallDialog').close());
    next.focus();
    busy = false;
  }

  async function choose(choice) {
    const f = shown;
    if (!f || busy) return;
    busy = true;
    const buttons = document.querySelectorAll('#flActs button');
    buttons.forEach(b => { b.disabled = true; });
    say(choice === 'continue' ? 'The wheel is turning.' : '', '');
    const j = await WG.post('/api/player/fall', {player: WG.PLAYER, choice});
    if (!j || !j.ok) {
      busy = false;
      buttons.forEach(b => { b.disabled = false; });
      say('', '');
      WG.toast('Could not answer', (j && j.error) || '', 'err');
      return;
    }
    if (choice === 'fade') { finish(f, j); return; }
    const rotor = $('flRotor');
    if (!rotor || reduced()) { finish(f, j); return; }
    // The wheel turns clockwise a few times and stops with `roll` under the pointer at the top: the end wedge starts there and runs clockwise.
    const stopAt = TURNS * 360 - (j.roll || 0) * 360;
    rotor.style.transition = 'transform ' + SPIN_MS + 'ms cubic-bezier(0.15, 0.62, 0.12, 1)';
    requestAnimationFrame(() => requestAnimationFrame(() => { rotor.style.transform = 'rotate(' + stopAt.toFixed(2) + 'deg)'; }));
    setTimeout(() => finish(f, j), SPIN_MS + 150);
  }

  async function closed() {
    if (busy) return;
    shown = null;
    if (WG.state) WG.state.fall = null;   // answered: the stale state must not bring the screen back before the refresh lands
    await WG.refresh();    // a death: the creation screen with the fallen note; a life: the character, carried out
    setTimeout(() => { if (WG.tryLevelUp) WG.tryLevelUp(); }, 0);
  }

  document.addEventListener('click', e => {
    const b = e.target.closest && e.target.closest('#fallDialog [data-choice]');
    if (b && !b.disabled) choose(b.dataset.choice);
  });
  const dlg = $('fallDialog');
  if (dlg) {
    dlg.addEventListener('cancel', e => e.preventDefault());   // the answer is the only way out
    dlg.addEventListener('close', closed);
  }
  ['runDialog', 'classDialog', 'loadDialog', 'levelDialog', 'lootDialog'].forEach(id => { const d = $(id); if (d) d.addEventListener('close', () => setTimeout(WG.tryFall, 0)); });
  setInterval(WG.tryFall, 600);

  WG.screens.fall = {onState: function () { WG.tryFall(); }};
})();
