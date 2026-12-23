/* The dungeon map, drawn while the party chooses where to go (maps.py `view`, sent with the run's "which way" question). Square rooms on a grid, in the
   place map's style: rooms the party has been in are filled and say what was in them, rooms next door show what can be heard or seen from the door,
   the rest are "?"; the party's marker sits on the room it is in, the end zone is marked from the start, and the doors you can take are the lit rooms
   (the same choices are in the list under the map, which is what a keyboard or a screen reader uses). The server decides everything; this file only draws it. */
(function () {
  'use strict';
  const WG = window.WG;
  const esc = WG.esc;
  const CELL = 78, GAP = 30, PAD = 20;
  const n1 = v => Math.round(v * 10) / 10;
  const cut = (x, y, w, h, c) => [[x + c, y], [x + w, y], [x + w, y + h - c], [x + w - c, y + h], [x, y + h], [x, y + c]].map(p => n1(p[0]) + ',' + n1(p[1])).join(' ');
  const SIGN = {monsters: ['NOISE', 'You hear something moving'], treasure: ['GLINT', 'Something glints'], camp: ['WARM', 'A warm light, a safe room']};

  // what a room the party has been in held, as short words: FOES, TRAP, LOOT, REST
  function tags(r) {
    if (r.start) return ['START'];
    if (r.kind === 'boss') return ['END ZONE'];
    if (r.kind === 'camp') return ['REST'];
    const t = [];
    if (r.fled) t.push('FLED');   // the party broke away from a fight here: the room is not cleared
    if (r.foes) t.push('FOES');
    if (r.trap) t.push('TRAP');
    if (r.treasure) t.push('LOOT');
    return t.length ? t : ['CLEAR'];
  }
  const signWords = r => (r.signs || []).map(s => SIGN[s][0]);

  // which way a room lies from another: the page's up is north
  function way(a, b) {
    const dx = b.x - a.x, dy = b.y - a.y;
    return Math.abs(dx) >= Math.abs(dy) ? (dx > 0 ? 'East' : 'West') : (dy > 0 ? 'South' : 'North');
  }
  function describe(r) {
    if (r.end) return r.state === 'entered' || r.state === 'here' ? 'The end zone' : 'The end zone: the boss waits there';
    if (r.state === 'entered' || r.state === 'here') return r.start ? 'Back to the start' : 'Been in: ' + tags(r).join(', ').toLowerCase();
    if (r.state === 'sign') return (r.signs || []).length ? r.signs.map(s => SIGN[s][1]).join('. ') : 'Quiet. Nothing to tell from here';
    return 'Not explored';
  }
  // the ways out of the room the party is in, for the list under the map: [{id, text, detail, state}] and the retreat, when there is one
  function exits(p) {
    const m = p.map, rooms = m.rooms, here = rooms[m.here];
    const out = p.options.filter(o => o !== 'retreat').map(o => {
      const r = rooms[Number(o)];
      return {id: o, text: way(here, r), detail: describe(r), state: r.state, end: r.end};
    });
    return out;
  }

  function svg(p) {
    const m = p.map, W = PAD * 2 + m.width * CELL + (m.width - 1) * GAP, H = PAD * 2 + m.height * CELL + (m.height - 1) * GAP;
    const at = r => ({x: PAD + r.x * (CELL + GAP), y: PAD + r.y * (CELL + GAP)});
    const take = new Set(p.options.filter(o => o !== 'retreat'));
    const rooms = m.rooms, here = rooms[m.here];
    const out = ['<svg class="dm-svg" viewBox="0 0 ' + W + ' ' + H + '" role="group" aria-label="Map of the dungeon. The same choices are in the list under it." preserveAspectRatio="xMidYMid meet">'];
    out.push('<g class="dm-doors" aria-hidden="true">' + m.doors.map(d => {
      const a = rooms[d[0]], b = rooms[d[1]], pa = at(a), pb = at(b);
      const open = (a.state === 'entered' || a.state === 'here') && (b.state === 'entered' || b.state === 'here');
      const ux = Math.sign(b.x - a.x), uy = Math.sign(b.y - a.y), h = CELL / 2;   // from the edge of one square to the edge of the next
      return '<line class="' + (open ? 'open' : '') + '" x1="' + n1(pa.x + h + ux * h) + '" y1="' + n1(pa.y + h + uy * h) + '" x2="' + n1(pb.x + h - ux * h) + '" y2="' + n1(pb.y + h - uy * h) + '"/>';
    }).join('') + '</g>');
    rooms.forEach(r => {
      const pt = at(r), cx = pt.x + CELL / 2, cy = pt.y + CELL / 2, go = take.has(String(r.i));
      const seen = r.state === 'entered' || r.state === 'here';
      const cls = 'dm-room ' + r.state + (r.end ? ' end' : '') + (r.start ? ' start' : '') + (go ? ' go' : '');
      let label;
      if (seen) label = tags(r);
      else if (r.end) label = ['END', 'ZONE'];
      else if (r.state === 'sign') label = ['?'].concat(signWords(r));
      else label = ['?'];
      const lines = label.slice(0, 3), big = !seen && !r.end;
      const text = lines.map((t, k) => {
        const y = cy + (k - (lines.length - 1) / 2) * (big && k === 0 ? 17 : 14) + (big && lines.length > 1 && k > 0 ? 4 : 0) + 4;
        const sz = big && k === 0 ? 20 : 11;
        return '<text class="' + (big && k > 0 ? 'pm-s' : 'pm-t') + '" x="' + n1(cx) + '" y="' + n1(y) + '" text-anchor="middle" style="font-size:' + sz + 'px">' + esc(t) + '</text>';
      }).join('');
      const words = (seen ? 'been in, ' + tags(r).join(' and ').toLowerCase() : r.end ? 'the end zone' : describe(r).toLowerCase()) + (r.state === 'here' ? ', the party is here' : '') + (go ? ', you can go there' : '');
      const you = r.state === 'here' ? '<circle class="pm-you" cx="' + n1(pt.x + 14) + '" cy="' + n1(pt.y + 14) + '" r="4.5"/><circle class="pm-you-ring" cx="' + n1(pt.x + 14) + '" cy="' + n1(pt.y + 14) + '" r="8"/>' : '';
      const dir = go ? way(here, r) : '';
      out.push('<g class="' + cls + '"' + (go ? ' tabindex="0" role="button" data-room="' + esc(String(r.i)) + '" data-fkey="dm-' + r.i + '" aria-label="' + esc(dir + ': ' + words) + '"' : ' role="img" aria-label="' + esc(words) + '"') + '>' +
        '<polygon points="' + cut(pt.x, pt.y, CELL, CELL, 12) + '"/>' + text + you + '</g>');
    });
    out.push('</svg>');
    return out.join('');
  }

  const legend = '<ul class="pm-legend dm-legend" aria-hidden="true">' +
    '<li><span class="k you"></span>The party</li><li><span class="k seen"></span>Been in</li><li><span class="k shut"></span>Not yet seen</li>' +
    '<li><span class="k foe"></span>End zone</li><li><span class="k go"></span>A way on</li></ul>';

  // what a computer member of the party leans towards (only a player votes: these are suggestions)
  function suggestions(p) {
    const rooms = p.map.rooms, here = rooms[p.map.here];
    const list = (p.suggest || []).map(s => esc(s.name) + ' ' + (s.choice === 'retreat' ? 'wants to leave' : 'leans ' + esc(way(here, rooms[Number(s.choice)]))));
    return list.length ? '<p class="dm-suggest muted">' + list.join(' · ') + '. </p>' : '';
  }

  // Scale the map to the room there is: the page should not need scrolling to see the map and every way on from it. Everything else in the card keeps its size;
  // what is left of the window's height, under the map's top and above the menu bar, is the map's.
  function fit(root) {
    const svg = root && root.querySelector('.dm-svg'); if (!svg) return;
    const box = svg.viewBox.baseVal, natural = Math.min(760, Math.round(box.width * 1.15));
    svg.style.maxWidth = natural + 'px';
    const r = svg.getBoundingClientRect(), top = r.top + window.pageYOffset;
    const below = root.getBoundingClientRect().bottom - r.bottom;   // the legend, the suggestions and the list of ways on
    const bar = document.getElementById('menubar'), barH = bar ? bar.getBoundingClientRect().height : 0;
    const room = window.innerHeight - top - below - barH - 16;
    svg.style.maxWidth = Math.max(180, Math.min(natural, Math.floor(room * box.width / box.height))) + 'px';
  }
  window.addEventListener('resize', () => { const root = document.getElementById('combatCommands'); if (root && root.querySelector('.dm-svg')) fit(root); });

  WG.dmap = {svg: svg, exits: exits, legend: legend, suggestions: suggestions, way: way, fit: fit};
})();
