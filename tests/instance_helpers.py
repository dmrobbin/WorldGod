"""Shared by the tests that send a party into a dungeon: the run is played out when the party's time in the dungeon is up (instance.py), so a test that
wants the run's record goes in, lets the time pass, and takes the record the party comes out with."""
from worldgod import instance
from worldgod.dungeon_choices import enter_dungeon


def come_out(world, content, entered: dict) -> dict:
    """`entered` is what enter_dungeon returned (outcome "away"): jump to the beat the party's time is up and play the run out. Returns the run's record
    (the one world.expeditions keeps). A refusal is returned as it is."""
    if entered.get("outcome") != "away":
        return entered
    world.cycle = max(world.cycle, entered["return_at"])
    done = instance.come_back(world, content, world.cycle)
    return next(r for r in done if r.get("party") == entered["party"])


def enter_and_come_out(world, content, person, dungeon_id, companion_ids, choices, n) -> dict:
    """enter_dungeon, then the run's time goes by and it is played out: the record of the run, or the refusal."""
    return come_out(world, content, enter_dungeon(world, content, person, dungeon_id, companion_ids, choices, n))
