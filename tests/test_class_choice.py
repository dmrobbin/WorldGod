"""A player's class changes only by their own choice: the guild's training after a dungeon run and the crown's picks pass them by."""
from pathlib import Path

import pytest

from worldgod import adventuring, creation, locations, session

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLAYER = "p1"


@pytest.fixture
def veteran():
    session.start(CONTENT_DIR, "class-choice", "none")
    session._state["characters"].clear()
    world, content = session.current()
    cls = next(c["id"] for c in creation.options(content)["classes"]
               if content.classes[c["id"]].get("caste") == "combat" and c["id"] not in content.config["guild"]["training"])
    session.create_character(PLAYER, {"name": "Tess", "classes": [cls]})
    hero = world.npcs[session._state["characters"][PLAYER]]
    locations.settle(world, content)
    hero.level, hero.wealth = 30, 500.0  # enough level and coin for any class the guild trains into
    guild = next(g for g in world.guilds.values() if g.region == hero.region)
    yield world, content, hero, guild, cls
    session._state["characters"].clear()


def test_the_guild_does_not_train_a_players_character_after_a_run(veteran):
    world, content, hero, guild, cls = veteran
    assert adventuring.train(world, content, guild, [hero], world.cycle) == []
    assert hero.cls == cls and not [e for e in world.events if "trains as" in e.text]


def test_the_same_survivor_in_the_cpus_hands_does_train_so_the_check_is_live(veteran):
    world, content, hero, guild, cls = veteran
    hero.controlled_by = ""  # (a CPU adventurer with the same level and coin)
    trained = adventuring.train(world, content, guild, [hero], world.cycle)
    assert trained == [hero] and hero.cls in content.config["guild"]["training"]


def _realm_with_a_king(world, content, hero):
    king = next(p for p in sorted(world.npcs.values(), key=lambda n: n.id) if p.cls == "king")
    for heir in [p for p in world.npcs.values() if p.faction == king.faction and p.cls in ("prince", "princess")]:
        heir.cls = "courtier"  # no heir living: the king has to name one
    hero.faction, hero.cls, hero.level = king.faction, "courtier", 40  # the strongest noble of the realm
    return king


def test_a_king_never_names_a_players_character_heir_unasked(veteran):
    from worldgod import succession
    world, content, hero, guild, cls = veteran
    _realm_with_a_king(world, content, hero)
    succession.ensure_heirs(world, content, world.cycle)
    assert hero.cls == "courtier"


def test_the_same_noble_in_the_cpus_hands_is_named_heir_so_the_check_is_live(veteran):
    from worldgod import succession
    world, content, hero, guild, cls = veteran
    _realm_with_a_king(world, content, hero)
    hero.controlled_by = ""
    succession.ensure_heirs(world, content, world.cycle)
    assert hero.cls in ("prince", "princess")


def test_the_proclaim_heir_action_leaves_a_players_character_as_they_are(veteran):
    import random
    from worldgod.rules import apply_effects
    world, content, hero, guild, cls = veteran
    king = _realm_with_a_king(world, content, hero)
    apply_effects(content.actions["proclaim_heir"], king, hero.id, world, random.Random(1))
    assert hero.cls == "courtier"
    hero.controlled_by = ""
    apply_effects(content.actions["proclaim_heir"], king, hero.id, world, random.Random(1))
    assert hero.cls in ("prince", "princess")
