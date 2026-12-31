"""Foes scale up with the party above a reference size (docs/LEADERSHIP.md, section 5).

A dungeon's rooms are made before any party is known, for a party of up to the reference size (`dungeons.party_scaling.reference_size`, 4). A party of 2 to 4
meets exactly those rooms. Each member above the reference makes a room harder, by one of two modes (config `dungeons.party_scaling.mode`):

  foes   `extra_per_member` more foes for each member above the reference, cloned from the room's own foes (a boss's retinue, or the room's other foes); the whole
         group is then weaker per foe by how many stand together, as `dungeons.foes.foe_scale` says (a count above five uses `foe_scale_more`, when given);
  hp     each foe has (size / reference) ** `hp_exponent` times the hit points (1.75: a party of 6 meets 2.0 times, of 8 3.4, of 10 5.2, which a bar check of per-room fights found
         keeps the win rate and the downs of a party of four, at ranks F to B) and gives (size / reference) ** `reward_exponent` times the experience and loot (1: each member earns as one of four).

Either way the experience and loot of the room grow with the extra foes (foes) or by the same share (hp), so a large party is not short-changed. The scaling is applied
where a fight is made up (expedition.run), to copies: the dungeon's own rooms are never changed, so a party that flees and comes back meets the same room. `enabled: false`
gives every party today's rooms.
"""
from __future__ import annotations

import dataclasses


def settings(content) -> dict:
    """The scaling's config (empty for content from before it, and so no scaling)."""
    return (content.config.get("dungeons") or {}).get("party_scaling") or {}


def reference(content) -> int:
    return int(settings(content).get("reference_size", 4))


def _share(content, count: int, boss: bool) -> dict:
    """The foe_scale entry for a room of this many foes: 1 for a lone foe; the table's own up to five; above five `foe_scale_more` if the config has it (not for a boss)."""
    if count <= 1:
        return {"hp": 1.0, "attack": 1.0, "reward": 1.0}
    foes_cfg = content.config["dungeons"]["foes"]
    table = foes_cfg["boss_foe_scale" if boss else "foe_scale"]
    top = max(int(k) for k in table)
    if count > top and not boss and settings(content).get("foe_scale_more"):
        return settings(content)["foe_scale_more"]
    return table[str(min(count, top))]


def _copy(room, **over):
    fields = {"adds": [], "chests": [], "loot": dict(room.loot), "mutations": list(room.mutations)}
    fields.update(over)
    return dataclasses.replace(room, **fields)


def hp_factor(content, size: int) -> float:
    """The share of hit points a foe has against a party of this size, in the hp mode: 1 for the reference size or fewer."""
    cfg = settings(content)
    if not cfg.get("enabled") or size <= reference(content):
        return 1.0
    return (size / reference(content)) ** float(cfg.get("hp_exponent", 1.0))


def reward_factor(content, size: int) -> float:
    """The share of experience and loot a foe gives against a party of this size, in the hp mode: 1 for the reference size or fewer. At an exponent of 1 each member of a larger
    party earns what a member of a party of the reference size does, for the same share of risk."""
    cfg = settings(content)
    if not cfg.get("enabled") or size <= reference(content):
        return 1.0
    return (size / reference(content)) ** float(cfg.get("reward_exponent", 1.0))


def scaled_rep(content, rep: dict, size: int) -> dict:
    """A wild hunt's representative (wild.representative) as a party of this many people meets it: the same record for a party of the reference size or fewer. In the foes mode each member
    above the reference adds a creature of the group (cloned from its own kind and stage; the group shares out the way wild.group_share says), and a creature that stands alone (an elder)
    grows in hit points and reward by `boss_hp_per_member`; in the hp mode the creature has `hp_factor` times the hit points and gives `reward_factor` times the reward. A copy, never the drawn record."""
    cfg = settings(content)
    over = size - reference(content)
    if not cfg.get("enabled") or over <= 0:
        return rep
    out = dict(rep)
    if cfg.get("mode", "foes") == "hp":
        out["hp_mult"] = rep.get("hp_mult", 1.0) * hp_factor(content, size)
        out["reward_mult"] = rep.get("reward_mult", 1.0) * reward_factor(content, size)
        return out
    adds = list(rep.get("adds") or ())
    if rep.get("surprise"):   # an elder stands alone
        out["hp_mult"] = out["reward_mult"] = rep.get("hp_mult", 1.0) * (1.0 + float(cfg.get("boss_hp_per_member", 0.0)) * over)
        return out
    extra = int(round(float(cfg.get("extra_per_member", 1.0)) * over))
    pool = adds or [{k: v for k, v in rep.items() if k not in ("adds", "warning", "band")} | {"name": ""}]
    out["adds"] = adds + [dict(pool[i % len(pool)]) for i in range(extra)]
    return out


def scaled_group(content, group: list, size: int) -> list:
    """The foes of a room (`dungeon.foes_of`) as a party of this many people meets them: the group itself for a party of the reference size or fewer."""
    cfg = settings(content)
    over = size - reference(content)
    if not cfg.get("enabled") or over <= 0 or not group:
        return group
    if cfg.get("mode", "foes") == "hp":
        factor, pay = hp_factor(content, size), reward_factor(content, size)
        return [_copy(f, hp=f.hp * factor, xp=f.xp * pay, loot={k: round(v * pay, 3) for k, v in f.loot.items()}) for f in group]
    boss = group[0].kind == "boss"
    pool = group[1:] if boss else group
    extra = int(round(float(cfg.get("extra_per_member", 1.0)) * over))
    if not pool:   # a lone boss has no retinue to clone: it grows by hit points, as in the hp mode
        factor = 1.0 + float(cfg.get("boss_hp_per_member", 0.1)) * over
        return [_copy(f, hp=f.hp * factor) for f in group]
    count, grown = len(group), len(group) + extra
    out = []
    for n, source in enumerate([*group, *(pool[i % len(pool)] for i in range(extra))]):
        lead = n == 0 and boss
        before, after = _share(content, count, lead), _share(content, grown, lead)
        out.append(_copy(source, hp=source.hp * after["hp"] / before["hp"], attack=source.attack * after["attack"] / before["attack"],
                         xp=source.xp * after["reward"] / before["reward"],
                         loot={k: round(v * after["reward"] / before["reward"], 3) for k, v in source.loot.items()}))
    return out
