"""A controlled character enters a dungeon (docs/PLAYABLE_PLAN.md, T15): the party and the run's choices come with the intent,
the run never stops to ask, and a fight in the run waits on the player's turns."""
import random
from pathlib import Path

import pytest

from worldgod import dungeon_ops, expedition
from worldgod.combat import Combatant
from worldgod.content import build_world, load_content
from worldgod.cycle import Intent, run_cycle
from instance_helpers import enter_and_come_out as enter_dungeon
from worldgod.expedition import rest_in_safe_room

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


class ScriptedSeat:
    def __init__(self):
        self.asked = []
        self.questions = []

    def choose(self, actor, combat, enemies):
        self.asked.append(actor.key)
        return ("blow", enemies[0])

    def ask(self, prompt):
        """A room's question, answered with its first option, which is what the run chooses by default."""
        self.questions.append(prompt["question"])
        return {"kind": "room", "choice": prompt["options"][0]}


def ready_party(content, seed):
    """A world with one open dungeon near two adventurers of its rank, both rested and controlled by one player."""
    from worldgod.character import initialise
    from worldgod.model import NPC
    world = build_world(content, seed)
    content.config["dungeons"]["build_interval"] = 10 ** 6  # the god makes no dungeons of its own here
    dungeon = dungeon_ops.create(world, content, "dungeon_god", "undead", 30, "dungeon-choices", created=0)
    region = next(n for n in world.npcs.values() if n.cls == "villager").region
    dungeon.known = [region]  # the rumour has reached their region
    members = []
    for k in range(2):  # a party is adventurers of the combat caste, as in the chest tests
        person = NPC(id=f"hero-{k}", name=f"Hero {k + 1}", faction="crown", region=region, archetype="guard",
                     protected=False, cls="fighter", controlled_by="player-1" if k == 0 else "")
        initialise(person, content.classes["fighter"], world, content, 20)
        person.rank = dungeon.rank
        world.npcs[person.id] = person
        members.append(person)
    return world, dungeon, members[0], members[1]


def test_an_unknown_dungeon_is_refused_with_a_reason(content):
    world, dungeon, person, _ = ready_party(content, "unknown")
    record = enter_dungeon(world, content, person, "no-such-dungeon", [], {}, 1)
    assert "no dungeon" in record["reason"]


def test_a_party_below_the_minimum_goes_in_with_a_warning(content):
    from worldgod.dungeon_choices import enter_dungeon as send_in
    world, dungeon, person, _ = ready_party(content, "alone")
    away = send_in(world, content, person, dungeon.id, [], {}, 1)
    assert "reason" not in away
    assert away["warnings"] == ["DANGER!// Entering the dungeon alone."]


def test_entering_with_a_companion_runs_the_dungeon(content):
    world, dungeon, person, companion = ready_party(content, "enter")
    record = enter_dungeon(world, content, person, dungeon.id, [companion.id], {}, 1)
    assert "reason" not in record
    assert record["dungeon"] == dungeon.id and record["entered_by"] == person.id
    assert record["outcome"]


def test_a_skipped_chest_is_left_in_its_room(content):
    world, dungeon, person, companion = ready_party(content, "chests")
    dungeon.rooms[0].chests = [{"kind": "gold", "value": 5.0, "epic": False}]
    enter_dungeon(world, content, person, dungeon.id, [companion.id], {"chests": "skip"}, 1)
    assert dungeon.rooms[0].chests  # not opened, so it stays


def test_a_party_can_keep_its_camp_kit_in_a_safe_room(content):
    world, dungeon, person, companion = ready_party(content, "camp")
    person.inventory[content.config["combat"]["camp_item"]] = 1.0
    fighter = Combatant(key=person.id, name=person.name, side="party", hp=5.0, max_hp=20.0, attack=1, armour=0,
                        speed=1)
    used = rest_in_safe_room(world, content.config["combat"], [fighter], {person.id: person}, use_kit=False)
    assert used is False
    assert person.inventory[content.config["combat"]["camp_item"]] == pytest.approx(1.0)  # the kit stays in the pack


