"""Static HTML report for one simulated age: what happened, who did it, and why.

Designer view. It exposes hidden information (player identities behind echoes),
so it must never be served to players.
"""
from __future__ import annotations

import html
from collections import Counter, defaultdict

import yaml

from .model import World, public_name
from .roster import CROWN_GUARD_CLASS

PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#9333ea", "#ea580c", "#0891b2", "#64748b", "#db2777"]
ORDER_COLOR = "#2563eb"
CHAOS_COLOR = "#dc2626"

CSS = """
:root{--bg:#f6f6f4;--fg:#1d1d1f;--muted:#6b6b72;--card:#fff;--line:#e2e2de;--accent:#2563eb}
@media (prefers-color-scheme: dark){:root{--bg:#131316;--fg:#ededf0;--muted:#9c9ca6;--card:#1c1c21;--line:#2e2e36;--accent:#7aa2ff}}
*{box-sizing:border-box}
body{font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);color:var(--fg);margin:0}
header,main{max-width:1200px;margin:0 auto;padding:16px}
header h1{margin:8px 0 4px;font-size:22px}
header p{margin:0;color:var(--muted)}
nav.tabs{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0;max-width:1200px;padding:0 16px;margin-left:auto;margin-right:auto}
nav.tabs button{font:inherit;color:var(--fg);border:1px solid var(--line);border-radius:999px;padding:5px 12px;background:var(--card);cursor:pointer}
nav.tabs button:hover{border-color:var(--accent)}
nav.tabs button[aria-selected=true]{background:var(--accent);border-color:var(--accent);color:#fff}
nav.tabs button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
[hidden]{display:none !important}
nav a{color:var(--accent);text-decoration:none;border:1px solid var(--line);border-radius:999px;padding:3px 10px;background:var(--card)}
section{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:16px;margin:16px 0}
h2{margin:0 0 12px;font-size:18px}
h3{margin:16px 0 8px;font-size:15px}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}
.card{border:1px solid var(--line);border-radius:8px;padding:10px 12px}
.card b{display:block;font-size:22px}
.card span{color:var(--muted);font-size:12px}
.muted{color:var(--muted)}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%}
th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.03em}
.badge{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;border:1px solid var(--line);white-space:nowrap}
.k-action{border-color:#2563eb;color:#2563eb}
.k-crime{border-color:#dc2626;color:#dc2626;font-weight:600}
.k-echo{border-color:#9333ea;color:#9333ea}
.k-commission{border-color:#16a34a;color:#16a34a}
.k-balance{border-color:#ea580c;color:#ea580c}
.k-invariant{border-color:#dc2626;color:#dc2626;font-weight:700}
.k-failed{border-color:var(--muted);color:var(--muted)}
.k-order{border-color:#7c3aed;color:#7c3aed}
.k-goddess{border-color:#d97706;color:#d97706}
.k-diplomacy{border-color:#0891b2;color:#0891b2}
.chart{width:100%;height:auto;display:block}
.mark{fill:var(--card);stroke:var(--fg);stroke-width:1.5}
.maplabel{fill:#111;stroke:#fff;stroke-width:3;paint-order:stroke;font-size:12px;font-weight:700}
.map{width:100%;height:auto;display:block}
.marknum{fill:var(--fg);font-size:11px;font-weight:700}
.dungeon-mark{fill:#7c3aed;stroke:var(--card);stroke-width:2}
.dungeon-mark[data-status=collapsed]{fill:#9ca3af}
.dungeon-swatch{background:#7c3aed;transform:rotate(45deg);width:10px;height:10px}
.turns{margin:0;padding-left:20px;font-size:13px}
.story p{font-size:15px;line-height:1.65;max-width:72ch}
.story h3{margin-top:18px;color:var(--fg)}
.turns li{margin:3px 0}
.grid{stroke:var(--line)}
.tick{fill:var(--muted);font-size:11px}
.legend{margin-top:6px;color:var(--muted);font-size:13px}
.swatch{display:inline-block;width:10px;height:10px;border-radius:2px;margin:0 4px 0 14px;vertical-align:middle}
.swatch.dash{background:none;border-top:2px dashed;height:0;width:14px;border-radius:0}
details{margin:6px 0;border:1px solid var(--line);border-radius:8px;padding:6px 10px}
summary{cursor:pointer;font-weight:600}
.empty{color:var(--muted);font-style:italic}
.chosen{font-weight:600}
.ineligible{color:var(--muted)}
.opts{margin:0;padding-left:18px}
.opts li{margin:2px 0}
.cell{font-size:12px;border-radius:4px;padding:2px 6px;color:#fff;white-space:nowrap}
.changed{outline:2px solid var(--fg);outline-offset:-2px}
.controls{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:10px}
input,select{background:var(--card);color:var(--fg);border:1px solid var(--line);border-radius:6px;padding:6px 8px;font:inherit}
pre{background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:10px;overflow-x:auto;font-size:12px}
"""

TAB_JS = """
const tabs = [...document.querySelectorAll('[data-tab-btn]')];
const known = tabs.map(b => b.dataset.tabBtn);
function showTab(id, focus){
  if (!known.includes(id)) id = known[0];
  document.querySelectorAll('[data-tab-panel]').forEach(p => { p.hidden = p.dataset.tabPanel !== id; });
  tabs.forEach(b => {
    const on = b.dataset.tabBtn === id;
    b.setAttribute('aria-selected', on ? 'true' : 'false');
    b.tabIndex = on ? 0 : -1;
    if (on && focus) b.focus();
  });
  if (location.hash.slice(1) !== id) history.replaceState(null, '', '#' + id);
}
tabs.forEach((b, i) => {
  b.addEventListener('click', () => showTab(b.dataset.tabBtn, false));
  b.addEventListener('keydown', ev => {
    const step = {ArrowRight: 1, ArrowLeft: -1}[ev.key];
    if (!step) return;
    ev.preventDefault();
    const next = tabs[(i + step + tabs.length) % tabs.length];
    showTab(next.dataset.tabBtn, true);
  });
});
window.addEventListener('hashchange', () => showTab(location.hash.slice(1), false));
showTab(location.hash.slice(1), false);
"""

JS = """
const kind = document.getElementById('kindFilter');
const text = document.getElementById('textFilter');
const rows = document.querySelectorAll('#eventRows tr');
function applyFilter(){
  const k = kind.value, t = text.value.toLowerCase();
  let shown = 0;
  rows.forEach(r => {
    const ok = (!k || r.dataset.kind === k) && (!t || r.textContent.toLowerCase().includes(t));
    r.hidden = !ok; if (ok) shown++;
  });
  document.getElementById('eventCount').textContent = shown + ' of ' + rows.length + ' events';
}
kind.addEventListener('change', applyFilter);
text.addEventListener('input', applyFilter);
applyFilter();
"""


def e(value) -> str:
    return html.escape(str(value))


def _fmt(value: float) -> str:
    return f"{value:.1f}"


def _name(world: World, entity_id: str | None) -> str:
    if entity_id is None:
        return ""
    if entity_id in world.npcs:
        return world.person(entity_id).name
    if entity_id in world.players:
        return world.players[entity_id].name
    if entity_id in world.regions:
        return world.regions[entity_id].name
    return entity_id


def _faction_of(world: World, entity_id: str | None) -> str:
    if entity_id in world.npcs:
        faction = world.person(entity_id).faction
        return world.factions[faction].name if faction else "Independent"
    if entity_id in world.players:
        return "Players"
    return "-"


def _faction_colors(world: World) -> dict[str, str]:
    return {fid: PALETTE[i % len(PALETTE)] for i, fid in enumerate(world.factions)}


def _label(content, action_id: str, target_id: str | None, world: World) -> str:
    template = content.actions[action_id]["label"]
    return template.format(target=_name(world, target_id))


