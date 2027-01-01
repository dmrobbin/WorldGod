"""Dungeons: generated labyrinths of monsters and treasure, each built around a boss.

A god spends power to make a dungeon. The spend sets its strength (how tough its monsters and boss are) and its
treasury (what the loot is worth). The layout comes from a seed, so the same spend and seed always give the same
dungeon. Nothing here touches the world: placing, discovering and clearing dungeons is elsewhere.

Layout: a map of square rooms on a grid (maps.py): a start room, the ordinary rooms, and the end zone, where the boss waits. The start room is
room 0 and holds nothing; it is in addition to the rooms the dungeon is sized by. Rooms before the boss are drawn by weight from room_weights,
except that the middle of them is a safe room (a camp), so a party that is hurt has somewhere to recover. Three rules then hold of every layout
(`min_fights`, `max_camps` in config.yaml): no safe room before the first fight, at most `max_camps` safe rooms, and at least `min_fights` fights, the
boss's and a castle's guard rooms counted. A layout that breaks one has rooms turned into fights (or into treasure, for too many safe rooms) from a
random stream of its own, so a layout that already kept the rules is the one it always was.
A room can hold a mix (`map` in config.yaml): a monster room may also have a trap and treasure, a trap room treasure, a treasure room a trap. A party
meets them in that order, the trap first and the treasure last. The mixes are drawn from a stream of their own.
Monsters near the boss are tougher than those at the entrance (`ramp`). Every monster and the boss gives
experience when it falls, scaled by strength.

Labyrinth rooms: a theme's `room_monsters` (and its `boss`) may name a line monster instead of a flat-number one: "line/stage", or "line/stage@level"
(a boss: {line, stage, level}). The room then carries `line`, `stage` and `level`, and its foe is built the way a hunt builds a creature
(`wild._template`: the stage's stats, skills, passives, armour and body parts at that level; `combat.combatant_of_monster`). The room's own hp, attack,
armour and speed are what that creature has, so a room of several foes can be made weaker by `foe_scale` as any room is, and its experience and loot are
what a hunt of the same creature pays (`wild.stage_xp`, `wild.stage_drops`). A line room is not made stronger by the dungeon's strength or its ramp: its
level is its strength. A theme of line rooms is a labyrinth theme (content/dungeons.yaml `labyrinth_themes`, never drawn by a god): see docs/LABYRINTHS.md.

Foes: a monster room is one monster and, by the dungeon's rank, some others that stand with it (`foes` in config.yaml). A boss room is
the boss and its retinue. When a room holds several, each is weaker than a lone monster would be (`foe_scale`), so the room is about as hard as
before, and each gives a share of the experience and loot. The extra foes are drawn from their own random stream, so the layout of the rooms is the
one a dungeon had before foes were added.

A dungeon of rank C or higher ends in a castle: sealed rooms before the boss. Once a party enters the first of them,
it cannot retreat. The castle holds guards who carry extra loot, and a vault that holds the largest share of the
treasure. The boss waits at the end of it.
"""
from __future__ import annotations

import random

from . import ranks
from .model import Dungeon, Room


def strength_of(cfg: dict, spend: float) -> float:
    """1.0 for the reference spend, more for more power, with diminishing returns."""
    return (max(spend, 0.0) / cfg["reference_spend"]) ** cfg["strength_exponent"]


def spend_for(cfg: dict, strength: float) -> float:
    """The spend that makes a dungeon of this strength. The inverse of strength_of."""
    return cfg["reference_spend"] * max(strength, 0.0) ** (1.0 / cfg["strength_exponent"])


def treasure_of(cfg: dict, spend: float) -> float:
    """The coin a dungeon holds for its loot."""
    return cfg["reference_treasure"] * (max(spend, 0.0) / cfg["reference_spend"]) ** cfg["reward_exponent"]


def room_count(cfg: dict, strength: float, rng: random.Random) -> int:
    """How many rooms, including the boss room. Stronger dungeons are bigger, with a little chance on top."""
    base = cfg["base_rooms"] + cfg["rooms_per_strength"] * (strength - 1.0)
    count = int(round(base)) + rng.randint(0, 1)
    return max(2, cfg.get("min_fights", 1), min(cfg["max_rooms"], count))  # at least min_fights rooms, so there is room for that many fights, the boss's included


