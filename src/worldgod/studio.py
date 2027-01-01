"""Studio: run simulations and tweak values from a browser, between runs.

Runs on 127.0.0.1 only. Saves go through the same validation as a simulation run,
so a change that breaks the content is rejected and nothing is written.
"""
from __future__ import annotations

import argparse
import html
import json
import logging
import re
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yaml

from .content import FILES, OPTIONAL_FILES, build_world, load_content, parse_content
from .cycle import run_cycle
from .interpreter import require_pypy
from .report import render_report
from .scenarios import SCENARIOS
from .yamledit import set_value

ROOT = Path(__file__).resolve().parents[2]
CONTENT_DIR = ROOT / "content"
REPORTS_DIR = ROOT / "reports"

SECTION_TITLES = {
    "time": "Time",
    "balance": "Order and Chaos",
    "npc": "NPC decisions",
    "echo": "Echoes",
    "factions": "Faction AI",
    "goddesses": "Goddesses",
    "relations": "Relations",
}

CSS = """
:root{--bg:#f6f6f4;--fg:#1d1d1f;--muted:#6b6b72;--card:#fff;--line:#e2e2de;--accent:#2563eb;--bad:#dc2626;--good:#16a34a}
@media (prefers-color-scheme: dark){:root{--bg:#131316;--fg:#ededf0;--muted:#9c9ca6;--card:#1c1c21;--line:#2e2e36;--accent:#7aa2ff}}
*{box-sizing:border-box}
body{font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--fg);margin:0}
header,main{max-width:1100px;margin:0 auto;padding:16px}
h1{font-size:22px;margin:8px 0 2px} h2{font-size:16px;margin:0 0 10px} h3{font-size:14px;margin:14px 0 6px;color:var(--muted)}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin:16px 0}
.muted{color:var(--muted)}
.row{display:flex;flex-wrap:wrap;gap:12px;align-items:end}
label{display:flex;flex-direction:column;gap:4px;font-size:12px;color:var(--muted)}
input,select{background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font:inherit;min-width:0}
input[type=number]{width:110px} input[type=checkbox]{width:18px;height:18px}
.fields{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:10px 14px}
.field{display:flex;flex-direction:column;gap:3px}
.field.check{flex-direction:row;align-items:center;gap:8px}
.field.changed input{outline:2px solid var(--accent);outline-offset:0}
button{font:inherit;border:1px solid var(--accent);background:var(--accent);color:#fff;border-radius:6px;padding:7px 14px;cursor:pointer}
button.secondary{background:transparent;color:var(--accent)}
button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
#status{min-height:22px;margin-top:10px}
#status.bad{color:var(--bad)} #status.good{color:var(--good)}
a{color:var(--accent)}
ul.runs{list-style:none;padding:0;margin:0} ul.runs li{padding:4px 0;border-bottom:1px solid var(--line)}
"""

NAV_HTML = ("<nav class='nav'><a href='/'>Settings and runs</a>"
            "<a href='/factions'>Starting resources</a></nav>")

TABLE_CSS = """
.nav{display:flex;gap:8px;margin:4px 0 8px}
.top{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px}
dialog{width:min(980px,95vw);max-height:90vh;border:1px solid #ccc;border-radius:8px;padding:16px}
.live-map{margin:8px 0 12px}
.live-map .map{width:100%;height:auto;display:block}
.maplabel{fill:#111;stroke:#fff;stroke-width:3;paint-order:stroke;font-size:12px;font-weight:700}
.marknum{fill:#1d1d1a;font-size:11px;font-weight:700}
.dungeon-mark{fill:#7c3aed;stroke:#fff;stroke-width:2}
.dungeon-mark[data-status=collapsed]{fill:#9ca3af}
dialog::backdrop{background:rgba(0,0,0,.35)}
.nav a,.pill{display:inline-block;color:var(--accent);text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:3px 12px;background:var(--card)}
.nav a:hover,.pill:hover{border-color:var(--accent)}
.nav a:focus-visible,.pill:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
ul.runs li{border-bottom:none;padding:3px 0}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:middle}
th{font-size:12px;color:var(--muted);font-weight:600}
td input,td select{width:100%;max-width:160px}
td input[type=text]{max-width:260px}
"""

