/* The class tree: a basic class, the advanced classes it unlocks, the epic classes each of those unlocks, with what each link needs ("Fighter 8").
   The tree itself is built on the server (progression.class_tree, sent as `tree` on a creation card and on a lesson's or an offer's preview); this file only draws it and
   answers the keyboard. It is an ARIA tree: Up and Down move between the nodes in view, Right opens a branch or goes in, Left closes it or goes out, Home and End go to
   the ends, and Enter or Space selects a node and shows its details below. A long tree (more than eight classes) keeps its epic classes folded under each advanced class,
   except on the way to the class the player is looking at or is in. A node is marked when it is the player's own class ("You are here") and when they qualify for it now. */
(function () {
  'use strict';
  const WG = window.WG;
  const esc = WG.esc;
  const TIER = {basic: 'Basic', advanced: 'Advanced', epic: 'Epic'};
  const FOLD_ABOVE = 8;       // a tree of more than this many classes folds the epic classes away
  let uid = 0;

  // opt.tiers and opt.words rename what the tree calls things, so a monster's evolution tree reads as stages, not classes ("First stage", "Your stage now").
  const WORDS = {tree: 'Class tree', details: 'Class details', start: 'A starting class', here: 'You are here', hereLong: 'This is your class now.', current: 'your class now', none: 'No advanced paths yet.'};

  function mount(el, tree, opt) {
    const u = 'ct' + (++uid);
    opt = opt || {};
    const W = Object.assign({}, WORDS, opt.words || {});
    const tierOf = n => (opt.tiers && opt.tiers[n.tier]) || TIER[n.tier] || n.tier;
    const byId = {}, parent = {};
    (function index(n, up) { byId[n.id] = n; parent[n.id] = up; n.children.forEach(k => index(k, n.id)); })(tree.root, null);
    // opt.detailOnSelect: the details panel stays shut (and nothing is marked selected) until the player picks a node, so a list of trees stays short.
    let focusId = byId[tree.target] ? tree.target : tree.root.id;
    let sel = opt.detailOnSelect ? null : focusId;
    const open = new Set([tree.root.id]);
    const keepOpen = id => { for (let p = parent[id]; p; p = parent[p]) open.add(p); };
    const hasMark = n => n.id === tree.target || n.current || n.children.some(hasMark);
    (function openDefault(n) {
      const fold = tree.nodes > FOLD_ABOVE && n.tier === 'advanced';
      if (n.children.length && (!fold || hasMark(n))) open.add(n.id);
      n.children.forEach(openDefault);
    })(tree.root);
    keepOpen(tree.target);

    const joinNeeds = (parts, word) => parts.length < 2 ? parts.join('') : parts.slice(0, -1).join(', ') + ' ' + word + ' ' + parts[parts.length - 1];   // "Fire Mage 25, Ice Mage 25 or Lightning Mage 25" (one of them is enough) or "... and ..." (all of them are needed)
    const needText = n => n.needs.length ? joinNeeds(n.needs.map(x => x.text), n.needs_mode === 'any' ? 'or' : 'and') : (n.tier === 'basic' ? W.start : n.requires.join(' '));
    const label = n => n.label + ', ' + tierOf(n).toLowerCase() + (n.needs.length ? ', needs ' + needText(n) : '') + (n.current ? ', ' + W.current : n.qualifies ? ', you qualify now' : '');
    const kidsWord = n => { const e = opt.tiers ? 0 : n.children.filter(k => k.tier === 'epic').length; return e ? e + ' epic' : n.children.length + ' more'; };   // a monster's tree has no epic classes: it says "more"

    function nodeHtml(n, level) {
      const isOpen = open.has(n.id), kids = n.children;
      const tags = (n.current ? '<span class="tag">' + esc(W.here) + '</span>' : '') + (n.qualifies ? '<span class="tag done">Ready</span>' : '') + (n.id !== tree.root.id ? '<span class="tag dim">' + esc(tierOf(n)) + '</span>' : '');
      return '<li role="treeitem" id="' + u + '-' + esc(n.id) + '" data-id="' + esc(n.id) + '" aria-level="' + level + '" aria-selected="' + (n.id === sel) + '" tabindex="' + (n.id === focusId ? 0 : -1) + '"' +
        (kids.length ? ' aria-expanded="' + isOpen + '"' : '') + ' aria-label="' + esc(label(n)) + '">' +
        '<div class="ct-row' + (n.current ? ' is-current' : '') + (n.qualifies ? ' is-ready' : '') + '">' +
        '<span class="ct-main"><b class="ct-name">' + esc(n.label) + '</b>' + tags + '</span>' +
        '<span class="ct-sub">' + (n.needs.length ? '<span class="ct-need">Needs ' + esc(needText(n)) + '</span>' : '') + (n.description ? '<span class="ct-desc">' + esc(n.description) + '</span>' : '') + '</span>' +
        (kids.length && tree.nodes > FOLD_ABOVE ? '<button type="button" class="ct-tog" tabindex="-1" aria-hidden="true">' + (isOpen ? 'Hide' : 'Show ' + esc(kidsWord(n))) + '</button>' : '') + '</div>' +
        (kids.length ? '<ul role="group"' + (isOpen ? '' : ' hidden') + '>' + kids.map(k => nodeHtml(k, level + 1)).join('') + '</ul>' : '') + '</li>';
    }

    function detailHtml(n) {
      const rows = [];
      if (n.needs.length || n.requires.length) rows.push('<dt>Needs</dt><dd>' + (n.requires.length ? n.requires.map(esc).join('<br>') : esc(needText(n))) + '</dd>');
      else rows.push('<dt>Needs</dt><dd>Nothing: ' + esc(W.start.toLowerCase()) + '.</dd>');
      if (n.current) rows.push('<dt>You</dt><dd>' + esc(W.hereLong) + '</dd>');
      else if (n.qualifies) rows.push('<dt>You</dt><dd class="ct-ok">You qualify now.</dd>');
      else if (n.gaps && n.gaps.length) rows.push('<dt>You lack</dt><dd>' + n.gaps.map(g => esc(g.replace(/^Needs /, ''))).join('<br>') + '</dd>');
      if (n.growth) rows.push('<dt>Growth</dt><dd>' + WG.growthStrip(n.growth) + '</dd>');
      if (n.children.length) rows.push('<dt>Leads to</dt><dd>' + n.children.map(k => esc(k.label)).join(', ') + '</dd>');
      return '<h5 class="ct-dh">' + esc(n.label) + ' <span class="tag dim">' + esc(tierOf(n)) + '</span></h5>' +
        (n.description ? '<p class="ct-dd">' + esc(n.description) + '</p>' : '') + '<dl class="ct-facts">' + rows.join('') + '</dl>';
    }

    el.innerHTML = '<div class="ctree">' + (opt.title ? '<h4 class="ct-title" id="' + u + '-t">' + esc(opt.title) + '</h4>' : '') +
      '<ul role="tree" class="ct-tree" aria-label="' + esc(opt.title || W.tree) + '">' + nodeHtml(tree.root, 1) + '</ul>' +
      (tree.advanced ? '' : '<p class="ct-empty">' + esc(W.none) + '</p>') +
      '<div class="ct-detail" id="' + u + '-d" role="region" aria-live="polite" aria-label="' + esc(W.details) + '"></div></div>';
    const ul = el.querySelector('.ct-tree'), det = el.querySelector('.ct-detail');
    const li = id => ul.querySelector('li[data-id="' + id + '"]');
    function select(id) {
      sel = id;
      ul.querySelectorAll('li[role="treeitem"]').forEach(x => x.setAttribute('aria-selected', String(x.dataset.id === id)));
      det.innerHTML = detailHtml(byId[id]);
    }
    function focusOn(id) {
      ul.querySelectorAll('li[role="treeitem"]').forEach(x => x.setAttribute('tabindex', x.dataset.id === id ? '0' : '-1'));
      focusId = id; li(id).focus({preventScroll: false});
    }
    function toggle(id, want) {
      const n = byId[id]; if (!n.children.length) return;
      const x = li(id), group = x.querySelector(':scope > ul'), now = want == null ? !open.has(id) : want;
      if (now) open.add(id); else open.delete(id);
      group.hidden = !now; x.setAttribute('aria-expanded', String(now));
      const tog = x.querySelector(':scope > .ct-row > .ct-tog');
      if (tog) tog.textContent = now ? 'Hide' : 'Show ' + kidsWord(n);
    }
    const visible = () => [...ul.querySelectorAll('li[role="treeitem"]')].filter(x => !x.parentElement.closest('ul[role="group"][hidden]'));
    ul.addEventListener('click', e => {
      const x = e.target.closest('li[role="treeitem"]'); if (!x) return;
      const id = x.dataset.id;
      if (e.target.closest('.ct-tog')) { toggle(id); focusOn(id); return; }
      if (e.target.closest('li[role="treeitem"]') !== x) return;
      select(id); focusOn(id);
    });
    ul.addEventListener('keydown', e => {
      const x = e.target.closest('li[role="treeitem"]'); if (!x || e.target !== x) return;
      const id = x.dataset.id, n = byId[id], items = visible(), at = items.indexOf(x);
      let used = true;
      if (e.key === 'ArrowDown') { if (items[at + 1]) focusOn(items[at + 1].dataset.id); }
      else if (e.key === 'ArrowUp') { if (items[at - 1]) focusOn(items[at - 1].dataset.id); }
      else if (e.key === 'Home') focusOn(items[0].dataset.id);
      else if (e.key === 'End') focusOn(items[items.length - 1].dataset.id);
      else if (e.key === 'ArrowRight') { if (n.children.length) { if (!open.has(id)) toggle(id, true); else focusOn(n.children[0].id); } }
      else if (e.key === 'ArrowLeft') { if (n.children.length && open.has(id)) toggle(id, false); else if (parent[id]) focusOn(parent[id]); }
      else if (e.key === 'Enter' || e.key === ' ') select(id);
      else used = false;
      if (used) e.preventDefault();
    });
    if (sel) select(sel);
  }

  WG.classTree = {mount: mount};
})();