def line_chart(series, ymin: float, ymax: float, hlines=(), width=760, height=260, marks=()) -> str:
    """series: list of (name, color, [(x, y), ...]). Pure SVG, no JavaScript.

    marks: (x, y, number) points to circle and number, for the notes under the chart.
    """
    series = [s for s in series if s[2]]
    if not series:
        return '<p class="empty">Nothing to chart yet.</p>'
    xs = [x for _, _, pts in series for x, _ in pts]
    x0, x1 = min(xs), max(xs)
    if x1 == x0:
        x1 = x0 + 1
    pl, pr, pt, pb = 44, 16, 12, 28

    def X(x):
        return pl + (x - x0) / (x1 - x0) * (width - pl - pr)

    def Y(y):
        return pt + (1 - (y - ymin) / (ymax - ymin)) * (height - pt - pb)

    out = [f'<svg viewBox="0 0 {width} {height}" class="chart" role="img" '
           f'aria-label="Line chart over {int(x1 - x0)} cycles">']
    for i in range(5):
        value = ymin + (ymax - ymin) * i / 4
        out.append(f'<line class="grid" x1="{pl}" x2="{width - pr}" y1="{Y(value):.1f}" y2="{Y(value):.1f}"/>')
        out.append(f'<text class="tick" x="{pl - 6}" y="{Y(value) + 4:.1f}" text-anchor="end">{value:.0f}</text>')
    for value, _label, color in hlines:
        out.append(f'<line x1="{pl}" x2="{width - pr}" y1="{Y(value):.1f}" y2="{Y(value):.1f}" '
                   f'stroke="{color}" stroke-dasharray="5 4" opacity=".7"/>')
    for name, color, pts in series:
        path = " ".join(f"{'M' if i == 0 else 'L'}{X(x):.1f},{Y(y):.1f}" for i, (x, y) in enumerate(pts))
        out.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="2.2" '
                   f'stroke-linejoin="round"><title>{e(name)}</title></path>')
    for mx, my, num in marks:
        cx, cy = X(mx), Y(my)
        out.append(f'<circle class="mark" cx="{cx:.1f}" cy="{cy:.1f}" r="9"/>')
        out.append(f'<text class="marknum" x="{cx:.1f}" y="{cy + 4:.1f}" text-anchor="middle">{num}</text>')
    out.append(f'<text class="tick" x="{pl}" y="{height - 8}">cycle {x0:g}</text>')
    out.append(f'<text class="tick" x="{width - pr}" y="{height - 8}" text-anchor="end">cycle {x1:g}</text>')
    out.append("</svg>")
    legend = "".join(f'<span class="swatch" style="background:{c}"></span>{e(n)}' for n, c, _ in series)
    legend += "".join(
        f'<span class="swatch dash" style="border-color:{c}"></span>{e(label)} ({value:g})'
        for value, label, c in hlines
    )
    return "".join(out) + f'<div class="legend">{legend}</div>'


DRIFT = "drift toward equilibrium"


def turning_points(points, eps: float = 2.0) -> list[int]:
    """Indices of the points where a line stops rising and starts falling, or the reverse.

    Moves smaller than eps are ignored, so jitter doesn't count as a turn.
    """
    turns, last_sign = [], 0
    for i in range(1, len(points)):
        d = points[i][1] - points[i - 1][1]
        if abs(d) < eps:
            continue
        sign = 1 if d > 0 else -1
        if last_sign and sign != last_sign:
            turns.append(i - 1)
        last_sign = sign
    return turns


def cause_at(entries, cycle: int):
    """The single largest cause of change in one cycle, as (source, total change). Drift is not a cause."""
    totals: Counter = Counter()
    for c, source, delta in entries:
        if c == cycle and source != DRIFT:
            totals[source] += delta
    if not totals:
        return None
    return max(totals.items(), key=lambda kv: abs(kv[1]))


def chart_with_notes(defs, ymin: float, ymax: float, unit: str = "", hlines=()) -> str:
    """A line chart where each line's biggest turning points are numbered and explained below.

    defs: list of (name, colour, points, entries, limit), where entries are (cycle, source, delta).
    """
    series, marks, notes = [], [], []
    number = 0
    for name, color, pts, entries, limit in defs:
        series.append((name, color, pts))
        found = []
        for i in turning_points(pts):
            x, y = pts[i]
            cause = cause_at(entries, int(x))
            if cause:
                found.append((abs(cause[1]), x, y, cause))
        for _, x, y, (source, delta) in sorted(found, reverse=True)[:limit]:
            number += 1
            marks.append((x, y, number))
            notes.append(f"{name} turned at cycle {x:g} ({y:.1f}{unit}). "
                         f"Largest cause: {source} ({delta:+.1f}).")
    svg = line_chart(series, ymin, ymax, hlines=hlines, marks=marks)
    if not notes:
        return svg + "<p class='muted'>No turning points with a clear cause.</p>"
    items = "".join(f"<li>{e(n)}</li>" for n in notes)
    return svg + f"<h3>Turning points</h3><ol class='turns'>{items}</ol>"


def _overview(world: World, content) -> str:
    kinds = Counter(ev.kind for ev in world.events)
    commission_status = Counter(c.status for c in world.commissions.values())
    cards = [
        (world.cycle, "cycles run"),
        (len(world.events), "events"),
        (kinds["action"] + kinds["crime"], "actions taken"),
        (kinds["crime"], "crimes"),
        (len(world.echoes), "echoes alive"),
        (len(world.thefts), "thefts recorded"),
        (f"{world.pressure.score:+.0f}", "order/chaos score (-100 chaos, +100 order)"),
        (kinds["invariant"], "invariant violations"),
    ]
    card_html = "".join(f'<div class="card"><b>{e(v)}</b><span>{e(label)}</span></div>' for v, label in cards)
    status = ", ".join(f"{k}: {v}" for k, v in sorted(commission_status.items())) or "none"
    return (f'<section id="overview"><h2>Overview</h2>'
            f'<p class="muted">Seed <b>{e(world.seed)}</b>. Designer view: this shows hidden information '
            f'such as the people behind masked thieves.</p>'
            f'<div class="cards">{card_html}</div>'
            f'<p class="muted">Commissions: {e(status)}.</p></section>')


def _balance_section(world: World, content) -> str:
    cfg = content.config["balance"]
    snaps = world.snapshots
    rebellions = sum(1 for r in world.balance_log if r.counter == "rebellion")
    crackdowns = sum(1 for r in world.balance_log if r.counter == "crackdown")
    score_entries = [(e.cycle, e.source, e.delta) for e in world.ledger if e.metric == "score"]
    chart = chart_with_notes(
        [("Order/chaos score", ORDER_COLOR, [(s.cycle, s.score) for s in snaps], score_entries, 6)],
        -100, 100, unit="",
        hlines=[(cfg["threshold"], "rebellion above", "#ea580c"),
                (cfg["chaos_threshold"], "crackdown below", "#dc2626"),
                (cfg["equilibrium"], "equilibrium", "#64748b")],
    )
    rows = "".join(
        f"<tr><td>{r.cycle}</td>"
        f"<td>{_fmt(r.score_before)} &rarr; {_fmt(r.score_after)}</td>"
        f"<td>{'<span class=&quot;badge k-balance&quot;>' + r.counter + '</span>' if r.counter else '<span class=&quot;muted&quot;>none</span>'}</td></tr>"
        for r in world.balance_log
    ) or '<tr><td colspan="3" class="empty">No cycles yet.</td></tr>'
    return (f'<section id="balance"><h2>Order and chaos</h2>'
            f'<p class="muted">One score from -100 (full chaos) to +100 (full order). Each cycle it drifts '
            f'{int(cfg["decay"] * 100)}% toward {cfg["equilibrium"]}. Above {cfg["threshold"]}, rebellion pushes it '
            f'back toward chaos by {cfg["counter_strength"]}. Below {cfg["chaos_threshold"]}, a crackdown pushes it '
            f'back toward order by {cfg["counter_strength"]}.</p>'
            f'<p>Counter-pressure fired <b>{rebellions}</b> times as rebellion and <b>{crackdowns}</b> times as crackdown.</p>'
            f'{chart}'
            f'<details open><summary>Balance log, cycle by cycle</summary>'
            f'<div class="scroll"><table><thead><tr><th>Cycle</th><th>Score</th>'
            f'<th>Counter-pressure</th></tr></thead><tbody>{rows}</tbody></table></div></details></section>')


