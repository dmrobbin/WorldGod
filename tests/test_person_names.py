"""Generated people have real, unique names from a seeded generator; authored people keep theirs."""
import random
from pathlib import Path

from worldgod import names, population, recruitment
from worldgod.content import build_world, load_content

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")
CFG = CONTENT.config["names"]


def test_a_name_is_a_given_name_and_a_family_name_or_byname_and_is_the_same_for_the_same_stream():
    rng = random.Random("a")
    made = [names.person_name(rng, CFG) for _ in range(300)]
    assert all(len(n.split(" ", 1)) == 2 and n.split(" ", 1)[0].isalpha() for n in made)
    again = random.Random("a")
    assert made == [names.person_name(again, CFG) for _ in range(300)]


def test_the_whole_name_is_never_one_that_is_taken():
    rng = random.Random(1)
    taken = set()
    for _ in range(3000):
        name = names.person_name(rng, CFG, taken)
        assert name.lower() not in taken
        taken.add(name.lower())


def test_names_are_easy_to_say_and_never_on_the_avoid_list():
    rng = random.Random(2)
    avoid = {a.lower() for a in CFG["avoid"]}
    for _ in range(2000):
        given, family = names.person_name(rng, CFG).split(" ", 1)
        assert names.easy_to_say(given) and given.lower() not in avoid and family.lower() not in avoid


def test_the_lists_make_far_more_names_than_a_world_needs():
    rng = random.Random(3)
    assert len({names.person_name(rng, CFG) for _ in range(20000)}) > 19000


def test_a_new_world_has_no_stand_in_names_and_no_two_people_share_one():
    world = build_world(CONTENT, "demo")
    everyone = [p.name for p in world.npcs.values()]
    assert not [n for n in everyone if names.PLACEHOLDER.match(n)] and "Villager" not in everyone
    assert len(everyone) == len(set(everyone))
    assert "Smith Brannoc" in everyone and "King Aldren" in everyone  # people the world file names keep their names
    assert build_world(CONTENT, "demo").npcs.keys() == world.npcs.keys()
    assert [p.name for p in build_world(CONTENT, "demo").npcs.values()] == everyone  # the same seed, the same names


def test_a_different_seed_names_the_same_townsperson_differently():
    first, second = build_world(CONTENT, "one"), build_world(CONTENT, "two")
    differing = [i for i in first.npcs if i in second.npcs and first.npcs[i].name != second.npcs[i].name]
    assert len(differing) > 100


def test_newcomers_are_named_uniquely_too():
    world = build_world(CONTENT, "demo")
    region = sorted(world.regions)[0]
    born = [population.new_commoner(world, CONTENT, region, 5, k, level=1) for k in range(40)]
    arrived = [recruitment.new_adventurer(world, CONTENT, 9, k) for k in range(20)]
    everyone = [p.name for p in world.npcs.values()]
    assert len(everyone) == len(set(everyone))
    assert all(p.name != "Villager" and " " in p.name for p in born + arrived)