def test_an_enter_intent_runs_through_the_cycle(content):
    world, dungeon, person, companion = ready_party(content, "intent")
    intent = Intent(actor_id=person.id, kind="enter", source="player", player_id="player-1", timestamp=0.4,
                    payload={"dungeon": dungeon.id, "companions": [companion.id], "choices": {"camp": "skip"}})
    run_cycle(world, content, [intent])
    assert any(e.kind == "dungeon" and e.actor == person.id for e in world.events)


def test_a_fight_in_the_run_waits_on_the_controlled_persons_seat(content):
    world, dungeon, person, companion = ready_party(content, "seat")
    seat = ScriptedSeat()
    world.settings["seats"] = {"player-1": seat}
    enter_dungeon(world, content, person, dungeon.id, [companion.id], {}, 1)
    assert set(seat.asked) <= {person.id}  # only the controlled person's turns wait on the seat


def test_a_dungeon_above_the_party_rank_is_entered_with_a_warning(content):
    world, dungeon, person, companion = ready_party(content, "rank-warning")
    for member in (person, companion):
        member.rank = "F"
    from worldgod import ranks
    top = ranks.letters(content)[-1]
    dungeon.rank = top  # the highest rank: the F party is under it, and only a warning
    from worldgod.dungeon_choices import enter_dungeon as send_in
    from instance_helpers import come_out
    away = send_in(world, content, person, dungeon.id, [companion.id], {}, 1)
    assert "reason" not in away
    assert away["warnings"] == [f"DANGER!// This dungeon is rank {top} and you are rank F. Enter at your own risk"]
    come_out(world, content, away)
    assert not [e for e in world.events if e.kind == "failed" and e.actor == person.id]


def test_a_companion_of_a_caste_that_does_not_go_in_is_refused_not_a_crash(content, monkeypatch):
    monkeypatch.setitem(content.config["companions"], "castes", ["combat"])   # the list of castes that may go into dungeons (T46)
    world, dungeon, person, _ = ready_party(content, "not-combat")
    villager = next(n for n in world.npcs.values() if n.cls == "villager" and n.region == person.region)
    villager.rank = dungeon.rank
    record = enter_dungeon(world, content, person, dungeon.id, [villager.id], {}, 1)  # must not raise
    assert "reason" in record and record["reason"]


def test_a_labourer_companion_is_accepted_under_the_shipped_castes(content):
    assert "laborer" in content.config["companions"]["castes"]
    world, dungeon, person, _ = ready_party(content, "labourer-in")
    villager = next(n for n in world.npcs.values() if n.cls == "villager" and n.region == person.region)
    villager.rank = dungeon.rank
    record = enter_dungeon(world, content, person, dungeon.id, [villager.id], {}, 1)
    assert "reason" not in record


def test_a_controlled_survivor_goes_through_the_guilds_training(content, monkeypatch):
    from worldgod import adventuring
    world, dungeon, person, companion = ready_party(content, "training")
    guild = next(iter(world.guilds.values()))
    guild.region = person.region  # the guild in the party's region trains them
    calls = []

    def recording_train(w, c, g, members, n):
        calls.append((g.id, [m.id for m in members]))
        return []

    monkeypatch.setattr(adventuring, "train", recording_train)
    record = enter_dungeon(world, content, person, dungeon.id, [companion.id], {}, 1)
    assert "reason" not in record
    assert calls, "the guild's training should run after a run with survivors"
    guild_id, trained_ids = calls[-1]
    assert guild_id == guild.id
    assert person.id in trained_ids or person.power <= 0  # a survivor is offered training; the fallen are not


def test_a_scroll_cast_in_a_run_is_used_up_when_the_run_ends(content):
    world, dungeon, person, companion = ready_party(content, "scroll-run")
    person.inventory["scroll_spark_dart"] = 2

    class ScrollSeat(ScriptedSeat):
        def __init__(self):
            super().__init__()
            self.cast = 0

        def choose(self, actor, combat, enemies):
            if actor.key == person.id and actor.scrolls.get("spark_dart") and self.cast < 1:
                self.cast += 1
                return ("scroll", "spark_dart", enemies[0])
            return super().choose(actor, combat, enemies)

    seat = ScrollSeat()
    world.settings["seats"] = {"player-1": seat}
    enter_dungeon(world, content, person, dungeon.id, [companion.id], {}, 1)
    assert seat.cast == 1
    assert person.inventory.get("scroll_spark_dart") == 1  # one cast, one used up; the other is still carried
    assert "spark_dart" not in person.known_spells
