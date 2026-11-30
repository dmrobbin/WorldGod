"""A live session: one world the studio holds in memory and advances a few cycles at a time.

After each advance, the studio shows what changed in that window: who gained or lost power, who took
land, who fell, how the population and stock moved, and what the people involved were doing.
"""
from __future__ import annotations

from .cycle import run_cycle
from .content import build_world, load_content
from .gear import KINDS, count
from .model import Event
from .scenarios import SCENARIOS

_state: dict = {"world": None, "content": None, "scenario": None, "seed": None}


def current():
    return _state["world"], _state["content"]


def start(content_dir, seed: str, scenario: str):
    content = load_content(content_dir)
    world = build_world(content, seed)
    _state.update(world=world, content=content, scenario=scenario, seed=seed)
    return world


def _label(world, actor_id) -> str:
    """Name a person with their class and level, as the studio lists people."""
    person = world.person(actor_id) or world.players.get(actor_id)
    if person is None:
        return ""
    name = "A hidden presence" if getattr(person, "hidden", False) else person.name
    cls = getattr(person, "cls", "")
    return f"{name} ({cls}, level {person.level})" if cls else name


def snapshot(world) -> dict:
    return {
        "powers": {f.id: world.faction_power(f.id) for f in world.factions.values()},
        "owners": {r.id: r.owner for r in world.regions.values()},
        "leaders": {f.id: f.leader_id for f in world.factions.values()},
        "goddess": {g.id: g.power for g in world.goddesses.values()},
        "people": {r.id: sum(1 for n in world.npcs.values() if n.region == r.id) for r in world.regions.values()},
        "fallen": len(world.dead),
        "stock": {k: sum(r.stock.get(k, 0.0) for r in world.regions.values())
                  for k in ("grain", "fish", "livestock", "game", "iron", "coal", "mythril")},
        "gear": {kind: count(world, kind) for kind in KINDS},
    }


def changes(world, before: dict) -> list[str]:
    after = snapshot(world)
    lines: list[str] = []
    for fid, value in after["powers"].items():
        delta = value - before["powers"].get(fid, 0.0)
        if abs(delta) >= 1:
            lines.append(f"{world.factions[fid].name}: power {'+' if delta > 0 else ''}{delta:.0f} "
                         f"(now {value:.0f})")
    for rid, owner in after["owners"].items():
        if owner != before["owners"].get(rid):
            lines.append(f"{world.regions[rid].name} changed hands: now held by {world.factions[owner].name}.")
    for fid, leader in after["leaders"].items():
        if leader != before["leaders"].get(fid):
            lines.append(f"{world.factions[fid].name} has a new leader: {_label(world, leader)}.")
    for gid, value in after["goddess"].items():
        delta = value - before["goddess"].get(gid, 0.0)
        if abs(delta) >= 1:
            lines.append(f"{world.goddesses[gid].name}: power {'+' if delta > 0 else ''}{delta:.0f} "
                         f"(now {value:.0f})")
    for rid, count in after["people"].items():
        delta = count - before["people"].get(rid, 0)
        if delta:
            lines.append(f"{world.regions[rid].name}: {'+' if delta > 0 else ''}{delta} people "
                         f"(now {count})")
    fallen = after["fallen"] - before["fallen"]
    if fallen:
        lines.append(f"{fallen} {'person has' if fallen == 1 else 'people have'} fallen.")
    for key, value in after["stock"].items():
        delta = value - before["stock"].get(key, 0.0)
        if abs(delta) >= 5:
            lines.append(f"Realm {key}: {'+' if delta > 0 else ''}{delta:.0f} (now {value:.0f})")
    for kind, value in after["gear"].items():
        delta = value - before["gear"].get(kind, 0)
        if delta:
            lines.append(f"Realm {kind}s: {'+' if delta > 0 else ''}{delta} (now {value})")
    return lines


def advance(cycles: int) -> dict:
    world, content = current()
    if world is None:
        raise ValueError("start a session first")
    scripted = SCENARIOS[_state["scenario"]]()
    before = snapshot(world)
    start_cycle = world.cycle
    new_events: list[Event] = []
    for _ in range(cycles):
        new_events += run_cycle(world, content, scripted.get(world.cycle + 1, []))
    interesting = [e for e in new_events if e.kind != "invariant"]
    return {
        "from_cycle": start_cycle + 1,
        "to_cycle": world.cycle,
        "changes": changes(world, before),
        "events": [
            {"cycle": e.cycle, "kind": e.kind,
             "text": e.text, "who": _label(world, e.actor) if e.actor else ""}
            for e in interesting[-200:]
        ],
        "invariants": sum(1 for e in new_events if e.kind == "invariant"),
    }