STANCE_COLOR = {"allied": "#16a34a", "friendly": "#65a30d", "neutral": "#64748b",
                "hostile": "#ea580c", "at war": "#dc2626"}


def _relations_section(world: World) -> str:
    from .relations import pair_key, stance

    faction_ids = list(world.factions)
    names = {fid: world.factions[fid].name for fid in faction_ids}
    snaps = world.snapshots

    head = "".join(f"<th>{e(names[f])}</th>" for f in faction_ids)
    rows = []
    for a in faction_ids:
        cells = []
        for b in faction_ids:
            if a == b:
                cells.append("<td class='muted'>&mdash;</td>")
                continue
            value = world.relations.get(pair_key(a, b), 0.0)
            label = stance(value)
            cells.append(f"<td><span class='cell' style='background:{STANCE_COLOR[label]}'>"
                         f"{value:+.0f} {e(label)}</span></td>")
        rows.append(f"<tr><th scope='row'>{e(names[a])}</th>{''.join(cells)}</tr>")
    matrix = (f"<div class='scroll'><table><thead><tr><th>Relations now</th>{head}</tr></thead>"
              f"<tbody>{''.join(rows)}</tbody></table></div>")

    moved = sorted({k for s in snaps for k, v in s.relations.items() if abs(v) > 1e-6})
    defs = []
    for i, key in enumerate(moved):
        a, b = key.split("|")
        entries = [(c.cycle, c.cause, c.delta) for c in world.relation_log if {c.a, c.b} == {a, b}]
        defs.append((f"{names[a]} / {names[b]}", PALETTE[i % len(PALETTE)],
                     [(s.cycle, s.relations.get(key, 0.0)) for s in snaps], entries, 2))
    if defs:
        chart = chart_with_notes(defs, -100, 100, unit="",
                                 hlines=[(50, "allied", "#16a34a"), (0, "neutral", "#64748b"),
                                         (-50, "at war", "#dc2626")])
    else:
        chart = '<p class="empty">No faction relations have moved yet.</p>'

    log_rows = "".join(
        f"<tr><td>{c.cycle}</td><td>{e(names[c.a])} / {e(names[c.b])}</td>"
        f"<td>{c.delta:+.0f}</td>"
        f"<td>{c.value:+.1f} <span class='muted'>({e(stance(c.value))})</span></td>"
        f"<td>{e(c.cause)}</td></tr>"
        for c in world.relation_log
    ) or "<tr><td colspan='5' class='empty'>No deliberate changes yet. Relations only move when a cause happens.</td></tr>"

    return (f'<section id="relations"><h2>Faction relations</h2>'
            f'<p class="muted">Relations run from -100 (at war) to +100 (allied), starting at 0. '
            f'They move for a logged cause: raids, thefts, alliances, and hunts. Fixed feuds never fade. '
            f'Otherwise they drift toward neutral a little each cycle.</p>'
            f'{matrix}<h3>Over time</h3>{chart}'
            f'<details open><summary>Every deliberate change and its cause ({len(world.relation_log)})</summary>'
            f'<div class="scroll"><table><thead><tr><th>Cycle</th><th>Between</th><th>Change</th>'
            f'<th>Now</th><th>Cause</th></tr></thead><tbody>{log_rows}</tbody></table></div></details></section>')


def _contest_outcomes(world: World) -> dict[str, Counter]:
    out: dict[str, Counter] = defaultdict(Counter)
    for ev in world.events:
        if "changed hands" in ev.text:
            out[_faction_of(world, ev.actor)]["won"] += 1
        elif "driven back" in ev.text:
            out[_faction_of(world, ev.actor)]["lost"] += 1
    return out


def _faction_section(world: World) -> str:
    colors = _faction_colors(world)
    snaps = world.snapshots
    power_defs = [
        (world.factions[fid].name, colors[fid], [(s.cycle, s.faction_power[fid]) for s in snaps],
         [(e.cycle, e.source, e.delta) for e in world.ledger if e.metric == "power" and e.subject == fid], 2)
        for fid in world.factions
    ]
    top = max((s.faction_power[f] for s in snaps for f in world.factions), default=1.0)
    chart = chart_with_notes(power_defs, 0, max(top * 1.1, 1.0))

    acted: dict[str, Counter] = defaultdict(Counter)
    crimes: Counter = Counter()
    for ev in world.events:
        if ev.action and ev.kind in ("action", "crime") and ev.actor in world.npcs:
            acted[_faction_of(world, ev.actor)][ev.action] += 1
        if ev.kind == "crime":
            crimes[_faction_of(world, ev.actor)] += 1
    outcomes = _contest_outcomes(world)

    rows = []
    for fid, faction in world.factions.items():
        mix = ", ".join(f"{a} &times;{n}" for a, n in acted[faction.name].most_common()) or '<span class="muted">none</span>'
        o = outcomes[faction.name]
        leader_person = world.person(faction.leader_id)
        leader = leader_person.name if leader_person else "no one (fallen)"
        members = len(world.members(fid))
        desire = f"{faction.desired_score:+.0f} &plusmn;{faction.tolerance:g}"
        rows.append(
            f"<tr><td><span class='swatch' style='background:{colors[fid]};margin-left:0'></span>{e(faction.name)}</td>"
            f"<td>{e(leader)}</td><td>{members}</td><td>{desire}</td>"
            f"<td>{e(faction.order_name or 'none yet')}</td>"
            f"<td>{_fmt(world.faction_power(fid))}</td>"
            f"<td>{sum(acted[faction.name].values())}</td><td>{crimes[faction.name]}</td>"
            f"<td>{o['won']} won / {o['lost']} lost</td><td>{mix}</td></tr>"
        )
    table = ("<div class='scroll'><table><thead><tr><th>Faction</th><th>Leader</th><th>Members</th>"
             "<th>Wants score</th><th>Current order</th><th>Power</th>"
             "<th>Actions</th><th>Crimes</th><th>Contests</th><th>What they did</th></tr></thead>"
             f"<tbody>{''.join(rows)}</tbody></table></div>")
    return (f'<section id="factions"><h2>Factions</h2>'
            f'<p class="muted">A faction is its members. Its power is the sum of their power. '
            f'Its leader sets the collective order each cycle, and members weight their actions toward it.</p>'
            f'<h3>Power over time</h3>{chart}'
            f'<h3>Summary</h3>{table}</section>')


