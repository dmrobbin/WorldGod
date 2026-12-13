/* The place map on the Main screen: where the character stands, drawn from location.map (placemap.py). The server decides who sits in
   which slot; this file scales the slots to a drawing and draws them. A town is its places round the square; open country is the sites
   of the zone and the four routes out; the edge buttons walk to the neighbouring country. The map and the list are one thing: pointing at
   a tile lights its row, and the other way round. The List view is the same places as plain rows, for anyone who would rather read them.
   Both drawings (wide for the desktop, tall for a phone) are in the page and the style sheet shows one. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$, esc = WG.esc;
  const KEY = 'worldgod.mapview';
  let view = 'map';
  try { view = localStorage.getItem(KEY) === 'list' ? 'list' : 'map'; } catch (e) { /* storage is off: the map */ }

  const ICON = {trainer_hall: 'book', hall: 'scroll', guild_hall: 'users', barracks: 'shield', temple: 'temple', workshop: 'flask', smithy: 'anvil',
    infirmary: 'heart', market: 'bag', inn: 'bed', gate: 'exit', square: 'pin', outskirts: 'road', shrine: 'temple', mouth: 'skull',
    town: 'pin', dungeon: 'skull', landmark: 'pin'};
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  const n1 = v => Math.round(v * 10) / 10;
  const cut = (x, y, w, h, c) => [[x + c, y], [x + w, y], [x + w, y + h - c], [x + w - c, y + h], [x, y + h], [x, y + c]].map(p => n1(p[0]) + ',' + n1(p[1])).join(' ');
  const pad = h => String(h % 24).padStart(2, '0') + ':00';
  // The same words the lists use for hours.
  function hoursText(t) {
    return t.opens % 24 === t.closes % 24 || (t.opens === 0 && t.closes >= 24) ? 'open all day' : 'open ' + pad(t.opens) + ' to ' + pad(t.closes);
  }
  // A font that fits `text` in `avail` units of width (a monospace glyph is about 0.68 em with the letter spacing).
  const fit = (text, avail, f) => n1(clamp(avail / (Math.max(1, text.length) * 0.68), 8.5, f));
  // A small seeded stream for the decoration, so a place looks the same every time it is drawn.
  function stream(seed) {
    let a = (seed >>> 0) || 1;
    return () => { a = (a + 0x6D2B79F5) >>> 0; let t = a; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  }
  const busy = loc => (loc.shift ? WG.shiftReason(loc) : '') || (loc.trip ? 'You are on the road.' : '') || (loc.asleep ? 'You are asleep.' : '');
  const goalId = () => { const g = WG.state && WG.state.goal && WG.state.goal.step; return g && g.kind === 'move' && g.to ? g.to.id : null; };

  // ---- Town ------------------------------------------------------------------------------------------------------------
  function townSvg(m, mode, st) {
    const lay = m.layouts[mode], wide = mode === 'wide';
    const W = wide ? 760 : 288, H = wide ? clamp(lay.rows * 100, 300, 540) : clamp(lay.rows * 56, 260, 460);
    const cw = W / lay.cols, ch = H / lay.rows, f1 = wide ? 17 : 11, f2 = wide ? 13.5 : 10, ic = wide ? 16 : 13, cc = wide ? 9 : 7;
    const byId = {};
    m.tiles.forEach(t => { byId[t.id] = t; });
    const tileBox = (t, big) => {
      const a = lay.at[t.id], cx = (a[0] + .5) * cw, cy = (a[1] + .5) * ch;
      const w = wide ? Math.min(cw - (big ? 12 : 16), big ? 170 : 158) : cw - 8, h = wide ? Math.min(ch - (big ? 8 : 18), big ? 110 : 74) : Math.min(ch - (big ? 6 : 8), big ? 54 : 48);
      return {x: cx - w / 2, y: cy - h / 2, w: w, h: h, cx: cx, cy: cy};
    };
    const out = ['<svg class="pm-svg" viewBox="0 0 ' + W + ' ' + H + '" role="group" aria-label="Map of ' + esc(m.title) + '. Every place on it is also in the list." preserveAspectRatio="xMidYMid meet">'];
    out.push('<defs><pattern id="grass-' + mode + '" width="10" height="10" patternUnits="userSpaceOnUse"><path d="M2 8l2-4 2 4M7 3l1-2 1 2" stroke="#3fb3a0" stroke-opacity=".35" fill="none" stroke-width=".8"/></pattern></defs>');
    const r = stream(m.seed);
    out.push('<g class="pm-contours" aria-hidden="true">' + [0, 1].map(k => {
      const y = (k ? 0.1 : 0.04) * H + r() * 8, y2 = H * (k ? 0.94 : 0.9) + r() * 10;
      return '<path d="M-10 ' + n1(y) + 'C' + n1(W * .15) + ' ' + n1(y + 30) + ' ' + n1(W * .3) + ' ' + n1(y - 30) + ' ' + n1(W * .5) + ' ' + n1(y) + 'S' + n1(W * .85) + ' ' + n1(y + 30) + ' ' + (W + 10) + ' ' + n1(y - 4) + '"/>' +
        '<path d="M-10 ' + n1(y2) + 'C' + n1(W * .15) + ' ' + n1(y2 - 30) + ' ' + n1(W * .3) + ' ' + n1(y2 + 30) + ' ' + n1(W * .5) + ' ' + n1(y2) + 'S' + n1(W * .85) + ' ' + n1(y2 - 30) + ' ' + (W + 10) + ' ' + n1(y2 + 4) + '"/>';
    }).join('') + '</g>');
    out.push('<polygon class="pm-wall" aria-hidden="true" points="' + cut(wide ? 12 : 3, wide ? 12 : 3, W - (wide ? 24 : 6), H - (wide ? 24 : 6), wide ? 30 : 18) + '"/>');
    out.push('<g class="pm-roads" aria-hidden="true">' + lay.roads.map(l => '<path d="M' + n1(l[0] * cw) + ' ' + n1(l[1] * ch) + 'L' + n1(l[2] * cw) + ' ' + n1(l[3] * ch) + '"/>').join('') + '</g>');
    const goal = st.goal;
    const aria = t => {
      const bits = [t.name, (t.kind === 'outskirts' ? 'the fields' : t.label.toLowerCase())];
      if (t.here) bits.push('you are here'); else bits.push(t.time ? t.time.label + ' away' : '');
      bits.push(t.kind === 'square' || t.kind === 'gate' || t.kind === 'outskirts' ? '' : (t.open ? hoursText(t) : 'closed now, opens ' + pad(t.opens)));
      if (t.id === goal) bits.push('your goal');
      return bits.filter(Boolean).join(', ');
    };
    const g = (t, cls, inner) => '<g class="pm-place' + cls + (t.id === goal ? ' goal' : '') + '" tabindex="0" role="' + (t.here ? 'img' : 'link') + '" aria-label="' + esc(aria(t)) + '" data-id="' + esc(t.id) +
      '" data-fkey="pm-' + esc(mode + t.id) + '">' + inner + '</g>';
    const youAt = (cx, cy, rr) => '<circle class="pm-you" cx="' + n1(cx) + '" cy="' + n1(cy) + '" r="' + (rr - 6) + '"/><circle class="pm-you-ring" cx="' + n1(cx) + '" cy="' + n1(cy) + '" r="' + rr + '"/>';
    m.tiles.forEach(t => {
      const b = tileBox(t, t.kind === 'square');
      if (t.kind === 'square') {
        out.push(g(t, t.here ? ' here' : '', '<polygon points="' + cut(b.x, b.y, b.w, b.h, 12) + '"/>' +
          '<text class="pm-t" x="' + n1(b.cx) + '" y="' + n1(b.cy - (t.here ? (wide ? 16 : 10) : -4)) + '" text-anchor="middle" style="font-size:' + f1 + 'px">SQUARE</text>' +
          (t.here ? youAt(b.cx, b.cy + (wide ? 6 : 3), wide ? 11 : 8) + '<text class="pm-s" x="' + n1(b.cx) + '" y="' + n1(b.cy + (wide ? 32 : 20)) + '" text-anchor="middle" style="font-size:' + f2 + 'px">YOU ARE HERE</text>' : '')));
      } else if (t.kind === 'gate') {
        const gx = b.cx, gy = b.cy - (wide ? 14 : 12);
        out.push(g(t, t.here ? ' here' : '', '<rect class="pm-hit" x="' + n1(gx - 34) + '" y="' + n1(gy - 8) + '" width="68" height="' + (wide ? 50 : 40) + '"/>' +
          '<path class="pm-gate" d="M' + n1(gx - 22) + ' ' + n1(gy + 22) + 'V' + n1(gy) + 'h8v8h28v-8h8v22"/>' +
          '<text class="pm-t" x="' + n1(gx) + '" y="' + n1(gy + (wide ? 40 : 34)) + '" text-anchor="middle" style="font-size:' + (f2 + 1) + 'px">GATE</text>' +
          (t.here ? youAt(gx, gy + 12, wide ? 13 : 10) : '')));
      } else if (t.kind === 'outskirts') {
        out.push(g(t, t.here ? ' here' : '', '<polygon class="pm-fields" points="' + cut(b.x, b.y + b.h * .15, b.w, b.h * .7, 8) + '" fill="url(#grass-' + mode + ')"/>' +
          '<text class="pm-field" x="' + n1(b.cx) + '" y="' + n1(b.cy + 4) + '" text-anchor="middle" style="font-size:' + f2 + 'px">FIELDS</text>' + (t.here ? youAt(b.cx, b.cy - 12, 9) : '')));
      } else {
        const lines = lay.lines[t.id] || [[t.label], []];
        const avail = b.w - 8 - ic - 5 - 6;
        const fl = fit(lines[0].reduce((a, s) => a.length > s.length ? a : s, ''), avail, f1);
        const fs = fit(lines[1].reduce((a, s) => a.length > s.length ? a : s, ''), b.w - 14 - (t.open ? 0 : 30), f2);
        const shut = !t.open;
        out.push(g(t, shut ? ' closed' : '', '<polygon points="' + cut(b.x, b.y, b.w, b.h, cc) + '"/>' +
          '<use href="#i-' + (ICON[t.kind] || 'pin') + '" class="pm-ic" x="' + n1(b.x + 8) + '" y="' + n1(b.y + 7) + '" width="' + ic + '" height="' + ic + '"/>' +
          lines[0].map((l, i) => '<text class="pm-t" x="' + n1(b.x + 8 + ic + 5) + '" y="' + n1(b.y + 7 + ic - 3 + i * (fl + 1)) + '" style="font-size:' + fl + 'px">' + esc(l.toUpperCase()) + '</text>').join('') +
          lines[1].map((l, i) => '<text class="pm-s" x="' + n1(b.x + 8) + '" y="' + n1(b.y + b.h - 9 - (lines[1].length - 1 - i) * (fs + 1)) + '" style="font-size:' + fs + 'px">' + esc(l) + '</text>').join('') +
          (shut ? '<text class="pm-m" x="' + n1(b.x + b.w - 8) + '" y="' + n1(b.y + b.h - 9) + '" text-anchor="end" style="font-size:' + (f2 - 2) + 'px">SHUT</text>' : '')));
      }
    });
    out.push('</svg>');
    return out.join('');
  }

  // ---- Open country ----------------------------------------------------------------------------------------------------
  function blob(cx, cy, rx, ry, r) {
    const j = () => (r() - .5) * 0.5;
    const pts = [];
    for (let k = 0; k < 8; k++) { const a = k / 8 * Math.PI * 2; pts.push([cx + Math.cos(a) * rx * (1 + j()), cy + Math.sin(a) * ry * (1 + j())]); }
    let d = 'M' + n1((pts[0][0] + pts[7][0]) / 2) + ' ' + n1((pts[0][1] + pts[7][1]) / 2);
    for (let k = 0; k < 8; k++) { const p = pts[k], q = pts[(k + 1) % 8]; d += 'Q' + n1(p[0]) + ' ' + n1(p[1]) + ' ' + n1((p[0] + q[0]) / 2) + ' ' + n1((p[1] + q[1]) / 2); }
    return d + 'Z';
  }
  function wildSvg(m, mode, st) {
    const lay = m.layouts[mode], wide = mode === 'wide';
    const W = wide ? 760 : 288, H = wide ? 500 : 380, cw = W / lay.cols, ch = H / lay.rows, f1 = wide ? 15 : 10, f2 = wide ? 12.5 : 9.5;
    const R = wide ? 17 : 15, r = stream(m.seed), goal = st.goal;
    const out = ['<svg class="pm-svg" viewBox="0 0 ' + W + ' ' + H + '" role="group" aria-label="Map of ' + esc(m.title) + '. Every place on it is also in the list." preserveAspectRatio="xMidYMid meet">'];
    out.push('<defs><pattern id="wood-' + mode + '" width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="1.4" fill="#3fb3a0" fill-opacity=".5"/><circle cx="9" cy="9" r="1.4" fill="#3fb3a0" fill-opacity=".5"/></pattern>' +
      '<pattern id="reed-' + mode + '" width="12" height="10" patternUnits="userSpaceOnUse"><path d="M1 6h4M7 2h4" stroke="#3fb3a0" stroke-opacity=".5" fill="none" stroke-width="1.2"/></pattern></defs>');
    const hill = m.terrain === 'hills' || m.terrain === 'mountains';
    const cx = W * (.35 + r() * .3), cy = H * (.3 + r() * .25), loops = hill ? 6 : 3;
    out.push('<g class="pm-contours' + (hill ? ' dense' : '') + '" aria-hidden="true">' + Array.from({length: loops}, (_, k) => {
      const f = (loops - k) / loops;
      return '<path class="' + (k % 3 === 0 ? 'idx' : '') + '" d="' + blob(cx, cy, W * .34 * f, H * .3 * f, r) + '"/>';
    }).join('') + '</g>');
    if (m.terrain === 'forest') out.push('<path class="pm-wood" aria-hidden="true" d="' + blob(W * (.2 + r() * .15), H * (.7 + r() * .1), W * .16, H * .16, r) + '" fill="url(#wood-' + mode + ')"/><path class="pm-wood" aria-hidden="true" d="' + blob(W * (.7 + r() * .1), H * (.2 + r() * .1), W * .13, H * .12, r) + '" fill="url(#wood-' + mode + ')"/>');
    if (m.terrain === 'marsh') out.push('<path class="pm-wood" aria-hidden="true" d="' + blob(W * .3, H * .7, W * .2, H * .14, r) + '" fill="url(#reed-' + mode + ')"/>');
    if (m.terrain === 'river' || m.features.some(f => /River/.test(f))) {
      const y0 = H * (.1 + r() * .2);
      out.push('<path class="pm-river" aria-hidden="true" d="M-10 ' + n1(y0) + 'C' + n1(W * .25) + ' ' + n1(y0 + H * .2) + ' ' + n1(W * .35) + ' ' + n1(y0 - H * .1) + ' ' + n1(W * .55) + ' ' + n1(y0 + H * .15) + 'S' + n1(W * .9) + ' ' + n1(y0 + H * .35) + ' ' + (W + 10) + ' ' + n1(y0 + H * .3) + '"/>');
    }
    const me = {x: (lay.you[0] + .5) * cw, y: (lay.you[1] + .5) * ch};
    const pos = id => { const a = lay.at[id]; return {x: (a[0] + .5) * cw, y: (a[1] + .5) * ch}; };
    // roads: a dashed way from you to each place, bent a little by the seed
    out.push('<g aria-hidden="true">' + m.tiles.filter(t => lay.at[t.id] && !t.here).map(t => {
      const p = pos(t.id), bend = (r() - .5) * 60;
      return '<path class="pm-road" d="M' + n1(me.x) + ' ' + n1(me.y) + 'Q' + n1((me.x + p.x) / 2 + bend) + ' ' + n1((me.y + p.y) / 2 - bend) + ' ' + n1(p.x) + ' ' + n1(p.y) + '"/>';
    }).join('') + '</g>');
    m.tiles.forEach(t => {
      if (!lay.at[t.id]) return;
      const p = pos(t.id), lines = (lay.lines[t.id] || [[t.name], []])[0];
      const below = !wide;   // a phone's labels sit under the marker, kept inside the drawing
      const anchor = below ? (p.x > W * .6 ? 'end' : p.x < W * .4 ? 'start' : 'middle') : (p.x > W * .62 ? 'end' : 'start');
      const tx = below ? (anchor === 'end' ? p.x + R : anchor === 'start' ? p.x - R : p.x) : (anchor === 'end' ? p.x - R - 6 : p.x + R + 6);
      const kind = t.kind === 'dungeon' ? 'DUNGEON' + (t.rank ? ' · RANK ' + t.rank : '') : t.kind === 'town' ? 'TOWN' : 'LANDMARK';
      const when = t.here ? 'HERE' : t.time ? t.time.label.toUpperCase() : '';
      const meta = below ? (t.kind === 'dungeon' && t.rank ? 'RANK ' + t.rank + (when ? ' · ' + when : '') : when || kind) : kind + (when ? ' · ' + when : '');
      const y0 = below ? p.y + R + f1 + 2 : p.y - 1 - (lines.length - 1) * (f1 + 1) / 2;
      const aria = t.name + ', ' + (t.kind === 'dungeon' ? 'a dungeon mouth' + (t.rank ? ', rank ' + t.rank : '') : t.kind === 'town' ? 'a town' : 'a landmark') + (t.here ? ', you are here' : t.time ? ', ' + t.time.label + ' away' : '') + (t.id === goal ? ', your goal' : '');
      out.push('<g class="pm-place poi ' + (t.kind === 'dungeon' ? 'foe' : '') + (t.id === goal ? ' goal' : '') + (t.here ? ' here' : '') + '" tabindex="0" role="' + (t.here ? 'img' : 'link') + '" aria-label="' + esc(aria) + '" data-id="' + esc(t.id) + '" data-fkey="pm-' + esc(mode + t.id) + '">' +
        '<circle cx="' + n1(p.x) + '" cy="' + n1(p.y) + '" r="' + R + '"/><use href="#i-' + (ICON[t.kind] || 'pin') + '" class="pm-ic" x="' + n1(p.x - 9) + '" y="' + n1(p.y - 9) + '" width="18" height="18"/>' +
        lines.map((l, i) => '<text class="pm-t" x="' + n1(tx) + '" y="' + n1(y0 + i * (f1 + 1)) + '" text-anchor="' + anchor + '" style="font-size:' + f1 + 'px">' + esc(l.toUpperCase()) + '</text>').join('') +
        '<text class="pm-m" x="' + n1(tx) + '" y="' + n1(y0 + lines.length * (f1 + 1) + (below ? -2 : 0)) + '" text-anchor="' + anchor + '" style="font-size:' + (f2 - 1) + 'px">' + esc(meta) + '</text></g>');
    });
    if (!m.tiles.some(t => t.here)) {
      out.push('<g aria-hidden="true"><circle class="pm-you" cx="' + n1(me.x) + '" cy="' + n1(me.y) + '" r="' + (wide ? 7 : 6) + '"/><circle class="pm-you-ring" cx="' + n1(me.x) + '" cy="' + n1(me.y) + '" r="' + (wide ? 13 : 11) + '"/>' +
        '<text class="pm-s" x="' + n1(wide ? me.x + 20 : me.x) + '" y="' + n1(wide ? me.y + 4 : me.y + 26) + '" text-anchor="' + (wide ? 'start' : 'middle') + '" style="font-size:' + f2 + 'px">YOU ARE HERE</text></g>');
    }
    out.push('</svg>');
    return out.join('');
  }

  // ---- Inside a place --------------------------------------------------------------------------------------------------
  // The stations are the place's actions in the order the list beside the map shows them, so station 3 and row 3 are the same thing, and the
  // number key 3 does it. A station the character cannot use yet is drawn dashed with a lock, and says why when it is chosen.
  const ACTION_ICON = [[/sleep|rest|log_off/, 'bed'], [/sell|collect|buy|stow/, 'bag'], [/hunt/, 'paw'], [/learn|teach|train|study/, 'book'],
    [/enhance|enchant|commission|craft|repair/, 'anvil'], [/treat|heal|potion|pray/, 'heart'], [/sign|notice|board|read|odd|work|job/, 'scroll'],
    [/companion|party|ask|talk/, 'users']];
  const iconFor = e => { const hit = ACTION_ICON.find(r => r[0].test(e.action || '')); return hit ? hit[1] : 'pin'; };
  // text broken at spaces into at most `lines` lines of `max` characters; what does not fit ends in a full stop
  function wrap(text, max, lines) {
    const words = String(text).split(/\s+/), out = [];
    let cur = '';
    words.forEach(w => {
      if (!cur) cur = w; else if ((cur + ' ' + w).length <= max) cur += ' ' + w; else { out.push(cur); cur = w; }
    });
    if (cur) out.push(cur);
    const cut = out.slice(0, lines);
    if (out.length > lines || cut.some(l => l.length > max)) cut[cut.length - 1] = cut[cut.length - 1].slice(0, max - 1) + '\u2026';
    return cut.map(l => (l.length > max ? l.slice(0, max - 1) + '\u2026' : l));
  }
  function interiorSvg(m, loc, mode, st, why) {
    const lay = m.layouts[mode], wide = mode === 'wide';
    const W = wide ? 760 : 288, H = wide ? lay.rows * 110 : lay.rows * 60, cw = W / lay.cols, ch = H / lay.rows;
    const f1 = wide ? 15 : 11.5, f2 = wide ? 12.5 : 10, ic = wide ? 20 : 15, pinR = wide ? 13 : 10, pad = 3;
    const box = a => ({x: a[0] * cw + pad, y: a[1] * ch + pad, w: a[2] * cw - pad * 2, h: a[3] * ch - pad * 2});
    const entries = (WG.mainActionList || []).slice(0, lay.stations.length), goal = WG.state && WG.state.goal && WG.state.goal.step;
    const out = ['<svg class="pm-svg" viewBox="0 0 ' + W + ' ' + H + '" role="group" aria-label="Inside ' + esc(m.title) + '. Each station is an action; the same actions are in the list, in the same order." preserveAspectRatio="xMidYMid meet">'];
    out.push('<defs><pattern id="floor-' + mode + '" width="24" height="24" patternUnits="userSpaceOnUse"><path d="M0 0H24V24" fill="none" stroke="var(--line)" stroke-opacity=".5" stroke-width="1"/></pattern></defs>');
    out.push('<polygon class="pm-wall solid" aria-hidden="true" points="' + cut(2, 2, W - 4, H - 4, wide ? 30 : 18) + '"/><polygon aria-hidden="true" fill="url(#floor-' + mode + ')" stroke="none" points="' + cut(6, 6, W - 12, H - 12, wide ? 28 : 16) + '"/>');
    const d = box(lay.decor);
    out.push('<g class="pm-decor" aria-hidden="true"><polygon points="' + cut(d.x, d.y, d.w, d.h, 8) + '"/><text class="pm-s" x="' + n1(d.x + 12) + '" y="' + n1(d.y + 20) + '" style="font-size:' + f2 + 'px">' + esc(String(m.decor).toUpperCase()) + '</text>' +
      (/^(Forge|Hearth)$/.test(m.decor) ? '<circle class="pm-coal" cx="' + n1(d.x + d.w - 40) + '" cy="' + n1(d.y + d.h / 2 + 6) + '" r="' + (wide ? 14 : 8) + '"/><circle class="pm-coal" cx="' + n1(d.x + d.w - 72) + '" cy="' + n1(d.y + d.h / 2 + 12) + '" r="' + (wide ? 8 : 5) + '"/>'
        : m.decor === 'Notice board' ? [0, 1, 2].map(k => '<rect class="pm-paper" x="' + n1(d.x + d.w * (.3 + k * .22)) + '" y="' + n1(d.y + d.h * (.38 + (k % 2) * .12)) + '" width="' + (wide ? 22 : 13) + '" height="' + (wide ? 28 : 16) + '"/>').join('') : '') + '</g>');
    lay.stations.forEach((slot, i) => {
      const e = entries[i];
      if (!e) {   // a slot with no action: a faint empty bay, so the room does not read as broken
        const b = box(slot);
        out.push('<polygon class="pm-bay" aria-hidden="true" points="' + cut(b.x, b.y, b.w, b.h, 10) + '"/>');
        return;
      }
      const b = box(slot), n = i + 1, ok = !!e.eligible;
      const title = WG.town.verbName(e), meta = WG.town.verbBits(e) || (ok ? '' : 'not yet');
      const maxT = Math.floor((b.w - 2 * pinR - (wide ? 52 : 36)) / (f1 * 0.62));
      const tl = wrap(title, Math.max(8, maxT), b.h >= (wide ? 70 : 54) ? 2 : 1);
      const reason = ok ? '' : WG.town.reasonOf(e);
      const isGoal = goal && goal.kind === 'action' && goal.action === e.action && (goal.target == null || goal.target === e.target);
      const aria = n + '. ' + title + (meta ? '. ' + meta : '') + (ok ? '. Available.' : '. Not yet: ' + reason + '.') + (isGoal ? ' Your goal.' : '');
      const label = String(n).padStart(2, '0');
      out.push('<g class="pm-place st' + (ok ? '' : ' locked') + (isGoal ? ' goal' : '') + '" tabindex="0" role="button" aria-label="' + esc(aria) + '" aria-keyshortcuts="' + n + '" data-id="st-' + n + '" data-station="' + (n - 1) + '" data-fkey="pm-' + mode + 'st' + n + '">' +
        '<polygon points="' + cut(b.x, b.y, b.w, b.h, 10) + '"/>' +
        '<circle class="pm-pin" cx="' + n1(b.x + pinR + 8) + '" cy="' + n1(b.y + pinR + 8) + '" r="' + pinR + '"/><text class="pm-pinn" x="' + n1(b.x + pinR + 8) + '" y="' + n1(b.y + pinR + 8 + f2 * .36) + '" text-anchor="middle" style="font-size:' + (f2 - (wide ? 0 : 1)) + 'px">' + label + '</text>' +
        '<use href="#i-' + (ok ? iconFor(e) : 'lock') + '" class="pm-ic" x="' + n1(b.x + b.w - ic - 8) + '" y="' + n1(b.y + 8) + '" width="' + ic + '" height="' + ic + '"/>' +
        tl.map((l, k) => '<text class="pm-t" x="' + n1(b.x + pinR * 2 + 16) + '" y="' + n1(b.y + pinR + 8 + f1 * .35 + k * (f1 + 2) - (tl.length > 1 ? (f1 + 2) / 2 - 2 : 0)) + '" style="font-size:' + f1 + 'px">' + esc(l) + '</text>').join('') +
        (meta ? '<text class="pm-m" x="' + n1(b.x + 10) + '" y="' + n1(b.y + b.h - 9) + '" style="font-size:' + (f2 - 1) + 'px">' + esc(wrap(meta, Math.floor((b.w - 16) / ((f2 - 1) * 0.62)), 1)[0]) + '</text>' : '') + '</g>');
    });
    // who is here (names only: the list of people is in the place window), and where you stand
    const people = (loc.here || []).slice(0, lay.people.length);
    people.forEach((p, i) => {
      const x = lay.people[i][0] * cw, y = lay.people[i][1] * ch, r = wide ? 13 : 10;
      out.push('<g class="pm-person" role="img" aria-label="' + esc(p.name + (p.role ? ', ' + p.role : '') + ', here') + '"><circle cx="' + n1(x) + '" cy="' + n1(y) + '" r="' + r + '"/><text class="pm-pl" x="' + n1(x) + '" y="' + n1(y + f2 * .36) + '" text-anchor="middle" style="font-size:' + f2 + 'px">' + esc(p.name.charAt(0).toUpperCase()) + '</text>' +
        '<text class="pm-s" x="' + n1(x) + '" y="' + n1(y + r + f2 + 2) + '" text-anchor="middle" style="font-size:' + (f2 - 1) + 'px">' + esc(wrap(p.name.split(' ')[0].toUpperCase(), 10, 1)[0]) + '</text></g>');
    });
    const yx = lay.you[0] * cw, yy = lay.you[1] * ch;
    out.push('<g aria-hidden="true"><circle class="pm-you" cx="' + n1(yx) + '" cy="' + n1(yy) + '" r="' + (wide ? 8 : 6) + '"/><circle class="pm-you-ring" cx="' + n1(yx) + '" cy="' + n1(yy) + '" r="' + (wide ? 15 : 11) + '"/>' +
      '<text class="pm-s" x="' + n1(yx + (wide ? 24 : 16)) + '" y="' + n1(yy + 4) + '" style="font-size:' + f2 + 'px">YOU</text></g>');
    const door = m.exit, o = box(lay.door);
    const dtime = door && door.time ? door.time.label : '';
    out.push('<g class="pm-place door' + (door ? '' : ' locked') + '" tabindex="0" role="link" aria-label="' + esc(door ? 'Door. Leave to the ' + door.name.toLowerCase() + ', ' + dtime + (why ? '. ' + why : '') : 'Door') + '" data-id="door" data-fkey="pm-' + mode + 'door">' +
      '<polygon points="' + cut(o.x, o.y, o.w, o.h, 7) + '"/><use href="#i-exit" class="pm-ic" x="' + n1(o.x + 10) + '" y="' + n1(o.y + (o.h - 18) / 2) + '" width="18" height="18"/>' +
      '<text class="pm-t" x="' + n1(o.x + 36) + '" y="' + n1(o.y + o.h / 2 + f2 * .36) + '" style="font-size:' + f2 + 'px">' + esc('LEAVE · ' + (door ? door.name.toUpperCase() : '')) + '</text></g>');
    out.push('</svg>');
    return out.join('');
  }
  const KEYS_ROOM = [['you', 'You'], ['goal', 'Goal'], ['open', 'Available'], ['shut', 'Not yet'], ['who', 'Someone here']];

  // ---- The frame: four edge routes round the drawing ---------------------------------------------------------------
  const ARROW = {n: '↑', e: '→', s: '↓', w: '←'}, SIDE = {n: 'north', e: 'east', s: 'south', w: 'west'};
  function edgeButton(side, e, why) {
    if (!e) return '<span class="pm-edge ' + side + ' none" aria-hidden="true"></span>';
    const time = e.time ? e.time.label : WG.minutesText(e.beats);
    return '<button type="button" class="pm-edge ' + side + '"' + (why ? ' aria-disabled="true"' : '') + ' data-pm-zone="' + esc(e.id) + '" data-pm-name="' + esc(e.name) + '" data-fkey="pm-e-' + side + '" title="' +
      esc(why || 'Walk ' + SIDE[side] + ' to ' + e.name + ' (' + time + ')') + '" aria-label="' + esc('Walk ' + SIDE[side] + ' to ' + e.name + ', ' + time + (why ? '. ' + why : '')) + '">' +
      '<span class="ar" aria-hidden="true">' + ARROW[side] + '</span><span class="nm">' + esc(e.name) + '</span><span class="tm">' + esc(time) + '</span></button>';
  }
  function frame(m, svgs, why) {
    const ed = m.edges || {};
    const none = ['n', 'e', 's', 'w'].filter(k => !ed[k]).map(k => ' no-' + k).join('');
    return '<div class="pm-frame' + none + '"><div class="pm-edgebar n">' + edgeButton('n', ed.n, why) + '</div><div class="pm-edgecol w">' + edgeButton('w', ed.w, why) + '</div>' +
      '<div class="pm-stage"><div class="pm-wide">' + svgs[0] + '</div><div class="pm-tall">' + svgs[1] + '</div></div>' +
      '<div class="pm-edgecol e">' + edgeButton('e', ed.e, why) + '</div><div class="pm-edgebar s">' + edgeButton('s', ed.s, why) + '</div></div>';
  }
  function legend(items) {
    return '<ul class="pm-legend" aria-label="Map key">' + items.map(i => '<li><i class="k ' + i[0] + '" aria-hidden="true"></i>' + esc(i[1]) + '</li>').join('') + '</ul>';
  }

  // ---- The list view: every place as plain rows -------------------------------------------------------------------
  function listHtml(m, loc, why) {
    let html = '';
    if (m.kind === 'town') {
      WG.town.groupedPlaces(loc).forEach(g => {
        html += '<h4 class="lab pm-lh">' + esc(g.title) + ' · ' + g.list.length + '</h4><ul class="rows indexed">' + g.list.map(p => WG.town.placeRow(p, loc)).join('') + '</ul>';
      });
      if (!html) html = '<p class="hint">No other places in this settlement.</p>';
    } else {
      html += m.tiles.length ? '<h4 class="lab pm-lh">Places in this country · ' + m.tiles.length + '</h4><ul class="rows indexed">' + m.tiles.map(t =>
        t.here ? '<li class="row-plain"><span class="t"><b>' + esc(t.name) + '</b><small>You are here</small></span></li>' :
          WG.goRow('site', t.id, t.name, WG.pretty(t.kind) + (t.rank ? ', rank ' + t.rank : ''), t.beats, why)).join('') + '</ul>' : '<p class="hint">No place here is known to you yet.</p>';
    }
    const routes = ['n', 'e', 's', 'w'].filter(k => m.edges[k]);
    if (routes.length) {
      html += '<h4 class="lab pm-lh">Ways out · ' + routes.length + '</h4><ul class="rows indexed">' + routes.map(k => {
        const e = m.edges[k];
        return WG.goRow('zone', e.id, e.name, (e.terrain ? WG.pretty(e.terrain) : 'Open country') + ' · ' + SIDE[k], e.beats, why);
      }).join('') + '</ul>';
    }
    return html;
  }

  // ---- Draw ------------------------------------------------------------------------------------------------------------
  const KEYS_TOWN = [['you', 'You'], ['goal', 'Goal'], ['open', 'Open'], ['shut', 'Closed now']];
  function draw(loc) {
    const win = $('mainMapWin'), box = $('mainMap');
    if (!win || !box) return;
    const m = loc.map;
    const root = $('view-home');
    root.dataset.map = m ? m.kind : 'none';
    if (!m) {
      win.hidden = !loc.trip && !loc.site;
      $('pmName').textContent = loc.trip ? 'On the road' : (loc.site ? loc.site.name : 'The map');
      $('pmSub').textContent = '';
      $('pmTools').hidden = true;
      box.innerHTML = '<p class="hint pm-none">' + (loc.trip ? 'You are on the road. The map is back when you arrive.' : 'There is no map of this place. The lists beside this show what you can do.') + '</p>';
      return;
    }
    const why = busy(loc), st = {goal: goalId()};
    $('pmName').textContent = m.title;
    $('pmSub').textContent = m.sub;
    $('pmTools').hidden = m.kind === 'interior';   // a room is its stations: there is no second view of it
    $('pmMapBtn').setAttribute('aria-pressed', String(view === 'map'));
    $('pmListBtn').setAttribute('aria-pressed', String(view === 'list'));
    $('pmMapBtn').classList.toggle('on', view === 'map');
    $('pmListBtn').classList.toggle('on', view === 'list');
    const a = document.activeElement, keep = a && box.contains(a) ? (a.getAttribute('data-id') ? 'id:' + a.getAttribute('data-id') : a.getAttribute('data-fkey') ? 'k:' + a.getAttribute('data-fkey') : '') : '';
    if (view === 'list' && m.kind !== 'interior') {
      box.innerHTML = '<div class="pm-list">' + listHtml(m, loc, why) + '</div>';
    } else if (m.kind === 'town') {
      box.innerHTML = '<button type="button" class="pm-skip" data-pm-skip="1">Skip the map and go to the list of places</button>' +
        frame(m, [townSvg(m, 'wide', st), townSvg(m, 'tall', st)], why) + legend(KEYS_TOWN);
    } else if (m.kind === 'wild') {
      box.innerHTML = '<button type="button" class="pm-skip" data-pm-skip="1">Skip the map and go to the list of places</button>' +
        frame(m, [wildSvg(m, 'wide', st), wildSvg(m, 'tall', st)], why) + legend([['you', 'You'], ['goal', 'Goal'], ['open', 'Place'], ['foe', 'Dungeon'], ['road', 'Way']]);
    } else {
      const more = Math.max(0, ((WG.state && WG.state.menu) ? WG.town.verbList('').length : 0) - m.layouts.wide.stations.length);
      box.innerHTML = '<p class="pm-feel">' + esc(m.feel || '') + '</p><button type="button" class="pm-skip" data-pm-skip="1">Skip the room and go to the list of actions</button>' +
        frame({edges: {}}, [interiorSvg(m, loc, 'wide', st, why), interiorSvg(m, loc, 'tall', st, why)], why) + legend(KEYS_ROOM) +
        '<p class="pm-keys">Keys <kbd>1</kbd> to <kbd>' + Math.min(6, (WG.mainActionList || []).length) + '</kbd> do the numbered station.' + (more ? ' ' + more + ' more in the list.' : '') + '</p>';
    }
    if (keep) {   // the same tile or button gets the focus back: the one that is on screen
      const sel = keep.indexOf('id:') === 0 ? '[data-id="' + keep.slice(3).replace(/"/g, '\\"') + '"]' : '[data-fkey="' + keep.slice(2).replace(/"/g, '\\"') + '"]';
      const again = Array.from(box.querySelectorAll(sel)).find(x => x.getClientRects().length);
      if (again) again.focus({preventScroll: true});
    }
  }

  // ---- Clicks, keys and the link between the map and the list ------------------------------------------------------
  function loc0() { return WG.state && WG.state.location; }
  function msg(text) { const el = $('locMsg'); if (el) { el.textContent = text; el.className = 'msg'; } }
  function rowFor(id) { return Array.from($('view-home').querySelectorAll('li[data-for]')).filter(li => li.dataset.for === id); }
  // A station does what its row in the list does: the row's own button is pressed, so one path (WG.townClick) runs every action.
  function station(i) {
    const row = $('mainActions').querySelectorAll('ul.rows.indexed > li')[i];
    if (!row) return;
    const b = row.querySelector('button.row-btn');
    if (b && b.getAttribute('aria-disabled') !== 'true') { b.click(); return; }
    const why = row.querySelector('.reason');
    msg(why ? why.textContent : 'Not yet.');
    const f = row.querySelector('button'); if (f) f.focus();
  }
  function activate(g) {
    const loc = WG.state && WG.state.location, id = g.dataset.id;
    if (!loc || !loc.map) return;
    if (g.dataset.station != null) { station(Number(g.dataset.station)); return; }
    if (id === 'door') {
      const out = loc.map.exit, why = busy(loc);
      if (why) msg(why); else if (out) WG.moveTo(out.to, 'Walking to the ' + out.name.toLowerCase());
      return;
    }
    const t = loc.map.tiles.find(x => x.id === id);
    if (!t || t.here) return;
    const why = busy(loc);
    if (why) { msg(why); return; }
    if (t.to.type === 'site') { WG.moveTo(t.to, 'Walking to ' + t.name); return; }
    if (t.open === false) {
      msg(t.name + ' is shut. It opens at ' + pad(t.opens) + '.');
      const row = rowFor(id)[0];
      if (row) { const f = row.querySelector('button'); if (f) f.focus(); row.scrollIntoView({block: 'nearest'}); }
      return;
    }
    WG.moveTo(t.to, 'Walking to ' + t.name);
  }
  function arrow(g, key) {
    const svg = g.closest('svg');
    const all = Array.from(svg.querySelectorAll('g.pm-place[tabindex]')), me = g.getBoundingClientRect();
    const cx = me.left + me.width / 2, cy = me.top + me.height / 2;
    const dir = {ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1]}[key];
    let best = null, bestD = Infinity;
    all.forEach(o => {
      if (o === g) return;
      const r = o.getBoundingClientRect(), dx = r.left + r.width / 2 - cx, dy = r.top + r.height / 2 - cy;
      const along = dx * dir[0] + dy * dir[1], across = Math.abs(dx * dir[1]) + Math.abs(dy * dir[0]);
      if (along <= 4) return;
      const d = along + across * 2;
      if (d < bestD) { bestD = d; best = o; }
    });
    if (best) best.focus();
  }
  function lightUp(id, on) {
    const root = $('view-home');
    rowFor(id).forEach(li => li.classList.toggle('hl', on));
    root.querySelectorAll('.pm-svg g[data-id]').forEach(x => { if (x.dataset.id === id) x.classList.toggle('hl', on); });
  }
  function setView(v) {
    view = v;
    try { localStorage.setItem(KEY, v); } catch (e) { /* storage is off: it lasts this visit */ }
    if (WG.state && WG.state.location) draw(WG.state.location);
    const b = $(v === 'list' ? 'pmListBtn' : 'pmMapBtn');
    if (b) b.focus();
  }
  // The number keys do the numbered station, from anywhere on the Main screen that is not a place to type.
  function numberKey(e) {
    if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || !/^[1-6]$/.test(e.key)) return;
    const loc = WG.state && WG.state.location;
    if (!loc || !loc.map || loc.map.kind !== 'interior' || $('view-home').hidden || (WG.top && WG.top()) || WG.combatActive || WG.skipBusy) return;
    if (document.querySelector('dialog[open]') || !$('moreSheet').hidden) return;
    const t = e.target;
    if (t && (/^(input|textarea|select)$/i.test(t.tagName) || t.isContentEditable)) return;
    const n = Number(e.key) - 1;
    if (!(WG.mainActionList || [])[n]) return;
    e.preventDefault();
    station(n);
  }
  function init() {
    document.addEventListener('keydown', numberKey);
    const home = $('view-home');
    home.addEventListener('click', e => {
      const g = e.target.closest('.pm-svg g.pm-place');
      if (g) { activate(g); return; }
      const ed = e.target.closest('button[data-pm-zone]');
      if (ed) {
        if (ed.getAttribute('aria-disabled') === 'true') { const loc = WG.state && WG.state.location; msg(loc ? busy(loc) : ''); return; }
        WG.moveTo({type: 'zone', id: ed.dataset.pmZone}, 'Walking to ' + ed.dataset.pmName);
        return;
      }
      if (e.target.closest('[data-pm-skip]')) {
        const room = loc0() && loc0().map && loc0().map.kind === 'interior';
        const f = room ? $('mainActions').querySelector('button') : $('mainNearby').querySelector('button, input');
        (f || $('townSearch')).focus();
        return;
      }
      const mb = e.target.closest('#pmMapBtn, #pmListBtn');
      if (mb) setView(mb.id === 'pmListBtn' ? 'list' : 'map');
    });
    home.addEventListener('keydown', e => {
      const g = e.target.closest && e.target.closest('.pm-svg g.pm-place');
      if (!g) return;
      if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); activate(g); }
      else if (e.key.indexOf('Arrow') === 0) { e.preventDefault(); arrow(g, e.key); }
    });
    home.addEventListener('mouseover', e => {
      const g = e.target.closest('.pm-svg g[data-id]'), li = e.target.closest('li[data-for]');
      document.querySelectorAll('#view-home .hl').forEach(x => x.classList.remove('hl'));
      if (g) lightUp(g.dataset.id, true); else if (li) lightUp(li.dataset.for, true);
    });
    home.addEventListener('mouseleave', () => document.querySelectorAll('#view-home .hl').forEach(x => x.classList.remove('hl')));
    home.addEventListener('focusin', e => {
      const g = e.target.closest && e.target.closest('.pm-svg g[data-id]'), li = e.target.closest && e.target.closest('li[data-for]');
      document.querySelectorAll('#view-home .hl').forEach(x => x.classList.remove('hl'));
      if (g) lightUp(g.dataset.id, true); else if (li) lightUp(li.dataset.for, true);
    });
    home.addEventListener('focusout', () => document.querySelectorAll('#view-home .hl').forEach(x => x.classList.remove('hl')));
  }
  init();

  WG.placeMap = {draw: draw, view: () => view, setView: setView};
})();
