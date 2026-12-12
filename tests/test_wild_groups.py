"""Wild groups (wild.group_of, encounters.settle): a meeting or a hunt can be a group of one family instead of one creature. How many follows the area's danger
(the band) and the hunter's level, each creature is weaker than a lone one so the fight is about as hard as before, and each pays a share of the reward."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import creation, encounters, wild
from worldgod.content import build_world, load_content
from worldgod.wild import foes_of_rep, group_name, group_of, group_share, group_text, representative, reward_share

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
GEAR = [{"category": "martial_weapon", "material": "iron", "grade": "E"}, {"category": "light_armour", "material": "wool", "grade": "E"}]


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


@pytest.fixture
def world(content):
    return build_world(content, "demo")


def hero(world, content, level, pid="p1-hero"):
    person, _ = creation.make_into(world, content, {"name": "Tess", "classes": ["swordsman"], "level": level, "gear": GEAR}, pid, "capital", player_id="p1")
    return person


def draws(world, content, person, band, n=150, tag="g"):
    return [representative(world, content, person, band, random.Random(f"{tag}:{band}:{i}")) for i in range(n)]


def no_surprises(content):
    quiet = copy.deepcopy(content)
    quiet.config["wild"]["record"]["surprise_max"] = 0.0
    return quiet


# --- how many ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("band,level", [("near", 8), ("mid", 8), ("far", 14)])
def test_the_number_in_a_group_follows_the_band(world, content, band, level):
    quiet = no_surprises(content)
    person = hero(world, quiet, level)
    low, high = quiet.config["wild"]["hunt"]["group"]["adds"][band]
    sizes = {len(rep["adds"]) for rep in draws(world, quiet, person, band) if rep["band"] == band}
    assert min(sizes) >= low and max(sizes) <= high
    if high > low:
        assert len(sizes) > 1  # the range is used: a hunt does not always meet the same number


def test_a_newcomer_meets_at_most_a_small_group(world, content):
    quiet = no_surprises(content)
    person = hero(world, quiet, 3)
    cap = quiet.config["wild"]["hunt"]["group"]["newbie_max_adds"]
    assert max(len(rep["adds"]) for rep in draws(world, quiet, person, "near")) <= cap


def test_a_far_road_holds_bigger_groups_than_the_roadside(world, content):
    quiet = no_surprises(content)
    person = hero(world, quiet, 14)
    near = [len(r["adds"]) for r in draws(world, quiet, person, "near")]
    far = [len(r["adds"]) for r in draws(world, quiet, person, "far")]
    assert sum(far) / len(far) > sum(near) / len(near)


def test_an_elder_always_stands_alone(world, content):
    loud = copy.deepcopy(content)
    loud.config["wild"]["record"].update(surprise_at=-1.0, surprise_max=1.0, newbie_share=1.0)
    person = hero(world, loud, 12)
    seen = 0
    for i in range(60):
        rep = representative(world, loud, person, "far", random.Random(f"elder:{i}"))
        if rep["surprise"]:
            seen += 1
            assert rep["adds"] == []
    assert seen > 10


def test_the_group_is_all_of_one_family_and_ready_kinds(world, content):
    quiet = no_surprises(content)
    person = hero(world, quiet, 12)
    mixed = False
    for rep in draws(world, quiet, person, "mid", 200):
        family = content.wild[rep["kind"]]["family"]
        for add in rep["adds"]:
            assert content.wild[add["kind"]]["family"] == family
            assert wild.min_level(content, add["kind"]) <= 12
            mixed |= add["kind"] != rep["kind"]
    assert mixed  # a family with two kinds the hunter is ready for does sometimes mix them (cats)


def test_a_group_is_the_same_every_time_the_same_draw_is_made(world, content):
    person = hero(world, content, 10)
    a = representative(world, content, person, "mid", random.Random("same"))
    b = representative(world, content, person, "mid", random.Random("same"))
    assert a == b


# --- the fighters -----------------------------------------------------------------------------------------------------

def sample_group(content, kind="adder", adds=2, level=6):
    spec = content.wild[kind]
    rep = {"kind": kind, "name": spec["label"], "label": spec["label"], "rating": spec["rating"], "level": level, "scale": 1.0, "surprise": False, "band": "mid", "warning": ""}
    rep["adds"] = [{"kind": kind, "name": spec["label"], "label": spec["label"], "rating": spec["rating"], "level": level, "scale": 1.0, "surprise": False} for _ in range(adds)]
    return rep


def test_a_lone_creature_is_exactly_what_it_was(content):
    rep = sample_group(content, adds=0)
    (foe,) = foes_of_rep(content, rep, "f")
    lone = wild.foe_of(content, rep, "f")
    assert (foe.name, foe.hp, foe.attack, foe.might) == (lone.name, lone.hp, lone.attack, lone.might)
    assert group_text(rep) == "a adder" and group_name(rep) == "adder"  # the words it always used
    assert reward_share(content, rep) == 1.0


def test_every_creature_in_a_group_is_weaker_and_named_apart(content):
    rep = sample_group(content, adds=2)
    foes = foes_of_rep(content, rep, "f")
    lone = wild.foe_of(content, sample_group(content, adds=0), "f")
    assert [f.name for f in foes] == ["Adder A", "Adder B", "Adder C"]
    assert [f.key for f in foes] == ["f", "f-2", "f-3"]
    share = group_share(content, rep)
    assert share == content.config["wild"]["hunt"]["group"]["foe_scale"]["3"]
    for f in foes:
        assert f.hp == pytest.approx(lone.hp * share["hp"]) and f.attack == pytest.approx(lone.attack * share["attack"])
        assert f.might == pytest.approx(lone.might * share["attack"])  # its abilities are weaker too
        assert f.hp < lone.hp and f.attack < lone.attack
    assert group_text(rep) == "a group of 3: Adder A, Adder B and Adder C" and group_name(rep) == "group"


def test_a_mixed_group_names_each_kind(content):
    rep = sample_group(content, kind="stalking_cat", adds=1)
    rep["adds"][0].update(kind="sabre_cat", name="Sabre cat", label="Sabre cat", rating="C")
    assert group_text(rep) == "a group of 2: Stalking Cat and Sabre Cat"
    assert [f.name for f in foes_of_rep(content, rep, "f")] == ["Stalking Cat", "Sabre Cat"]


def test_the_group_is_about_as_hard_as_a_lone_creature_was(content):
    """Total hit points times total attack, the group's weight in a fight, stays a small multiple of a lone creature's (the hunts are measured in the 100-fight trials)."""
    lone = wild.foe_of(content, sample_group(content, adds=0), "f")
    for adds in (1, 2, 3):
        foes = foes_of_rep(content, sample_group(content, adds=adds), "f")
        weight = sum(f.hp for f in foes) * sum(f.attack for f in foes) / (lone.hp * lone.attack)
        assert 0.8 < weight < 2.5, (adds, weight)


def test_experience_and_drops_scale_with_the_group(content):
    for adds in (1, 2, 3):
        rep = sample_group(content, adds=adds)
        total = reward_share(content, rep) * (1 + adds)
        assert 0.9 <= total <= 1.4, (adds, total)  # a group pays a little more than one creature did, not several times as much


# --- the fight ------------------------------------------------------------------------------------------------------------

def test_beating_a_group_pays_every_member_and_says_so(world, content):
    person = hero(world, content, 20)
    world.pending_xp.clear()
    rep = sample_group(content, kind="wandering_spirit", adds=2, level=1)
    rep["name"] = rep["label"] = "Wandering spirit"
    for add in rep["adds"]:
        add.update(name="Wandering spirit", label="Wandering spirit")
    person.inventory.pop("bone", None)
    winner = encounters.settle(world, content, person, rep, random.Random("pays"), "{name} finds {foe}.")
    assert winner == "party"
    share = reward_share(content, rep)
    paid = [xp for who, xp, _, _ in world.pending_xp if who == person.id]
    assert len(paid) == 1 and paid[0] == pytest.approx(sum(wild.kill_xp(content, person, m) for m in [rep, *rep["adds"]]) * share)
    assert person.inventory["bone"] == pytest.approx(3 * share)  # one bone each, a share each
    said = [e.text for e in world.events if e.kind == "encounter"]
    assert any("a group of 3: Wandering Spirit A, Wandering Spirit B and Wandering Spirit C" in t for t in said)
    assert any("brings down the group" in t for t in said)


def test_the_opening_names_the_group_and_the_fight_has_every_foe(world, content):
    person = hero(world, content, 20)
    rep = sample_group(content, kind="wandering_spirit", adds=2, level=1)
    rep["name"] = rep["label"] = "Wandering spirit"
    for add in rep["adds"]:
        add.update(name="Wandering spirit", label="Wandering spirit")
    live: dict = {}
    from worldgod import combat
    original = combat.fight
    seen = {}

    def spy(content_, rng, party, foes, **kw):
        seen["foes"] = [f.name for f in foes]
        seen["scene"] = list(kw["live"]["scene"])
        return original(content_, rng, party, foes, **kw)
    combat.fight = spy
    try:
        encounters.settle(world, content, person, rep, random.Random("opening"), "{name} meets {foe} on the road.")
    finally:
        combat.fight = original
    assert seen["foes"] == ["Wandering Spirit A", "Wandering Spirit B", "Wandering Spirit C"]
    assert "meets a group of 3" in seen["scene"][0]


def test_a_lone_creature_is_met_with_the_words_it_always_had(world, content):
    person = hero(world, content, 20)
    rep = sample_group(content, kind="wandering_spirit", adds=0, level=1)
    rep["name"] = rep["label"] = "Wandering spirit"
    encounters.settle(world, content, person, rep, random.Random("lone"), "{name} finds {foe}.")
    said = [e.text for e in world.events if e.kind == "encounter"]
    assert any(t == "Tess finds a wandering spirit." for t in said) and any("brings down the wandering spirit" in t for t in said)


def test_the_bestiary_learns_each_kind_in_the_group_once(world, content):
    person = hero(world, content, 20)
    person.bestiary = {}
    rep = sample_group(content, kind="stalking_cat", adds=2, level=1)
    rep["adds"][0].update(kind="sabre_cat", name="Sabre cat", label="Sabre cat", rating="C")
    rep["adds"][1].update(kind="sabre_cat", name="Sabre cat", label="Sabre cat", rating="C")
    # make the creatures harmless so the fight is won: this tests the record, not the balance
    weak = copy.deepcopy(content)
    for kind in ("stalking_cat", "sabre_cat"):
        weak.wild[kind]["stats"] = {s: 1 for s in weak.wild[kind]["stats"]}
    encounters.settle(world, weak, person, rep, random.Random("bestiary"), "{name} finds {foe}.")
    assert sorted(person.bestiary) == ["Sabre cat", "Stalking cat"]
    assert person.bestiary["Sabre cat"]["fought"] == 1  # once for the kind, though two stood there
