"""G10, step T11: each person's draws come from a stream of their own (docs/CPUS_G10.md, D8), seeded from integers: the world's seed, the beat and who
acts. What one person rolls does not depend on who else acted that beat, or in what order, so the same seed gives the same story whichever of the
others are skipped (the level of detail, T12 on, skips some)."""
import random
from pathlib import Path

import pytest

from worldgod.content import build_world, load_content
from worldgod.cycle import _Stream, _key, _npc_intents, run_cycle

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def _intents_over_a_window(world, content):
    """Every CPU person's choice on their own beat across one 12-beat window, with no action applied: {(beat, actor): (action, target, timestamp)}."""
    out = {}
    for beat in range(1, content.config["time"]["clocks"]["action_every"] + 1):
        world.cycle = beat
        for intent in _npc_intents(world, content):
            out[beat, intent.actor_id] = (intent.action_id, intent.target_id, intent.timestamp)
    return out


def test_the_same_seed_tells_the_same_story_twice(content):
    first, second = build_world(content, "streams"), build_world(content, "streams")
    for _ in range(40):
        a, b = run_cycle(first, content, []), run_cycle(second, content, [])
        assert [(e.kind, e.text) for e in a] == [(e.kind, e.text) for e in b]


def test_a_key_is_a_pure_function_of_seed_beat_and_person(content):
    world = build_world(content, "streams")
    assert _key(world, 5, "someone") == _key(world, 5, "someone")
    assert len({_key(world, 5, "a"), _key(world, 5, "b"), _key(world, 6, "a")}) == 3
    other = build_world(content, "another-seed")
    assert _key(other, 5, "a") != _key(world, 5, "a")


def test_a_stream_is_built_only_when_something_draws_from_it(content):
    world = build_world(content, "streams")
    stream = _Stream(world, 3, "someone:craft")
    assert stream._rng is None
    drawn = [stream.random(), stream.uniform(0, 1)]
    assert stream._rng is not None
    expected = random.Random(_key(world, 3, "someone:craft"))
    assert drawn == [expected.random(), expected.uniform(0, 1)]


def test_a_persons_choice_does_not_depend_on_who_else_is_there(content):
    """Take one villager out of one region: everyone in the other regions chooses, and is ordered, exactly as before."""
    whole, missing = build_world(content, "streams-skip"), build_world(content, "streams-skip")
    gone = next(n for n in sorted(missing.npcs.values(), key=lambda n: n.id) if n.faction is None and n.cls == "villager" and not n.controlled_by)
    region = gone.region
    del missing.npcs[gone.id]
    a, b = _intents_over_a_window(whole, content), _intents_over_a_window(missing, content)
    elsewhere = lambda world, table: {k: v for k, v in table.items() if world.npcs[k[1]].region != region}
    assert elsewhere(whole, a) == elsewhere(missing, b) and elsewhere(whole, a), "the other regions chose, and chose the same"