SESSION_JS = """
const sStatus = document.getElementById('sStatus');
const sMinor = document.getElementById('sMinor');
const sAuto = document.getElementById('sAuto');
const sCadence = document.getElementById('sCadence');
let busy = false, timer = null, history = [];
function esc(s){ return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'})[c]); }

// One clock for the whole page. A day is 240 beats of 5 seconds (20 minutes of real time); the in-game day is 24 hours,
// so each beat is 6 in-game minutes. The label shows the day, the in-game time, the beat and the real time so far.
function clockOf(beat){
  const day = Math.floor(beat / 240) + 1;
  const mins = Math.floor((beat % 240) * 6);
  const hh = String(Math.floor(mins / 60)).padStart(2, '0');
  const mm = String(mins % 60).padStart(2, '0');
  const secs = beat * 5;
  const real = secs < 60 ? secs + ' s' : (Math.floor(secs / 60) + ' min ' + (secs % 60) + ' s');
  return 'Day ' + day + ', ' + hh + ':' + mm + ' (beat ' + beat + ', ' + real + ' of real time)';
}
function say(text, kind){ sStatus.textContent = text; sStatus.className = kind || ''; }
function minorOn(){ return sMinor.checked; }
function eventRow(e){
  return '<li class="ev ' + e.category + '"' + (e.category === 'minor' && !minorOn() ? ' hidden' : '') + '><span class="muted">' +
    esc(e.kind) + '</span> ' + esc(e.text) + (e.who ? ' <span class="muted">[' + esc(e.who) + ']</span>' : '') + '</li>';
}
function eventList(events){ return events.length ? '<ul class="turns">' + events.map(eventRow).join('') + '</ul>' : '<p class="muted">Nothing happened.</p>'; }
function changeList(items){ return items.length ? '<ul class="turns">' + items.map(i => '<li>' + esc(i) + '</li>').join('') + '</ul>' : '<p class="muted">Nothing changed.</p>'; }
function overviewHtml(o){
  if (!o) return '';
  const map = o.map ? '<div class="live-map">' + o.map + '</div>' : '';
  const factions = o.factions.map(f => '<tr><td>' + esc(f.name) + '</td><td>' + f.power + '</td><td>' + f.treasury + '</td></tr>').join('');
  const gods = o.goddesses.map(g => esc(g.name) + ' ' + g.power).join(' &middot; ');
  return map + '<h3>Overview</h3><p>' + clockOf(o.cycle) + ' &middot; ' + o.people + ' people &middot; realm score ' + o.realm_score +
    ' &middot; fallen ' + o.fallen + '</p><table><tr><th>Faction</th><th>Power</th><th>Treasury</th></tr>' + factions + '</table>' +
    (gods ? '<p class="muted">Goddesses: ' + gods + '</p>' : '');
}
function showCurrent(rec, overview){
  document.getElementById('sOverview').innerHTML = overviewHtml(overview);
  document.getElementById('sCycleTitle').textContent = clockOf(rec.cycle) + ' (took ' + rec.seconds.toFixed(2) + ' s)';
  document.getElementById('sOut').innerHTML = '<h3>What changed</h3>' + changeList(rec.changes) +
    '<h3>What happened</h3>' + eventList(rec.events);
}
function renderHistory(){
  const box = document.getElementById('sHistory');
  if (!history.length) { box.innerHTML = '<p class="muted">No beats played yet. Earlier beats appear here.</p>'; return; }
  box.innerHTML = history.slice().reverse().map(rec => {
    const major = rec.events.filter(e => e.category === 'major').length;
    const minor = rec.events.length - major;
    return '<details><summary>' + clockOf(rec.cycle) + ' &middot; ' + rec.seconds.toFixed(2) + ' s &middot; ' + major + ' major, ' + minor + ' minor</summary>' +
      '<h3>What changed</h3>' + changeList(rec.changes) + '<h3>What happened</h3>' + eventList(rec.events) + '</details>';
  }).join('');
}
function applyMinor(){ document.querySelectorAll('.ev.minor').forEach(li => { li.hidden = !minorOn(); }); }
sMinor.addEventListener('change', applyMinor);

async function loadState(){
  const r = await fetch('/api/session/state');
  const j = await r.json();
  if (!j.started) { say('Start a session to begin.'); return; }
  history = j.history;
  if (history.length) showCurrent(history[history.length - 1], j.overview);
  else document.getElementById('sOverview').innerHTML = overviewHtml(j.overview);
  renderHistory();
}

let pollTimer = null;
async function pollProgress(){
  try {
    const r = await fetch('/api/session/progress');
    const p = await r.json();
    document.getElementById('sProgress').hidden = false;
    document.getElementById('sBar').value = Math.round((p.fraction || 0) * 100);
    document.getElementById('sBarText').textContent = p.busy ? (p.label || 'Starting...') : 'Finished.';
    const log = document.getElementById('sRunLog');
    const atEnd = log.scrollTop + log.clientHeight >= log.scrollHeight - 4;
    log.textContent = p.log.join('\\n');
    if (atEnd) log.scrollTop = log.scrollHeight;
  } catch (e) { /* the next poll will try again */ }
}
function startPolling(){ stopPolling(); pollProgress(); pollTimer = setInterval(pollProgress, 250); }
function stopPolling(){ if (pollTimer) clearInterval(pollTimer); pollTimer = null; pollProgress(); }

async function advance(n){
  if (busy) return false;
  busy = true;
  say('Playing ' + n + ' beat' + (n > 1 ? 's' : '') + '...');
  const began = performance.now();
  startPolling();
  try {
    const r = await fetch('/api/session/advance', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({cycles: n})});
    const j = await r.json();
    if (j.waiting) { stopPolling(); showPrompts(j.waiting); stopAuto(); say('A choice is needed before the next beat.', 'bad'); return false; }
    if (!j.ok) { say(j.error, 'bad'); stopAuto(); return false; }
    stopPolling();
    const waited = ((performance.now() - began) / 1000).toFixed(2);
    history = history.concat(j.cycles);
    showCurrent(j.cycles[j.cycles.length - 1], j.overview);
    applyMinor();
    renderHistory();
    say('Beats ' + j.from_cycle + ' to ' + j.to_cycle + ' played. The last beat took ' + j.last_seconds.toFixed(2) +
        ' s on the server; this request took ' + waited + ' s.', 'good');
    return true;
  } finally { busy = false; stopPolling(); }
}

function showPrompts(prompts){
  const box = document.getElementById('sPrompts');
  box.innerHTML = prompts.map(p => '<div class="prompt"><p><strong>' + esc(p.label) + '</strong></p>' +
    p.options.map(o => '<button type="button" data-player="' + esc(p.player) + '" data-prompt="' + esc(p.id) +
      '" data-option="' + esc(o) + '">' + esc(o) + '</button>').join(' ') + '</div>').join('');
  box.hidden = false;
  box.querySelectorAll('button').forEach(b => b.addEventListener('click', async () => {
    const r = await fetch('/api/session/answer', {method: 'POST', headers: {'content-type': 'application/json'},
      body: JSON.stringify({player: b.dataset.player, prompt: b.dataset.prompt, option: b.dataset.option})});
    const j = await r.json();
    if (!j.ok) { say(j.error, 'bad'); return; }
    box.hidden = true;
    say('Answer kept. Press Next beat to continue.', 'good');
  }));
}
function stopAuto(){ if (timer) clearInterval(timer); timer = null; sAuto.checked = false; }
function startAuto(){
  const sec = Math.max(1, Number(sCadence.value) || 5);
  stopAuto();
  sAuto.checked = true;
  timer = setInterval(() => { advance(1); }, sec * 1000);
  say('Auto-advancing one beat every ' + sec + ' s. A beat that takes longer than that delays the next one.');
}
sAuto.addEventListener('change', () => { if (sAuto.checked) startAuto(); else stopAuto(); });

document.getElementById('sStart').addEventListener('click', async () => {
  stopAuto();
  const seed = document.getElementById('sSeed').value || 'demo';
  const scenario = document.getElementById('sScenario').value;
  const r = await fetch('/api/session/start', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({seed, scenario})});
  const j = await r.json();
  if (!j.ok) { say(j.error, 'bad'); return; }
  history = [];
  document.getElementById('sOut').innerHTML = '';
  document.getElementById('sCycleTitle').textContent = '';
  await loadState();
  say('Session started at ' + clockOf(0) + '. Press Next beat to play the first one.', 'good');
});
document.getElementById('sNext').addEventListener('click', () => { advance(1); });
async function loadUnits(){
  const r = await fetch('/api/session/units');
  const j = await r.json();
  const sel = document.getElementById('ffUnit');
  sel.innerHTML = Object.entries(j.units).map(([k, u]) =>
    '<option value="' + esc(k) + '"' + (k === 'day' ? ' selected' : '') + '>' + esc(u.label) + ' · ' + u.beats + ' beats</option>').join('');
}
document.getElementById('ffGo').addEventListener('click', async () => {
  const amount = Math.max(1, Number(document.getElementById('ffAmount').value) || 1);
  const unit = document.getElementById('ffUnit').value;
  if (busy) return;
  busy = true;
  say('Fast-forwarding ' + amount + ' ' + unit + (amount > 1 ? 's' : '') + '. This can take a while; the bar shows progress.', '');
  startPolling();
  try {
    const r = await fetch('/api/session/fastforward', {method: 'POST', headers: {'content-type': 'application/json'},
      body: JSON.stringify({amount: amount, unit: unit})});
    const j = await r.json();
    if (j.waiting) { showPrompts(j.waiting); say('A choice is needed before time can pass.', 'bad'); return; }
    if (!j.ok) { say(j.error, 'bad'); return; }
    await loadState();
    say('Fast-forwarded to ' + clockOf(j.to_cycle) + '. The last beat took ' + j.last_seconds.toFixed(2) + ' s.', 'good');
  } finally { busy = false; stopPolling(); }
});
loadUnits();
document.getElementById('sAdvance').addEventListener('click', () => {
  advance(Math.min(Math.max(Number(document.getElementById('sCycles').value) || 1, 1), 500));
});
document.getElementById('sReport').addEventListener('click', async () => {
  const r = await fetch('/api/session/report', {method: 'POST', headers: {'content-type': 'application/json'}, body: '{}'});
  const j = await r.json();
  if (j.ok) window.open(j.url, '_blank'); else say(j.error, 'bad');
});
function showPane(name){
  const current = name === 'current';
  document.getElementById('paneCurrent').hidden = !current;
  document.getElementById('paneHistory').hidden = current;
  document.getElementById('tabCurrent').setAttribute('aria-pressed', String(current));
  document.getElementById('tabHistory').setAttribute('aria-pressed', String(!current));
}
document.getElementById('tabCurrent').addEventListener('click', () => showPane('current'));
document.getElementById('tabHistory').addEventListener('click', () => showPane('history'));
loadState();
document.getElementById('openSettings').addEventListener('click', () => document.getElementById('settings').showModal());
document.getElementById('closeSettings').addEventListener('click', () => document.getElementById('settings').close());
"""


