"""A scripted playtest: one player, a fixed seed, a fixed list of choices, run for a fixed number of cycles.

It records a digest of every cycle's input log and the final overview. The digest is printed, not asserted: the first
recorded digest goes in docs/PLAYABLE_PLAN.md, and a later change that moves it is a change to look at.

Run it:  python tests/playtest/scripted_playtest.py
Dungeon timing run:  python tests/playtest/scripted_playtest.py dungeon <seed> <beats> [log file]
"""
import hashlib
import json
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from worldgod import creation, inputlog, session  # noqa: E402
from worldgod.content import load_content  # noqa: E402

CONTENT_DIR = ROOT / "content"
# the player services G4 added: the script picks the first eligible verb in the menu's order and was recorded before they existed, so it leaves them to the tour
# (tests/test_service_tour.py). New services go here too.
SERVICES_SINCE_G4 = {"rest_at_inn", "treat_wounds", "drink_potion", "sell_at_market", "sell_at_guild", "sign_on_guild", "rest_at_guild", "buy_camp_kit",
                     "pray", "ask_along", "part_ways", "hunt_wild", "equip_piece", "stow_piece", "rest_open"}
SEED = "scripted-playtest"
CYCLES = 30
PLAYER = "scripted"
CHARACTER = {"name": "Tess"}  # the first class on the creation menu, at its default level
SETUP_SITE = "settlement:lowmere-lowmere"  # the dungeon run's setup: the character starts in Lowmere, where a rank F dungeon appears early
LOG_EVERY = 100  # beats between progress lines in the dungeon timing log
STALL_SECONDS = 60  # a cycle that runs this long without the seat waiting is reported as still computing


def run(cycles: int = CYCLES) -> dict:
    session.start(CONTENT_DIR, SEED, "none")
    content = load_content(CONTENT_DIR)
    classes = creation.options(content)["classes"]
    session.create_character(PLAYER, {**CHARACTER, "classes": [classes[0]["id"]]})
    world = session.current()[0]
    signatures = []
    entered = 0
    for _ in range(cycles):
        view = session.player_view(PLAYER)
        # 1. a prompt blocks the cycle until answered: take its first option, in the order the session lists them
        for prompt in session.pending_prompts():
            session.answer(prompt["player"], prompt["id"], prompt["options"][0])
        # 2. an open dungeon the character can reach: go in, with no companions and no optional choices
        options = session.dungeon_options(PLAYER)
        if options["dungeons"] and entered < 1:
            session.queue_enter(PLAYER, options["dungeons"][0]["id"], [], {})
            entered += 1
        # 3. the first eligible action on the menu, every cycle (the menu is in a fixed order)
        eligible = [entry for entry in view["menu"] if entry["eligible"] and "intent" not in entry and entry["action"] not in SERVICES_SINCE_G4]
        if eligible:
            session.queue_action(PLAYER, eligible[0]["action"], eligible[0]["target"])
        session.advance(1)
        signatures.append(inputlog.signature(world, world.cycle))
    overview = session.overview(world)
    text = json.dumps({"cycles": cycles, "signatures": signatures, "overview": overview}, sort_keys=True, default=str)
    return {"digest": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16], "cycles": cycles,
            "cycle": overview["cycle"], "people": overview["people"], "entered": entered}


class _Log:
    """Progress lines: printed, and written to a file as they happen (flushed), so a run that stops still leaves its
    last line on disk. ASCII only, so the Windows console can't fail on an event's text."""

    def __init__(self, path):
        self.began = time.perf_counter()
        self.file = open(path, "a", encoding="utf-8") if path else None

    def line(self, text: str) -> None:
        text = f"[{time.perf_counter() - self.began:8.1f} s] {text}".encode("ascii", "backslashreplace").decode("ascii")
        print(text, flush=True)
        if self.file:
            self.file.write(text + "\n")
            self.file.flush()

    def close(self) -> None:
        if self.file:
            self.file.close()


def _last_events(world, entered_at) -> tuple[str, str]:
    """The last dungeon event since the entry, and the last event of any kind."""
    dungeon = [e for e in world.events if e.kind in ("expedition", "dungeon") and e.cycle >= (entered_at or 0)]
    last_dungeon = dungeon[-1].text if dungeon else ""
    last_any = f"{world.events[-1].kind}: {world.events[-1].text}" if world.events else ""
    return last_dungeon, last_any


