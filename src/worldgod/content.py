"""Loads the YAML content, checks it for broken references, and builds a fresh world."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from .model import Faction, NPC, Player, Region, World
from .rules import SIMPLE_EFFECTS

DRIVES = {"order", "wealth", "power", "knowledge", "territory", "security"}
TARGET_KINDS = {"npc_in_region", "adjacent_enemy_region"}
TAGS = {"order", "chaos", "raid", "recruit", "defense", "rule", "wealth", "economy", "knowledge", "hide", "crime"}


@dataclass
class Content:
    config: dict
    actions: dict
    archetypes: dict
    world: dict


def _known_effect(key: str) -> bool:
    return key in SIMPLE_EFFECTS or key.startswith(("target_stock_", "stock_"))


def validate_content(c: Content) -> list[str]:
    """Return a list of human-readable problems. Empty means the content is consistent."""
    errors: list[str] = []
    w = c.world
    factions, regions, npcs, players = w["factions"], w["regions"], w["npcs"], w["players"]

    for aid, a in c.actions.items():
        target = a.get("target")
        effects = a.get("effects", {})
        if target is not None and target not in TARGET_KINDS:
            errors.append(f"action {aid}: unknown target {target!r}")
        for d in a.get("gains", {}):
            if d not in DRIVES:
                errors.append(f"action {aid}: unknown drive {d!r}")
        for k in effects:
            if not _known_effect(k):
                errors.append(f"action {aid}: unknown effect {k!r}")
        if any(k.startswith("target_") for k in effects) and target is None:
            errors.append(f"action {aid}: has target effects but no target")
        if effects.get("contest") and target != "adjacent_enemy_region":
            errors.append(f"action {aid}: contest needs target adjacent_enemy_region")

    for name, spec in c.archetypes.items():
        for d in spec.get("drives", {}):
            if d not in DRIVES:
                errors.append(f"archetype {name}: unknown drive {d!r}")
        for aid in spec.get("actions", []):
            if aid not in c.actions:
                errors.append(f"archetype {name}: unknown action {aid!r}")

    for aid, a in c.actions.items():
        for tag in a.get("tags", []):
            if tag not in TAGS:
                errors.append(f"action {aid}: unknown tag {tag!r}")

    for rid, r in regions.items():
        if r["owner"] not in factions:
            errors.append(f"region {rid}: unknown owner {r['owner']!r}")
        for n in r["neighbors"]:
            if n not in regions:
                errors.append(f"region {rid}: unknown neighbor {n!r}")
            elif rid not in regions[n]["neighbors"]:
                errors.append(f"region {rid}: neighbor {n} does not link back")

    for nid, n in npcs.items():
        faction = n.get("faction")
        if faction is not None and faction not in factions:
            errors.append(f"npc {nid}: unknown faction {faction!r}")
        if n["region"] not in regions:
            errors.append(f"npc {nid}: unknown region {n['region']!r}")
        if n["archetype"] not in c.archetypes:
            errors.append(f"npc {nid}: unknown archetype {n['archetype']!r}")

    for fid, f in factions.items():
        leader = npcs.get(f["leader"])
        if leader is None:
            errors.append(f"faction {fid}: leader {f['leader']!r} does not exist")
        elif leader.get("faction") != fid or leader.get("role") != "leader":
            errors.append(f"faction {fid}: leader {f['leader']!r} must be a leader of this faction")

    for pid, p in players.items():
        if p["region"] not in regions:
            errors.append(f"player {pid}: unknown region {p['region']!r}")

    return errors


def load_content(directory: Path) -> Content:
    def read(name: str) -> dict:
        return yaml.safe_load((directory / name).read_text(encoding="utf-8"))

    content = Content(
        config=read("config.yaml"),
        actions=read("actions.yaml"),
        archetypes=read("archetypes.yaml"),
        world=read("world.yaml"),
    )
    errors = validate_content(content)
    if errors:
        raise ValueError("Content has problems:\n  " + "\n  ".join(errors))
    return content


def build_world(content: Content, seed: str) -> World:
    w = content.world
    factions = {
        fid: Faction(
            id=fid, name=f["name"], desired_gap=f["desired_gap"], tolerance=f["tolerance"],
            can_ally=f["can_ally"], leader_id=f["leader"],
        )
        for fid, f in w["factions"].items()
    }
    regions = {
        rid: Region(
            id=rid, name=r["name"], owner=r["owner"], stability=r["stability"],
            defense=r["defense"], neighbors=list(r["neighbors"]),
        )
        for rid, r in w["regions"].items()
    }
    npcs = {
        nid: NPC(
            id=nid, name=n["name"], faction=n.get("faction"), region=n["region"],
            archetype=n["archetype"], protected=n.get("protected", True),
            role=n.get("role", "member"), power=n.get("power", 1.0),
            base_power=n.get("power", 1.0),
            wealth=n.get("wealth", 0), knowledge=n.get("knowledge", 0),
            tags=list(n.get("tags", [])), inventory=dict(n.get("inventory", {})),
        )
        for nid, n in w["npcs"].items()
    }
    players = {
        pid: Player(
            id=pid, name=p["name"], region=p["region"], power=p["power"],
            wealth=p.get("wealth", 0), knowledge=p.get("knowledge", 0),
            inventory=dict(p.get("inventory", {})),
        )
        for pid, p in w["players"].items()
    }
    return World(seed=seed, factions=factions, regions=regions, npcs=npcs, players=players,
                 settings=content.config)
