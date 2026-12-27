"""Regression check: the demo seed must produce the same age on PyPy 3.12 as it did when the digest was recorded.

Named long_run so tests/conftest.py skips it unless RUN_SLOW=1 is set:  RUN_SLOW=1 python -m pytest -q tests/test_determinism_pypy.py
"""
import hashlib
import json
from pathlib import Path

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle
from worldgod.scenarios import SCENARIOS

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
SEED = "demo"
CYCLES = 30
SCENARIO = "blacksmith"
EXPECTED_PYPY_312 = "2f83f0ee479e6e13"  # 2026-12-26 G14 T5 (the class ids conjurer, swordsman, skirmisher became arcanist, fighter, rogue: the CPU class choice and the guild draw walk the classes in id order, so the same dice pick a different class; proved to be only the order: with new names that sort where the old ones did the world state hash is the old one, and the shipped names give 88e40b9e66c29a63 with the same code) (was 6e2a2eaf7f261eb3); 2026-12-26 G14 T1 review (the twelve spells keep their design names and the passives that shared them were renamed instead; the core faith skill is "Piety" and a priest's passive "Sacred Duty", so the age text reads "draws on Sacred Duty"; text only: the world state hash 599ece31497a2dc8 is unchanged) (was 234f432e4d662ddc); 2026-12-26 G14 T1 (one name per skill: the duplicated labels of existing content were renamed, older id keeps the name, and a priest's "draws on Devotion" is "draws on Priestly Devotion"; text only: the world state hash 599ece31497a2dc8 is the same before and after; G13 (class skills kept and greyed out away from their line) did not move the age) (was 8593e12ab44f1e02); 2026-12-25 E1a (armour and accessories have names and traits: the age run's event text names pieces by their new names ("Leather jerkin", "Robe"), and a recipe for a family draws from a longer list of types; the people's power, xp and treasuries are identical (state hash 599ece31497a2dc8 before and after)) (was d3d61287fe23bed5); 2026-12-21 G12 T6 (every monster stage has new skills: the brood and the wild roam and fight with signature actives (fear, slow, root, blind, silence, mark, taunt, guard, summon, breath), so the fights the age holds, who is hurt, and what the brood and its levels do, moved; docs/MONSTERS_G12.md section 14; CPython and PyPy agree) (was 13d96a32ab85e3e0). Before that, 2026-12-21 CPU class choice (docs/MONSTERS_G12.md section 10: a computer-played person settles in a class, thinks of another only now and then, keeps coin in hand and picks by weight from a stream of their own, so who takes which class, and the days that follow, moved; train_with appeals less; CPython and PyPy agree) (was 10ab6c923e28c3be). Before that, 2026-12-20 G11 T16 to T18 (the smithy trade: each blacksmith, tailor and artificer adds `shop.start_material` to the stock of the region they live in when the world is made, so a region with no iron or no wool (the capital, Lowmere) can make things at once, and what the makers make, forge and leave on the ground moves; a piece is also listed at a counter or the market by a draw of its own that touches no shared stream; CPython and PyPy agree) (was 0617357cc387c1af). Before that, 2026-12-19 G11 T8 to T10 (the gear types: 64 new kinds of gear, a recipe for a family makes one of its types, the class lines carry weapons, armour and shields in place of the old proficiency lists, every class starts in the kit of its first weapon, and CPU adventurers carry their class's own kit, so what people make, carry and wear, and how they fight, moved; same engine, other gear; CPython and PyPy agree) (was 9b5e13e10d67fc9b). Before that, 2026-12-19 G11 (frost is ice: every id and word of the element was renamed, so the ids sort in another order and the age's text lines carry the new labels; same rules; CPython and PyPy agree) (was 54e902e6e753df13). Before that, 2026-12-19 later (a guild desk in every settlement, a flat 100 coin for a noble basic class, and the realm's pooled stock summed with math.fsum so CPython and PyPy agree where a limit sits exactly on it; CPU class changes and where they happen differ) (was 90f18a62e2f12f6b). Before that, 2026-12-19 (a class is taken up at the guild desk, no trainer: a CPU's train_with is offered every class it qualifies for and can pay for, the fee lands at the guild or the treasury, and the retired masters gate nothing; CPU class changes now differ, so the world around moves) (was daa136830c61cf9b). Before that, 2026-12-18 later (G10 T11, per-person random streams: each CPU person scores with, and is ordered by, a stream of their own seeded from the world, the beat and their id, and each action applies with one seeded from the beat and who acts, instead of all drawing from one shared stream per beat, so every draw moved; same rules, other dice; the wild digest did not move) (was fb89ded8f8cf3c92). Before that, 2026-12-18 (G10 T3 to T9, CPUs deal with people at the same site (config location.rules.cpu: smith, enchanter, trainer, healer, rival temple, noble, commoner, theft, human, hostile and venue at the site), and CPU adventurers rest at an inn and pay its keeper (guild.rest_at): who a CPU can reach changes, so which candidates it scores, which action it picks and where it stands moved; the draws that follow shift. Nothing is broken: the wild digest did not move) (was 2786bae53b9b154d). Before that, 2026-12-14 (speed and schedule: CPU people each act on a beat of their own in the 12-beat window, not all on one, and a choice commits them (commitments.py), so who acts when, and the order the day's actions land in, moved; also the weekly clock and the daily deaths. The age's first 30 beats are the same world; nothing is broken, the events are drawn in another order) (was 017ccc5493995150). Before that, possessive apostrophes in skill, action and monster labels (2026-12-12: "Swordsmans Drill" is "Swordsman's Drill", and the age's text lines carry labels), text only: the 30-cycle digest and the scripted dungeon did not move for it (was 1dde70faf71cfeb0). Before that, no stat gates (2026-12-11): people are given every skill their class and level allow, so the 30-beat age moved once (was 97accb748e413b08; CPython and PyPy agree). Before that, G4 (a67836ae03222574 -> 97accb748e413b08): the world has masters at every town's trainers' hall and an enchanter at each workshop