def is_castle(content, rank: str) -> bool:
    """Dungeons of this rank or higher have a castle."""
    return ranks.index(content, rank) >= ranks.index(content, content.config["castle"]["min_rank"])


def is_line_entry(mid: str) -> bool:
    """Whether a theme's monster entry names a line monster ("line/stage" or "line/stage@level") and not a flat-number one."""
    return "/" in mid


def line_entry(content, mid) -> tuple[str, str, int | None]:
    """(line id, stage id, level or None) of a line entry: a "line/stage[@level]" string or a {line, stage, level} dict (a boss). None for the level asks for
    the stage's own (the level its `requires` names, or 1 for a line's first stage). Raises KeyError for a line or stage the content does not have."""
    if isinstance(mid, dict):
        line_id, stage_id, level = mid["line"], mid["stage"], mid.get("level")
    else:
        text, _, at = mid.partition("@")
        line_id, _, stage_id = text.partition("/")
        level = int(at) if at else None
    stages = content.monsters[line_id]["stages"]
    if not any(st["id"] == stage_id for st in stages):
        raise KeyError(f"the line {line_id} has no stage {stage_id}")
    return line_id, stage_id, (None if level is None else max(1, int(level)))


def stage_rating(content, room) -> str:
    """The rating (F to A) of the stage a labyrinth's room holds; "" for a flat-number room."""
    if not getattr(room, "line", ""):
        return ""
    return next((st.get("rating", "") for st in content.monsters[room.line]["stages"] if st["id"] == room.stage), "")


def _line_room(content, mid, kind: str = "encounter", level: int | None = None) -> Room:
    """A room whose foe is a line's stage at a level (the entry's own, else `level`, else the stage's own), with the stats, experience and loot that creature
    has (see the module's words). Its experience and loot are a lone creature's: `_scale_room` shares them when it stands with others."""
    from . import wild
    line_id, stage_id, at = line_entry(content, mid)
    stages = content.monsters[line_id]["stages"]
    index = next(i for i, st in enumerate(stages) if st["id"] == stage_id)
    stage = stages[index]
    level = at or level or max(1, int((stage.get("requires") or {}).get("level", 1)))
    made = wild._template(content, line_id, index, level)
    rating = stage.get("rating") or "F"
    return Room(kind=kind, label=stage.get("label", stage_id), hp=made.max_hp, attack=made.attack, armour=made.armour, speed=made.speed,
                loot=wild.stage_drops(content, line_id, stage_id, rating), xp=wild.stage_xp(content, level, rating),
                line=line_id, stage=stage_id, level=level, row=made.row)


def _monster_room(theme_monsters: dict, mid: str, scale: float, strength: float, content=None, level: int | None = None) -> Room:
    if is_line_entry(mid):
        return _line_room(content, mid, "encounter", level)  # a labyrinth's room: its level is its strength
    m = theme_monsters[mid]
    # strength raises hit points and attack; armour stays as the monster's own, so a stronger dungeon is not
    # one that cannot be hurt at all
    return Room(kind="encounter", label=m["label"], hp=m["hp"] * scale, attack=m["attack"] * scale,
                armour=m["armour"], speed=m["speed"], loot=dict(m.get("loot", {})),
                xp=m.get("xp", 0) * strength)


def foes_of(room) -> list:
    """Every foe in a room that holds monsters: its own monster first, then the ones that stand with it. A room of any other kind has none.
    (A room from a save made before foes were added has no `adds`.)"""
    return [room, *getattr(room, "adds", ())] if room.kind in ("encounter", "boss") else []


def has_trap(room) -> bool:
    """Whether a room has a trap: a trap room, or any other room that also holds one (its `damage`)."""
    return room.kind == "trap" or room.damage > 0


def has_hoard(room) -> bool:
    """Whether a room has treasure lying in it for the party to take: a treasure room, or any other room that also holds some (a boss's coin is not this:
    it is paid when the boss falls). A room made before maps has no `hoard`."""
    return room.kind == "treasure" or bool(getattr(room, "hoard", False))


def foe_names(labels: list[str]) -> list[str]:
    """The names a fight gives a room's foes, one for each label, in order: each is capitalised, and a name that two or more foes share gets a letter
    ("Giant Spider A", "Giant Spider B"), so every foe can be told apart."""
    names = [" ".join(w[:1].upper() + w[1:] for w in label.split(" ")) for label in labels]
    counts = {n: names.count(n) for n in names}
    seen: dict[str, int] = {}
    out = []
    for n in names:
        if counts[n] > 1:
            seen[n] = seen.get(n, 0) + 1
            n = f"{n} {chr(64 + seen[n])}"
        out.append(n)
    return out


