"""A monster's pack: the creatures that fight beside a player's monster (docs/LABYRINTHS.md, step E1).

A player's monster may keep a small pack. Each member is a real person of a monster line (a line, a stage, a level, body parts, skills) that the computer plays: it fights beside the player in every
fight of the Depths (a floor's rooms, a hunt, a warden), grows by the computer's own rules (`monsters.evolve_one`), and is permanent once lost: a member at no hit points when a fight is over is dead.

Where the members live. They are kept on the player's own record, `person.depths["pack"]`, a list of people (NPC objects) with ids `<player id>-pack-<n>`. They are never in `world.npcs`, so the world
neither sees nor counts them, no pass of the world's day touches them, and the digests of a world with no monster player cannot move; the few places that need to find one by its id ask `member_of`.
The record also holds `pack_next` (the number the next member takes), `pack_log` (the last lines of pack news, for the Pack window) and, on every member, `depths["pack_of"]` (the owner's id).

How big. The pack is capped by the rating of the player's monster's stage (config depths.pack.size, by rating: F and E one, D and C two, B three, A four), not counting the player. A cap that falls (a
branch to a lower rating) takes no one away: the extras stay until one is lost, and no one new joins until the pack is under the cap again.

What it shares. Experience and bio-mass are shared as a party shares them: each member standing takes a share, the player's own share carries the punch-up bonus (xp_rules.punch_up_mult, players only), a
member's bio-mass is kept on the member for its own evolutions. A member rests when the player rests or sleeps. When the player falls, the wheel is the player's alone (fall.py): the members who were
downed are dead and the rest stay with the player's body; if the player dies the pack scatters (`scatter`).

The engine's recruit (`recruit`) is the only way in; nothing here is a button yet. Release and rename are the player's own instants (cycle.apply_instant, kind "pack").
"""
from __future__ import annotations

import random

from . import monsters
from .art import art_of
from .model import Event, NPC

DEFAULT_SIZE = {"F": 1, "E": 1, "D": 2, "C": 2, "B": 3, "A": 4}   # the pack's room, by the rating of the player's stage (config depths.pack.size says the same; the code's own is for a save that has none)
LOG_LINES = 12
NAME_LENGTH = 24


# --- who is in a pack ------------------------------------------------------------------------------------------------------------------

def members(person) -> list:
    """The members of a player's pack, in the order they joined."""
    return list((getattr(person, "depths", None) or {}).get("pack") or [])


def is_member(person) -> bool:
    """Whether a person is a member of someone's pack."""
    return bool((getattr(person, "depths", None) or {}).get("pack_of"))


def member_of(world, member_id: str):
    """The pack member with this id, or None. Ids are `<owner id>-pack-<n>`: the owner is read from the id, so nothing is searched."""
    owner_id, sep, _ = str(member_id).rpartition("-pack-")
    owner = world.npcs.get(owner_id) if sep else None
    return next((m for m in members(owner) if m.id == member_id), None) if owner is not None else None


def ids_of(person) -> list[str]:
    return [m.id for m in members(person)]


def _cfg(content) -> dict:
    return (content.config.get("depths") or {}).get("pack") or {}


# --- how many -------------------------------------------------------------------------------------------------------------------------

def rating_of(content, person) -> str:
    """The rating of the player's monster's stage, which sets how big its pack may be."""
    return str((monsters.current_stage(content, person) or {}).get("rating") or "F")


def cap(content, person) -> int:
    """How many members the pack may hold now (not counting the player)."""
    size = {**DEFAULT_SIZE, **(_cfg(content).get("size") or {})}
    return int(size.get(rating_of(content, person), 0))


def room_refusal(content, person) -> str:
    """"" if one more may join, else why not, in words."""
    from . import monster_player
    if not monster_player.is_monster(person) or not getattr(person, "controlled_by", ""):
        return "only a player's monster keeps a pack"
    n, most = len(members(person)), cap(content, person)
    if n >= most:
        return f"your pack is full ({n} of {most}): let one go first, or grow stronger" if most else "you cannot keep a pack yet"
    return ""


# --- making and losing members ---------------------------------------------------------------------------------------------------------

def _push(person, text: str) -> None:
    log = person.depths.setdefault("pack_log", [])
    log.append(text)
    del log[:-LOG_LINES]