def digest_of_age() -> str:
    """Same method as ab.py: each event's text as it happens, then a summary of the live world."""
    content = load_content(CONTENT_DIR)
    content.config["xp"]["global_multiplier"] = 1.0   # the pin is of the rules; the shipped multiplier is for tuning the feel of the game and is free to change
    world = build_world(content, SEED)
    scripted = SCENARIOS[SCENARIO]()
    h = hashlib.sha256()
    for _ in range(CYCLES):
        for event in run_cycle(world, content, scripted.get(world.cycle + 1, [])):
            h.update(f"{event.cycle}|{event.kind}|{event.text}".encode())
    state = {"npcs": sorted((n.id, round(n.power, 9), n.faction or "", n.region, round(n.xp, 6))
                            for n in world.npcs.values()),
             "factions": sorted((f.id, round(f.treasury, 9)) for f in world.factions.values()),
             "score": round(world.pressure.score, 9)}
    h.update(json.dumps(state, sort_keys=True).encode())
    return h.hexdigest()[:16]


def test_long_run_demo_seed_digest_matches_pypy_312():
    assert digest_of_age() == EXPECTED_PYPY_312


# The scripted dungeon run (tests/playtest/scripted_playtest.py run_to_dungeon): a player's character walks to the first dungeon on the demo seed, goes in with a
# companion and answers every fight with a blow at the first foe, until the run is over. It exercises the dungeon's layout, every foe in its rooms, the fight and
# the party's choices end to end. CPython and PyPy give the same digest, so one pin serves both. History: e7b08f486dbb6f41 (no stat gates, 2026-12-11; was
# d65dfd0ce71abec0 on CPython and 2130689a660d9b74 on PyPy), 09c1c915579ff715 (enemy intent: a foe's target is drawn at the end of its previous turn), then the value
# below (several foes to a room: the dungeon's rooms hold more than one foe and each foe is weaker).
EXPECTED_DUNGEON = "851225f2f34cabc9"  # 2026-12-26 G14 T5 (the class ids conjurer, swordsman, skirmisher became arcanist, fighter, rogue: the CPU class choice and the guild draw walk the classes in id order, so the same dice pick a different class; proved to be only the order: with new names that sort where the old ones did the world state hash is the old one, and the shipped names give 88e40b9e66c29a63 with the same code) (was ad61e7077c8094fc); 2026-12-25 E1a (the scripted character wears a Leather jerkin (+3% dodge) and the companions their own traits, so fight rolls land differently, and the run's text names pieces by their new names; the run still clears its dungeon, entering at beat 792) (was b3c7e4d0339acf75); 2026-12-24 K1 (combat names a move after the skill that gives it, not after the ability it shares: the scripted run's fight lines say "Sword Strike" where they said the ability's own label; text only: with the names put back the digest is 0d6b6be32972b62b again, and two skills on one move being one entry, and the ten new monster abilities, moved nothing; the age, LOD and wild digests did not move; the run still clears and enters at beat 792; docs/MONSTERS_G12.md section 20; CPython and PyPy agree) (was 0d6b6be32972b62b). Before that, 2026-12-23 G12 T8a (four new bird parts (keel bone, heavy keel, tail feathers, fanned tail) joined the beast pool's bird family, and the scripted run's cockatrice roost boss draws its mutations from the bird family; with those four parts taken out the digest is 19841776b9375e8e again; the run still clears and enters at beat 792; docs/MONSTERS_G12.md section 18; CPython and PyPy agree) (was 19841776b9375e8e). Before that, 2026-12-21 T5e (the realm's coin stays in circulation: a lever's cost, a levy, a muster, upkeep, enchanting and a recruit's pay, is paid to the settlement, the crafter or the recruit instead of burned, so purses and what people can afford moved; docs/MONSTERS_G12.md section 13; CPython and PyPy agree); the run still clears and enters at beat 792 (was 9bb197a12cbc9c08). Before that, 2026-12-21 T5c (the Crown's militia draft driven by need: only officers draft, where the garrison is under its target, which threat raises; docs/MONSTERS_G12.md section 11; CPython and PyPy agree); the run still clears and enters at beat 792 (was 32f2872c762547a6). Before that, 2026-12-21 CPU class choice (docs/MONSTERS_G12.md section 10: a computer-played person settles in a class, thinks of another only now and then, keeps coin in hand and picks by weight from a stream of their own, so who takes which class, and the days that follow, moved; train_with appeals less; CPython and PyPy agree); the run still clears and enters at beat 792 (was b2a5ce18f65f0c5c). Before that, 2026-12-20 G11 T16 to T18 (the smithy trade: each blacksmith, tailor and artificer adds `shop.start_material` to the stock of the region they live in when the world is made, so a region with no iron or no wool (the capital, Lowmere) can make things at once, and what the makers make, forge and leave on the ground moves; a piece is also listed at a counter or the market by a draw of its own that touches no shared stream; CPython and PyPy agree); the run still clears and enters at beat 792; the wild digest did not move (was 09013b59979f0d81). Before that, 2026-12-19 G11 T11 (spell books and scrolls: dungeons now hold spell chests of their own, which a computer party leaves where it lies and a player is asked to claim, so the run record, its loot lines and the world around it moved; the run still clears and enters at beat 792; no other chest moved, the age and wild digests did not; CPython and PyPy agree) (was 21eb5e3595c03720). Before that, 2026-12-19 G11 T8 to T10 (the gear types: 64 new kinds of gear, a recipe for a family makes one of its types, the class lines carry weapons, armour and shields in place of the old proficiency lists, every class starts in the kit of its first weapon, and CPU adventurers carry their class's own kit, so what people make, carry and wear, and how they fight, moved; same engine, other gear; CPython and PyPy agree) (was 094059dddea5fc7b). Before that, 2026-12-19 later (a guild desk in every settlement, a flat 100 coin for a noble basic class, and the realm's pooled stock summed with math.fsum so CPython and PyPy agree where a limit sits exactly on it; CPU class changes and where they happen differ) (was 23b0531e6a13224b). Before that, 2026-12-19 (a class is taken up at the guild desk, no trainer: a CPU's train_with is offered every class it qualifies for and can pay for, the fee lands at the guild or the treasury, and the retired masters gate nothing; CPU class changes now differ, so the world around moves) (was 9fea7912a895b315). Before that, 2026-12-18 later (G10 T11: per-person streams moved the dice of the world around the scripted run; it still clears at the same beat) (was 74f0d7076f0f2b8e). Before that, 2026-12-18 (G10 T3 to T9: the world around the scripted run changed as the age did, with CPUs dealing with people at the same site; the run still clears at the same beat) (was 5e32e6bf657e39ae). Before that, 2026-12-18 (coin in the run's own words is a whole number: "The party finds 46 coin", not 45.8; text only, the run, its beats and its outcome are the same, and the 30-beat age and the wild digest did not move) (was 0501e5cb14e8d20c). Before that, 2026-12-17 (P8, dungeon maps: the dungeon is a grid of rooms with a start room (room 0, empty) and the boss in the end zone, some rooms hold a mix of trap, monsters and treasure, and the party chooses its way room by room (the scripted hero is asked "which way" and answers the first option) instead of walking a line with a fight-or-retreat question at each fight, so the dungeon, its run record and the party's path moved; the run still clears, and enters at the same beat, 792; the 30-beat age and the wild digest did not move: no computer party runs a dungeon in those first 30 beats) (was d19a7e44274c6e4c). Before that, 2026-12-17 (P7, chest loot is shared: gold is split in whole coins among the members standing with the remainder to the opener, and each item is rolled for (Need, Greed, Pass; seeded) and given to its winner as a piece of gear instead of being sold into the market, so the run record, the party's purses and the gear in the world moved; the run still clears, and enters at the same beat, 792; the 30-beat age and the wild digest did not move) (was 3a1dac92fe4efa4b). Before that, 2026-12-17 (P3, the player's character starts at level 1, not 3 (creation.START_LEVEL): the scripted hero is weaker, so its run, its fights and its record moved; the run still clears, and enters at the same beat, 792; death is now power BELOW the threshold, so a level-1 hero is not doomed at birth; P2, a fighter left under half a hit point is down, did not move any digest) (was 7f2b6595eb3a5b4d). Before that, 2026-12-14 (speed and schedule: staggered CPU decisions and commitments, the weekly clock and the daily deaths move what the world does around the run: the god's pick of theme (it is the cockatrice roost now, not another), the people about; the run still clears, and enters at the same beat, 792) (was a2915b51faab157d). Before that, 2026-12-13 (dungeon themes, one for each monster line: the god picks among twelve themes, not two, so the dungeon the scripted run goes into is another theme's; it still clears and enters at beat 792; the 30-beat age and the wild digest did not move) (was cab16ded8c7358a4). Before that, 2026-12-13 (party XP split): a dungeon kill's experience is one pool divided evenly among those still standing, not paid in full to each, so the run record and the experience the survivors are paid moved; the run still clears, and enters at the same beat (792) (was 36711680a45bd527). Before that, 2026-12-12 (G9, the dungeon as an instance): the run takes world time (3 beats a room, 6 at least) and its result lands when the party comes out, so the run record, its beat and the world around it moved (was 32c64b604f6e3360). Before that, dungeon layout rules (3 fights at least, no safe room before the first fight, at most 2), a safe room not offered to a party that is fresh, and mutations on every boss (was 6d1801766da4b3d5)
DUNGEON_SEED = "demo"
DUNGEON_MAX_BEATS = 2000