def _scale_room(room: Room, share: dict) -> None:
    """Make a foe weaker, or poorer, by the share a foe_scale entry gives ({hp, attack, reward}): its hit points and attack, and the experience and
    loot it gives."""
    room.hp *= share["hp"]
    room.attack *= share["attack"]
    room.xp *= share["reward"]
    room.loot = {k: round(v * share["reward"], 3) for k, v in room.loot.items()}


def _scale_for(table: dict, count: int) -> dict:
    """The foe_scale entry for a room of this many foes (the largest entry the table has, for more)."""
    return table[str(min(count, max(int(k) for k in table)))]


def add_foes(cfg: dict, theme: dict, monsters: dict, room: Room, lead: str | None, rank: str, scale: float, strength: float, rng: random.Random,
             content=None, level: int | None = None) -> None:
    """Give a monster room (or a boss room) the foes that stand with it, and make the group weaker to match. `lead` is the monster the room was made
    from (None for a boss: its retinue is `boss_adds`, or else the theme's room monsters). Each add is that monster again or, by `mixed_chance`, a
    different one from the pool. Does nothing when the dungeon's rank gives this kind of room no adds."""
    foes_cfg = cfg["foes"]
    boss = room.kind == "boss"
    low, high = foes_cfg["boss" if boss else "encounter"][rank]
    wanted = rng.randint(low, high)
    if wanted <= 0:
        return
    pool = (theme.get("boss_adds") or theme["room_monsters"]) if boss else theme["room_monsters"]
    mids: list[str] = []
    for _ in range(wanted):
        if lead is None:
            lead = rng.choice(pool)  # a boss's first add: the retinue's kind
            mids.append(lead)
        elif rng.random() < foes_cfg["mixed_chance"]:
            others = [m for m in pool if m != lead]
            mids.append(rng.choice(others) if others else lead)
        else:
            mids.append(lead)
    share = _scale_for(foes_cfg["foe_scale"], len(mids) + 1)
    for mid in mids:
        add = _monster_room(monsters, mid, scale, strength, content, level)
        _scale_room(add, share)
        room.adds.append(add)
    _scale_room(room, _scale_for(foes_cfg["boss_foe_scale" if boss else "foe_scale"], len(mids) + 1))


def _scale_at(cfg: dict, strength: float, index: int, count: int) -> float:
    """How much stronger than a standard room the room at this place is: nothing at the entrance, `ramp` more near the boss."""
    depth = index / max(1, count - 2)  # 0 at the entrance, nearly 1 at the boss
    return strength * (1 + cfg["ramp"] * depth)


def _keep_the_rules(content, cfg: dict, theme: dict, monsters: dict, rooms: list, safe: int, count: int, strength: float, rank: str, stream: str,
                    level: int | None = None) -> None:
    """Make the rooms before the boss keep the layout rules (see the module's words), in place. Rooms are turned into encounters (drawn from the theme's
    room monsters, with their foes, on a random stream of their own) or, for a surplus of safe rooms, into treasure rooms."""
    fix, fix_foes = random.Random(stream), random.Random(stream + ":foes")

    def fight_at(index: int) -> None:
        scale = _scale_at(cfg, strength, index, count)
        mid = fix.choice(theme["room_monsters"])
        rooms[index] = _monster_room(monsters, mid, scale, strength, content, level)
        add_foes(cfg, theme, monsters, rooms[index], mid, rank, scale, strength, fix_foes, content, level)

    camps = [i for i, r in enumerate(rooms) if r.kind == "camp"]
    if camps and not any(r.kind == "encounter" for r in rooms[:camps[0]]):
        fight_at(camps[0] - 1 if camps[0] > 0 else 0)  # the room just before the first safe room becomes its fight (or the safe room itself, if it is first)
    camps = [i for i, r in enumerate(rooms) if r.kind == "camp"]
    for i in sorted(camps, key=lambda i: (i != safe, i))[cfg.get("max_camps", len(camps)):]:
        rooms[i] = Room(kind="treasure", label="a treasure room")  # too many safe rooms: the surplus ones (never the middle one) hold treasure
    guards = content.config["castle"]["guard_rooms"] if is_castle(content, rank) else 0
    need = cfg.get("min_fights", 0) - 1 - guards - sum(r.kind == "encounter" for r in rooms)  # the boss is a fight too
    for kind in ("trap", "treasure", "camp"):  # the rooms that cost the party least come first
        for i, r in enumerate(rooms):
            if need > 0 and r.kind == kind:
                fight_at(i)
                need -= 1