def _name_for(world, content, owner, pid: str, stage_label: str) -> str:
    """A short name for a new member, one word from the names' own syllables, from a stream of its own (the world's seed and its id): never the player's or a member's."""
    from . import names
    cfg = names.person_config(content)
    taken = {owner.name, *(m.name for m in members(owner))}
    if cfg is None:
        return stage_label
    try:
        return names.make_name(random.Random(f"{world.seed}:pack-name:{pid}"), cfg["given"], cfg.get("avoid") or (), taken=taken, ok=names.easy_to_say)
    except ValueError:
        return f"{stage_label} {len(taken)}"


def make_member(world, content, owner, line_id: str, stage_id: str, level: int, name: str = "") -> NPC:
    """A person of a line's stage at a level, made as a creature of the line is (its class's growth to the level, the line's stages up to this one with their body parts and skills), kept in no
    place. Nothing is written to the world: the events the parts make are dropped, and nothing is added to `world.npcs`."""
    from .character import initialise
    from .mana import max_mana
    from .skills import update_passives
    line = content.monsters[line_id]
    index = next(i for i, st in enumerate(line["stages"]) if st["id"] == stage_id)
    state = owner.depths
    n = int(state.get("pack_next", 1))
    state["pack_next"] = n + 1
    pid = f"{owner.id}-pack-{n}"
    person = NPC(id=pid, name=name or "", faction=None, region=owner.region, archetype="brood_spawn", protected=False, cls="brood_spawn", order_affinity=5.0)
    person.depths = {"pack_of": owner.id}
    initialise(person, monsters.growth_class(content, content.classes["brood_spawn"], line_id, stage_id), world, content, max(1, int(level)))
    monsters.start_line(content, person, line_id, world.cycle)
    kept = len(world.events)
    for stage in line["stages"][1:index + 1]:
        person.biomass = float(stage.get("cost", 0))
        monsters.evolve(content, person, stage, world.cycle)
        monsters.grow_mutation(world, content, person, world.cycle)
    del world.events[kept:]   # the parts it grew are its own business: the world is told nothing of them
    person.biomass = 0.0
    monsters.learn_level_skills(content, person)
    monsters.refresh_slots(content, person)
    update_passives(world, content, world.cycle, only=person)
    person.hp = -1.0
    person.mp = max_mana(content, person, world)
    person.name = name or _name_for(world, content, owner, pid, str(line["stages"][index].get("label", stage_id)))
    return person


def recruit(world, content, person, line_id: str, stage_id: str, level: int, name: str = "") -> dict:
    """A creature of this line, stage and level joins the player's pack, if there is room (`cap`). Returns {"outcome": "joined", "member": the new member} or {"outcome": "refused", "reason": ...}.
    Nothing in the game calls it yet (a later step offers it from the Depths); it is the one way in."""
    why = room_refusal(content, person)
    if why:
        return {"outcome": "refused", "reason": why}
    stages = (content.monsters.get(line_id) or {}).get("stages") or []
    if not any(st["id"] == stage_id for st in stages):
        return {"outcome": "refused", "reason": f"there is no {line_id}/{stage_id} to take in"}
    member = make_member(world, content, person, line_id, stage_id, level, name)
    person.depths.setdefault("pack", []).append(member)
    stage = monsters.current_stage(content, member) or {}
    _push(person, f"{member.name}, a level {member.level} {stage.get('label', stage_id)}, joins your pack.")
    world.events.append(Event(cycle=world.cycle, kind="depths", actor=person.id, text=f"{member.name} joins {person.name}'s pack."))
    return {"outcome": "joined", "member": member}


def release(world, content, person, member_id: str) -> dict:
    """The player lets a member go. Returns {"outcome": "released", "name"} or {"outcome": "refused", "reason"}."""
    member = next((m for m in members(person) if m.id == member_id), None)
    if member is None:
        return {"outcome": "refused", "reason": "that creature is not in your pack"}
    if person.fall:
        return {"outcome": "refused", "reason": "your fall waits on you"}
    person.depths["pack"] = [m for m in members(person) if m is not member]
    _push(person, f"{member.name} leaves your pack.")
    world.events.append(Event(cycle=world.cycle, kind="depths", actor=person.id, text=f"{member.name} leaves {person.name}'s pack."))
    return {"outcome": "released", "name": member.name}


