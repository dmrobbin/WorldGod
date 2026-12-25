/* The fight screen's popover: one shared box for every hover, focus or tap note (a fighter, a target, an action). It lives on <body>, so no window edge
   can clip it, and it is opaque and above everything. Anything with data-pop opens it: on mouse hover, on keyboard focus (focus-visible only, so a click
   does not leave it open), and on a tap. It closes on mouse out, blur, Esc, or a tap elsewhere.
   On desktop it goes above the thing, below it, or beside it, whichever covers no other fighter (a box or a strip entry); if none is clear, the one
   that covers least. On a phone (760 px and below) it is a bottom sheet instead: full width, fixed to the bottom above the menu bar (when one is
   showing), with a Close button; if the sheet would sit on the tapped thing, the page scrolls so that stays clear above it.
   The words come from screen_combat.js: it sets WG.fxTip.provider = ref => html (or null for nothing to say). */
(function () {
  'use strict';
  const WG = window.WG;

  const tip = document.createElement('div');
  tip.className = 'fx-tip'; tip.id = 'fxTip'; tip.setAttribute('role', 'tooltip'); tip.hidden = true;
  document.body.appendChild(tip);
  let owner = null, mode = '', html = '', last = '', raf = 0, lastTouch = 0;
  const sheetMq = window.matchMedia('(max-width: 760px)');
  const isSheet = () => sheetMq.matches;

  // The height of a bar along the foot of the page when there is one (the rail sits at the side on a desktop and is away in a fight, so this is 0 there).
  function navH() {
    const n = document.getElementById('rail');
    if (!n || n.hidden) return 0;
    const b = n.getBoundingClientRect();
    return b.height > 0 && b.width > window.innerWidth * 0.9 && b.bottom >= window.innerHeight - 1 && b.top < window.innerHeight ? Math.round(window.innerHeight - b.top) : 0;
  }
  function fill() {
    const sh = isSheet();
    tip.setAttribute('role', sh ? 'dialog' : 'tooltip');
    if (sh) tip.setAttribute('aria-label', 'Details'); else tip.removeAttribute('aria-label');
    tip.innerHTML = html + (sh ? '<button type="button" class="btn sm fx-tip-x">Close</button>' : '');
  }
  const content = ref => (WG.fxTip && WG.fxTip.provider ? WG.fxTip.provider(ref) : null);

  function place() {
    if (!owner) return;
    const r = owner.getBoundingClientRect(), vw = document.documentElement.clientWidth, vh = window.innerHeight, gap = 8, edge = 8;
    const sheet = isSheet();
    if (sheet !== tip.classList.contains('sheet')) { tip.classList.toggle('sheet', sheet); fill(); }
    if (sheet) {   // CSS places the sheet; here we only make room under the page so the thing can scroll clear of it
      tip.style.left = ''; tip.style.top = ''; tip.style.maxHeight = '';
      document.documentElement.style.setProperty('--sheet-bottom', navH() + 'px');
      document.body.style.paddingBottom = (tip.offsetHeight + navH()) + 'px';
      tip.dataset.side = 'sheet';
      return;
    }
    document.body.style.paddingBottom = '';
    if (r.bottom < 0 || r.top > vh) { close(); return; }
    tip.style.maxHeight = ''; tip.style.left = '0px'; tip.style.top = '0px';
    const pw = tip.offsetWidth, ph = tip.offsetHeight;
    const pop = owner.dataset.pop || '', ownKey = pop.indexOf('unit:') === 0 ? pop.slice(5) : null;
    const avoid = [...document.querySelectorAll('#view-combat .unit, #combatOrder li')]
      .filter(el => el.dataset.key !== ownKey && !el.contains(owner) && !owner.contains(el))
      .map(el => el.getBoundingClientRect()).filter(b => b.bottom > 0 && b.top < vh);
    const clampX = x => Math.min(Math.max(edge, x), Math.max(edge, vw - pw - edge));
    const clampY = y => Math.min(Math.max(edge, y), Math.max(edge, vh - ph - edge));
    const cands = [
      {n: 'above', l: clampX(r.left + 12), t: r.top - gap - ph}, {n: 'below', l: clampX(r.left + 12), t: r.bottom + gap},
      {n: 'right', l: r.right + gap, t: clampY(r.top)}, {n: 'left', l: r.left - gap - pw, t: clampY(r.top)}
    ].map(c => {
      c.fit = c.l >= edge && c.t >= edge && c.l + pw <= vw - edge && c.t + ph <= vh - edge;
      c.cover = avoid.reduce((a, b) => a + Math.max(0, Math.min(c.l + pw, b.right) - Math.max(c.l, b.left)) * Math.max(0, Math.min(c.t + ph, b.bottom) - Math.max(c.t, b.top)), 0);
      return c;
    });
    const ok = cands.filter(c => c.fit);
    let best;
    if (ok.length) best = ok.reduce((a, c) => (c.cover < a.cover ? c : a));
    else {   // nothing fits whole: take the roomier side and let the box scroll inside
      const above = r.top - gap - edge, below = vh - r.bottom - gap - edge;
      best = above >= below ? {l: clampX(r.left + 12), t: edge, h: above} : {l: clampX(r.left + 12), t: r.bottom + gap, h: below};
      if (best.h < ph) tip.style.maxHeight = Math.max(60, best.h) + 'px';
      if (above >= below) best.t = Math.max(edge, r.top - gap - Math.min(ph, Math.max(60, best.h)));
    }
    tip.style.left = Math.round(best.l) + 'px'; tip.style.top = Math.round(best.t) + 'px';
    tip.dataset.side = best.n || 'fallback';
  }
  // Sheet mode: if the sheet would sit on the thing, scroll the page so it is clear above the sheet.
  function clear() {
    const r = owner.getBoundingClientRect(), vh = window.innerHeight, top = vh - navH() - tip.offsetHeight;   // not the sheet's own rect: it is mid-slide as it opens
    if (r.bottom > top - 8) window.scrollBy({top: r.bottom - (top - 8), behavior: 'instant'});
    else if (r.top < 8) window.scrollBy({top: r.top - 8, behavior: 'instant'});
  }
  function undescribe() { if (owner && owner.dataset.tipDesc) { owner.removeAttribute('aria-describedby'); delete owner.dataset.tipDesc; } }
  function open(el, how) {
    const h = content(el.dataset.pop);
    if (h == null) { close(); return; }
    if (owner && owner !== el) undescribe();
    owner = el;
    if (!el.hasAttribute('aria-describedby')) { el.setAttribute('aria-describedby', 'fxTip'); el.dataset.tipDesc = '1'; }
    mode = how; html = h; tip.hidden = false; tip.classList.toggle('sheet', isSheet()); fill(); last = ''; place();
    if (isSheet()) clear();
    if (!raf) raf = requestAnimationFrame(watch);
  }
  // While it is open, follow the thing if the page moves under it (scrolling, the command window redrawing, a log line arriving).
  function watch() {
    if (!owner) { raf = 0; return; }
    const r = owner.getBoundingClientRect(), k = [r.left, r.top, r.width, r.height, window.innerHeight, window.innerWidth].join();
    if (k !== last) { last = k; place(); }
    raf = requestAnimationFrame(watch);
  }
  function close() { undescribe(); tip.hidden = true; owner = null; mode = ''; document.body.style.paddingBottom = ''; }
  // The thing's words changed (a hit point, a status, the chosen target): say them again.
  function sync() {
    if (!owner) return;
    if (!document.body.contains(owner)) { close(); return; }
    const h = content(owner.dataset.pop);
    if (h == null) { close(); return; }
    html = h; fill(); place();
  }
  const popAt = n => (n && n.closest) ? n.closest('[data-pop]') : null;

  document.addEventListener('pointerover', e => {
    if (e.pointerType !== 'mouse' && e.pointerType !== 'pen') return;
    if (isSheet() || Date.now() - lastTouch < 800) return;   // a phone-width window opens it by tap; and the mouse events a browser fakes after a tap are ignored
    const t = popAt(e.target); if (t && t !== owner) open(t, 'hover');
  });
  document.addEventListener('pointerout', e => {
    if (mode !== 'hover' || !owner || !owner.contains(e.target)) return;
    if (e.relatedTarget && owner.contains(e.relatedTarget)) return;
    close();
  });
  document.addEventListener('focusin', e => { const t = popAt(e.target); if (t && e.target.matches(':focus-visible') && t !== owner) open(t, 'focus'); });
  document.addEventListener('focusout', e => {
    if (mode === 'touch') return;
    if (owner && owner.contains(e.target) && !(e.relatedTarget && owner.contains(e.relatedTarget))) close();
  });
  document.addEventListener('keydown', e => { if (e.key === 'Escape' && owner) close(); });
  document.addEventListener('pointerdown', e => {
    if ((e.pointerType === 'mouse' || e.pointerType === 'pen') && !isSheet()) return;
    if (tip.contains(e.target)) return;   // a tap on the sheet itself (its Close button handles its own)
    if (e.pointerType !== 'mouse') lastTouch = Date.now();
    const t = popAt(e.target);
    if (t && t.dataset.popTouch !== 'no') { if (t !== owner) open(t, 'touch'); } else close();
  }, true);
  tip.addEventListener('click', e => { if (e.target.closest('.fx-tip-x')) close(); });
  window.addEventListener('scroll', () => place(), true);
  window.addEventListener('resize', () => place());

  WG.fxTip = {provider: null, close: close, sync: sync, isOpen: () => !!owner};
})();