JS = """
const status = document.getElementById('status');
function say(text, kind){ status.textContent = text; status.className = kind || ''; }
function collect(){
  const changes = [];
  document.querySelectorAll('[data-path]').forEach(el => {
    if (el.dataset.kind === 'bool') {
      const v = el.checked;
      if (String(v) !== el.dataset.orig) changes.push({file: el.dataset.file, path: JSON.parse(el.dataset.path), value: v});
    } else {
      const v = el.valueAsNumber;
      if (!Number.isNaN(v) && v !== Number(el.dataset.orig)) changes.push({file: el.dataset.file, path: JSON.parse(el.dataset.path), value: v});
    }
  });
  return changes;
}
async function saveSettings(){
  const changes = collect();
  if (!changes.length) return {ok: true, changes};
  const r = await fetch('/api/settings', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({changes})});
  const j = await r.json();
  if (!j.ok) throw new Error(j.error);
  return {ok: true, changes};
}
document.getElementById('save').addEventListener('click', async () => {
  try { const r = await saveSettings(); say(r.changes.length ? 'Saved ' + r.changes.length + ' change(s).' : 'Nothing to save.', 'good'); if (r.changes.length) setTimeout(() => location.reload(), 400); }
  catch (e) { say('Not saved: ' + e.message, 'bad'); }
});
async function runNow(){
  const seed = document.getElementById('seed').value || 'age';
  const cycles = Number(document.getElementById('cycles').value) || 100;
  const scenario = document.getElementById('scenario').value;
  say('Running ' + cycles + ' beats...', '');
  const r = await fetch('/api/run', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({seed, cycles, scenario})});
  const j = await r.json();
  if (!j.ok) throw new Error(j.error);
  say('Report ready.', 'good');
  window.open(j.url, '_blank');
  setTimeout(() => location.reload(), 600);
}
document.getElementById('run').addEventListener('click', () => runNow().catch(e => say('Run failed: ' + e.message, 'bad')));
document.getElementById('both').addEventListener('click', async () => {
  try { await saveSettings(); await runNow(); } catch (e) { say('Failed: ' + e.message, 'bad'); }
});
"""


def read_texts(content_dir: Path = CONTENT_DIR) -> dict[str, str]:
    texts = {name: (content_dir / name).read_text(encoding="utf-8") for name in FILES}
    texts.update({name: (content_dir / name).read_text(encoding="utf-8") for name in OPTIONAL_FILES if (content_dir / name).exists()})
    return texts  # the optional files ride along, so a run the studio makes has the same content as one from disk


def _leaves(data: dict, prefix: list[str]):
    for key, value in data.items():
        if isinstance(value, dict):
            yield from _leaves(value, prefix + [key])
        elif isinstance(value, (bool, int, float)):
            yield prefix + [key], value


def settings_fields(texts: dict[str, str]) -> list[dict]:
    """Every value the studio lets you tweak, with where it lives and which section it belongs to."""
    config = yaml.safe_load(texts["config.yaml"])
    world = yaml.safe_load(texts["world.yaml"])
    fields: list[dict] = []

    def add(file, path, value, section):
        fields.append({"file": file, "path": path, "value": value, "section": section, "label": path[-1]})

    for path, value in _leaves(config, []):
        add("config.yaml", path, value, SECTION_TITLES.get(path[0], path[0].title()))
    for fid, f in world["factions"].items():
        section = f"Faction: {f['name']}"
        for key in ("desired_score", "tolerance", "can_ally"):
            add("world.yaml", ["factions", fid, key], f[key], section)
    for gid, g in world.get("goddesses", {}).items():
        add("world.yaml", ["goddesses", gid, "power"], g["power"], f"Goddess: {g['name']}")
    for rid, r in world["regions"].items():
        for key in ("stability", "defense"):
            add("world.yaml", ["regions", rid, key], r[key], f"Region: {r['name']}")
    for nid, n in world["npcs"].items():
        for key in ("level", "wealth", "order_affinity"):
            if key in n:
                add("world.yaml", ["npcs", nid, key], n[key], "People")
                fields[-1]["label"] = f"{n['name']} {key.replace('_', ' ')}"
    return fields


def apply_changes(texts: dict[str, str], changes: list[dict]) -> dict[str, str]:
    """Return new file texts with the changes applied. Raises ValueError if the result is inconsistent."""
    new = dict(texts)
    for change in changes:
        if change["file"] not in new:
            raise ValueError(f"unknown file {change['file']!r}")
        new[change["file"]] = set_value(new[change["file"]], change["path"], change["value"])
    parse_content(new)  # validates the whole content; raises ValueError with reasons
    return new


FACTIONS_JS = """
const status = document.getElementById('status');
function say(text, kind){ status.textContent = text; status.className = kind || ''; }
function parseInventory(raw){
  const out = {};
  if (!raw.trim()) return out;
  raw.split(',').forEach(part => {
    const [name, amount] = part.split(':').map(s => (s || '').trim());
    if (!name) return;
    const n = Number(amount);
    if (Number.isNaN(n)) throw new Error('"' + name + '" needs a number, like ' + name + ': 1');
    out[name] = n;
  });
  return out;
}
function collect(){
  const changes = [];
  document.querySelectorAll('[data-path]').forEach(el => {
    const kind = el.dataset.kind;
    let value;
    if (kind === 'number') {
      value = el.valueAsNumber;
      if (Number.isNaN(value) || value === Number(el.dataset.orig)) return;
    } else if (kind === 'select') {
      value = el.value;
      if (value === el.dataset.orig) return;
    } else if (kind === 'inventory') {
      if (el.value.trim() === el.dataset.orig.trim()) return;
      value = parseInventory(el.value);
    } else { return; }
    changes.push({file: el.dataset.file, path: JSON.parse(el.dataset.path), value});
  });
  return changes;
}
document.getElementById('save').addEventListener('click', async () => {
  try {
    const changes = collect();
    if (!changes.length) { say('Nothing to save.', ''); return; }
    const r = await fetch('/api/settings', {method: 'POST', headers: {'content-type': 'application/json'}, body: JSON.stringify({changes})});
    const j = await r.json();
    if (!j.ok) throw new Error(j.error);
    say('Saved ' + changes.length + ' change(s).', 'good');
    setTimeout(() => location.reload(), 400);
  } catch (e) { say('Not saved: ' + e.message, 'bad'); }
});
"""