def _mix_rooms(cfg: dict, rooms: list, strength: float, count: int, rng: random.Random) -> None:
    """Give some rooms a second thing to meet, in place: a monster room may also have a trap and treasure, a trap room treasure, a treasure room a trap.
    The sealed rooms and the safe room stay as they are. Drawn from a stream of its own, so the rooms themselves are the ones they were."""
    mix = cfg.get("map") or {}
    trap_chance, treasure_chance = float(mix.get("trap_chance", 0.25)), float(mix.get("treasure_chance", 0.2))
    for index, room in enumerate(rooms):
        if room.locked or room.kind == "camp":
            continue
        damage = cfg["trap_damage"] * _scale_at(cfg, strength, index, count) * float(mix.get("trap_share", 1.0))
        if room.kind in ("encounter", "treasure") and rng.random() < trap_chance:
            room.damage = damage
        if room.kind in ("encounter", "trap") and rng.random() < treasure_chance:
            room.hoard = True


def boss_mutations(content, cfg: dict, boss: dict, rng: random.Random) -> list[str]:
    """The body-part mutations a boss has grown: config dungeons.boss_mutations.count of them, each from a different body slot, drawn from the
    families its theme names (`mutation_families`) and the tiers the config allows. The ids, in the order grown."""
    want = cfg.get("boss_mutations") or {}
    families = set(boss.get("mutation_families") or [])
    if not want or not families:
        return []
    pool = [mid for mid, spec in sorted(content.mutations.items()) if spec.get("family") in families and spec.get("tier", 1) in want["tiers"] and not spec.get("exclusive")]   # an exclusive part is grown only by its own stage
    rng.shuffle(pool)
    count = rng.randint(*want["count"])
    chosen, slots = [], set()
    for mid in pool:
        slot = content.mutations[mid]["slot"]
        if slot not in slots:
            slots.add(slot)
            chosen.append(mid)
        if len(chosen) == count:
            break
    return chosen


def theme_of(content, theme_id: str) -> dict:
    """A theme by id: one of the world's dungeon themes, or a labyrinth theme (content/dungeons.yaml `labyrinth_themes`)."""
    data = content.dungeons
    return data["themes"][theme_id] if theme_id in data["themes"] else data["labyrinth_themes"][theme_id]