def rename_problem(content, person, member_id: str, name: str) -> str:
    """"" if the member may be given this name, else why not (one to 24 letters, spaces, hyphens and apostrophes; not the name of anyone else in the pack, nor the player's)."""
    member = next((m for m in members(person) if m.id == member_id), None)
    if member is None:
        return "that creature is not in your pack"
    name = " ".join(str(name or "").split())
    if not name or len(name) > NAME_LENGTH:
        return f"a name is one to {NAME_LENGTH} characters"
    if any(not (ch.isalpha() or ch in " -'") for ch in name):
        return "a name is made of letters, spaces, hyphens and apostrophes"
    if name.lower() in {person.name.lower(), *(m.name.lower() for m in members(person) if m is not member)}:
        return "someone in your pack already has that name"
    return ""


def rename(world, content, person, member_id: str, name: str) -> dict:
    """The player gives a member a new name (rename_problem says what is allowed)."""
    why = rename_problem(content, person, member_id, name)
    if why:
        return {"outcome": "refused", "reason": why}
    member = next(m for m in members(person) if m.id == member_id)
    name = " ".join(str(name).split())
    old, member.name = member.name, name
    _push(person, f"{old} is now called {name}.")
    return {"outcome": "renamed", "name": name}


def problem(world, content, person, payload: dict) -> str:
    """"" if the player's instant (`apply`) would be taken, else why not, in words (checked before it is logged)."""
    from . import monster_player
    if not monster_player.is_monster(person):
        return "only a monster keeps a pack"
    what = (payload or {}).get("do")
    if what not in ("release", "rename"):
        return "that is not something to do with a pack"
    if not any(m.id == (payload or {}).get("member") for m in members(person)):
        return "that creature is not in your pack"
    if person.fall:
        return "your fall waits on you"
    if person.away or person.shift or person.trip is not None:
        return "you are busy: the pack is with you until you are back at the rest area"
    return ""


def apply(world, content, actor_id: str, payload: dict) -> list:
    """The player's instant (cycle.apply_instant, kind "pack"): {"do": "release" | "rename", "member": id, "name": ...}. Returns the events it made; a refusal makes none."""
    start = len(world.events)
    person = world.npcs.get(actor_id)
    if person is None:
        return []
    what = (payload or {}).get("do")
    if what == "release":
        release(world, content, person, str(payload.get("member", "")))
    elif what == "rename":
        rename(world, content, person, str(payload.get("member", "")), str(payload.get("name", "")))
    return world.events[start:]


def bury(world, content, person) -> list[str]:
    """The members who have fallen (no power left: a fight or a run settled them at nothing) are dead and leave the pack for good. Returns their names."""
    gone = [m for m in members(person) if m.power <= 0]
    if gone:
        person.depths["pack"] = [m for m in members(person) if m.power > 0]
        for m in gone:
            _push(person, f"{m.name} fell and did not get up.")
            world.events.append(Event(cycle=world.cycle, kind="depths", actor=person.id, text=f"{m.name} dies in {person.name}'s service."))
    return [m.name for m in gone]


def scatter(world, content, person) -> list[str]:
    """The player is dead: the pack scatters into the dark and is not kept. Returns the names."""
    gone = [m.name for m in members(person)]
    if getattr(person, "depths", None) and "pack" in person.depths:
        person.depths["pack"] = []
    return gone


# --- growing, resting, sharing ---------------------------------------------------------------------------------------------------------

def grow(world, content, person, cycle: int) -> list[str]:
    """Each member takes its turn at evolving by the computer's own rules (monsters.evolve_one), and what happens is told in the pack's log, not the world's. Returns the lines."""
    out: list[str] = []
    for m in members(person):
        kept = len(world.events)
        before = (m.stage, m.monster_line, m.level)
        changed = monsters.evolve_one(world, content, m, cycle)
        out += [e.text for e in world.events[kept:] if e.actor == m.id]
        del world.events[kept:]
        if changed:
            from .skills import update_passives
            monsters.learn_level_skills(content, m)
            monsters.refresh_slots(content, m)
            update_passives(world, content, cycle, only=m)
    for line in out:
        _push(person, line)
    return out


def level_lines(person, before: dict) -> list[str]:
    """The pack's log of the levels its members gained since `before` ({id: level})."""
    out = [f"{m.name} reaches level {m.level}." for m in members(person) if m.level > before.get(m.id, m.level)]
    for line in out:
        _push(person, line)
    return out


def levels(person) -> dict:
    return {m.id: m.level for m in members(person)}


def share_biomass(person, kills: list[tuple]) -> float:
    """`kills` is [(bio-mass of the foe, [ids of those who took a share], the player's multiplier)]: each living sharer takes an even part, the player's own times its punch-up bonus, a member's kept on the
    member. Returns what the player took."""
    mine = 0.0
    by_id = {m.id: m for m in members(person)}
    for amount, sharers, mult in kills:
        if not sharers:
            continue
        part = amount / len(sharers)
        for sid in sharers:
            if sid == person.id:
                mine += part * mult
            elif sid in by_id:
                by_id[sid].biomass += part
    return mine