def faction_resources(texts: dict[str, str]) -> list[dict]:
    """Each faction's holdings (regions) and members, read from the world file."""
    world = yaml.safe_load(texts["world.yaml"])
    groups = []
    for fid, faction in world["factions"].items():
        groups.append({
            "id": fid,
            "name": faction["name"],
            "leader": faction["leader"],
            "regions": [(rid, r) for rid, r in world["regions"].items() if r["owner"] == fid],
            "members": [(nid, n) for nid, n in world["npcs"].items() if n.get("faction") == fid],
        })
    independents = [(nid, n) for nid, n in world["npcs"].items() if n.get("faction") is None]
    if independents:
        groups.append({"id": None, "name": "Independent", "leader": None, "regions": [], "members": independents})
    return groups


def _number_input(file: str, path: list[str], value) -> str:
    value = 0 if value is None else value
    path_attr = html.escape(json.dumps(path), quote=True)
    return (f'<input type="number" step="any" data-kind="number" data-orig="{value}" value="{value}" '
            f'data-file="{file}" data-path="{path_attr}" aria-label="{html.escape(".".join(path))}">')


def _select_input(file: str, path: list[str], value: str, options: list[tuple[str, str]]) -> str:
    path_attr = html.escape(json.dumps(path), quote=True)
    opts = "".join(
        f'<option value="{html.escape(v)}"{" selected" if v == value else ""}>{html.escape(label)}</option>'
        for v, label in options
    )
    return (f'<select data-kind="select" data-orig="{html.escape(value)}" data-file="{file}" '
            f'data-path="{path_attr}" aria-label="{html.escape(".".join(path))}">{opts}</select>')


def _goddess_resources_html(texts: dict[str, str]) -> str:
    """Starting power of each goddess, editable like everything else on this page."""
    world = yaml.safe_load(texts["world.yaml"])
    goddesses = world.get("goddesses", {})
    if not goddesses:
        return ""
    rows = "".join(
        f"<tr><th scope='row'>{html.escape(g['name'])}<div class='muted'>{html.escape(g['alignment'])}</div></th>"
        f"<td>{_number_input('world.yaml', ['goddesses', gid, 'power'], g.get('power'))}</td></tr>"
        for gid, g in goddesses.items()
    )
    return (f"<section><h2>Goddesses</h2>"
            f"<p class='muted'>Starting power. Goddesses cannot act in the world directly: they gain power each day "
            f"and spend it empowering champions.</p>"
            f"<div class='scroll'><table><thead><tr><th>Goddess</th><th>Starting power</th></tr></thead>"
            f"<tbody>{rows}</tbody></table></div></section>")


def render_factions_page(texts: dict[str, str]) -> str:
    world = yaml.safe_load(texts["world.yaml"])
    faction_options = [(fid, f["name"]) for fid, f in world["factions"].items()]
    sections = []
    for group in faction_resources(texts):
        region_rows = "".join(
            f"<tr><th scope='row'>{html.escape(r['name'])}</th>"
            f"<td>{_select_input('world.yaml', ['regions', rid, 'owner'], r['owner'], faction_options)}</td>"
            f"<td>{_number_input('world.yaml', ['regions', rid, 'defense'], r.get('defense'))}</td>"
            f"<td>{_number_input('world.yaml', ['regions', rid, 'stability'], r.get('stability'))}</td></tr>"
            for rid, r in group["regions"]
        ) or "<tr><td colspan='4' class='muted'>No regions held.</td></tr>"

        member_rows = []
        for nid, n in group["members"]:
            inventory = ", ".join(f"{k}: {v:g}" if isinstance(v, (int, float)) else f"{k}: {v}"
                                  for k, v in (n.get("inventory") or {}).items())
            inv_path = html.escape(json.dumps(["npcs", nid, "inventory"]), quote=True)
            role = "leader" if group["leader"] == nid else "member"
            member_rows.append(
                f"<tr><th scope='row'>{html.escape(n['name'])}<div class='muted'>{role} · {html.escape(n['archetype'])}</div></th>"
                f"<td>{_number_input('world.yaml', ['npcs', nid, 'level'], n.get('level', 1))}"
                f"<div class='muted'>{html.escape(n.get('class', 'villager'))}</div></td>"
                f"<td>{_number_input('world.yaml', ['npcs', nid, 'wealth'], n.get('wealth'))}</td>"
                f"<td>{_number_input('world.yaml', ['npcs', nid, 'knowledge'], n.get('knowledge'))}</td>"
                f"<td><input type='text' data-kind='inventory' data-orig='{html.escape(inventory)}' "
                f"value='{html.escape(inventory)}' data-file='world.yaml' data-path='{inv_path}' "
                f"aria-label='{html.escape(n['name'])} holdings' placeholder='ore: 1, supplies: 2'></td></tr>"
            )
        member_table = "".join(member_rows) or "<tr><td colspan='5' class='muted'>No members.</td></tr>"
        power = (f"<span class='muted'>members' levels {sum(n.get('level', 1) for _, n in group['members']):g}</span>"
                 if group["id"] else "")
        sections.append(
            f"<section><h2>{html.escape(group['name'])} {power}</h2>"
            f"<h3>Holdings</h3><div class='scroll'><table><thead><tr><th>Region</th><th>Held by</th>"
            f"<th>Defense</th><th>Stability</th></tr></thead><tbody>{region_rows}</tbody></table></div>"
            f"<h3>Members</h3><div class='scroll'><table><thead><tr><th>Person</th><th>Level and class</th><th>Wealth</th>"
            f"<th>Knowledge</th><th>Holdings</th></tr></thead><tbody>{member_table}</tbody></table></div></section>"
        )

    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>WorldGod factions</title><style>{CSS}{TABLE_CSS}</style></head><body>"
        f"<header>{NAV_HTML}<h1>Starting resources</h1>"
        "<p class='muted'>What each faction starts with: who holds which region, and each member's power, "
        "wealth, knowledge, and holdings. Holdings are written as name: amount, separated by commas. "
        "Changes are checked before anything is written and take effect on the next run.</p>"
        f"<div class='row'><button id='save' type='button'>Save resources</button></div>"
        f"<div id='status' role='status' aria-live='polite'></div></header>"
        f"<main>{''.join(sections)}{_goddess_resources_html(texts)}</main>"
        f"<script>{FACTIONS_JS}</script></body></html>"
    )


