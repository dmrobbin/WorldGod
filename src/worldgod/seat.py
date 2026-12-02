"""A seat: where a player's turn in a fight waits for the player's choice.

The fight runs on a worker thread. On a turn that belongs to a seated player, the fight calls the seat, which blocks
until the page sends a choice. The combat tester and the player page both use this, so there's one way to wait for
a player's turn.
"""
from __future__ import annotations

import queue


class Seat:
    def __init__(self) -> None:
        self.actions: queue.Queue = queue.Queue()
        self.waiting_for: str | None = None  # the combatant key whose turn the seat is waiting on, if any

    def clear(self) -> None:
        """Forget any choices sent before the next fight began."""
        while not self.actions.empty():
            self.actions.get_nowait()
        self.waiting_for = None

    def act(self, action: dict) -> None:
        """The page sends a choice: {"kind": "ability", "ability": id, "target": key}, {"kind": "blow", "target": key},
        {"kind": "brace"} or {"kind": "retreat"}."""
        self.actions.put(action)

    def choose(self, actor, combat: dict, enemies):
        """Called by the fight on the seated player's turn. Waits for the choice and returns it in the fight's form."""
        self.waiting_for = actor.key
        raw = self.actions.get()
        self.waiting_for = None
        if raw.get("kind") == "ability":
            return ("ability", raw.get("ability"), combat.get(raw.get("target"), actor))
        if raw.get("kind") == "blow":
            return ("blow", combat.get(raw.get("target"), next(iter(enemies))))
        return (raw.get("kind", "brace"),)