def _goddess_section(world: World) -> str:
    if not world.goddesses:
        return ""
    snaps = world.snapshots
    series = [
        (g.name, PALETTE[i % len(PALETTE)], [(s.cycle, s.goddess_power.get(g.id, 0.0)) for s in snaps])
        for i, g in enumerate(world.goddesses.values())
    ]
    top = max((s.goddess_power.get(g, 0.0) for s in snaps for g in world.goddesses), default=1.0)
    chart = line_chart(series, 0, max(top * 1.1, 1.0))
    log = "".join(
        f"<tr><td>{r.cycle}</td><td>{e(world.goddesses[r.goddess].name)}</td>"
        f"<td>{r.share:.0f}</td><td>{'<span class=\"badge k-invariant\">dire</span>' if r.dire else '<span class=\"muted\">no</span>'}</td>"
        f"<td>+{r.gained:.1f}</td><td>{r.power:.1f}</td>"
        f"<td><span class='badge k-goddess'>{e(r.action)}</span></td><td>{e(r.detail)}</td></tr>"
        for r in world.goddess_log
    ) or "<tr><td colspan='8' class='empty'>No cycles yet.</td></tr>"
    champs = "".join(
        f"<tr><td>{e(world.person(c.npc_id).name)}</td>"
        f"<td>{e(_faction_of(world, c.npc_id))}</td>"
        f"<td>{e(world.goddesses[c.goddess_id].name)}</td>"
        f"<td>{c.tier}, cost {c.cost:g}</td><td>since cycle {c.cycle}, until it dies</td><td>+{c.boost:g}</td></tr>"
        for c in world.champions
    ) or "<tr><td colspan='5' class='empty'>No champions are blessed right now.</td></tr>"
    return (f'<section id="goddesses"><h2>Goddesses</h2>'
            f'<p class="muted">Goddesses gain power every day, more when the realm leans their way. '
            f'They stay out of the world and spend only when the realm is dire, on champions who then act through normal rules.</p>'
            f'<h3>Power over time</h3>{chart}'
            f'<h3>Champions</h3><div class="scroll"><table><thead><tr><th>Champion</th><th>Faction</th>'
            f'<th>Goddess</th><th>Tier</th><th>Held</th><th>Boost</th></tr></thead><tbody>{champs}</tbody></table></div>'
            f'<details open><summary>Every daily decision and why</summary>'
            f'<div class="scroll"><table><thead><tr><th>Cycle</th><th>Goddess</th><th>Realm on her side</th>'
            f'<th>Dire</th><th>Gained</th><th>Power after</th><th>Action</th><th>Why</th></tr></thead>'
            f'<tbody>{log}</tbody></table></div></details></section>')


def _goddess_effect_section(world: World) -> str:
    """How much each goddess's blessings change what people do, and how fast they grow."""
    if not world.goddesses:
        return ""
    temple_rows = "".join(
        f"<tr><td>{e(tp.id)}</td><td>{e(world.regions[tp.region].name)}</td>"
        f"<td>{e(world.goddesses[tp.goddess].name)}</td><td>{tp.condition:.0f}</td>"
        f"</tr>"
        for tp in world.temples.values()
    ) or "<tr><td colspan='5' class='empty'>No shrines stand.</td></tr>"

    goddess_rows = []
    for g in world.goddesses.values():
        blessings = [b for b in world.blessing_history if b[1] == g.id]
        decisions = [d for d in world.decisions if d.blessed_by == g.id]
        changed = sum(1 for d in decisions if d.blessing_changed)
        acted = sum(1 for d in decisions if d.chosen is not None)
        grown = [x for x in world.xp_log if x[2] == g.id]
        extra = sum(x[3] - x[4] for x in grown)
        goddess_rows.append(
            f"<tr><td>{e(g.name)}</td><td>{g.level}</td><td>{g.power:.1f}</td>"
            f"<td>{len(blessings)}</td><td>{acted}</td><td>{changed}"
            f" <span class='muted'>({(changed / acted * 100) if acted else 0:.0f}% of their choices)</span></td>"
            f"<td>{extra:+.1f} xp</td></tr>"
        )
    champion_rows = []
    for b_cycle, gid, pid, tier, cost in world.blessing_history:
        person = world.person(pid)
        name = e(public_name(person)) if person else "a fallen champion"
        decisions = [d for d in world.decisions if d.npc_id == pid and d.blessed_by == gid]
        changed = sum(1 for d in decisions if d.blessing_changed)
        gained = sum(x[3] - x[4] for x in world.xp_log if x[1] == pid and x[2] == gid)
        champion_rows.append(
            f"<tr><td>{b_cycle}</td><td>{name}</td><td>{e(world.goddesses[gid].name)}</td><td>{tier}</td>"
            f"<td>{len(decisions)}</td><td>{changed}</td><td>{gained:+.1f} xp</td></tr>"
        )
    champion_table = "".join(champion_rows) or "<tr><td colspan='7' class='empty'>No blessings given yet.</td></tr>"
    return (f'<section id="goddess-effect"><h2>Goddesses: their effect</h2>'
            f'<p class="muted">How much each goddess changes her champions. "Choices changed" counts decisions that '
            f'would have gone differently without the blessing. "Extra xp" is what her faith and blessing added to '
            f'growth, compared with the same work without her.</p>'
            f'<h3>By goddess</h3><div class="scroll"><table><thead><tr><th>Goddess</th><th>Level</th>'
            f'<th>Power now</th><th>Blessings given</th><th>Choices by her champions</th><th>Choices changed</th>'
            f'<th>Growth from her</th></tr></thead><tbody>{"".join(goddess_rows)}</tbody></table></div>'
            f'<h3>Champions</h3><div class="scroll"><table><thead><tr><th>Cycle</th><th>Champion</th><th>Goddess</th>'
            f'<th>Tier</th><th>Choices while blessed</th><th>Choices changed</th><th>Growth from her</th></tr></thead>'
            f'<tbody>{champion_table}</tbody></table></div>'
            f'<h3>Shrines</h3><div class="scroll"><table><thead><tr><th>Shrine</th><th>Region</th><th>Serves</th>'
            f'<th>Condition</th></tr></thead><tbody>{temple_rows}</tbody></table></div></section>')


def _guards_section(world: World, content) -> str:
    """How the Crown's guards are faring: headcount over time, and each guard's record."""
    snaps = world.snapshots
    chart = line_chart(
        [("Crown members", ORDER_COLOR, [(s.cycle, s.crown_members) for s in snaps]),
         ("Crown guards", "#16a34a", [(s.cycle, s.crown_guards) for s in snaps])],
        0, max([s.crown_members for s in snaps] + [1]) * 1.1,
    )
    people = [n for n in list(world.npcs.values()) + list(world.dead.values())
              if n.faction == content.config["factions"]["roles"]["realm"] and n.cls == CROWN_GUARD_CLASS]
    repels = Counter(e.actor for e in world.events if e.action == "repel_raiders")
    rows = "".join(
        f"<tr><td>{e(n.name)}</td><td>{'fallen in cycle ' + str(world.death_cycle[n.id]) if n.id in world.death_cycle else 'alive'}</td>"
        f"<td>{n.level}</td><td>{n.xp:.0f}</td><td>{n.power:.1f}</td><td>{repels.get(n.id, 0)}</td></tr>"
        for n in sorted(people, key=lambda n: n.id)
    ) or "<tr><td colspan='6' class='empty'>No guards in the Crown.</td></tr>"
    alive = sum(1 for n in people if n.id not in world.death_cycle)
    return (f'<section id="guards"><h2>The Crown\'s guards</h2>'
            f'<p class="muted">{alive} of {len(people)} guards are alive. Raids are the guards\' main source of '
            f'dangerous experience: each raider driven off is worth a great deal of xp.</p>'
            f'{chart}'
            f'<div class="scroll"><table><thead><tr><th>Guard</th><th>Status</th><th>Level</th><th>XP</th>'
            f'<th>Power</th><th>Raiders driven off</th></tr></thead><tbody>{rows}</tbody></table></div></section>')


