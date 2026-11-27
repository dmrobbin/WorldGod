from worldgod.clock import cycle_for_day, hours_until_next_cycle, in_game_day


def test_two_hour_days():
    assert in_game_day(0.0, 2.0) == 0
    assert in_game_day(3.9, 2.0) == 1
    assert in_game_day(4.0, 2.0) == 2


def test_cycle_is_a_group_of_days():
    assert cycle_for_day(0, 1) == 0
    assert cycle_for_day(3, 2) == 1


def test_countdown_to_next_cycle():
    # cycle = 2 real hours here, so 3 hours in leaves 1 hour to go
    assert hours_until_next_cycle(3.0, 2.0, 1) == 1.0
