"""The combat tester: a random party of adventurers against brood creatures of about the same power.

A match is built from a seed, so it can be replayed. The party is drawn from the adventurer classes in config
(adventurers.classes); the foes are brood creatures from a fresh world, added until their power matches the party's.
One party member is the player's seat: a random one per match, unless the caller picks it.

run_headless plays a match with everyone on the CPU, for testing. The play server (play_server.py) plays a match with
the player's seat controlled from the browser.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field

from .character import initialise
from .combat import combatant_of_person, fight
from .content import build_world
from .gear import make_item
from .model import NPC
from .skills import learn, update_passives

PARTY_SIZE = 3
TESTER_CASTES = ("combat", "noble", "laborer")  # every human caste; monsters have none
TESTER_LEVELS = (20, 30)  # the party's level range: active skills of the advanced and epic classes begin at 20
MATCH_TOLERANCE = 0.1  # foes are added until their fighting value is within this share of the party's
FOE_SCALE = 0.8        # the brood's share of the party's fighting value; tuned so a fair match is close to even


@dataclass
class Match:
    seed: str
    world: object
    party: list[NPC]
    foes: list[NPC]
    your_key: str
    original_your_key: str = ""  # the seat the match began with (a rerun returns to it)
    combatants: dict = field(default_factory=dict)  # key -> Combatant, for both sides
    match_ratio: float = 1.0  # foe fighting value over party fighting value, measured when the match was made


def adventurer_classes(content) -> list[str]:
    """Every class a tester party member can be, from every human caste (combat, noble and laborer), at every tier and
    including the royal classes, so a class's own skills can be tested. Monster classes have no caste and are not
    adventurers, so they are left out."""
    return sorted(c for c, spec in content.classes.items() if spec.get("caste") in TESTER_CASTES)


def _gear_up(world, person, content) -> None:
    """Give a party member the gear their class wears, of iron at the middle grade. Where a class's active skills need
    a particular kind of gear (a shield for a ward bash, say), that gear is chosen, so the skill can be used."""
    cats = content.config["gear"]["categories"]
    spec = content.classes[person.cls]
    needed = set()
    for sid, sk in content.skills.items():
        if sk.get("class") == person.cls and sk.get("kind") == "active" and sk.get("gear") not in (None, "any", "none"):
            needed.add(sk["gear"])
    if "focus" in needed:
        needed |= {"staff", "orb"}
    for slot in spec.get("wear", ["right_hand", "torso"]):
        choices = [k for k, v in cats.items() if v["slot"] == slot and k in spec.get("proficient", [])
                   and k not in spec.get("forbidden", [])]
        if not choices:
            continue
        wanted = [k for k in choices if k in needed]
        pick = wanted[0] if wanted else max(choices, key=lambda k: cats[k]["scale"])
        make_item(world, person.region, pick, "iron", "D", owner=person.id)


def make_match(content, seed: str, level: int | None = None, party_size: int = PARTY_SIZE,
               your_index: int | None = None, you: dict | None = None) -> Match:
    """Build a match. The party is adventurers of random classes, gear on; the foes are brood creatures, added until
    their fighting value is close to the party's. Party level is random from 20 to 30 unless given: the advanced and
    epic classes' active skills start at level 20, so a lower level would leave them with no abilities to test."""
    rng = random.Random(f"{seed}:match")
    if level is None:
        level = rng.randint(TESTER_LEVELS[0], TESTER_LEVELS[1])
    party = []
    if you is not None:  # the player's own character, made by the creation screen, is the first party member
        from .creation import build
        world, hero, _ = build(content, you, seed=seed)
        party.append(hero)
        your_index = 0
    else:
        world = build_world(content, seed)
    classes = adventurer_classes(content)
    if not classes:
        raise ValueError("no adventurer classes are configured for the tester")
    for k in range(len(party), party_size):
        cls = rng.choice(classes)
        person = NPC(id=f"hero-{k}", name=f"Adventurer {k + 1}", faction="crown", region="capital",
                     archetype=content.classes[cls].get("archetype", "guard"), protected=False, cls=cls)
        initialise(person, content.classes[cls], world, content, level)
        world.npcs[person.id] = person
        party.append(person)
        _gear_up(world, person, content)
        update_passives(world, content, 0)
    your_index = rng.randrange(len(party)) if your_index is None else your_index
    return build_match(content, world, party, party[your_index].id, seed, rng)