def digest_of_dungeon_run() -> tuple[str, str, int]:
    """(digest, outcome, the beat the character entered at) of the scripted dungeon run on the demo seed."""
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent / "playtest"))
    import scripted_playtest
    from worldgod import session
    real_start = session.start

    def start(*args, **kwargs):   # the run loads its own content: it is held to a multiplier of 1.0 as the others are (see digest_of_age)
        out = real_start(*args, **kwargs)
        session.current()[1].config["xp"]["global_multiplier"] = 1.0
        return out
    session.start = start
    try:
        result = scripted_playtest.run_to_dungeon(DUNGEON_SEED, DUNGEON_MAX_BEATS)
    finally:
        session.start = real_start
    return result["digest"], result["outcome"], result["entered_at_beat"]


def test_long_run_scripted_dungeon_digest_matches():
    digest, outcome, entered = digest_of_dungeon_run()
    assert outcome == "cleared", f"the scripted run no longer clears its dungeon: {outcome} (entered at beat {entered})"
    assert digest == EXPECTED_DUNGEON


# The world's own wild creatures (wild.spawn_wild, resolve_wild and clash, which the 30-beat age above never reaches: they run on the daily slow tick): sixty days of
# them on the demo seed, hashed by the wild events, the creatures left and the record of each line. It moved once, for docs/WILD_FIGHTS.md section 0: the spawn
# table became the monster line stages (the great worm, which no line has a stage for, is retired; the feral slime is four slimes; each entry is named for its stage).
# History: 97f57e123be0605d before, 92973fee10268068 after (87 wild events, was 95); then 718c0aad65f30dd0 with the rank A far entries.
EXPECTED_WILD = "49c7db7fee60c912"  # 2026-12-24 G12 T8c (four new wild entries: baby dragon, dragon, elder dragon and ancient dragon, so what spawns, clashes and falls moved; with them taken out the digest is 6cd3632e9100b501 again; the LOD, age and dungeon digests did not move; docs/MONSTERS_G12.md section 18; CPython and PyPy agree) (was 6cd3632e9100b501). Before that, 2026-12-23 G12 T8b (ten new wild entries: monkey, armed ape, gorilla, kongling, slugger primate, great kong, the thunder, fire and ice kongs, and the monkey king, so what spawns, clashes and falls moved; with them taken out the digest is afe1e2c23f6012ba again; docs/MONSTERS_G12.md section 18; CPython and PyPy agree) (was afe1e2c23f6012ba). Before that, 2026-12-23 G12 T8a (five new wild entries: chick, grub, murder pigeon, dark eagle and death vulture, so what spawns, clashes and falls moved; with them taken out the digest is 7dadca4e8142b101 again; docs/MONSTERS_G12.md section 18; CPython and PyPy agree) (was 7dadca4e8142b101). Before that, 2026-12-23 N1 (the brood stages are labelled "Brood ...", and the wild entry that is the stalker brood's Lurker is called Brood Lurker: six wild events say "a brood lurker" where they said "a lurker"; with the label put back in those events the digest is 718c0aad65f30dd0, so the label text is the only change; CPython and PyPy agree) (was 718c0aad65f30dd0). Before that, 2026-12-13: the rank A stages (wyrm, dire cat, primal elemental) joined the far band of the spawn table, so the far zones draw from eight kinds, not three, and what spawns, clashes and falls there moved (was 92973fee10268068)
WILD_DAYS = 60


def digest_of_wild(seed: str = SEED, days: int = WILD_DAYS) -> str:
    from worldgod import wild
    content = load_content(CONTENT_DIR)
    content.config["xp"]["global_multiplier"] = 1.0   # (see digest_of_age)
    world = build_world(content, seed)
    h = hashlib.sha256()
    start = len(world.events)
    for day in range(1, days + 1):
        n = 240 * day
        world.cycle = n
        wild.spawn_wild(world, content, n)
        wild.resolve_wild(world, content, n)
        wild.clash(world, content, n)
    for e in world.events[start:]:
        if e.kind == "wild":
            h.update(f"{e.cycle}|{e.kind}|{e.text}".encode())
    state = {"wild": sorted((n.id, n.wild_kind, n.region, n.zone) for n in world.npcs.values() if "wild" in n.tags), "record": world.wild_record}
    h.update(json.dumps(state, sort_keys=True, default=str).encode())
    return h.hexdigest()[:16]


def test_long_run_wild_creatures_digest_matches():
    assert digest_of_wild() == EXPECTED_WILD