def run_simulation(seed: str, cycles: int, scenario: str) -> Path:
    content = load_content(CONTENT_DIR)
    world = build_world(content, seed)
    scripted = SCENARIOS[scenario]()
    for _ in range(cycles):
        run_cycle(world, content, scripted.get(world.cycle + 1, []))
    REPORTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    path = REPORTS_DIR / f"run-{stamp}-{seed}.html"
    path.write_text(render_report(world, content, f"Age {seed}"), encoding="utf-8")
    return path


def recent_reports(limit: int = 20) -> list[Path]:
    if not REPORTS_DIR.exists():
        return []
    return sorted(REPORTS_DIR.glob("run-*.html"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]


def _field_html(field: dict) -> str:
    path_attr = html.escape(json.dumps(field["path"]), quote=True)
    base = f'data-file="{html.escape(field["file"])}" data-path="{path_attr}"'
    label = html.escape(field["label"])
    if isinstance(field["value"], bool):
        orig = "true" if field["value"] else "false"
        checked = " checked" if field["value"] else ""
        return (f'<label class="field check"><input type="checkbox" data-kind="bool" '
                f'data-orig="{orig}" {base}{checked}> {label}</label>')
    value = field["value"]
    return (f'<label class="field">{label}<input type="number" step="any" data-kind="number" '
            f'data-orig="{value}" value="{value}" {base}></label>')


def render_page(texts: dict[str, str], recent: list[Path]) -> str:
    sections: dict[str, list[dict]] = {}
    for field in settings_fields(texts):
        sections.setdefault(field["section"], []).append(field)

    settings_html = "".join(
        f"<section><h2>{html.escape(name)}</h2><div class='fields'>"
        + "".join(_field_html(f) for f in items) + "</div></section>"
        for name, items in sections.items()
    )
    options = "".join(
        f'<option value="{html.escape(s)}"{" selected" if s == "blacksmith" else ""}>{html.escape(s)}</option>'
        for s in SCENARIOS
    )
    runs = "".join(
        f'<li><a class="pill" href="/reports/{html.escape(p.name)}" target="_blank">{html.escape(p.name)}</a></li>'
        for p in recent
    ) or '<li class="muted">No runs yet.</li>'

    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>WorldGod studio</title><style>{CSS}{TABLE_CSS}</style></head><body>"
        "<header class='top'><h1>WorldGod</h1>"
        "<div class='row'>"
        "<button id='openSettings' type='button' class='secondary'>Settings</button>"
        "<a href='/factions'>Starting resources</a></div></header>"
        "<main>"
        "<section id='live'>"
        "<p class='muted'>Time in this view: a beat is 5 seconds of real time and 6 minutes of in-game time, "
        "so 240 beats (20 real minutes) make one in-game day. The clock shows the day, the in-game time, the beat "
        "and the real time so far.</p>"
        "<div class='row'>"
        "<label>Seed<input id='sSeed' type='text' value='demo'></label>"
        f"<label>Scenario<select id='sScenario'>{options}</select></label>"
        "<button id='sStart' type='button' class='secondary'>Start session</button>"
        "</div>"
        "<div class='row'>"
        "<button id='sNext' type='button'>Next beat</button>"
        "<label>Beats to play<input id='sCycles' type='number' min='1' max='500' value='1'></label>"
        "<button id='sAdvance' type='button' class='secondary'>Play beats</button>"
        "<label class='check'><input id='sAuto' type='checkbox'> Auto-advance every</label>"
        "<label>seconds per beat<input id='sCadence' type='number' min='1' max='600' value='5'></label>"
        "<button id='sReport' type='button' class='secondary'>Open full report</button>"
        "</div><div id='sStatus' role='status' aria-live='polite'></div>"
        "<div id='sPrompts' hidden></div>"
        "<div class='row' id='ffRow'>"
        "<label>Fast-forward <input id='ffAmount' type='number' min='1' max='100000' value='1' style='width:6em'></label>"
        "<label>of <select id='ffUnit'></select></label>"
        "<button id='ffGo' type='button' class='secondary'>Fast-forward</button>"
        "<span class='muted'>Runs the whole span and shows only the final state. Use it to grow a world before play.</span>"
        "</div>"
        "<div id='sProgress' hidden>"
        "<progress id='sBar' max='100' value='0' style='width:100%'></progress>"
        "<div id='sBarText' class='muted'></div>"
        "<pre id='sRunLog' role='log' aria-live='off' style='max-height:9em;overflow:auto;font:12px ui-monospace,monospace;"
        "white-space:pre-wrap;border:1px solid #ccc;padding:6px;margin:6px 0'></pre></div>"
        "<div class='row'>"
        "<button id='tabCurrent' type='button' aria-pressed='true'>Current</button>"
        "<button id='tabHistory' type='button' aria-pressed='false'>History</button>"
        "</div>"
        "<div id='paneCurrent'>"
        "<div id='sOverview'></div>"
        "<label class='check'><input id='sMinor' type='checkbox'> Show minor events</label>"
        "<h3 id='sCycleTitle'></h3><div id='sOut'></div></div>"
        "<div id='paneHistory' hidden><div id='sHistory'></div></div>"
        "</section>"
        "</main>"
        "<dialog id='settings' aria-labelledby='settingsTitle'>"
        "<div class='row'><h2 id='settingsTitle'>Settings</h2>"
        "<button id='closeSettings' type='button' class='secondary'>Close</button></div>"
        "<section><h3>Batch run</h3><p class='muted'>Run a whole age in one go, or change values and run again. "
        "Changed values are highlighted. Saves are checked before anything is written.</p>"
        "<div class='row'>"
        "<label>Seed<input id='seed' type='text' value='demo'></label>"
        "<label>Beats<input id='cycles' type='number' min='1' max='500' value='100'></label>"
        f"<label>Scenario<select id='scenario'>{options}</select></label>"
        "<button id='run' type='button'>Run simulation</button>"
        "<button id='both' type='button' class='secondary'>Save and run</button>"
        "<button id='save' type='button' class='secondary'>Save settings</button>"
        "</div><div id='status' role='status' aria-live='polite'></div>"
        f"<h3>Recent runs</h3><ul class='runs'>{runs}</ul></section>"
        f"{settings_html}"
        "</dialog>"
        f"<script>{JS}{SESSION_JS}</script></body></html>"
    )


PLAYER_DIR = Path(__file__).with_name("player")  # the play page: index.html, one stylesheet and a script per screen
PLAYER_TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8"}


def _known_exits(world, content, person) -> dict:
    """Where they can go from here: only the sites they know of (an unheard-of dungeon is not a place they can name), and the open ground around
    them by its name, not its id."""
    from . import locations, travel
    exits = travel.exits(world, content, person, known=locations.known_sites(world, person))
    names = locations.zone_names(world) if exits else {}
    for entry in exits.get("zones", []):
        entry["name"] = names.get(entry["id"], entry["id"])
    return exits


