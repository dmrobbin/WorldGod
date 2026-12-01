"""The local play server: a combat tester in the browser.

Run it with:  python -m worldgod.play_server  (then open http://127.0.0.1:8765)

A match is played on a background thread. Your party member is the player's seat: when it is their turn, the fight
waits for the action sent from the page. Everyone else is on the CPU. The server uses only the standard library.

Endpoints:
  GET  /          the page (play_page.html)
  GET  /state     the current match, as JSON
  POST /action    your action: {"kind": "ability", "ability": id, "target": key} | {"kind": "blow", "target": key}
                  | {"kind": "brace"} | {"kind": "retreat"}. Returns the new state.
  POST /new       start a new match. Returns the new state.
"""
from __future__ import annotations

import json
import queue
import random
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .content import load_content
from .combat import fight
from .interpreter import require_pypy
from . import tester

ROOT = Path(__file__).resolve().parents[2]
CONTENT_DIR = ROOT / "content"
PAGE = Path(__file__).with_name("play_page.html")
CREATE_PAGE = Path(__file__).with_name("create_page.html")
BUILDER_PAGE = Path(__file__).with_name("builder_page.html")
MONSTER_PAGE = Path(__file__).with_name("monster_page.html")
HOME_PAGE = Path(__file__).with_name("home_page.html")
CPU_PACE = 0.9  # seconds each CPU action is shown for, so a player can follow the fight
STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")


class Session:
    """One match at a time: its state, its log, and the queue the page's actions come through."""

    def __init__(self, content):
        self.content = content
        self.lock = threading.Lock()
        self.match = None
        self.live = {"log": [], "round": 0}
        self.actions: queue.Queue = queue.Queue()
        self.waiting_for: str | None = None
        self.result = None
        self.thread = None
        self.seed = 0
        self.builder = None
        self.monster = None  # the monster builder, when a monster is being made

    def new(self, you: dict | None = None) -> None:
        self.seed += 1
        self.start(tester.make_match(self.content, f"play-{self.seed}-{random.randrange(10**6)}", you=you))

    def start(self, match) -> None:
        """Begin a fight for a match: the seat is the player's, the rest of the party is on the CPU."""
        self.match = match
        self.live = {"log": [], "round": 0, "pace": CPU_PACE}
        self.result = None
        self.waiting_for = None
        while not self.actions.empty():
            self.actions.get_nowait()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _run(self) -> None:
        match = self.match
        party = [match.combatants[p.id] for p in match.party]
        foes = [match.combatants[f.id] for f in match.foes]
        controllers = {p.id: self._seat for p in match.party}  # every party member is routed here; the seat decides
        rng = random.Random(f"{match.seed}:fight")
        self.result = fight(self.content, rng, party, foes, can_flee=False, controllers=controllers, live=self.live)
        self.waiting_for = None

    def _seat(self, actor, allies, enemies):
        """Called on any party member's turn. The player's seat is whoever holds it. If the player has fallen, the seat
        passes to the member whose turn it is, so the battle goes on under a new commander. Other turns go to the CPU."""
        match = self.match
        if match.combatants[match.your_key].hp <= 0 and actor.hp > 0:
            match.your_key = actor.key
        if actor.key != match.your_key:
            return None
        return self._player(actor, allies, enemies)

    def rerun(self) -> None:
        """Another fight with the same party: fresh hit points and mana, the same seat, a new run of the dice."""
        self.rounds_run = getattr(self, "rounds_run", 0) + 1
        match = self.match
        match.your_key = match.original_your_key
        for person in match.party + match.foes:
            match.combatants[person.id] = tester.combatant_of_person_fresh(match, person)
        self.live = {"log": [], "round": 0, "pace": CPU_PACE}
        self.result = None
        self.waiting_for = None
        while not self.actions.empty():
            self.actions.get_nowait()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def _player(self, actor, allies, enemies):
        """Called by the fight on the player's turn. Waits for the page's action, then turns it into the fight's form."""
        self.waiting_for = actor.key
        raw = self.actions.get()
        self.waiting_for = None
        combat = self.match.combatants
        if raw.get("kind") == "ability":
            return ("ability", raw.get("ability"), combat.get(raw.get("target"), actor))
        if raw.get("kind") == "blow":
            return ("blow", combat.get(raw.get("target"), next(iter(enemies))))
        return (raw.get("kind", "brace"),)

    def act(self, action: dict) -> None:
        self.actions.put(action)

    def snapshot(self) -> dict:
        match = self.match
        if match is None:
            return {"round": 0, "over": True, "winner": None, "your_key": None, "turn": None, "log": [], "fighters": []}
        fighters = []
        for person in match.party + match.foes:
            c = match.combatants[person.id]
            side = "party" if person in match.party else "foes"
            abilities = []
            for aid in c.abilities:
                spec = self.content.abilities[aid]
                affordable = c.mp >= spec["mp"]
                abilities.append({
                    "id": aid, "label": spec.get("label", aid), "mp": spec["mp"], "kind": spec["kind"],
                    "type": spec.get("type"), "target": spec["target"], "affordable": affordable,
                    "reason": None if affordable else "not enough mana",
                })
            fighters.append({
                "key": c.key, "name": c.name, "side": side, "is_you": c.key == match.your_key,
                "class": person.cls, "level": person.level,
                "hp": round(c.hp, 1), "max_hp": round(c.max_hp, 1), "mp": round(c.mp, 1), "mp_max": round(c.mp_max, 1),
                "attack": round(c.attack, 1), "armour": round(c.armour, 1), "ward": round(c.ward, 1),
                "speed": round(c.speed, 1), "crit_chance": round(c.crit_chance, 3),
                "crit_damage": round(c.crit_damage, 2), "dodge": round(c.dodge, 3),
                "status": {k: dict(v) for k, v in c.status.items()},
                "stats": {s: round(c.stats.get(s, 0.0), 1) for s in STATS},
                "gear": [{"label": g.category.replace("_", " "), "slot": g.slot}
                         for g in _gear_of(self.content, person)],
                "abilities": abilities, "alive": c.hp > 0,
            })
        result = self.result
        return {
            "round": self.live.get("round", 0),
            "over": result is not None,
            "winner": result.winner if result else None,
            "your_key": match.your_key,
            "turn": {"actor": self.waiting_for} if self.waiting_for else None,
            "log": list(self.live["log"]),
            "fighters": fighters,
        }