def generate(content, theme_id: str, spend: float, seed: str, dungeon_id: str,
             god: str = "", created: int = 0, foe_level: int | None = None) -> Dungeon:
    """Make a dungeon of the given theme. Deterministic for a given seed and dungeon id. `foe_level` is the level the theme's line monsters are built at
    when their entry names none (the stage's own level when this is None too); a flat-number theme ignores it."""
    cfg = content.config["dungeons"]
    castle_cfg = content.config["castle"]
    data = content.dungeons
    theme = theme_of(content, theme_id)
    monsters = data["monsters"]
    rng = random.Random(f"{seed}:dungeon:{dungeon_id}")
    foe_rng = random.Random(f"{seed}:dungeon:{dungeon_id}:foes")  # the extra foes, apart from the layout

    strength = strength_of(cfg, spend)
    rank = theme.get("rank") or ranks.rank_for_strength(content, strength)
    count = room_count(cfg, strength, rng)
    kinds = sorted(cfg["room_weights"])
    weights = [cfg["room_weights"][k] for k in kinds]
    treasure = treasure_of(cfg, spend)
    safe = (count - 1) // 2 if cfg.get("safe_room_before_boss", True) and count >= 3 else -1

    rooms: list[Room] = []
    for index in range(count - 1):  # every room before the boss
        scale = _scale_at(cfg, strength, index, count)
        kind = rng.choices(kinds, weights)[0]
        if index == safe:
            kind = "camp"  # a safe room, whatever the dice say
        if kind == "encounter":
            mid = rng.choice(theme["room_monsters"])
            rooms.append(_monster_room(monsters, mid, scale, strength, content, foe_level))
            add_foes(cfg, theme, monsters, rooms[-1], mid, rank, scale, strength, foe_rng, content, foe_level)
        elif kind == "trap":
            rooms.append(Room(kind="trap", label="a trap", damage=cfg["trap_damage"] * scale))
        elif kind == "camp":
            rooms.append(Room(kind="camp", label="a safe room"))
        else:
            rooms.append(Room(kind="treasure", label="a treasure room"))

    _keep_the_rules(content, cfg, theme, monsters, rooms, safe, count, strength, rank, f"{seed}:dungeon:{dungeon_id}:rules", foe_level)
    _mix_rooms(cfg, rooms, strength, count, random.Random(f"{seed}:dungeon:{dungeon_id}:mix"))

    vault_coin = 0.0
    if is_castle(content, rank):
        scale = strength * (1 + cfg["ramp"])
        for _ in range(castle_cfg["guard_rooms"]):  # sealed guard rooms: the monsters carry extra loot
            mid = rng.choice(theme["room_monsters"])
            guard = _monster_room(monsters, mid, scale, strength, content, foe_level)
            guard.locked = True
            add_foes(cfg, theme, monsters, guard, mid, rank, scale, strength, foe_rng, content, foe_level)
            for foe in foes_of(guard):  # every guard in the room carries the extra loot
                foe.loot = {k: v * castle_cfg["guard_loot"] for k, v in foe.loot.items()}
            rooms.append(guard)
        vault_coin = treasure * castle_cfg["vault_share"]
        rooms.append(Room(kind="treasure", label="the vault", coin=vault_coin, locked=True))

    boss = theme["boss"]
    boss_scale = strength * cfg["boss_scale"]
    if boss.get("line"):  # a labyrinth's boss: a line monster at a level, with the body parts of its stages (no mutations are drawn for it)
        at = foe_level
        if at is None and theme_id in data["themes"]:   # a world dungeon's boss built from a stage (T54): at the ladder level of the dungeon's rank, so it is as strong as the dungeon is
            at = int(content.config["monsters"]["ladder"].get(rank, 1))
        lead = _line_room(content, boss, "boss", at)
        lead.label, lead.locked = boss.get("label") or lead.label, is_castle(content, rank)
        rooms.append(lead)
    else:
        rooms.append(Room(kind="boss", label=boss["label"], hp=boss["hp"] * boss_scale,
                          attack=boss["attack"] * boss_scale, armour=boss["armour"],
                          speed=boss["speed"], loot=dict(boss.get("loot", {})),
                          xp=boss.get("xp", 0) * strength, locked=is_castle(content, rank)))
    add_foes(cfg, theme, monsters, rooms[-1], None, rank, strength * (1 + cfg["ramp"]), strength, foe_rng, content, foe_level)  # the boss's retinue
    if not boss.get("line"):
        rooms[-1].mutations = boss_mutations(content, cfg, boss, random.Random(f"{seed}:dungeon:{dungeon_id}:mutations"))

    # The rest of the treasure is shared out in full: half over the open treasure rooms, and the boss keeps the other
    # half. With no open treasure rooms the boss keeps all of it. The vault has already taken its share.
    rest = treasure - vault_coin
    open_treasure = [r for r in rooms if has_hoard(r) and not r.locked]
    if vault_coin > 0:
        # a castle: the boss takes half of what the vault leaves, and the rest goes to the open treasure rooms,
        # or into the vault when there are none, so the vault always holds the most
        boss_share = rest * 0.5
        spare = rest - boss_share
        if open_treasure:
            for room in open_treasure:
                room.coin = spare / len(open_treasure)
        else:
            rooms[[r.label for r in rooms].index("the vault")].coin += spare
    else:
        boss_share = rest * 0.5 if open_treasure else rest
        if open_treasure:
            per_room = rest * 0.5 / len(open_treasure)
            for room in open_treasure:
                room.coin = per_room
    rooms[-1].coin = boss_share

    from . import maps
    chain = len(rooms) - (count - 1) - 1  # the sealed rooms of a castle: they come before the boss
    layout = maps.build(random.Random(f"{seed}:dungeon:{dungeon_id}:map"), count - 1, chain, cfg.get("map"))
    rooms.insert(0, Room(kind="start", label="the entrance"))  # room 0: the map's start
    return Dungeon(id=dungeon_id, theme=theme_id, god=god, spend=spend, strength=strength, seed=seed,
                   rooms=rooms, treasury=treasure, created=created, rank=rank, layout=layout)