def travel_view(player_id: str) -> dict:
    """What the page shows for travel and sleep: the exits and the sleep options, and what is already chosen. Nothing is changed."""
    from . import session, sleeping, schedule, travel
    world, content = session.current()
    person = session.character_of_player(world, player_id) if world is not None else None
    if person is None:
        return {"available": False}
    move = session._state["moves"].get(player_id)
    asleep = sleeping.is_asleep(person)
    return {
        "available": True, "cycle": world.cycle, "minutes_per_beat": 24 * 60 // schedule.day_beats(content),
        "here": {"site": world.sites[person.site].name if person.site in world.sites else "",
                 "place": world.places[person.place].name if person.place in world.places else "", "zone": person.zone},
        "asleep": asleep,
        "wakes": schedule.calendar_at(person.asleep_until, content).clock if asleep else None,
        "trip": {"dest": person.trip.dest, "ready": person.trip.ready} if person.trip is not None else None,
        "exits": _known_exits(world, content, person),
        "sleep": sleeping.options(world, content, person, world.cycle + 1),
        "queued": {"kind": move.kind, "payload": dict(move.payload)} if move is not None else None,
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):  # keep the console quiet
        pass

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        if self._deferred is not None:
            self._deferred.append((status, body, content_type))
            return
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, payload: dict) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json; charset=utf-8")

    _deferred = None  # while a read holds the world lock, its answer is kept here and sent after the lock is let go (a slow client must not hold the world)

    def do_GET(self):
        """A page read sees the world whole: it takes the world lock, so it waits for the beat in hand (milliseconds; a fight that waits for the
        player parks the lock and reads go on being answered) and never sees a beat half done. The progress poll is the exception: it is read
        without the lock by design, so the page can show a long run moving. (This replaces the retry the studio had for "dictionary changed
        size during iteration", which dropped the connection once in a while: docs/TIME_G9.md.)"""
        path = urlparse(self.path).path
        if not path.startswith("/api/") or path == "/api/session/progress":
            return self._get()
        from . import session
        self._deferred = []
        try:
            with session.reading():
                self._get()
        except session.WorldBusy as error:
            self._deferred = None
            return self._json(503, {"ok": False, "error": str(error)})
        finally:
            answers, self._deferred = self._deferred, None
        for status, body, content_type in answers or []:
            self._send(status, body, content_type)

    def _get(self):
        path = urlparse(self.path).path
        if path == "/":
            page = render_page(read_texts(), recent_reports())
            self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
        elif path == "/api/session/state":
            from . import session
            self._json(200, session.state())
        elif path == "/play":
            self._send(200, (PLAYER_DIR / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path.startswith("/play/"):
            name = path[len("/play/"):]
            target = PLAYER_DIR / name
            if re.fullmatch(r"[\w.-]+", name) and target.suffix in PLAYER_TYPES and target.is_file():
                self._send(200, target.read_bytes(), PLAYER_TYPES[target.suffix])
            else:
                self._send(404, b"Not found", "text/plain")
        elif path.startswith("/art/"):   # a monster's picture (art.py): only a .png under art/monsters/<line>/
            from .art import ART_TYPES, art_file
            target = art_file(path[len("/art/"):])
            if target is None:
                self._send(404, b"Not found", "text/plain")
            else:
                self._send(200, target.read_bytes(), ART_TYPES[target.suffix])
        elif path == "/api/player/state":
            from . import session
            query = parse_qs(urlparse(self.path).query)
            self._json(200, session.player_view((query.get("player") or ["p1"])[0]))
        elif path == "/api/admin/relics":   # the blessed weapons of the content, for World mode's Admin list (read-only; the giving is POST /api/admin/relic)
            from . import session
            try:
                self._json(200, {"ok": True, "relics": session.admin_relics()})
            except ValueError as error:
                self._json(200, {"ok": False, "error": str(error)})
        elif path == "/api/player/options":
            from . import creation
            from .content import load_content
            # a new player begins as one of the basic combat classes (config new_game.start_tier), each with its card; the advanced ones are reached by training
            self._json(200, creation.starting_cards(load_content(CONTENT_DIR)))
        elif path == "/api/player/dungeons":
            from . import session
            query = parse_qs(urlparse(self.path).query)
            self._json(200, session.dungeon_options((query.get("player") or ["p1"])[0]))
        elif path == "/api/player/claimable":
            from . import session
            self._json(200, {"people": session.claimable()})
        elif path == "/api/skills/browse":
            from . import session
            query = parse_qs(urlparse(self.path).query)
            def one(name):
                return (query.get(name) or [None])[0]
            try:
                self._json(200, session.skill_browse(one("caste"), one("tier"), one("class"), one("skill"), one("player")))
            except ValueError as error:
                self._json(400, {"ok": False, "error": str(error)})
        elif path == "/api/player/rooms":
            from . import session
            query = parse_qs(urlparse(self.path).query)
            self._json(200, session.run_view((query.get("player") or ["p1"])[0]))
        elif path == "/api/player/class":
            from . import session
            query = parse_qs(urlparse(self.path).query)
            self._json(200, session.class_view((query.get("player") or ["p1"])[0]))
        elif path == "/api/player/reclass":   # the guild desk's Reclass menu: every class of the caste, the open ones first (?player=p1&class=<id> adds that class's card)
            from . import session
            query = parse_qs(urlparse(self.path).query)
            self._json(200, session.reclass_view((query.get("player") or ["p1"])[0], (query.get("class") or [""])[0]))
        elif path == "/api/player/tree":
            from . import session
            query = parse_qs(urlparse(self.path).query)
            self._json(200, session.tree_view((query.get("player") or ["p1"])[0]))
        elif path == "/api/combat/state":
            from . import session
            query = parse_qs(urlparse(self.path).query)
            def whole(name):  # ?since=N&fight=F: the fight's events after the last one the page has (docs/COMBAT_FEEL.md); a bad number is "none yet"
                try:
                    return int((query.get(name) or [""])[0])
                except ValueError:
                    return None
            self._json(200, session.combat_view((query.get("player") or ["p1"])[0], since=whole("since"), fight=whole("fight")))
        elif path == "/api/player/lore":   # what the character has learned: bestiary and readable things in the pack (?player=p1)
            from . import session
            query = parse_qs(urlparse(self.path).query)
            try:
                self._json(200, {"ok": True, **session.lore_view((query.get("player") or ["p1"])[0])})
            except ValueError as error:
                self._json(200, {"ok": False, "error": str(error)})
        elif path.startswith("/api/player/") and path.rsplit("/", 1)[1] in _menu_names():   # the G7 windows: one route, one shape each (session.MENU_VIEWS)
            from . import session
            query = parse_qs(urlparse(self.path).query)
            params = {k: v[0] for k, v in query.items() if k != "player"}
            try:
                self._json(200, {"ok": True, **session.menu_view(path.rsplit("/", 1)[1], (query.get("player") or ["p1"])[0], params)})
            except ValueError as error:
                self._json(400, {"ok": False, "error": str(error)})
        elif path == "/api/player/map":   # the player's fogged map: ?player=p1&to=<site id>&scale=auto|region|world&embed=1
            from . import session
            query = parse_qs(urlparse(self.path).query)
            try:
                self._json(200, {"ok": True, **session.map_view((query.get("player") or ["p1"])[0], (query.get("to") or [""])[0] or None,
                                                                 (query.get("scale") or ["auto"])[0], (query.get("embed") or ["0"])[0] == "1")})
            except ValueError as error:
                self._json(400, {"ok": False, "error": str(error)})
        elif path == "/api/player/travel":
            query = parse_qs(urlparse(self.path).query)
            self._json(200, travel_view((query.get("player") or ["p1"])[0]))
        elif path == "/api/session/units":
            from . import session
            self._json(200, {"units": session.time_units()})
        elif path == "/api/session/progress":
            from . import session
            self._json(200, session.progress())
        elif path == "/factions":
            page = render_factions_page(read_texts())
            self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
        elif path.startswith("/reports/"):
            name = path[len("/reports/"):]
            target = REPORTS_DIR / name
            if re.fullmatch(r"[\w.-]+\.html", name) and target.is_file():
                self._send(200, target.read_bytes(), "text/html; charset=utf-8")
            else:
                self._send(404, b"Not found", "text/plain")
        else:
            self._send(404, b"Not found", "text/plain")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0) or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            return self._json(400, {"ok": False, "error": "bad request"})
        path = urlparse(self.path).path

        if path == "/api/settings":
            texts = read_texts()
            try:
                new = apply_changes(texts, body.get("changes", []))
            except (ValueError, KeyError) as error:
                return self._json(400, {"ok": False, "error": str(error)})
            written = []
            for name in FILES:
                if new[name] != texts[name]:
                    (CONTENT_DIR / name).write_text(new[name], encoding="utf-8")
                    written.append(name)
            return self._json(200, {"ok": True, "written": written})

        if path == "/api/session/start":
            from . import session
            seed = re.sub(r"[^A-Za-z0-9_-]", "", str(body.get("seed", ""))) or "age"
            scenario = body.get("scenario", "blacksmith")
            if scenario not in SCENARIOS:
                return self._json(400, {"ok": False, "error": f"unknown scenario {scenario!r}"})
            session.start(CONTENT_DIR, seed, scenario)
            return self._json(200, {"ok": True, "cycle": 0})

        if path == "/api/session/newgame":   # {"seed"?}: a fresh world on the config's new_game defaults (scenario none, adventure mode), with the class cards to choose from
            from . import session
            seed = re.sub(r"[^A-Za-z0-9_-]", "", str(body.get("seed", ""))) or None
            return self._json(200, {"ok": True, **session.new_game(CONTENT_DIR, seed)})

        if path == "/api/session/advance":
            from . import session
            try:
                result = session.advance(min(max(int(body.get("cycles", 1)), 1), 500))
            except session.WaitingForPlayer as waiting:
                return self._json(409, {"ok": False, "waiting": waiting.prompts,
                                        "error": "a choice is needed before the next beat"})
            except session.WorldWaits as error:  # adventure mode: time moves only when the player acts (skip, interact)
                return self._json(400, {"ok": False, "error": str(error), "mode": "adventure", "refused": "world_waits"})
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **result})

        if path == "/api/session/mode":   # {"mode": "adventure" | "world"}: the world waits for the player, or runs on request
            from . import session
            try:
                done = session.set_mode(str(body.get("mode", "")))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path in ("/api/player/claim", "/api/player/abandon", "/api/player/logoff", "/api/player/logon"):
            from . import session
            player = str(body.get("player", "p1"))
            try:
                if path == "/api/player/claim":
                    done = session.claim_npc(player, str(body.get("npc", "")))
                elif path == "/api/player/abandon":
                    done = session.abandon_character(player)
                elif path == "/api/player/logoff":
                    done = session.log_off_character(player)
                else:
                    done = session.log_on_character(player)
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/enter":
            from . import session
            try:
                companions = body.get("companions")  # absent: the character's party goes in; a list (even empty) is the companions named
                done = session.queue_enter(str(body.get("player", "p1")), str(body.get("dungeon", "")),
                                           None if companions is None else list(companions), dict(body.get("choices") or {}))
            except session.EnterRefused as error:   # with what is missing and what to do, as a menu refusal has them
                return self._json(200, {"ok": False, "error": str(error), "missing": error.missing, "next_step": error.next_step,
                                        "alternative": error.alternative})  # a refusal is an answer, not a failed request: 200 with ok false, so the browser logs no error
            except ValueError as error:
                return self._json(200, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/depths":   # {player, what: "floor" | "warden"}: a player's monster goes down into the floor, or to its warden (depths.py)
            from . import session
            try:
                done = session.queue_depths(str(body.get("player", "p1")), str(body.get("what", "")), str(body.get("to", "")))
            except ValueError as error:
                return self._json(200, {"ok": False, "error": str(error)})   # a refusal is an answer, not a failed request
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/evolve/plan":   # {player, to: "line/stage", picks: [part ids], extra?: true}: the path, the picks made, the full list for the next one (with `extra`, the list for the next extra part bought with spare bio-mass), and what it would change
            from . import session
            try:
                done = session.evolve_plan(str(body.get("player", "p1")), str(body.get("to", "")), list(body.get("picks") or []), bool(body.get("extra")))
            except ValueError as error:
                return self._json(200, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/evolve/told":   # {player}: the wake-up report has been read
            from . import session
            try:
                done = session.evolve_told(str(body.get("player", "p1")))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/halls":   # {player, what: "start" | "go" | "rest" | "explore" | "choose" | "leave", to?, companions?, hours?, floor?}: a player's adventurer in the Proving Halls (halls.py)
            from . import session
            try:
                done = session.queue_halls(str(body.get("player", "p1")), str(body.get("what", "")), str(body.get("to", "")), list(body.get("companions") or []), str(body.get("hours", "1")),
                                           body.get("floor"))
            except ValueError as error:
                return self._json(200, {"ok": False, "error": str(error)})   # a refusal is an answer, not a failed request
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/halls/told":   # {player, what?: "result" | "last"}: the card of a Halls result has been read
            from . import session
            try:
                done = session.halls_told(str(body.get("player", "p1")), str(body.get("what", "result")))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/depths/told":   # {player}: the emergence screen has been read
            from . import session
            try:
                done = session.depths_told(str(body.get("player", "p1")), str(body.get("what", "emerge")))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/offer":   # {player, offer: id, accept: bool}: say yes or no to what the character has been offered
            from . import session
            try:
                done = session.answer_offer(str(body.get("player", "p1")), str(body.get("offer", "")), bool(body.get("accept")))
            except ValueError as error:
                return self._json(200, {"ok": False, "error": str(error)})   # a refusal is an answer, not a failed request
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/fall":   # {player, choice: "continue" | "fade"}: the fallen character's screen: spin the wheel, or fade into history (fall.py)
            from . import session
            try:
                done = session.answer_fall(str(body.get("player", "p1")), str(body.get("choice", "")))
            except ValueError as error:
                return self._json(200, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/admin/relic":   # {player, relic}: admin: put a blessed weapon (gear.yaml relics: lumenveil, riftbrand) in the character's pack
            from . import session
            try:
                done = session.admin_give_relic(str(body.get("player", "p1")), str(body.get("relic", "")))
            except ValueError as error:
                return self._json(200, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/level_up":   # {player}: the Level Up screen has been read
            from . import session
            try:
                done = session.level_up_seen(str(body.get("player", "p1")))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/pack_members":   # {player, do: "release" | "rename", member: id, name}: let a member of the monster's pack go, or rename one (monster_pack.py)
            from . import session
            try:
                done = session.monster_pack_action(str(body.get("player", "p1")), str(body.get("do", "")), str(body.get("member", "")), str(body.get("name", "")))
            except ValueError as error:
                return self._json(200, {"ok": False, "error": str(error)})   # a refusal is an answer, not a failed request
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/party":   # {player, companions: [ids]}: take them along; an empty list goes on alone
            from . import session
            try:
                done = session.set_party(str(body.get("player", "p1")), list(body.get("companions") or []))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            except Exception as error:  # never a 500 with no words: the party could not be made, and the console has the trace
                import traceback
                traceback.print_exc()
                return self._json(400, {"ok": False, "error": f"that party could not be made ({type(error).__name__})"})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/move":
            from . import session
            try:
                done = session.queue_move(str(body.get("player", "p1")), dict(body.get("to") or {}))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/sleep":   # at is "inn", "home", or "wake" to wake early
            from . import session
            try:
                done = session.queue_sleep(str(body.get("player", "p1")), str(body.get("at", "")), body.get("evolve") if isinstance(body.get("evolve"), dict) else None, str(body.get("rest_until") or ""))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/combat/act":
            from . import session
            try:
                done = session.combat_act(str(body.get("player", "p1")), body.get("action") or {})
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/create":
            from . import session
            try:
                from . import knowledge
                made = session.create_character(str(body.get("player", "p1")), body.get("spec") or {}, starting_only=not knowledge.god())
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            if body.get("mode", "adventure") in session.MODES:  # a character made on /play plays in adventure mode unless the page says otherwise
                session.set_mode(body.get("mode", "adventure"))
            return self._json(200, {"ok": True, "character": made, "mode": session.mode()})

        if path == "/api/player/action":
            from . import session
            try:
                done = session.queue_action(str(body.get("player", "p1")), str(body.get("action", "")),
                                            body.get("target"))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path in ("/api/player/save", "/api/player/load"):   # the Save and load window: a slot is written, or a slot replaces the world (session.save_slot, load_slot)
            from . import session
            try:
                if path.endswith("/save"):
                    done = session.save_slot(str(body.get("player", "p1")), str(body.get("slot", "")))
                else:
                    done = session.load_slot(str(body.get("player", "p1")), str(body.get("slot", "")), bool(body.get("confirm")))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/interact":   # a counter transaction (an action whose time is instant): done now, no beat passes
            from . import session
            try:
                done = session.interact(str(body.get("player", "p1")), str(body.get("action", "")), body.get("target"),
                                        body.get("choices") or {})
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/player/skip":   # a timed choice (walk, shift, sleep, wait): queue it and run until it is over or something needs the player
            from . import session
            try:
                done = session.skip(str(body.get("player", "p1")), body.get("until") or None, body.get("choose") or None)
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, **done})

        if path == "/api/session/fastforward":
            from . import session
            try:
                result = session.fast_forward(int(body.get("amount", 1)), str(body.get("unit", "day")))
            except session.WaitingForPlayer as waiting:
                return self._json(409, {"ok": False, "waiting": waiting.prompts,
                                        "error": "a choice is needed before time can pass"})
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, "to_cycle": result["to_cycle"], "overview": result["overview"],
                                    "last_seconds": result["last_seconds"]})

        if path == "/api/session/answer":
            from . import session
            try:
                record = session.answer(str(body.get("player", "")), str(body.get("prompt", "")), str(body.get("option", "")))
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, "answer": record})

        if path == "/api/session/pause":
            from . import session
            session.set_paused(bool(body.get("paused", True)))
            return self._json(200, {"ok": True, "paused": session.progress()["paused"]})

        if path == "/api/session/report":
            from . import session
            world, content = session.current()
            if world is None:
                return self._json(400, {"ok": False, "error": "start a session first"})
            REPORTS_DIR.mkdir(exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            path_out = REPORTS_DIR / f"session-{stamp}-{session._state['seed']}.html"
            title = f"Session {session._state['seed']}" + (" (logs trimmed by a fast-forward: covers a window, not the whole age)" if session._state.get("trimmed") else "")
            path_out.write_text(render_report(world, content, title), encoding="utf-8")
            return self._json(200, {"ok": True, "url": f"/reports/{path_out.name}"})

        if path == "/api/run":
            seed = re.sub(r"[^A-Za-z0-9_-]", "", str(body.get("seed", ""))) or "age"
            cycles = min(max(int(body.get("cycles", 100)), 1), 500)
            scenario = body.get("scenario", "blacksmith")
            if scenario not in SCENARIOS:
                return self._json(400, {"ok": False, "error": f"unknown scenario {scenario!r}"})
            try:
                report = run_simulation(seed, cycles, scenario)
            except ValueError as error:
                return self._json(400, {"ok": False, "error": str(error)})
            return self._json(200, {"ok": True, "url": f"/reports/{report.name}"})

        self._json(404, {"ok": False, "error": "not found"})


def _menu_names() -> set:
    from . import session
    return set(session.MENU_VIEWS)


class StudioServer(ThreadingHTTPServer):
    """The studio's server. The stock listen backlog is 5: a page that asks for fifteen scripts at once, while a beat is running and the
    accepting thread is starved, overflows it and the browser is refused or reset (ERR_CONNECTION_REFUSED). 128 holds any burst a page makes."""
    request_queue_size = 128
    daemon_threads = True  # a request still running does not keep the studio from stopping


def main(argv: list[str] | None = None) -> None:
    require_pypy()
    parser = argparse.ArgumentParser(description="Run and tune simulations in the browser.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-open", action="store_true", help="don't open the browser")
    parser.add_argument("--god", action="store_true", help="the god's view: the play page's answers also carry the numbers a character would not know (knowledge.py)")
    args = parser.parse_args(argv)
    if args.god:
        from . import knowledge
        knowledge.set_god(True)
    from . import session
    session.AUTOSAVE = True   # the studio is live play: the game saves before a dungeon and at bedtime
    # The run trace (expedition.trace) prints to this console: each room, fight, move and exit of a dungeon or Halls floor.
    trace_log = logging.getLogger("worldgod.trace")
    trace_log.setLevel(logging.INFO)
    if not trace_log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s TRACE %(message)s", "%H:%M:%S"))
        trace_log.addHandler(handler)

    server = StudioServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"WorldGod studio running at {url}  (Ctrl+C to stop)" + ("  [god view on]" if args.god else ""))
    if not args.no_open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":  # python -m worldgod.studio works as well as run.cmd studio
    main()
