from pathlib import Path

import pytest

from worldgod.balance import update_balance
from worldgod.content import build_world, load_content, validate_content
from worldgod.cycle import run_cycle
from worldgod.invariants import check_invariants
from worldgod.scenarios import blacksmith_commission

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture
def content():
    return load_content(CONTENT_DIR)


def fresh(content, seed="test"):
    return build_world(content, seed)


def run_scenario(content, seed="test", cycles=2):
    world = fresh(content, seed)
    scripted = blacksmith_commission()
    for _ in range(cycles):
        run_cycle(world, content, scripted.get(world.cycle + 1, []))
    return world


# --- content ---------------------------------------------------------------

def test_shipped_content_is_consistent(content):
    assert validate_content(content) == []


def test_validator_catches_a_broken_reference(content):
    content.world["npcs"]["brannoc"]["region"] = "nowhere"
    assert any("unknown region" in e for e in validate_content(content))


# --- the blacksmith scenario from the design -------------------------------

def test_robbed_smith_cannot_honour_commission(content):
    world = run_scenario(content)
    commission = world.commissions["com-pa-1"]
    assert commission.status == "robbed"


def test_theft_creates_an_echo_and_a_lead_for_the_victim(content):
    world = run_scenario(content)
    assert len(world.thefts) == 1
    theft = world.thefts[0]
    assert theft.thief == "pb" and theft.victim == "brannoc"
    assert theft.echo_id in world.echoes
    quest = next(q for q in world.quests if q["player_id"] == "pa")
    assert quest["kind"] == "find_thief"
    assert quest["echo_id"] == theft.echo_id


def test_public_crime_news_never_names_the_thief(content):
    world = run_scenario(content)
    public = [e for e in world.events if e.kind in {"crime", "echo", "commission", "invariant"}]
    assert any(e.kind == "crime" for e in public)
    for event in public:
        assert "Player B" not in event.text
    assert any("masked thief" in e.text for e in public if e.kind == "crime")


def test_player_who_returns_before_the_cycle_gets_the_reward(content):
    world = fresh(content)
    from worldgod.cycle import Intent
    run_cycle(world, content, [Intent(
        actor_id="pa", kind="deliver", target_id="brannoc", source="player", timestamp=0.2,
        payload={"items": {"ore": 1},
                 "commission": {"reward": "weapon", "requires": {"ore": 1, "supplies": 1}}},
    )])
    run_cycle(world, content, [Intent(actor_id="pa", kind="collect",
                                      commission_id="com-pa-1", source="player")])
    assert world.commissions["com-pa-1"].status == "fulfilled"
    assert world.players["pa"].inventory.get("weapon") == 1


def test_theft_only_lands_at_the_cycle_boundary(content):
    world = run_scenario(content, cycles=1)
    # After cycle 1 the theft has resolved, so supplies are gone from the smith.
    assert world.npcs["brannoc"].inventory.get("supplies", 0) == 0
    assert world.players["pb"].inventory.get("supplies", 0) == 1


# --- the world acts without players -----------------------------------------

def test_world_runs_with_no_players_acting(content):
    world = fresh(content, "quiet-age")
    for _ in range(30):
        run_cycle(world, content, [])
    kinds = {e.text.split(" ", 2)[1] for e in world.events if e.kind == "action"}
    assert world.events, "the world should produce events with nobody playing"
    assert check_invariants(world) == []
    texts = " ".join(e.text for e in world.events)
    assert any(e.kind == "action" for e in world.events) and texts


def test_npc_crime_never_targets_a_protected_npc(content):
    world = fresh(content, "no-crime")
    for _ in range(30):
        run_cycle(world, content, [])
    protected = [n.name for n in world.npcs.values() if n.protected]
    crimes = [e.text for e in world.events if e.kind == "crime"]  # V1 has no thieves in the world, so this may be empty
    for text in crimes:
        assert not any(f"robbed {name}" in text for name in protected), text
    # With no players acting, no player-made echoes should exist.
    assert not world.echoes


def test_same_seed_gives_the_same_age(content):
    a = run_scenario(content, seed="same", cycles=12)
    b = run_scenario(content, seed="same", cycles=12)
    assert [e.text for e in a.events] == [e.text for e in b.events]


# --- balance and invariants --------------------------------------------------

def test_counter_pressure_pushes_back_when_order_runs_away(content):
    world = fresh(content)
    world.pressure.score = 90
    messages, record = update_balance(world, content)
    assert world.pressure.score < 90
    assert any("rebels" in m for m in messages)
    assert record.counter == "rebellion"
    assert record.score_before == 90


def test_order_and_chaos_stay_on_the_scale(content):
    world = fresh(content)
    for _ in range(40):
        run_cycle(world, content, [])
        assert -100 <= world.pressure.score <= 100


def test_pushing_toward_order_raises_the_score(content):
    world = fresh(content)
    before = world.pressure.score
    world.pressure.shift(10)
    assert world.pressure.score == pytest.approx(before + 10)


def test_losing_all_services_breaks_the_invariant(content):
    world = fresh(content)
    for person in world.npcs.values():  # every service in Ashford must go for the region to lose them
        if person.region == "ashford":
            person.tags = [t for t in person.tags if t != "service"]
    problems = check_invariants(world)
    assert any("cannot reach a service" in p for p in problems)
