"""A live session: one world the studio holds in memory and advances a few cycles at a time.

After each advance, the studio shows what changed in that window: who gained or lost power, who took
land, who fell, how the population and stock moved, and what the people involved were doing.
"""
from __future__ import annotations

import time

from .cycle import run_cycle
from .content import build_world, load_content
from .gear import KINDS, count
from .model import Event
from .scenarios import SCENARIOS

_state: dict = {"world": None, "content": None, "scenario": None, "seed": None, "history": []}
# What the page polls while a cycle runs: whether one is running, where it has got to, and a short log.
_progress: dict = {"busy": False, "cycle": 0, "label": "", "fraction": 0.0, "log": []}

# Events the player should see by default. Anything unknown is major, so nothing is hidden by mistake.
MAJOR_KINDS = frozenset({
    "battle", "crime", "death", "famine", "defection", "level", "class", "rank", "goddess", "population", "brood",
    "raid", "echo", "turn", "dungeon", "expedition", "boss", "commission", "balance", "invariant",
})
MINOR_KINDS = frozenset({
    "action", "skill", "failed", "monster", "wild", "guild", "recruit", "deliver", "collect", "trap",
    "treasure", "encounter", "camp",
})


def category(kind: str) -> str:
    """'minor' for routine events, 'major' for everything else."""
    return "minor" if kind in MINOR_KINDS else "major"


def current():
    return _state["world"], _state["content"]


def start(content_dir, seed: str, scenario: str):
    content = load_content(content_dir)
    world = build_world(content, seed)
    _state.update(world=world, content=content, scenario=scenario, seed=seed, history=[])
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


def _event_rows(world, events: list[Event]) -> list[dict]:
    return [
        {"cycle": e.cycle, "kind": e.kind, "category": category(e.kind),
         "text": e.text, "who": _label(world, e.actor) if e.actor else ""}
        for e in events if e.kind != "invariant"
    ]


def overview(world) -> dict:
    """The numbers the Overview shows: people, realm score, factions, goddesses, and the fallen."""
    return {
        "cycle": world.cycle,
        "people": len(world.npcs),
        "realm_score": round(world.pressure.score, 1),
        "fallen": len(world.dead),
        "factions": [{"id": f.id, "name": f.name, "power": round(world.faction_power(f.id), 1),
                      "treasury": round(f.treasury, 1)} for f in world.factions.values()],
        "goddesses": [{"id": g.id, "name": g.name, "power": round(g.power, 1)} for g in world.goddesses.values()],
        "map": _map(world),
    }


def _map(world) -> str:
    from .report import map_svg
    return map_svg(world)


def progress() -> dict:
    return {**_progress, "log": list(_progress["log"])}


def _log(line: str) -> None:
    _progress["log"] = (_progress["log"] + [line])[-40:]


def advance(cycles: int = 1) -> dict:
    """Run cycles one at a time. Each cycle is recorded in the history with its changes, its events and how long
    it took. The result describes the cycles just run; the page shows only the last one as the current cycle.
    While it runs, progress() says which stage the cycle has reached."""
    world, content = current()
    if world is None:
        raise ValueError("start a session first")
    scripted = SCENARIOS[_state["scenario"]]()
    start_cycle = world.cycle
    records: list[dict] = []
    _progress.update(busy=True, label="", fraction=0.0, log=[])
    try:
        for step in range(cycles):
            records.append(_run_one(world, content, scripted, step, cycles))
    finally:
        _progress.update(busy=False, label="Done", fraction=1.0)
    last = records[-1]
    return {
        "from_cycle": start_cycle + 1,
        "to_cycle": world.cycle,
        "cycles": records,
        "changes": [line for r in records for line in r["changes"]],
        "events": [e for r in records for e in r["events"]][-200:],
        "invariants": sum(r["invariants"] for r in records),
        "overview": overview(world),
        "last_seconds": last["seconds"],
    }


def _run_one(world, content, scripted, step: int, cycles: int) -> dict:
    """Play one cycle, record it in the history, and report its progress as it goes."""
    def report(label: str, fraction: float) -> None:
        if label != _progress["label"]:
            _log(f"cycle {world.cycle + 1}: {label}")
        _progress.update(cycle=world.cycle + 1, label=label, fraction=(step + fraction) / cycles)

    _log(f"cycle {world.cycle + 1} started")
    before = snapshot(world)
    began = time.perf_counter()
    new_events = run_cycle(world, content, scripted.get(world.cycle + 1, []), progress=report)
    seconds = time.perf_counter() - began
    _log(f"cycle {world.cycle} finished in {seconds:.2f} s")
    record = {
        "cycle": world.cycle,
        "seconds": round(seconds, 3),
        "changes": changes(world, before),
        "events": _event_rows(world, new_events),
        "invariants": sum(1 for e in new_events if e.kind == "invariant"),
    }
    _state["history"].append(record)
    return record


def state() -> dict:
    """Everything the page needs to show after a reload: the current cycle, the overview and the history."""
    world, _ = current()
    if world is None:
        return {"started": False, "history": []}
    return {
        "started": True,
        "seed": _state["seed"],
        "scenario": _state["scenario"],
        "cycle": world.cycle,
        "overview": overview(world),
        "history": list(_state["history"]),
    }