def build_match(content, world, party: list, your_key: str, seed: str, rng) -> Match:
    """Brood foes are grown and added until their fighting value is close to the party's, and the match is set up."""
    party_c = [combatant_of_person(world, p, side="party") for p in party]
    target = sum(fighting_value(c) for c in party_c) * FOE_SCALE  # matched on what they can do in a fight: hit points times attack
    foes, total, k = [], 0.0, 0
    foe_level = max(1, round(sum(p.level for p in party) / len(party) * FOE_SCALE))  # foes climb with the party, so they keep their stats' growth
    while total < target * (1 - MATCH_TOLERANCE) and k < 12:
        creature = grow_foe(world, content, rng, k, level=foe_level)
        foes.append(creature)
        total += fighting_value(combatant_of_person(world, creature, side="foes"))
        k += 1
    if not foes:
        raise ValueError("the brood has no creatures to match the party with")
    match = Match(seed=seed, world=world, party=party, foes=foes, your_key=your_key,
                  original_your_key=your_key, match_ratio=total / target if target else 0.0)
    for person in party:
        match.combatants[person.id] = combatant_of_person(world, person, side="party")
    for person in foes:
        match.combatants[person.id] = combatant_of_person(world, person, side="foes")
    return match


def make_allies(content, world, count: int, level: int, rng) -> list:
    """Random adventurers of the given level for a party, with gear, in the same world as the player."""
    classes = adventurer_classes(content)
    allies = []
    for k in range(count):
        cls = rng.choice(classes)
        person = NPC(id=f"ally-{k}", name=f"Ally {k + 1}", faction="crown", region="capital",
                     archetype=content.classes[cls].get("archetype", "guard"), protected=False, cls=cls)
        initialise(person, content.classes[cls], world, content, level)
        world.npcs[person.id] = person
        _gear_up(world, person, content)
        update_passives(world, content, 0)
        allies.append(person)
    return allies


def grow_foe(world, content, rng, index: int, level: int | None = None) -> NPC:
    """A brood creature with a stage's skills: a hatchling grown up its line to a random early stage (drone,
    warrior or spitter), so the foe can use the abilities its stage gives it. Then it climbs to `level` by experience,
    so its stats grow through the class grades the same way a party member's do."""
    from .brood import new_hatchling
    from .character import advance, xp_to_reach
    from .monsters import evolve, unmet, next_stage
    creature = new_hatchling(world, content.config["factions"]["roles"]["monsters"], "marrow", content)
    creature.name = f"Brood creature {index + 1}"
    target_stages = rng.randint(1, 3)
    for _ in range(target_stages):
        nxt = next_stage(content, creature)
        if nxt is None:
            break
        creature.biomass = 1e9
        creature.stage_cycle = -10 ** 6
        req = nxt.get("requires", {})
        creature.xp = max(creature.xp, xp_to_reach(req.get("level", 1), content.config["character"]))
        advance(creature, content, world)
        for stat, minimum in req.get("stats", {}).items():
            creature.stats[stat] = max(creature.stats.get(stat, 0.0), minimum + 0.5)
        for sid in req.get("skills", []):
            if sid not in creature.skills:
                creature.skills.append(sid)
        evolve(content, creature, nxt, 0)
    if level is not None and creature.level < level:
        creature.xp = max(creature.xp, xp_to_reach(level, content.config["character"]))
        advance(creature, content, world)
    update_passives(world, content, 0)
    return creature


def fighting_value(c) -> float:
    """What a fighter brings to a fight: hit points times attack (a rough measure of how long it lasts and how hard it hits)."""
    return c.hp * c.attack


def combatant_of_person_fresh(match: Match, person) -> "Combatant":
    """A fighter for a rerun: the person as they stand now, at full hit points and mana, on their side."""
    side = "party" if any(p.id == person.id for p in match.party) else "foes"
    person.hp = -1.0
    return combatant_of_person(match.world, person, side=side)


def power_ratio(match: Match) -> float:
    """Foe fighting value over party fighting value, as measured when the match was made."""
    return match.match_ratio


def run_headless(content, seed: str, controllers: dict | None = None, live: dict | None = None):
    """Play one match to the end. controllers maps fighter keys to player choosers; everyone else is on the CPU."""
    match = make_match(content, seed)
    party = [match.combatants[p.id] for p in match.party]
    foes = [match.combatants[f.id] for f in match.foes]
    rng = random.Random(f"{seed}:fight")
    result = fight(content, rng, party, foes, can_flee=False, controllers=controllers, live=live)
    return match, result