def rest(world, content, person, heal_share: float | None = None, mana_share: float | None = None) -> None:
    """The members rest as the player does: all of it (no share given: a night's sleep) or a share of the most they can have (an hour's rest)."""
    from .healing import heal, wounds
    from .mana import pool
    for m in members(person):
        if m.power <= 0:
            continue
        if heal_share is None:
            m.hp = -1.0
        else:
            _, most = wounds(world, m)
            heal(world, m, heal_share * most)
        full = pool(world, m)
        m.mp = full if mana_share is None else min(full, (full if m.mp < 0 else m.mp) + mana_share * full)


def recover(world, person, share: float) -> None:
    """A beat's mending for each member, as the world's own pass gives it to everyone (combat.recover_wounds): a share of the most it can have, never past full. A member who never was hurt is full already."""
    from .combat import combatant_of_person
    for m in members(person):
        if m.hp < 0 or m.power <= 0:
            continue
        full = combatant_of_person(world, m).max_hp
        if m.hp < full:
            m.hp = min(full, m.hp + share * full)


def regen(world, content, person, amount: float) -> None:
    """A beat's mana back for each member, as the world's own pass gives it to everyone (mana.regenerate)."""
    from .mana import pool
    for m in members(person):
        if m.mp >= 0:
            m.mp = min(pool(world, m), m.mp + amount)


# --- what the page shows ---------------------------------------------------------------------------------------------------------------

def _row(world, content, m, full: bool) -> dict:
    from .healing import wounds
    from .mana import pool
    from . import monster_player
    from .playerview import growth_grades
    hp, most = wounds(world, m)
    stage = monsters.current_stage(content, m) or {}
    row = {"id": m.id, "name": m.name, "line": m.monster_line, "line_label": monster_player.line_label(content, m.monster_line), "stage": m.stage,
           "stage_label": monster_player.species_name(content, m), "rating": stage.get("rating", ""), "level": m.level, "art": art_of(m),
           "hp": round(hp), "max_hp": round(most), "mp": round(m.mp if m.mp >= 0 else pool(world, m)), "max_mp": round(pool(world, m)), "hurt": hp < most - 1e-6}
    if full:
        sp = monster_player.species_view(world, content, m)
        parts = [{"slot": s["label"], "label": s["part"]["label"], "text": s["part"]["text"]} for s in monster_player.mutations_view(world, content, m)["slots"] if s["part"]]
        nxt = next((c for c in sp["choices"]), None)
        row.update({"row": sp["row"], "description": sp["description"], "xp": round(m.xp), "biomass": round(m.biomass, 1), "evolutions": sp["evolutions"],
                    "parts": parts, "skills": [{"label": s["label"], "description": s["description"], "learned": s["learned"], "level": s["level"]} for s in sp["skills"] if s["learned"]],
                    "stats": {k: round(v, 1) for k, v in m.stats.items()}, "growth": growth_grades(content, m),
                    "next": ({"label": nxt["label"], "ready": nxt["ready"], "missing": nxt["missing"]} if nxt else None)})
    return row


def card(world, content, person) -> dict:
    """The pack as the Depths' main screen and the Pack window show it: the room (`size` of `cap`), the members, why a recruit would be turned away, and the last news."""
    from . import monster_player
    n, most = len(members(person)), cap(content, person)
    return {"size": n, "cap": most, "rating": rating_of(content, person), "full": n >= most, "over": n > most, "members": [_row(world, content, m, False) for m in members(person)],
            "empty": ((content.config.get("depths") or {}).get("text") or {}).get("pack_empty", "") if not n else "",
            "refusal": room_refusal(content, person), "log": list(person.depths.get("pack_log") or [])[::-1]}


def view(world, content, person) -> dict:
    """The Pack window: the card, with each member in full (species, parts, skills, what its next evolution wants)."""
    out = card(world, content, person)
    out["members"] = [_row(world, content, m, True) for m in members(person)]
    out["text"] = ((content.config.get("depths") or {}).get("text") or {}).get("pack", "")
    out["sizes"] = [{"rating": r, "size": s} for r, s in {**DEFAULT_SIZE, **(_cfg(content).get("size") or {})}.items()]
    return out
