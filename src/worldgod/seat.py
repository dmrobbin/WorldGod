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
        self.view: dict | None = None  # what the page shows while the seat waits: the actor and its targets
        self.order: list[dict] = []  # the fighters still standing, in the order the fight runs them (for the timeline)
        self.options: dict = {}  # the choices allowed on this turn: retreat, potion and the potion's targets
        self.abilities: list[dict] = []  # the actor's own abilities this turn: id, label, mp, usable, targets
        self.round: int = 0  # the round the fight is in, for the page's timeline (0 outside a fight)
        self.log: list | None = None  # the running fight's log (a live list), so an answer can say what its turn did

    def clear(self) -> None:
        """Forget any choices sent before the next fight began."""
        while not self.actions.empty():
            self.actions.get_nowait()
        self.waiting_for = None
        self.view = None

    def act(self, action: dict) -> None:
        """The page sends a choice: {"kind": "ability", "ability": id, "target": key}, {"kind": "blow", "target": key},
        {"kind": "potion", "target": key}, {"kind": "brace"},
        {"kind": "retreat"}, or, for a room's question, {"kind": "room", "choice": option}."""
        self.actions.put(action)

    def ask(self, prompt: dict) -> dict:
        """A question the run asks at a room: fight or retreat, open or skip the chests, use or skip the camp kit. The page
        answers with {"kind": "room", "choice": ...}, and the run waits until it does, as a fight waits for a turn."""
        self.waiting_for = prompt.get("id", "room")
        self.view = {"kind": "room", "prompt": dict(prompt)}
        raw = self.actions.get()
        self.waiting_for = None
        self.view = None
        return raw

    def choose(self, actor, combat: dict, enemies):
        """Called by the fight on the seated player's turn. Waits for the choice and returns it in the fight's form."""
        self.waiting_for = actor.key
        self.view = {
            "kind": "turn",
            "actor": actor.key,
            "round": self.round,
            "actor_name": getattr(actor, "name", actor.key),
            "targets": [{"key": e.key, "name": getattr(e, "name", e.key)} for e in enemies],
            "order": list(self.order),
            "options": dict(self.options),
            "abilities": [dict(a) for a in self.abilities],
            "fighters": [{"key": c.key, "name": getattr(c, "name", c.key), "side": getattr(c, "side", ""),
                          "hp": round(float(getattr(c, "hp", 0.0)), 1),
                          "max_hp": round(float(getattr(c, "max_hp", 0.0) or 0.0), 1),
                          "potions": int(getattr(c, "potions", 0))}
                         for c in combat.values()],
        }
        raw = self.actions.get()
        self.waiting_for = None
        self.view = None
        if raw.get("kind") == "ability":
            return ("ability", raw.get("ability"), combat.get(raw.get("target"), actor))
        if raw.get("kind") == "blow":
            return ("blow", combat.get(raw.get("target"), next(iter(enemies))))
        if raw.get("kind") == "potion":  # a healing potion, for the ally named (default: the one who drinks)
            return ("potion", combat.get(raw.get("target"), actor))
        return (raw.get("kind", "brace"),)
