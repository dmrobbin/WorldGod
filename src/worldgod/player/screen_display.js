/* Display (Settings): text size, colours and what shows under the page. Kept in this browser's localStorage, read and written inside try/catch
   so a browser that refuses storage still works with the defaults. The choices are applied as attributes on <html>: data-text (larger sizes
   only; standard leaves it off) and data-theme (dark, light, or none = follow the system). The page's head applies them before the first paint. */
(function () {
  'use strict';
  const WG = window.WG;
  const $ = WG.$;
  const KEY = 'worldgod.display';
  const DEFAULTS = {text: 'standard', theme: 'dark', log: 'full', fight: 'normal'};   // fight: how long each action stays on the fight screen (slow, normal, fast)
  let prefs = Object.assign({}, DEFAULTS);

  function read() {
    try {
      const saved = JSON.parse(window.localStorage.getItem(KEY) || '{}');
      return Object.assign({}, DEFAULTS, saved && typeof saved === 'object' ? saved : {});
    } catch (error) {
      return Object.assign({}, DEFAULTS);
    }
  }
  function write() {
    try { window.localStorage.setItem(KEY, JSON.stringify(prefs)); return true; } catch (error) { return false; }
  }
  function apply() {
    const h = document.documentElement;
    h.dataset.theme = ['dark', 'light', 'none'].indexOf(prefs.theme) >= 0 ? prefs.theme : 'dark';
    if (prefs.text && prefs.text !== 'standard') h.dataset.text = prefs.text; else delete h.dataset.text;
  }

  WG.prefs = function () { return prefs; };
  // A choice made somewhere else on the page (the fight screen's speed buttons): kept like one made in Settings.
  WG.setPref = function (key, value) { prefs[key] = value; apply(); write(); sync(); };
  prefs = read();
  apply();

  // The radio groups mirror the choices; a change is applied and kept at once.
  function sync() {
    ['text', 'theme', 'log', 'fight'].forEach(k => {
      document.querySelectorAll('input[name="pref' + k[0].toUpperCase() + k.slice(1) + '"]').forEach(r => { r.checked = r.value === prefs[k]; });
    });
  }
  document.querySelectorAll('input[name^="pref"]').forEach(r => {
    r.addEventListener('change', () => {
      const key = r.name.replace('pref', '').toLowerCase();
      prefs[key] = r.value;
      apply();
      $('displayMsg').textContent = write() ? 'Saved on this device.' : 'Applied for this visit. This browser would not keep it.';
      $('displayMsg').className = 'msg good';
      if (WG.renderGoal) WG.renderGoal();
      if (WG.layout) WG.layout();
    });
  });

  WG.windowHooks['win-settings'] = WG.windowHooks['win-settings'] || {};
  const before = WG.windowHooks['win-settings'].open;
  WG.windowHooks['win-settings'].open = function () { if (before) before(); sync(); $('displayMsg').textContent = ''; };
  sync();
})();
