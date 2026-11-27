"""Static HTML report for one simulated age: what happened, who did it, and why.

Designer view. It exposes hidden information (player identities behind echoes),
so it must never be served to players.
"""
from __future__ import annotations

import html
from collections import Counter, defaultdict

import yaml

from .model import World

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
nav{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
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
.chart{width:100%;height:auto;display:block}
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
        return world.npcs[entity_id].name
    if entity_id in world.players:
        return world.players[entity_id].name
    if entity_id in world.regions:
        return world.regions[entity_id].name
    return entity_id


def _faction_of(world: World, entity_id: str | None) -> str:
    if entity_id in world.npcs:
        return world.factions[world.npcs[entity_id].faction].name
    if entity_id in world.players:
        return "Players"
    return "-"


def _faction_colors(world: World) -> dict[str, str]:
    return {fid: PALETTE[i % len(PALETTE)] for i, fid in enumerate(world.factions)}


def _label(content, action_id: str, target_id: str | None, world: World) -> str:
    template = content.actions[action_id]["label"]
    return template.format(target=_name(world, target_id))


def line_chart(series, ymin: float, ymax: float, hlines=(), width=760, height=260) -> str:
    """series: list of (name, color, [(x, y), ...]). Pure SVG, no JavaScript."""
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
    out.append(f'<text class="tick" x="{pl}" y="{height - 8}">cycle {x0:g}</text>')
    out.append(f'<text class="tick" x="{width - pr}" y="{height - 8}" text-anchor="end">cycle {x1:g}</text>')
    out.append("</svg>")
    legend = "".join(f'<span class="swatch" style="background:{c}"></span>{e(n)}' for n, c, _ in series)
    legend += "".join(
        f'<span class="swatch dash" style="border-color:{c}"></span>{e(label)} ({value:g})'
        for value, label, c in hlines
    )
    return "".join(out) + f'<div class="legend">{legend}</div>'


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
        (f"{_fmt(world.pressure.order)} / {_fmt(world.pressure.chaos)}", "order / chaos now"),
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
    both_high = sum(1 for s in snaps if s.order > cfg["threshold"] and s.chaos > cfg["threshold"])
    rebellions = sum(1 for r in world.balance_log if r.counter == "rebellion")
    crackdowns = sum(1 for r in world.balance_log if r.counter == "crackdown")
    chart = line_chart(
        [("Order", ORDER_COLOR, [(s.cycle, s.order) for s in snaps]),
         ("Chaos", CHAOS_COLOR, [(s.cycle, s.chaos) for s in snaps])],
        0, 100,
        hlines=[(cfg["threshold"], "counter-pressure threshold", "#ea580c"),
                (cfg["equilibrium"], "equilibrium", "#64748b")],
    )
    rows = "".join(
        f"<tr><td>{r.cycle}</td>"
        f"<td>{_fmt(r.order_before)} &rarr; {_fmt(r.order_after)}</td>"
        f"<td>{_fmt(r.chaos_before)} &rarr; {_fmt(r.chaos_after)}</td>"
        f"<td>{'<span class=&quot;badge k-balance&quot;>' + r.counter + '</span>' if r.counter else '<span class=&quot;muted&quot;>none</span>'}</td></tr>"
        for r in world.balance_log
    ) or '<tr><td colspan="4" class="empty">No cycles yet.</td></tr>'
    flag = ""
    if both_high:
        flag = (f'<p><span class="badge k-invariant">{both_high} cycles with both Order and Chaos above '
                f'the threshold</span> Counter-pressure cancels out in those cycles. See the balance notes.</p>')
    return (f'<section id="balance"><h2>Order and Chaos</h2>'
            f'<p class="muted">Each cycle, Order and Chaos drift {int(cfg["decay"] * 100)}% toward '
            f'{cfg["equilibrium"]}. If one passes {cfg["threshold"]}, counter-pressure of '
            f'{cfg["counter_strength"]} moves from it to the other side.</p>'
            f'<p>Counter-pressure fired <b>{rebellions}</b> times as rebellion and <b>{crackdowns}</b> times as crackdown.</p>'
            f'{flag}{chart}'
            f'<details open><summary>Balance log, cycle by cycle</summary>'
            f'<div class="scroll"><table><thead><tr><th>Cycle</th><th>Order</th><th>Chaos</th>'
            f'<th>Counter-pressure</th></tr></thead><tbody>{rows}</tbody></table></div></details></section>')


STANCE_COLOR = {"allied": "#16a34a", "friendly": "#65a30d", "neutral": "#64748b",
                "hostile": "#ea580c", "at war": "#dc2626"}


def _relations_section(world: World) -> str:
    from .relations import pair_key, stance

    faction_ids = list(world.factions)
    names = {fid: world.factions[fid].name for fid in faction_ids}
    snaps = world.snapshots

    # Matrix of where things stand now.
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

    # Lines for every pair that has ever moved.
    moved = sorted({k for s in snaps for k, v in s.relations.items() if abs(v) > 1e-6})
    series = []
    for i, key in enumerate(moved):
        a, b = key.split("|")
        series.append((f"{names[a]} / {names[b]}", PALETTE[i % len(PALETTE)],
                       [(s.cycle, s.relations.get(key, 0.0)) for s in snaps]))
    if series:
        chart = line_chart(series, -100, 100,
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
            f'They only move for a logged cause: a raid on another faction (won or driven back), or an NPC '
            f'stealing from another faction. Every cycle they also drift toward neutral a little, with no cause.</p>'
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
    power_series = [
        (world.factions[fid].name, colors[fid], [(s.cycle, s.faction_power[fid]) for s in snaps])
        for fid in world.factions
    ]
    top = max((s.faction_power[f] for s in snaps for f in world.factions), default=1.0)
    chart = line_chart(power_series, 0, max(top * 1.1, 1.0))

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
        rows.append(
            f"<tr><td><span class='swatch' style='background:{colors[fid]};margin-left:0'></span>{e(faction.name)}</td>"
            f"<td>{_fmt(faction.base_power)}</td><td>{_fmt(faction.power)}</td>"
            f"<td>{sum(acted[faction.name].values())}</td><td>{crimes[faction.name]}</td>"
            f"<td>{o['won']} won / {o['lost']} lost</td><td>{mix}</td></tr>"
        )
    table = ("<div class='scroll'><table><thead><tr><th>Faction</th><th>Base power</th><th>Final power</th>"
             "<th>Actions</th><th>Crimes</th><th>Contests</th><th>What they did</th></tr></thead>"
             f"<tbody>{''.join(rows)}</tbody></table></div>")
    return (f'<section id="factions"><h2>Factions</h2>'
            f'<h3>Power over time</h3>{chart}'
            f'<h3>Summary</h3>{table}</section>')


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
    people = sorted(world.npcs.values(), key=lambda n: (world.factions[n.faction].name, n.id))
    for npc in people:
        counts = Counter(ev.action for ev in _person_history(world, npc.id) if ev.action and ev.kind in ("action", "crime"))
        summary = ", ".join(f"{a} &times;{n}" for a, n in counts.most_common()) or '<span class="muted">no actions</span>'
        history = _person_history(world, npc.id)
        body = "".join(f"<tr><td>{ev.cycle}</td><td><span class='badge k-{ev.kind}'>{e(ev.kind)}</span></td>"
                       f"<td>{e(ev.text)}</td></tr>" for ev in history) or \
            "<tr><td colspan='3' class='empty'>Nothing happened to or by this person.</td></tr>"
        blocks.append(
            f"<details><summary>{e(npc.name)} <span class='muted'>&middot; {e(world.factions[npc.faction].name)}"
            f" &middot; {e(npc.archetype)}{' &middot; protected' if npc.protected else ''}</span></summary>"
            f"<p>Wealth {_fmt(npc.wealth)}, knowledge {_fmt(npc.knowledge)}, "
            f"holdings {e(dict(npc.inventory) or 'none')}.</p>"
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
    return (f"<li class='{'chosen' if c is decision.chosen else ''}'>{e(label)}: score {c.score:.2f} "
            f"= gain {c.gain:.2f} &minus; risk {c.risk_penalty:.2f} + noise {c.noise:.2f}{mark}</li>")


def _decisions_section(world: World, content) -> str:
    if not world.decisions:
        return '<section id="decisions"><h2>Decisions</h2><p class="empty">No decisions recorded.</p></section>'
    by_cycle: dict[int, list] = defaultdict(list)
    for d in world.decisions:
        by_cycle[d.cycle].append(d)
    blocks = []
    for cycle in sorted(by_cycle):
        decisions = by_cycle[cycle]
        acted = sum(1 for d in decisions if d.chosen is not None)
        rows = []
        for d in decisions:
            npc = world.npcs[d.npc_id]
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
    return (f'<section id="decisions"><h2>Decisions</h2>'
            f'<p class="muted">Every option each NPC considered, with its score. '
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


NAV = [("overview", "Overview"), ("balance", "Order &amp; Chaos"), ("factions", "Factions"),
       ("relations", "Relations"), ("regions", "Regions"), ("people", "Individuals"),
       ("decisions", "Decisions"), ("log", "Event log"), ("players", "Commissions &amp; echoes"),
       ("config", "Config")]


def render_report(world: World, content, title: str = "Simulation report") -> str:
    nav = "".join(f'<a href="#{anchor}">{label}</a>' for anchor, label in NAV)
    body = "".join([
        _overview(world, content),
        _balance_section(world, content),
        _faction_section(world),
        _relations_section(world),
        _region_section(world),
        _individuals_section(world, content),
        _decisions_section(world, content),
        _log_section(world),
        _players_section(world),
        _config_section(content),
    ])
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{e(title)}</title><style>{CSS}</style></head><body>"
        f"<header><h1>{e(title)}</h1><p>Seed {e(world.seed)} &middot; {world.cycle} cycles</p>"
        f"<nav>{nav}</nav></header><main>{body}</main></body></html>"
    )
