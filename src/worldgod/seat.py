"""A seat: where a player's turn in a fight waits for the player's choice.

The fight runs on a worker thread. On a turn that belongs to a seated player, the fight calls the seat, which blocks
until the page sends a choice. The combat tester and the player page both use this, so there's one way to wait for
a player's turn.
"""
from __future__ import annotations

import queue
import time

from .worldsync import parked


class Seat:
    """`patience` is how long (real seconds) a wait for the player may last before the seat answers for them (None: forever, as the combat
    tester has it). A seat is also `close`d when its player is gone (a closed page, a new session): the wait ends at once and every later
    wait is answered the same way, so a beat is never left holding the world for someone who is not there (docs/GAME_PLAN.md)."""

    POLL = 0.5  # how often a waiting seat looks to see whether it has been closed

    def __init__(self, patience: float | None = None) -> None:
        self.patience = patience
        self.closed = False
        self.actions: queue.Queue = queue.Queue()
        self.waiting_for: str | None = None  # the combatant key whose turn the seat is waiting on, if any
        self.view: dict | None = None  # what the page shows while the seat waits: the actor and its targets
        self.order: list[dict] = []  # the fighters still standing, in the order the fight runs them (for the timeline)
        self.options: dict = {}  # the choices allowed on this turn: retreat, potion and the potion's targets
        self.estimates: dict = {}  # what the actor's plain blow would do to each foe this turn: {"blow": {foe key: {hit, lo, hi, crit}}} (no random number drawn)
        self.abilities: list[dict] = []  # the actor's own abilities this turn: id, label, mp, usable, targets
        self.scrolls: list[dict] = []  # the scrolls the actor carries, shaped like abilities (mp 0) with `qty` and `scroll`: used from the Items group, once each
        self.off_line = 0   # how many skills the actor holds that belong to another line (G13): off, so not in the lists below, counted for the footer
        self.passives: list[dict] = []  # the actor's passive skills (and a monster's body parts) this turn, each with its source and rank (skill_rank.passives_of): the list shows them as always on
        self.round: int = 0  # the round the fight is in, for the page's timeline (0 outside a fight)
        self.log: list | None = None  # the running fight's log (a live list), so an answer can say what its turn did
        self.events: list | None = None  # the running (or last) fight's structured events (combat._Tape), kept after the fight so the page can finish replaying it
        self.live: dict | None = None  # the dict that fight ran with: its "rewards" (combat.set_rewards) are what the conclusion screen reads
        self.fight_no: int = 0  # which fight `events` belong to: it counts up with each fight the seat is in

    def clear(self) -> None:
        """Forget any choices sent before the next fight began."""
        while not self.actions.empty():
            self.actions.get_nowait()
        self.waiting_for = None
        self.view = None

    def close(self) -> None:
        """The player is gone: whoever waits on this seat is answered at once (and each later wait too) until it is reopened."""
        self.closed = True
        self.actions.put({"kind": "_closed"})

    def reopen(self) -> None:
        """The player is back: the seat waits for them again."""
        self.closed = False
        self.clear()

    def _wait(self) -> dict | None:
        """The player's answer, or None once the seat is closed or its patience has run out."""
        began = time.monotonic()
        with parked():  # the beat waits on the player, not on the world: page reads are answered meanwhile (worldsync.py)
            while True:
                if self.closed:
                    return None
                try:
                    raw = self.actions.get(timeout=self.POLL)
                except queue.Empty:
                    if self.patience is not None and time.monotonic() - began >= self.patience:
                        return None
                    continue
                if raw.get("kind") == "_closed":
                    return None
                return raw

    def act(self, action: dict) -> None:
        """The page sends a choice: {"kind": "ability", "ability": id, "target": key}, {"kind": "blow", "target": key},
        {"kind": "potion", "target": key}, {"kind": "scroll", "scroll": spell id, "target": key}, {"kind": "brace"},
        {"kind": "retreat"}, or, for a room's question, {"kind": "room", "choice": option}."""
        self.actions.put(action)

    def ask(self, prompt: dict) -> dict:
        """A question the run asks at a room: which way to go next (a map), fight or retreat (a dungeon with no map), open or skip the chests, use or skip the camp kit, claim a chest's loot. The page
        answers with {"kind": "room", "choice": ...}, and the run waits until it does, as a fight waits for a turn."""
        self.waiting_for = prompt.get("id", "room")
        self.view = {"kind": "room", "prompt": dict(prompt)}
        raw = self._wait()
        self.waiting_for = None
        self.view = None
        if raw is None:  # nobody is there: the safest answer (back out of a room, use what helps, skip what risks)
            options = list(prompt.get("options", []))
            if prompt.get("default") in options:  # a question that names its own (loot: pass)
                return {"kind": "room", "choice": prompt["default"]}
            return {"kind": "room", "choice": "retreat" if "retreat" in options else ("use" if "use" in options else (options[0] if options else ""))}
        return raw

    def choose(self, actor, combat: dict, enemies):
        """Called by the fight on the seated player's turn. Waits for the choice and returns it in the fight's form."""
        self.waiting_for = actor.key
        self.view = {
            "kind": "turn",
            "actor": actor.key,
            "round": self.round,
            "actor_name": getattr(actor, "name", actor.key),
            "targets": [{"key": e.key, "name": getattr(e, "name", e.key)} for e in enemies if getattr(e, "hp", 1.0) > 0],  # a foe that has fallen is not offered
            "order": list(self.order),
            "options": dict(self.options),
            "estimates": {k: dict(v) for k, v in self.estimates.items()},
            "abilities": [dict(a) for a in self.abilities],
            "scrolls": [dict(a) for a in self.scrolls],
            "passives": [dict(a) for a in self.passives],
            "off_line": self.off_line,
            "fighters": [{"key": c.key, "name": getattr(c, "name", c.key), "side": getattr(c, "side", ""),
                          "hp": round(float(getattr(c, "hp", 0.0)), 1),
                          "max_hp": round(float(getattr(c, "max_hp", 0.0) or 0.0), 1),
                          "potions": int(getattr(c, "potions", 0))}
                         for c in combat.values()],
        }
        raw = self._wait()
        self.waiting_for = None
        self.view = None
        if raw is None:  # nobody is there: they get out of the fight if they can, and defend themselves if not
            if self.options.get("retreat"):
                return ("retreat",)
            return ("blow", next(iter(enemies))) if enemies else ("brace",)
        if raw.get("kind") == "ability":
            return ("ability", raw.get("ability"), combat.get(raw.get("target"), actor))
        if raw.get("kind") == "scroll":
            return ("scroll", raw.get("scroll"), combat.get(raw.get("target"), actor))
        if raw.get("kind") == "blow":
            return ("blow", combat.get(raw.get("target"), next(iter(enemies))))
        if raw.get("kind") == "potion":  # a healing potion, for the ally named (default: the one who drinks)
            return ("potion", combat.get(raw.get("target"), actor))
        return (raw.get("kind", "brace"),)
