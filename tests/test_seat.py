"""A seat waits for the player's choice and turns it into the fight's form."""
import threading
from types import SimpleNamespace

from worldgod.seat import Seat


def _run_choice(seat, raw):
    out = {}
    actor = SimpleNamespace(key="hero")
    target = SimpleNamespace(key="foe")
    combat = {"foe": target}
    worker = threading.Thread(target=lambda: out.update(result=seat.choose(actor, combat, [target])))
    worker.start()
    while seat.waiting_for is None:  # the worker has reached the seat
        pass
    seat.act(raw)
    worker.join(timeout=5)
    return out.get("result")


def test_a_blow_becomes_a_blow_on_the_chosen_target():
    assert _run_choice(Seat(), {"kind": "blow", "target": "foe"})[0] == "blow"


def test_retreat_and_brace_pass_through():
    assert _run_choice(Seat(), {"kind": "retreat"}) == ("retreat",)
    assert _run_choice(Seat(), {"kind": "brace"}) == ("brace",)


def test_clear_forgets_choices_sent_before_a_fight():
    seat = Seat()
    seat.act({"kind": "brace"})
    seat.clear()
    assert seat.actions.empty()