def _population_section(world: World, content) -> str:
    """How many people live in each land, against what it can hold, and how the realm is recruiting."""
    from .population import faction_capacity, faction_population
    snaps = world.snapshots
    if not snaps:
        return '<section id="population"><h2>Population</h2><p class="empty">No cycles yet.</p></section>'
    series = [
        (r.name, PALETTE[i % len(PALETTE)], [(s.cycle, s.region_population.get(r.id, 0)) for s in snaps])
        for i, r in enumerate(world.regions.values())
    ]
    top = max([max(v for _, v in pts) for _, _, pts in series] + [1])
    chart = line_chart(series, 0, max(top * 1.1, 1.0))
    recruits = Counter(e.actor for e in world.events if e.action == "recruit_commoner")
    region_rows = "".join(
        f"<tr><td>{e(r.name)}</td><td>{r.capacity}</td><td>{snaps[-1].region_population.get(r.id, 0)}</td>"
        f"<td>{e(world.factions[r.owner].name) if r.owner in world.factions else '-'}</td></tr>"
        for r in world.regions.values()
    )
    faction_rows = "".join(
        f"<tr><td>{e(f.name)}</td><td>{faction_population(world, f.id)}</td><td>{faction_capacity(world, f.id)}</td>"
        f"<td>{sum(v for k, v in recruits.items() if k and world.person(k) and world.person(k).faction == f.id)}</td>"
        f"<td>{e(f.order_name or 'none yet')}</td></tr>"
        for f in world.factions.values() if not f.extinct
    )
    return (f'<section id="population"><h2>Population</h2>'
            f'<p class="muted">People grow toward what the land can hold, and rulers focus on recruiting when their '
            f'people fall short. Recruits are commoners taken into a faction\'s ranks from its own land.</p>'
            f'{chart}'
            f'<h3>Land</h3><div class="scroll"><table><thead><tr><th>Region</th><th>Capacity</th>'
            f'<th>People now</th><th>Held by</th></tr></thead><tbody>{region_rows}</tbody></table></div>'
            f'<h3>Factions</h3><div class="scroll"><table><thead><tr><th>Faction</th><th>People in its land</th>'
            f'<th>Capacity of its land</th><th>Recruited</th><th>Current focus</th></tr></thead>'
            f'<tbody>{faction_rows}</tbody></table></div></section>')


TERRAIN_COLOR = {"plains": "#d9c77a", "forest": "#4f8a4b", "hills": "#a3a77a", "mountains": "#8a8a94",
                 "marsh": "#6e8f7a", "river": "#5b9bd5"}


def map_svg(world: World) -> str:
    """The land as an SVG: each zone coloured by terrain, its region's border, each city, and the dungeons.
    Empty if there is no map. The report and the live view both draw it."""
    if not world.zones:
        return ""
    cell = 44
    width = max(z.x for z in world.zones.values()) + 1
    height = max(z.y for z in world.zones.values()) + 1
    pad = 26
    colour = {f.id: PALETTE[i % len(PALETTE)] for i, f in enumerate(world.factions.values())}
    out = [f'<svg viewBox="0 0 {width * cell + 2 * pad} {height * cell + 2 * pad}" class="map" '
           f'role="img" aria-label="Map of the realm, with its regions and settlements">']
    for zone in sorted(world.zones.values(), key=lambda z: (z.y, z.x)):
        region = world.regions[zone.region]
        owner = colour.get(region.owner, "#999")
        yields = ", ".join(f"{k} {v:g}" for k, v in sorted(zone.yields.items()))
        out.append(
            f'<rect x="{pad + zone.x * cell}" y="{pad + zone.y * cell}" width="{cell}" height="{cell}" '
            f'fill="{TERRAIN_COLOR.get(zone.terrain, "#ccc")}" stroke="{owner}" stroke-width="3">'
            f'<title>{e(zone.id)}: {e(zone.terrain)} in {e(region.name)}. Yields per cycle: {e(yields)}</title></rect>'
        )
    for settlement in world.settlements.values():
        zone = world.zones[settlement.zone]
        sx, sy = pad + zone.x * cell + cell / 2, pad + zone.y * cell + cell / 2
        mark = "C" if settlement.kind == "city" else "v"
        out.append(f'<circle cx="{sx}" cy="{sy}" r="8" class="mark"><title>{e(settlement.name)} '
                   f'({e(settlement.kind)})</title></circle>')
        out.append(f'<text x="{sx}" y="{sy + 4}" text-anchor="middle" class="marknum">{mark}</text>')
    for zone in world.zones.values():  # a dungeon lies in its zone: a diamond, open or not
        if not zone.dungeon:
            continue
        dungeon = world.dungeons.get(zone.dungeon)
        dx, dy = pad + zone.x * cell + cell / 2, pad + zone.y * cell + cell / 2
        status = dungeon.status if dungeon else "unknown"
        label = dungeon.theme if dungeon else "dungeon"
        out.append(f'<rect x="{dx - 7}" y="{dy - 7}" width="14" height="14" transform="rotate(45 {dx} {dy})" '
                   f'class="dungeon-mark" data-status="{e(status)}"><title>{e(zone.dungeon)}: a {e(label)} '
                   f'dungeon, {e(status)}</title></rect>')
    for region in world.regions.values():
        cx, cy = region.centre
        out.append(f'<text x="{pad + cx * cell + cell / 2}" y="{pad + cy * cell + cell + 14}" '
                   f'text-anchor="middle" class="maplabel">{e(region.name)}</text>')
    out.append("</svg>")
    return "".join(out)


def _map_section(world: World, content) -> str:
    """The land as a map: each zone coloured by terrain, its region's border, and each region's city."""
    if not world.zones:
        return '<section id="map"><h2>Map</h2><p class="empty">No map yet.</p></section>'
    colour = {f.id: PALETTE[i % len(PALETTE)] for i, f in enumerate(world.factions.values())}
    svg = map_svg(world)
    legend = "".join(
        f'<span class="swatch" style="background:{c}"></span>{e(name)}' for name, c in TERRAIN_COLOR.items()
    )
    dungeon_key = ('<span class="swatch dungeon-swatch"></span>Dungeon (diamond; open or collapsed, see the '
                   'Gods &amp; dungeons tab)') if any(z.dungeon for z in world.zones.values()) else ""
    owners = "".join(
        f'<span class="swatch" style="background:{colour[f.id]}"></span>{e(f.name)}' for f in world.factions.values()
    )
    return (f'<section id="map"><h2>The land</h2>'
            f'<p class="muted">Each square is a zone, coloured by its terrain. Its border shows who holds it, and '
            f'C marks each region\'s city. Hover a zone to see what it yields each cycle.</p>'
            f'<div class="map-wrap">{svg}</div>'
            f'<div class="legend">Terrain: {legend}</div><div class="legend">Held by: {owners}</div>'
            + (f'<div class="legend">{dungeon_key}</div>' if dungeon_key else '') + '</section>')


def _resources_section(world: World) -> str:
    """What each region holds in stock, and the realm's totals."""
    items = sorted({k for r in world.regions.values() for k in r.stock})
    gear_html = _gear_table(world)
    if not items:
        return (f'<section id="resources"><h2>Resources</h2><p class="empty">Nothing in stock yet.</p>'
                f'{gear_html}</section>')
    header = "".join(f"<th>{e(i)}</th>" for i in items)
    rows = "".join(
        f"<tr><th scope='row'>{e(r.name)}</th>"
        + "".join(f"<td>{r.stock.get(i, 0.0):.0f}</td>" for i in items) + "</tr>"
        for r in world.regions.values()
    )
    totals = "".join(
        f"<td><b>{sum(r.stock.get(i, 0.0) for r in world.regions.values()):.0f}</b></td>" for i in items
    )
    return (f'<section id="resources"><h2>Resources</h2>'
            f'<p class="muted">Stock held in each region. Materials and food are pooled across the realm for now, '
            f'so a region short of one thing can draw on the others.</p>'
            f'<div class="scroll"><table><thead><tr><th>Region</th>{header}</tr></thead>'
            f'<tbody>{rows}<tr><th scope="row">Realm</th>{totals}</tr></tbody></table></div>'
            f'{gear_html}</section>')


def _gear_table(world: World) -> str:
    """Every weapon and piece of armour in the realm: who carries it, or where it lies."""
    if not world.gear:
        return '<h3>Gear</h3><p class="empty">No weapons or armour have been made yet.</p>'
    rows = []
    for item in sorted(world.gear.values(), key=lambda g: (g.kind, g.id)):
        holder = world.person(item.owner)
        where = (f"carried by {e(public_name(holder))}" if holder is not None
                 else f"lying in {e(world.regions[item.region].name)}")
        rows.append(f"<tr><td>{e(item.kind)}</td><td>{e(item.quality)}</td><td>{e(item.material)}</td>"
                    f"<td>{_fmt(_gear_value(world, item))}</td><td>{where}</td></tr>")
    return ('<h3>Gear</h3><p class="muted">Each item is made from a material, and graded for workmanship from F '
            'to A. Its worth is the material\'s base value, scaled by its grade.</p>'
            '<div class="scroll"><table><thead><tr><th>Kind</th><th>Grade</th><th>Material</th>'
            '<th>Worth</th><th>Where</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div>')


