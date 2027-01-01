"""Monster creation, and the tester's matchmaking in reverse.

build_monster makes a monster the way creation.build makes a character: pick a line, the stage it should be at, how many
times it has been reborn, and (optionally) its body parts. Without an explicit list of parts, it grows them the way a
monster does, one evolution at a time.

make_monster_match works the tester's matchmaking backwards: the monster is the foe, and a party of humans is drawn
until its fighting value is close to the monster's (the same share and tolerance the tester uses, read the other way).
"""
from __future__ import annotations

import random

from .combat import combatant_of_person, fight
from .tester import FOE_SCALE, MATCH_TOLERANCE, TESTER_LEVELS, Match, fighting_value, make_allies

MAX_HUMANS = 4  # the most humans who can be drawn against one monster


def monster_lines(content) -> list[str]:
    """Every monster line a monster can be built on."""
    return sorted(content.monsters)


def _climb(content, world, creature, to_index: int, specimen: bool = False) -> None:
    """Evolve the creature up its line to the stage at to_index, the way the tester grows a foe to a stage."""
    from .character import advance, xp_to_reach
    from .monsters import evolve, next_stage, stage_index, line_of
    line = line_of(content, creature)
    while stage_index(line, creature.stage) < to_index:
        nxt = next_stage(content, creature)
        if nxt is None:
            break
        creature.biomass = 1e9  # creation pays no bio-mass: it is what the line would have grown to
        creature.stage_cycle = -10 ** 6
        from .monsters import requirement_for
        req = requirement_for(content, creature, nxt, world.cycle)   # a stage with two roads in: the one this creature is nearest to (the skills it has grown)
        creature.xp = max(creature.xp, xp_to_reach(req.get("level", 1), content.config["character"]))
        advance(creature, content, world)
        for stat, minimum in req.get("stats", {}).items():
            creature.stats[stat] = max(creature.stats.get(stat, 0.0), minimum + 0.5)
        for sid in req.get("skills", []):
            if sid not in creature.skills:
                creature.skills.append(sid)
        evolve(content, creature, nxt, world.cycle)
        from .monsters import grow_mutation
        grow_mutation(world, content, creature, world.cycle, specimen=specimen)  # a creature grows its parts as it evolves


def _set_parts(content, creature, parts: list[str]) -> None:
    """Put the named body parts on the creature, in order. An upgrade must replace a part it improves, so its base must come first (or already be there). A part must be
    one the creature's line may grow (its pools, `monsters.part_in_pool`) and have a slot on its body (`monsters.part_slot`: an open slot of its kind, or the one holding the part it improves)."""
    from .monsters import _ancestors, part_in_pool, part_slot, refresh_name, slot_label
    creature.mutations = {}
    creature.mutation_order = []
    for mid in parts:
        spec = content.mutations.get(mid)
        if spec is None:
            raise ValueError(f"there is no body part {mid}")
        if not part_in_pool(content, creature, spec):
            raise ValueError(f"{mid} does not grow on this line")
        if any(mid in _ancestors(content.mutations, held) for held in creature.mutations.values()):
            raise ValueError(f"the creature already has {mid}")
        slot = part_slot(content, creature, mid)
        if slot is None:
            if spec.get("upgrades"):
                raise ValueError(f"{mid} improves {spec['upgrades']}, which the creature does not have in that slot")
            raise ValueError(f"the {slot_label(content, spec['slot']).lower()} slot is already taken")
        base = creature.mutations.get(slot)
        creature.mutations[slot] = mid
        if base is None:
            creature.mutation_order.append(mid)
        else:
            creature.mutation_order[creature.mutation_order.index(base)] = mid
    refresh_name(content, creature)


def build_monster(content, spec: dict, seed: str = "monster-creation"):
    """Make a monster from a spec and return (world, monster). The spec:
      line:      the monster line (a key of content.monsters)
      stage:     the stage index it is at (0 is the line's first stage)
      rebirths:  how many times it has returned to its base form (each one needs a flagged line at its top stage)
      mutations: optional list of body-part ids, in the order they were grown; omitted, the monster grows its own parts
      specimen:  true to grow the parts of the typical creature of each stage (the draw of a hunt's creature, `wild`), the same in every world: what the ladder tables measure
    Raises ValueError for a bad spec."""
    from .brood import new_hatchling
    from .content import build_world
    from .monsters import can_rebirth, rebirth, refresh_name, start_line
    from .skills import update_passives
    line_id = spec.get("line")
    if line_id not in content.monsters:
        raise ValueError("a monster needs a real line")
    line = content.monsters[line_id]
    last = len(line["stages"]) - 1
    stage = int(spec.get("stage", 0))
    rebirths = int(spec.get("rebirths", 0))
    if not 0 <= stage <= last:
        raise ValueError(f"the stage must be between 0 and {last}")
    if rebirths and not line.get("rebirth"):
        raise ValueError(f"{line_id} does not allow rebirth")
    world = build_world(content, seed)
    creature = new_hatchling(world, content.config["factions"]["roles"]["monsters"], "marrow", content)
    start_line(content, creature, line_id, world.cycle)
    creature.name = "Created monster"
    for _ in range(rebirths):
        _climb(content, world, creature, last, specimen=bool(spec.get("specimen")))
        if not can_rebirth(content, creature):
            raise ValueError(f"{line_id} could not reach its top stage to be reborn")
        rebirth(content, creature, world.cycle)
    _climb(content, world, creature, stage, specimen=bool(spec.get("specimen")))
    if spec.get("mutations") is not None:  # null means the monster grows its own parts
        _set_parts(content, creature, list(spec["mutations"]))
    refresh_name(content, creature)
    update_passives(world, content, 0)
    return world, creature


def human_party_for(content, world, monster, seed: str) -> list:
    """Draw humans against a monster, the tester's matchmaking backwards: humans are added until their fighting value is
    close to the monster's divided by the tester's foe share. Returns the party, at least one human, at most MAX_HUMANS."""
    rng = random.Random(f"{seed}:humans")
    level = rng.randint(*TESTER_LEVELS)
    target = fighting_value(combatant_of_person(world, monster, side="foes")) / FOE_SCALE
    candidates = make_allies(content, world, MAX_HUMANS, level, rng)
    party, total = [], 0.0
    for person in candidates:
        if party and total >= target * (1 - MATCH_TOLERANCE):
            break
        party.append(person)
        total += fighting_value(combatant_of_person(world, person, side="party"))
    return party


def make_monster_match(content, spec: dict, seed: str = "monster-match") -> Match:
    """A match with the monster built from spec as the foe, and humans drawn against it as the party."""
    world, monster = build_monster(content, spec, seed=seed)
    party = human_party_for(content, world, monster, seed)
    combatants = {}
    for person in party:
        combatants[person.id] = combatant_of_person(world, person, side="party")
    combatants[monster.id] = combatant_of_person(world, monster, side="foes")
    foe_value = fighting_value(combatants[monster.id])
    party_value = sum(fighting_value(combatants[p.id]) for p in party)
    return Match(seed=seed, world=world, party=party, foes=[monster], your_key=party[0].id,
                 original_your_key=party[0].id, combatants=combatants,
                 match_ratio=foe_value / party_value if party_value else 0.0)


def run_monster_match(content, spec: dict, seed: str = "monster-match"):
    """Play a monster match to the end with everyone on the CPU, for testing. Returns (match, result)."""
    match = make_monster_match(content, spec, seed)
    party = [match.combatants[p.id] for p in match.party]
    foes = [match.combatants[f.id] for f in match.foes]
    result = fight(content, random.Random(f"{seed}:fight"), party, foes, can_flee=False)
    return match, result