def _gear_of(content, person):
    from .gear import worn_items
    return worn_items(_SESSION.match.world, person.id) if _SESSION.match else []


_SESSION: Session | None = None


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: dict, status: int = 200) -> None:
        self._send(status, json.dumps(payload).encode("utf-8"), "application/json")

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, HOME_PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path in ("/fight", "/fight/"):
            self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path in ("/create", "/create/"):
            self._send(200, CREATE_PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path in ("/builder", "/builder/"):
            self._send(200, BUILDER_PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/builder/options":
            if _SESSION.builder is None:
                self._json({"error": "start a character first"}, 409)
            else:
                with _SESSION.lock:
                    self._json({"reclass": _SESSION.builder.reclass_options()})
        elif self.path in ("/monster", "/monster/"):
            self._send(200, MONSTER_PAGE.read_bytes(), "text/html; charset=utf-8")
        elif self.path == "/monster/options":
            from .monster_builder import MonsterBuilder
            self._json(MonsterBuilder.line_options(_SESSION.content))  # reads the content only: makes no monster
        elif self.path == "/monster/state":
            with _SESSION.lock:
                if _SESSION.monster is None:
                    self._json({"error": "start a monster first"}, 409)
                else:
                    self._json(_SESSION.monster.state())
        elif self.path == "/builder/state":
            if _SESSION.builder is None:
                self._json({"error": "start a character first"}, 409)
            else:
                with _SESSION.lock:
                    self._json(_SESSION.builder.state())
        elif self.path == "/options":
            from .creation import options
            self._json(options(_SESSION.content))
        elif self.path == "/state":
            with _SESSION.lock:
                self._json(_SESSION.snapshot())
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        body = json.loads(self.rfile.read(length) or b"{}") if length else {}
        if self.path == "/builder/new":
            from .builder import Builder
            try:
                with _SESSION.lock:
                    _SESSION.builder = Builder(_SESSION.content, str(body.get("name", "")), str(body.get("class", "")))
                    self._json(_SESSION.builder.state())
            except ValueError as err:
                self._json({"error": str(err)}, 400)
        elif self.path == "/builder/levelup":
            self._builder(lambda b: b.level_up())
        elif self.path == "/builder/reclass":
            self._builder(lambda b: b.reclass(str(body.get("class", "")), str(body.get("trainer", ""))))
        elif self.path == "/builder/preview":
            self._builder(lambda b: {"breakdown": b.preview(body.get("entry", {}))})
        elif self.path == "/monster/new":
            from .monster_builder import MonsterBuilder
            try:
                with _SESSION.lock:
                    _SESSION.monster = MonsterBuilder(_SESSION.content, str(body.get("line", "marrow_brood")))
                    self._json(_SESSION.monster.state())
            except ValueError as err:
                self._json({"error": str(err)}, 400)
        elif self.path == "/monster/levelup":
            self._monster(lambda m: m.level_up())
        elif self.path == "/monster/evolve":
            self._monster(lambda m: m.evolve(str(body.get("to", ""))))
        elif self.path == "/monster/part":
            self._monster(lambda m: m.pick_part(str(body.get("id", ""))))
        elif self.path == "/monster/prestige":
            self._monster(lambda m: m.prestige())
        elif self.path == "/monster/fight":
            def go(m):
                match = m.fight(int(body.get("allies", 0)))
                _SESSION.start(match)
                return _SESSION.snapshot()
            self._monster(go)
        elif self.path == "/builder/gear":
            self._builder(lambda b: b.set_gear(body.get("gear", [])))
        elif self.path == "/builder/spell":
            self._builder(lambda b: b.pick_spell(str(body.get("id", ""))))
        elif self.path == "/builder/focus":
            self._builder(lambda b: b.focus_spell(str(body.get("id", ""))))
        elif self.path == "/builder/fight":
            def go(b):
                match = b.fight(int(body.get("allies", 0)))
                _SESSION.start(match)
                return _SESSION.snapshot()
            self._builder(go)
        elif self.path == "/new":
            with _SESSION.lock:
                _SESSION.new()
                self._json(_SESSION.snapshot())
        elif self.path == "/character":
            from .creation import build
            try:
                with _SESSION.lock:
                    build(_SESSION.content, body, seed="check")  # validate before starting the run
                    _SESSION.new(you=body)
                    self._json(_SESSION.snapshot())
            except ValueError as err:
                self._json({"error": str(err)}, 400)
        elif self.path == "/rerun":
            with _SESSION.lock:
                _SESSION.rerun()
                self._json(_SESSION.snapshot())
        elif self.path == "/action":
            if _SESSION.waiting_for is None:
                self._json({"error": "it is not your turn"}, 409)
                return
            _SESSION.act(body)
            self._json(_SESSION.snapshot())
        else:
            self._send(404, b"not found", "text/plain")

    def _monster(self, action) -> None:
        """Run a monster-builder action and answer with the result, or the reason it was refused."""
        try:
            with _SESSION.lock:
                if _SESSION.monster is None:
                    self._json({"error": "start a monster first"}, 409)
                    return
                result = action(_SESSION.monster)
                self._json(result if isinstance(result, dict) else {"result": result})
        except ValueError as err:
            self._json({"error": str(err)}, 400)

    def _builder(self, action) -> None:
        """Run a builder action and answer with the result, or the reason it was refused."""
        if _SESSION.builder is None:
            self._json({"error": "start a character first"}, 409)
            return
        try:
            with _SESSION.lock:
                result = action(_SESSION.builder)
                self._json(result if isinstance(result, dict) else {"result": result})
        except ValueError as err:
            self._json({"error": str(err)}, 400)

    def log_message(self, fmt, *args):  # keep the console quiet
        pass


def main(port: int = 8765) -> None:
    global _SESSION
    require_pypy()
    content = load_content(CONTENT_DIR)
    _SESSION = Session(content)
    _SESSION.new()
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"combat tester on http://127.0.0.1:{port}  (Ctrl+C to stop)")
    server.serve_forever()


if __name__ == "__main__":
    main()