def _gear_value(world: World, item) -> float:
    from .gear import value
    return value(world, item)


def _skills_text(world: World, person) -> str:
    if not person.skills:
        return "none"
    parts = []
    for sid in person.skills:
        spec = world.content.skills[sid]
        tag = " (on)" if sid in person.active_skills else ""
        parts.append(f"{spec['label']}{tag}")
    return ", ".join(parts)


def _pool_size(world: World, person) -> float:
    from .mana import max_mana
    return max_mana(world.content, person, world)


def _carried_text(world: World, person_id: str) -> str:
    from .gear import describe
    items = [g for g in world.gear.values() if g.owner == person_id]
    return "; ".join(describe(world, g) for g in items) or "nothing"


def _orders_section(world: World) -> str:
    rows = "".join(
        f"<tr><td>{o.cycle}</td><td>{e(world.factions[o.faction].name)}</td>"
        f"<td><span class='badge k-order'>{e(o.name)}</span></td><td>{e(', '.join(o.tags))}</td>"
        f"<td>{e(o.text)}</td></tr>"
        for o in world.orders
    ) or "<tr><td colspan='5' class='empty'>No orders yet.</td></tr>"
    return (f'<section id="orders"><h2>Collective orders</h2>'
            f'<p class="muted">What each faction\'s leader ordered, cycle by cycle. '
            f'Each order\'s tags decide which members\' actions get a directive bonus.</p>'
            f'<div class="scroll"><table><thead><tr><th>Cycle</th><th>Faction</th><th>Order</th>'
            f'<th>Tags</th><th>Text</th></tr></thead><tbody>{rows}</tbody></table></div></section>')


def _region_section(world: World) -> str:
    colors = _faction_colors(world)
    snaps = world.snapshots
    if not snaps:
        return '<section id="regions"><h2>Regions</h2><p class="empty">No cycles yet.</p></section>'
    head = "".join(f"<th>{s.cycle}</th>" for s in snaps)
    rows = []
    for region in world.regions.values():
        cells = []
        prev = None
        for s in snaps:
            owner = s.region_owner[region.id]
            changed = prev is not None and owner != prev
            cls = " changed" if changed else ""
            cells.append(f"<td><span class='cell{cls}' style='background:{colors[owner]}'>"
                         f"{e(world.factions[owner].name)}</span></td>")
            prev = owner
        rows.append(f"<tr><th scope='row'>{e(region.name)}</th>{''.join(cells)}</tr>")
    return (f'<section id="regions"><h2>Regions</h2>'
            f'<p class="muted">Who holds each region at the end of each cycle. A ring marks the cycle the region changed hands.</p>'
            f'<div class="scroll"><table><thead><tr><th>Region</th>{head}</tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table></div></section>')


def _person_history(world: World, person_id: str) -> list:
    return [ev for ev in world.events if ev.actor == person_id and ev.kind in ("action", "crime", "failed", "commission", "echo")]


def _individuals_section(world: World, content) -> str:
    blocks = []
    people = sorted(list(world.npcs.values()) + list(world.dead.values()),
                    key=lambda n: (n.id in world.death_cycle, _faction_of(world, n.id), n.role != "leader", n.id))
    for npc in people:
        counts = Counter(ev.action for ev in _person_history(world, npc.id) if ev.action and ev.kind in ("action", "crime"))
        summary = ", ".join(f"{a} &times;{n}" for a, n in counts.most_common()) or '<span class="muted">no actions</span>'
        history = _person_history(world, npc.id)
        body = "".join(f"<tr><td>{ev.cycle}</td><td><span class='badge k-{ev.kind}'>{e(ev.kind)}</span></td>"
                       f"<td>{e(ev.text)}</td></tr>" for ev in history) or \
            "<tr><td colspan='3' class='empty'>Nothing happened to or by this person.</td></tr>"
        role = " &middot; leader" if npc.role == "leader" else ""
        if npc.id in world.death_cycle:
            role += f" &middot; <b>fallen in cycle {world.death_cycle[npc.id]}</b>"
        blocks.append(
            f"<details><summary>{e(npc.name)} <span class='muted'>&middot; {e(_faction_of(world, npc.id))}"
            f"{role} &middot; {e(npc.cls)} level {npc.level} &middot; power {_fmt(npc.power)}"
            f"{' &middot; protected' if npc.protected else ''}</span></summary>"
            f"<p>Wealth {_fmt(npc.wealth)}, knowledge {_fmt(npc.knowledge)}, "
            f"holdings {e(dict(npc.inventory) or 'none')}; wearing {e(_carried_text(world, npc.id))}. "
            f"Skills: {e(_skills_text(world, npc))}; mana {_fmt(npc.mp)} of {_fmt(_pool_size(world, npc))}.</p>"
            f"<p>Actions: {summary}</p>"
            f"<div class='scroll'><table><thead><tr><th>Cycle</th><th>Kind</th><th>What happened</th></tr></thead>"
            f"<tbody>{body}</tbody></table></div></details>"
        )
    for player in world.players.values():
        history = _person_history(world, player.id)
        body = "".join(f"<tr><td>{ev.cycle}</td><td><span class='badge k-{ev.kind}'>{e(ev.kind)}</span></td>"
                       f"<td>{e(ev.text)}</td></tr>" for ev in history) or \
            "<tr><td colspan='3' class='empty'>No recorded actions.</td></tr>"
        blocks.append(
            f"<details open><summary>{e(player.name)} <span class='muted'>&middot; player</span></summary>"
            f"<p>Power {_fmt(player.power)}, wealth {_fmt(player.wealth)}, "
            f"inventory {e(dict(player.inventory) or 'empty')}.</p>"
            f"<div class='scroll'><table><thead><tr><th>Cycle</th><th>Kind</th><th>What happened</th></tr></thead>"
            f"<tbody>{body}</tbody></table></div></details>"
        )
    return f'<section id="people"><h2>Individuals</h2>{"".join(blocks)}</section>'


def _option(world, content, decision, c) -> str:
    label = _label(content, c.action_id, c.target_id, world)
    if not c.eligible:
        return f"<li class='ineligible'>{e(label)}: <i>{e(c.reason)}</i></li>"
    mark = " &larr; <b>chosen</b>" if c is decision.chosen else ""
    directive = f" + directive {c.directive:.2f}" if c.directive else ""
    return (f"<li class='{'chosen' if c is decision.chosen else ''}'>{e(label)}: score {c.score:.2f} "
            f"= gain {c.gain:.2f} &minus; risk {c.risk_penalty:.2f} + noise {c.noise:.2f}{directive}{mark}</li>")


DECISION_CYCLES_SHOWN = 2  # about 500 decisions a cycle at full size: two cycles keep the page usable