def run_to_dungeon(seed: str, max_beats: int, log_path=None) -> dict:
    """The same choices as run(), but on a given seed, until the character has been into a dungeon and the run has
    finished (its outcome is set), or until max_beats. Returns the digest and the last dungeon event.

    Each cycle runs on a worker thread: a fight that reaches the character's turn blocks on the seat until a choice
    arrives, and that blocks the thread running the cycle. The script answers from this thread, through
    session.combat_act: the first target as a blow, or brace when there is none. A line is logged every LOG_EVERY
    beats, and at the entry."""
    log = _Log(log_path)
    session.start(CONTENT_DIR, seed, "none")
    content = load_content(CONTENT_DIR)
    # the dungeon god draws a rank by weight (T48b); this run is of a rank F rookie in a rank F dungeon, so the draw is held to rank F (the spread has its own tests: tests/test_dungeon_ranks.py)
    letters = session.current()[1].config["ranks"]["letters"]
    session.current()[1].config["dungeons"]["rank_weights"] = {r: (1 if r == letters[0] else 0) for r in letters}
    # only combat-caste people may enter dungeons, so the dungeon run takes the first combat class on the menu
    # the first combat class by id before the G14 T5 rename ("arcanist" now sorts first); the digest is of this hero
    session.create_character(PLAYER, {**CHARACTER, "classes": ["blademaster"]})
    world = session.current()[0]
    person = session._state["characters"][PLAYER]
    seat = session._seat_of(PLAYER)  # the seat where this player's combat turns wait
    # setup step, recorded in the result: the character starts in Lowmere, where a rank F dungeon appears early
    from worldgod import locations
    setup = {"region": world.npcs[person].region}
    locations.put(world, world.npcs[person], SETUP_SITE, locations.first_place(world, world.sites[SETUP_SITE], "square"))
    world.npcs[person].home_region = world.npcs[person].region  # the character begins here, so this country's settlements are the ones they know (G6 S5)
    world.npcs[person].guild_card = "signed-on"  # the sign-on at the guild hall (G4 S5) is not what this run is about
    setup["moved_to"] = SETUP_SITE
    log.line(f"start seed={seed} max_beats={max_beats} setup={setup}")
    signatures = []
    entered_at = None
    finished = None
    turns = 0
    late_prompts = 0
    began = time.perf_counter()
    while world.cycle < max_beats:
        view = session.player_view(PLAYER)
        for prompt in session.pending_prompts():
            session.answer(prompt["player"], prompt["id"], prompt["options"][0])
        if entered_at is None and world.cycle % 12 == 0:  # the action clock: a person looks at dungeons once a minute
            options = session.dungeon_options(PLAYER)
            first = options["dungeons"][0] if options["dungeons"] else None
            mouth = f"dungeon:{first['id']}" if first else ""
            if first and "mouth" in first["why_not"] and world.npcs[person].trip is None:
                # a dungeon the character could enter if they stood at its mouth: they set out for it, and enter on arrival
                session.queue_move(PLAYER, {"type": "site", "id": mouth})
                log.line(f"beat {world.cycle}: sets out for {mouth}")
            if first and first["can_enter"]:
                # a party needs two to six, and a companion must stand with the character (G3): the first one on the list who is here goes in;
                # with no one here, the first who can get here is sent for (the party walks to the leader), and the next look finds them arrived
                companions = [c["id"] for c in options["companions"] if c["here"]][:1]
                if companions:
                    session.queue_enter(PLAYER, options["dungeons"][0]["id"], companions, {})
                    entered_at = world.cycle
                    log.line(f"beat {world.cycle}: ENTERED dungeon {options['dungeons'][0]['id']} "
                             f"with companions {companions}")
                elif not any(c["coming"] for c in options["companions"]):
                    for candidate in options["companions"]:
                        try:
                            session.set_party(PLAYER, [candidate["id"]])
                        except ValueError:
                            continue  # too far to come: ask the next
                        log.line(f"beat {world.cycle}: sends for {candidate['id']}")
                        break
        eligible = [entry for entry in view["menu"] if entry["eligible"] and "intent" not in entry and entry["action"] not in SERVICES_SINCE_G4]
        if eligible:
            session.queue_action(PLAYER, eligible[0]["action"], eligible[0]["target"])

        errors = []

        def _cycle():
            nonlocal late_prompts
            try:
                while True:
                    try:
                        session.advance(1)
                        return
                    except session.WaitingForPlayer as waiting:  # a level-up pick raised during the cycle
                        for prompt in waiting.prompts:
                            session.answer(prompt["player"], prompt["id"], prompt["options"][0])
                            late_prompts += 1
            except Exception as exc:  # re-raised on this thread, below
                errors.append(exc)

        worker = threading.Thread(target=_cycle, daemon=True)
        cycle_began = time.perf_counter()
        worker.start()
        answered = None  # the seat's view object for the last turn answered; each turn gets a new one
        stall_noted = False
        while worker.is_alive():
            worker.join(0.02)
            current = seat.view
            if current is not None and seat.waiting_for is not None and current is not answered:
                if current.get("kind") == "room":  # a room's question: its first option (fight, use the kit, open the chests)
                    action = {"kind": "room", "choice": current["prompt"]["options"][0]}
                    log.line(f"beat {world.cycle}: room {current['prompt']['room']} asks "
                             f"{current['prompt']['question']!r}, answered {action['choice']!r}")
                else:
                    targets = current["targets"]
                    action = {"kind": "blow", "target": targets[0]["key"]} if targets else {"kind": "brace"}
                    turns += 1
                    if turns == 1:
                        log.line(f"beat {world.cycle}: first combat turn, actor {current['actor']}, "
                                 f"answered {action}")
                session.combat_act(PLAYER, action)
                answered = current
            elif (worker.is_alive() and not stall_noted and seat.waiting_for is None
                  and time.perf_counter() - cycle_began > STALL_SECONDS):
                log.line(f"beat {world.cycle}: still computing after {STALL_SECONDS} s, seat not waiting")
                stall_noted = True
        if errors:
            log.line(f"beat {world.cycle}: ERROR {type(errors[0]).__name__}: {errors[0]}")
            raise errors[0]
        signatures.append(inputlog.signature(world, world.cycle))
        if world.cycle % LOG_EVERY == 0:
            last_dungeon, last_any = _last_events(world, entered_at)
            log.line(f"beat {world.cycle}: turns={turns} late_prompts={late_prompts} "
                     f"seat_waiting={seat.waiting_for} last event: {last_any or '-'} | "
                     f"last dungeon event: {last_dungeon or '-'}")
        runs = [r for r in world.expeditions if person in r.get("members_ids", []) or
                world.npcs[person].name in r.get("members", [])]
        if entered_at is not None and runs and runs[-1].get("outcome"):
            finished = runs[-1]
            break
    last, last_any = _last_events(world, entered_at)
    seconds = round(time.perf_counter() - began, 1)
    log.line(f"end: beat {world.cycle}, entered_at={entered_at}, outcome={(finished or {}).get('outcome', 'not finished')}, "
             f"turns={turns}, seconds={seconds}, last dungeon event: {last or '-'}")
    log.close()
    overview = session.overview(world)
    text = json.dumps({"seed": seed, "signatures": signatures, "overview": overview, "finished": finished},
                      sort_keys=True, default=str)
    return {"seed": seed, "setup": setup, "beats": world.cycle, "entered_at_beat": entered_at,
            "outcome": (finished or {}).get("outcome", "not finished"), "turns_answered": turns,
            "late_prompts": late_prompts, "seconds": seconds,
            "last_dungeon_event": last, "digest": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]}


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "dungeon":
        seed = sys.argv[2] if len(sys.argv) > 2 else SEED
        max_beats = int(sys.argv[3]) if len(sys.argv) > 3 else 2000
        log_path = sys.argv[4] if len(sys.argv) > 4 else None
        print(json.dumps(run_to_dungeon(seed, max_beats, log_path), indent=2, default=str), flush=True)
    else:
        result = run()
        print(json.dumps(result, indent=2))
