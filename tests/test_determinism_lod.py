"""G10, step T15: a world run with the level of detail on (far people, lumps) gives the same events and the same state on CPython and on PyPy.

Named long_run so tests/conftest.py skips it unless RUN_SLOW=1 is set:  RUN_SLOW=1 python -m pytest -q tests/test_determinism_lod.py
The demo seed for one in-game day (240 beats) with the level of detail centred on lowmere and nothing near but that region, so most of the
world is far and lumps are in play. One pin serves both interpreters.
"""
import copy
import hashlib
import json
from pathlib import Path

from worldgod.content import build_world, load_content
from worldgod.cycle import run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
EXPECTED = "ce368c7c01d9948c"  # 2026-12-26 G14 T1 review (renamed labels in event text: spells back to their own names, passives renamed; the state hash c286be1cf5f6149f is identical to before) (was fee48ebd5623c0a5); 2026-12-26 G14 T1 and G13 (T1: renamed labels in event text, b6bd541abbc7c210 with that alone; G13: a person who took a class without change_class (the militia draft sets the class directly) now keeps their old line's passives in the book greyed out, and each one switched off is a line "X lets go of Stubborn", ten of them in the day; npc power, xp, wealth and class are unchanged) (was 904d5f8eb739744b); 2026-12-25 E1a (new names and traits on armour and accessories, and a family recipe draws from a longer list of types, so different pieces are made and worn: the day's total power 15828.08 to 15853.09, one piece more made (164 to 165)) (was f4c3fb8e5a31ff85); 2026-12-23 G12 T8b (the Monkey, the two ape lines and the Kongs are new wild kinds: the wild table has ten more entries, so the spawn draws and what the world's wild creatures meet moved; the age digest did not; with the ten wild entries taken out the digest is d2eaca3569a0d910 again; docs/MONSTERS_G12.md section 18; CPython and PyPy agree) (was d2eaca3569a0d910). Before that, 2026-12-23 G12 T8a (the Chick, the Grub and the bird line are new wild kinds: the wild table has five more entries, so the spawn draws and what the world's wild creatures meet moved; the label and the age digest did not; with the five wild entries taken out the digest is e47470070481e89c again; docs/MONSTERS_G12.md section 18; CPython and PyPy agree) (was e47470070481e89c). Before that, 2026-12-21 G12 T6 (every monster stage has new skills: the brood and the wild roam and fight with signature actives (fear, slow, root, blind, silence, mark, taunt, guard, summon, breath), so the fights the age holds, who is hurt, and what the brood and its levels do, moved; docs/MONSTERS_G12.md section 14; CPython and PyPy agree) (was 3c017ba6e996604c). Before that, 2026-12-21 T5e (the realm's coin stays in circulation: a lever's cost, a levy, a muster, upkeep, enchanting and a recruit's pay, is paid to the settlement, the crafter or the recruit instead of burned, so purses and what people can afford moved; docs/MONSTERS_G12.md section 13; CPython and PyPy agree) (was e0c6e4b538ab667e). Before that, 2026-12-21 T5c (the Crown's militia draft driven by need: only officers draft, where the garrison is under its target, which threat raises; docs/MONSTERS_G12.md section 11; CPython and PyPy agree) (was a175b997fd04f3cc). Before that, 2026-12-21 CPU class choice (docs/MONSTERS_G12.md section 10: a computer-played person settles in a class, thinks of another only now and then, keeps coin in hand and picks by weight from a stream of their own; train_with appeals less; CPython and PyPy agree) (was 27b0c5068088f02c). Before that, 2026-12-20 G12 T5 (stage levels on the ladder, monster stat scales and trimmed stage growth: the brood grows and evolves on other numbers, and its fights are other fights; CPython 3.13 and PyPy agree) (was d82ed48fa5ac803a). Before that, 2026-12-20 G11 T16 to T18 (the smithy trade: each blacksmith, tailor and artificer adds `shop.start_material` to the stock of the region they live in when the world is made, so a region with no iron or no wool (the capital, Lowmere) can make things at once, and what the makers make, forge and leave on the ground moves; a piece is also listed at a counter or the market by a draw of its own that touches no shared stream; CPython and PyPy agree) (was 10a0d249b65f1cbb). Before that, 2026-12-19 G11 T8 to T10 (the gear types: 64 new kinds of gear, a recipe for a family makes one of its types, the class lines carry weapons, armour and shields in place of the old proficiency lists, every class starts in the kit of its first weapon, and CPU adventurers carry their class's own kit, so what people make, carry and wear, and how they fight, moved; same engine, other gear; CPython and PyPy agree) (was 69d858bc68678d27). Before that, 2026-12-19 G11 (frost is ice: every id and word of the element was renamed, so the ids sort in another order and the age's text lines carry the new labels; same rules; CPython and PyPy agree) (was 117cac3f89f36b0f). Before that, 2026-12-19 later (a guild desk in every settlement, a flat 100 coin for a noble basic class, and the realm's pooled stock summed with math.fsum so CPython and PyPy agree where a limit sits exactly on it; CPU class changes and where they happen differ) (was 5bd6e87a69963575). Before that, 2026-12-19 (a class is taken up at the guild desk, no trainer: a CPU's train_with is offered every class it qualifies for and can pay for, the fee lands at the guild or the treasury, and the retired masters gate nothing; CPU class changes now differ, so the world around moves) (was 492441052813e859). Before that, 2026-12-18 (G10 T15): first pin, the same on CPython 3.13 and PyPy 3.12. (Before the pin was taken a far person whose action moved their region was left standing in the old one: dee26ccda9440420.)


def digest_of_lod_day() -> str:
    c = copy.deepcopy(load_content(CONTENT_DIR))
    c.config["xp"]["global_multiplier"] = 1.0   # the pin is of the rules; the shipped multiplier is for tuning the feel of the game (see test_determinism_pypy.digest_of_age)
    c.config["lod"] = {**c.config["lod"], "focus": "regions", "focus_regions": ["lowmere"], "near_steps": 0}
    world = build_world(c, "demo")
    h = hashlib.sha256()
    for _ in range(240):
        for event in run_cycle(world, c, []):
            h.update(f"{event.cycle}|{event.kind}|{event.text}".encode())
    state = {"npcs": sorted((n.id, round(n.power, 6), n.faction or "", n.region, round(n.xp, 4), round(n.wealth, 4)) for n in world.npcs.values()),
             "factions": sorted((f.id, round(f.treasury, 6)) for f in world.factions.values()), "lod": world.lod}
    h.update(json.dumps(state, sort_keys=True).encode())
    return h.hexdigest()[:16]


def test_long_run_lod_day_digest_matches_on_both_interpreters():
    assert digest_of_lod_day() == EXPECTED