def _decisions_section(world: World, content) -> str:
    if not world.decisions:
        return '<section id="decisions"><h2>Decisions</h2><p class="empty">No decisions recorded.</p></section>'
    by_cycle: dict[int, list] = defaultdict(list)
    for d in world.decisions:
        by_cycle[d.cycle].append(d)
    blocks = []
    shown = sorted(by_cycle)[-DECISION_CYCLES_SHOWN:]  # the whole record is too large for a browser to render; the latest cycles are shown
    for cycle in shown:
        decisions = by_cycle[cycle]
        acted = sum(1 for d in decisions if d.chosen is not None)
        rows = []
        for d in decisions:
            npc = world.person(d.npc_id)
            if npc is None:  # the person died after deciding; their decision stays in the record but has no name to show
                continue
            if d.chosen is None:
                chosen = '<span class="muted">did nothing (no option cleared ' + f"{d.threshold:.2f})</span>"
            else:
                chosen = f"<b>{e(_label(content, d.chosen.action_id, d.chosen.target_id, world))}</b>"
            options = "".join(_option(world, content, d, c) for c in d.candidates) or \
                "<li class='ineligible'>no options for this archetype</li>"
            rows.append(f"<tr><td>{e(npc.name)}</td><td>{chosen}</td>"
                        f"<td><ul class='opts'>{options}</ul></td></tr>")
        blocks.append(
            f"<details><summary>Cycle {cycle} <span class='muted'>&middot; {acted} of {len(decisions)} acted</span></summary>"
            f"<div class='scroll'><table><thead><tr><th>Who</th><th>Chose</th><th>Options considered</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div></details>"
        )
    earlier = len(by_cycle) - len(shown)
    note = (f"Showing the last {len(shown)} of {len(by_cycle)} cycles. " if earlier else "")
    return (f'<section id="decisions"><h2>Decisions</h2>'
            f'<p class="muted">{note}Every option each NPC considered, with its score. '
            f'Score = gain from its drives, minus risk weighted by its risk tolerance, plus a little noise. '
            f'Ineligible options show the reason they were ruled out.</p>{"".join(blocks)}</section>')


def _log_section(world: World) -> str:
    kinds = sorted({ev.kind for ev in world.events})
    options = "".join(f'<option value="{e(k)}">{e(k)}</option>' for k in kinds)
    rows = "".join(
        f"<tr data-kind='{e(ev.kind)}'><td>{ev.cycle}</td>"
        f"<td><span class='badge k-{e(ev.kind)}'>{e(ev.kind)}</span></td>"
        f"<td>{e(_name(world, ev.actor))}</td><td>{e(ev.text)}</td></tr>"
        for ev in world.events
    ) or "<tr><td colspan='4' class='empty'>No events.</td></tr>"
    return (f'<section id="log"><h2>Event log</h2>'
            f'<div class="controls"><select id="kindFilter"><option value="">All kinds</option>{options}</select>'
            f'<input id="textFilter" type="search" placeholder="Search text" aria-label="Search events">'
            f'<span id="eventCount" class="muted"></span></div>'
            f'<div class="scroll"><table><thead><tr><th>Cycle</th><th>Kind</th><th>Who</th><th>What happened</th>'
            f'</tr></thead><tbody id="eventRows">{rows}</tbody></table></div>'
            f'<script>{JS}</script></section>')


def _players_section(world: World) -> str:
    commissions = "".join(
        f"<tr><td>{e(c.id)}</td><td>{e(_name(world, c.player_id))}</td><td>{e(_name(world, c.npc_id))}</td>"
        f"<td>{e(c.reward)} ({e(', '.join(f'{k} {v:g}' for k, v in c.requires.items()))})</td>"
        f"<td>cycle {c.created_cycle}</td><td>{e(c.status)}</td></tr>"
        for c in world.commissions.values()
    ) or "<tr><td colspan='6' class='empty'>No commissions.</td></tr>"
    quests = "".join(
        f"<tr><td>{e(_name(world, q['player_id']))}</td><td>{e(q['kind'])}</td>"
        f"<td>{e(q['echo_id'] or 'none')}</td><td>{e(q['status'])}</td></tr>"
        for q in world.quests
    ) or "<tr><td colspan='4' class='empty'>No quests.</td></tr>"
    thefts = "".join(
        f"<tr><td>{t.cycle}</td><td>{e(_name(world, t.thief))}</td><td>{e(_name(world, t.victim))}</td>"
        f"<td>{e(t.echo_id)}</td></tr>"
        for t in world.thefts
    ) or "<tr><td colspan='4' class='empty'>No thefts.</td></tr>"
    echoes = "".join(
        f"<tr><td>{e(echo.id)}</td><td>{e(world.regions[echo.region].name)}</td><td>{_fmt(echo.power)}</td>"
        f"<td>{e(', '.join(f'{k} {v:g}' for k, v in echo.loot.items()))}</td>"
        f"<td>cycle {echo.created_cycle} to {echo.expires_cycle}</td>"
        f"<td>{e(_name(world, echo.source_player))}</td></tr>"
        for echo in world.echoes.values()
    ) or "<tr><td colspan='6' class='empty'>No echoes alive.</td></tr>"
    return (f'<section id="players"><h2>Commissions, thefts and echoes</h2>'
            f'<h3>Commissions</h3><div class="scroll"><table><thead><tr><th>ID</th><th>Player</th><th>NPC</th>'
            f'<th>Reward</th><th>Made</th><th>Status</th></tr></thead><tbody>{commissions}</tbody></table></div>'
            f'<h3>Quests</h3><div class="scroll"><table><thead><tr><th>Player</th><th>Kind</th><th>Lead</th>'
            f'<th>Status</th></tr></thead><tbody>{quests}</tbody></table></div>'
            f'<h3>Thefts</h3><div class="scroll"><table><thead><tr><th>Cycle</th><th>Thief</th><th>Victim</th>'
            f'<th>Echo</th></tr></thead><tbody>{thefts}</tbody></table></div>'
            f'<h3>Live echoes</h3><div class="scroll"><table><thead><tr><th>ID</th><th>Region</th><th>Power</th>'
            f'<th>Loot</th><th>Lifespan</th><th>Modelled on</th></tr></thead><tbody>{echoes}</tbody></table></div>'
            f'</section>')


def _config_section(content) -> str:
    return ('<section id="config"><h2>Run configuration</h2>'
            '<p class="muted">The numbers this run used. Edit content/*.yaml and rerun to compare.</p>'
            f'<pre>{e(yaml.safe_dump(content.config, sort_keys=False))}</pre></section>')


def _gods_section(world: World) -> str:
    from .power import total_power
    if not world.gods:
        return '<section id="gods"><h2>Gods</h2><p class="empty">No gods in this age.</p></section>'
    rows = []
    for god in world.gods.values():
        held = sum(world.power_reserves.get(d.id, 0.0) for d in world.dungeons.values() if d.god == god.id)
        rows.append(f"<tr><td>{e(god.name)}</td><td>{e(god.domain)}</td><td>{_fmt(god.power)}</td>"
                    f"<td>{_fmt(god.income)}</td><td>{_fmt(held)}</td></tr>")
    return ('<section id="gods"><h2>Gods</h2>'
            '<p class="muted">Gods make things in the world and never act on people. Their power is finite: '
            'it is spent on what they make, returned when that ends, and gained as income each cycle.</p>'
            '<div class="scroll"><table><thead><tr><th>God</th><th>Domain</th><th>Power now</th>'
            '<th>Income per cycle</th><th>Held in dungeons</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></div>'
            f'<p class="muted">Power in the world: {_fmt(total_power(world))} '
            f'(minted {_fmt(world.power_minted)}, burned {_fmt(world.power_burned)}).</p></section>')


def _dungeons_section(world: World, content) -> str:
    if not world.dungeons:
        return ('<section id="dungeons"><h2>Dungeons</h2><p class="empty">No dungeons have been made in this age. '
                'To look at what a dungeon would be like, run <code>python simulate.py dungeon</code>.</p></section>')
    themes = content.dungeons.get("themes", {})
    rows = []
    for d in sorted(world.dungeons.values(), key=lambda d: d.id):
        label = themes.get(d.theme, {}).get("label", d.theme)
        collapses = "never" if d.permanent else d.expires
        rows.append(f"<tr><td>{e(d.id)}</td><td>{e(label)}</td><td>{e(d.rank)}</td><td>{_fmt(d.spend)}</td>"
                    f"<td>{d.strength:.2f}</td><td>{len(d.rooms)}</td><td>{_fmt(d.treasury)}</td>"
                    f"<td>{e(d.status)}</td><td>{d.created}</td><td>{collapses}</td></tr>")
    return ('<section id="dungeons"><h2>Dungeons</h2>'
            '<div class="scroll"><table><thead><tr><th>Dungeon</th><th>Theme</th><th>Rank</th><th>Spend</th>'
            '<th>Strength</th><th>Rooms</th><th>Treasury</th><th>Status</th><th>Made</th><th>Collapses</th>'
            '</tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></div></section>')


def _rank_counts(world: World, guild) -> str:
    from .adventuring import roster
    counts = Counter(p.rank for p in roster(world, guild))
    order = world.content.config["ranks"]["letters"]
    return ", ".join(f"{r} x{counts[r]}" for r in order if counts[r]) or "none"


def _guilds_section(world: World) -> str:
    from .adventuring import roster
    if not world.guilds:
        return '<section id="guilds"><h2>Adventurers&#39; guilds</h2><p class="empty">No guilds in this age.</p></section>'
    rows = []
    for guild in sorted(world.guilds.values(), key=lambda g: g.id):
        loot = ", ".join(f"{k} {v:.1f}" for k, v in sorted(guild.stock.items()) if v > 0) or "none"
        rows.append(f"<tr><td>{e(guild.name)}</td><td>{e(world.regions[guild.region].name)}</td>"
                    f"<td>{_fmt(guild.purse)}</td><td>{len(roster(world, guild))}</td>"
                    f"<td>{e(_rank_counts(world, guild))}</td><td>{e(loot)}</td></tr>")
    return ('<section id="guilds"><h2>Adventurers&#39; guilds</h2>'
            '<p class="muted">Each city&#39;s guild signs villagers on as adventurers, rests them for a fee, and buys '
            'the loot they carry out. The realm funds it from its treasury.</p>'
            '<div class="scroll"><table><thead><tr><th>Guild</th><th>City</th><th>Purse</th><th>Adventurers</th>'
            '<th>Ranks</th><th>Loot held</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div></section>')


def _battles_section(world: World) -> str:
    """Each war as a bracket: one row per round, with who fought and who won it."""
    if not world.battles:
        return ('<section id="battles"><h2>Wars</h2><p class="empty">No war has been fought yet.</p></section>')
    blocks = []
    for number, rec in enumerate(world.battles[-12:], start=max(1, len(world.battles) - 11)):
        rows = "".join(
            f"<tr><td>Round {r['number']}</td><td>{e(', '.join(r['attackers']))}</td>"
            f"<td>{e(', '.join(r['defenders']))}</td><td>{e(r['winner'])}</td></tr>"
            for r in rec["rounds"]
        ) or "<tr><td colspan='4' class='empty'>No round was fought.</td></tr>"
        blocks.append(
            f"<h3>War {number}: {e(rec['region'])} (cycle {rec['cycle']}) &mdash; "
            f"{e(rec['winner'])} hold the field</h3>"
            f"<div class='scroll'><table><thead><tr><th>Round</th><th>Attackers</th><th>Defenders</th>"
            f"<th>Round won by</th></tr></thead><tbody>{rows}</tbody></table></div>")
    return ('<section id="battles"><h2>Wars, as brackets</h2>'
            '<p class="muted">Each round, a small group from each side fights. Hit points carry over; the wounded may be '
            'healed between rounds. The most recent wars are shown.</p>' + "".join(blocks) + "</section>")


def _expeditions_section(world: World) -> str:
    if not world.expeditions:
        return ('<section id="expeditions"><h2>Parties and dungeon runs</h2>'
                '<p class="empty">No party has gone into a dungeon yet. To see how a party fares, run '
                '<code>python simulate.py dungeon --party 4 --level 6 --runs 50</code>.</p></section>')
    rows = []
    for rec in world.expeditions:
        rows.append(f"<tr><td>{rec['cycle']}</td><td>{e(rec['party'])} ({e(rec.get('party_rank') or '-')})</td>"
                    f"<td>{e(rec['dungeon'])} ({e(rec.get('dungeon_rank') or '-')})</td>"
                    f"<td>{e(', '.join(rec['members']))}</td><td>{e(rec['outcome'])}</td>"
                    f"<td>{rec['rooms_cleared']}</td><td>{e(', '.join(rec['downed']) or 'none')}</td>"
                    f"<td>{_fmt(rec.get('xp', 0.0))}</td><td>{_fmt(rec['coin'])}</td></tr>")
    return ('<section id="expeditions"><h2>Parties and dungeon runs</h2>'
            '<div class="scroll"><table><thead><tr><th>Cycle</th><th>Party (rank)</th><th>Dungeon (rank)</th>'
            '<th>Members</th><th>Outcome</th><th>Rooms cleared</th><th>Downed</th><th>Experience</th>'
            '<th>Coin paid</th></tr></thead><tbody>'
            + "".join(rows) + '</tbody></table></div></section>')


def _chronicle_section(world: World, content) -> str:
    from .chronicle import chronicle
    sections = chronicle(world, content)
    if not sections:
        return '<section id="chronicle"><h2>Chronicle</h2><p class="empty">Nothing has happened yet.</p></section>'
    body = "".join(
        f"<h3>{e(s['title'])}</h3>" + "".join(f"<p>{e(p)}</p>" for p in s["paragraphs"])
        for s in sections
    )
    return (f'<section id="chronicle" class="story"><h2>Chronicle of the age</h2>'
            f'<p class="muted">The age told as a story. Every line comes from events in this run. '
            f'Designer view: it names people who are hidden in public news.</p>{body}</section>')


# Tabs group the sections of the report. Each section belongs to exactly one tab.
TABS = [
    ("overview", "Overview", ["overview", "chronicle"]),
    ("realm", "Realm", ["balance", "relations", "regions"]),
    ("factions", "Factions", ["factions", "battles", "orders", "guards"]),
    ("land", "Land &amp; food", ["map", "resources", "population"]),
    ("gods", "Gods &amp; dungeons", ["gods", "goddesses", "goddess-effect", "dungeons"]),
    ("parties", "Parties &amp; combat", ["guilds", "expeditions"]),
    ("people", "People", ["people", "decisions", "players"]),
    ("log", "Event log", ["log"]),
    ("config", "Config", ["config"]),
]


def render_report(world: World, content, title: str = "Simulation report") -> str:
    sections = {
        "overview": _overview(world, content),
        "chronicle": _chronicle_section(world, content),
        "balance": _balance_section(world, content),
        "relations": _relations_section(world),
        "regions": _region_section(world),
        "factions": _faction_section(world),
        "orders": _orders_section(world),
        "goddesses": _goddess_section(world),
        "goddess-effect": _goddess_effect_section(world),
        "guards": _guards_section(world, content),
        "map": _map_section(world, content),
        "resources": _resources_section(world),
        "population": _population_section(world, content),
        "gods": _gods_section(world),
        "dungeons": _dungeons_section(world, content),
        "expeditions": _expeditions_section(world),
        "battles": _battles_section(world),
        "guilds": _guilds_section(world),
        "people": _individuals_section(world, content),
        "decisions": _decisions_section(world, content),
        "players": _players_section(world),
        "log": _log_section(world),
        "config": _config_section(content),
    }
    listed = [sid for _, _, ids in TABS for sid in ids]
    assert sorted(listed) == sorted(sections), "every section must belong to exactly one tab"
    tabs = "".join(
        f'<button type="button" role="tab" id="btn-{tid}" aria-controls="tab-{tid}" data-tab-btn="{tid}" '
        f'aria-selected="false" tabindex="-1">{label}</button>'
        for tid, label, _ in TABS
    )
    panels = "".join(
        f'<div class="tab-panel" role="tabpanel" id="tab-{tid}" aria-labelledby="btn-{tid}" '
        f'data-tab-panel="{tid}" hidden>' + "".join(sections[sid] for sid in ids) + "</div>"
        for tid, _, ids in TABS
    )
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{e(title)}</title><style>{CSS}</style></head><body>"
        f"<header><h1>{e(title)}</h1><p>Seed {e(world.seed)} &middot; {world.cycle} cycles</p></header>"
        f"<nav class='tabs' role='tablist' aria-label='Report sections'>{tabs}</nav>"
        f"<main>{panels}</main><script>{TAB_JS}</script></body></html>"
    )
