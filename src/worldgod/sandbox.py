"""The dungeon sandbox: make dungeons on their own, with no world, and see what they are like.

Use it to tune strength and treasure before any dungeon meets a party:
    python simulate.py dungeon --theme undead --spend 30 --seed demo --count 3
"""
from __future__ import annotations

from .dungeon import generate


def describe(dungeon) -> list[str]:
    """A readable layout of one dungeon: its strength, treasure, and each room in order."""
    lines = [
        f"{dungeon.id}: {dungeon.theme} dungeon, spend {dungeon.spend:g}, strength {dungeon.strength:.2f}, "
        f"treasury {dungeon.treasury:.1f} coin, {len(dungeon.rooms)} rooms",
    ]
    for number, room in enumerate(dungeon.rooms, start=1):
        if room.kind == "encounter":
            detail = f"{room.label}: hp {room.hp:.1f}, attack {room.attack:.1f}, armour {room.armour:.1f}"
            if room.loot:
                detail += ", drops " + ", ".join(f"{k} x{v}" for k, v in room.loot.items())
        elif room.kind == "boss":
            detail = f"BOSS {room.label}: hp {room.hp:.1f}, attack {room.attack:.1f}, armour {room.armour:.1f}"
        elif room.kind == "trap":
            detail = f"trap: {room.damage:.1f} damage to each member of the party"
        elif room.kind == "camp":
            detail = "camp: a safe place to rest"
        else:
            detail = "treasure room"
        for add in getattr(room, "adds", ()):
            detail += f"; with {add.label}: hp {add.hp:.1f}, attack {add.attack:.1f}"
        if room.coin:
            detail += f" (coin {room.coin:.1f})"
        lines.append(f"  {number:2d}. {detail}")
    return lines


def run(content, theme: str, spend: float, seed: str, count: int) -> str:
    """Make `count` dungeons of a theme from one seed and describe them. Each gets its own id, so each is different."""
    if theme not in content.dungeons["themes"]:
        known = ", ".join(sorted(content.dungeons["themes"]))
        raise SystemExit(f"unknown theme {theme!r}. Known themes: {known}")
    out: list[str] = []
    for index in range(count):
        dungeon = generate(content, theme, spend, seed, dungeon_id=f"{theme}-{index + 1}")
        out.extend(describe(dungeon))
        out.append("")
    return "\n".join(out)


def party_trials(content, theme: str, spend: float, seed: str, size: int, level: int, runs: int,
                 potions: int = 0, camp_kit: bool = False, rank: str = "F") -> str:
    """Send a party through the same kind of dungeon many times, each time in a fresh world, and report the outcomes.

    The party is the `size` combat-caste people of the region that has the most of them, raised to `level`.
    Each member carries `potions` healing potions, and a camp kit if `camp_kit` is set.
    """
    from collections import Counter
    from .content import build_world
    from .dungeon_ops import create
    from .expedition import form_party, run
    from .character import initialise
    import random

    if theme not in content.dungeons["themes"]:
        raise SystemExit(f"unknown theme {theme!r}")
    outcomes: Counter = Counter()
    rooms, coin, downed, died, lines = [], [], [], [], []
    rank_text = "?"
    for i in range(runs):
        world = build_world(content, f"{seed}:trial{i}")
        by_region: dict[str, list] = {}
        for n in sorted(world.npcs.values(), key=lambda p: p.id):
            if content.classes[n.cls].get("caste") == "combat" and world.regions[n.region].owner in world.factions:
                by_region.setdefault(n.region, []).append(n)
        if not by_region:
            raise SystemExit("no combat-caste people to form a party")
        region = max(sorted(by_region), key=lambda r: len(by_region[r]))
        members = by_region[region][:size]
        for m in members:  # levelled the way the world levels people: their stats grow with the class
            initialise(m, content.classes[m.cls], world, content, level)
            m.rank = rank
            if potions:
                m.inventory[content.config["combat"]["potion_item"]] = potions
            if camp_kit:
                m.inventory[content.config["combat"]["camp_item"]] = 1
        dungeon = create(world, content, "dungeon_god", theme, spend, seed, created=0)
        rank_text = dungeon.rank
        party = form_party(world, content, [m.id for m in members])
        rng = random.Random(f"{seed}:trial{i}:run")
        record = run(world, content, dungeon, party, rng, cycle=1)
        outcomes[record["outcome"]] += 1
        rooms.append(record["rooms_cleared"])
        coin.append(record["coin"])
        downed.append(len(record["downed"]))
        died.append(len(record["died"]))
        if i == 0:
            lines.append(f"first run in full:")
            lines.extend("  " + line for line in record["log"])
    total = runs or 1
    kit = [f"{potions} potions" if potions else "", "camp kit" if camp_kit else ""]
    kit_text = ", ".join(k for k in kit if k) or "no potions or camp kit"
    out = [
        f"{runs} runs: {theme} dungeon, spend {spend:g}, party of {size} at level {level}, rank {rank}, "
        f"with {kit_text}; the dungeon is rank {rank_text}",
    ]
    for key in ("cleared", "retreated", "wiped", "refused"):
        out.append(f"  {key:10s} {outcomes.get(key, 0) / total:6.1%}")
    out.append(f"  rooms cleared on average {sum(rooms) / total:.1f}")
    out.append(f"  coin paid on average {sum(coin) / total:.1f}")
    out.append(f"  people downed on average {sum(downed) / total:.2f}, died {sum(died) / total:.2f}")
    out.extend(lines)
    return "\n".join(out)


def campaign(content, theme: str, spend: float, seed: str, size: int, level: int, rank: str, attempts: int) -> str:
    """One party tries the same dungeon again and again. Between attempts it rests fully (as at the guild) and the
    experience it earned is applied, so it grows stronger. It stops when the dungeon is cleared, the party is dead,
    or it has made `attempts` tries. This is the retreat-and-retry loop, run without a cycle."""
    import random
    from .character import initialise
    from .content import build_world
    from .cycle import _grant_xp
    from .dungeon_ops import create
    from .expedition import form_party, run
    from .gear import worn

    world = build_world(content, f"{seed}:campaign")
    by_region: dict[str, list] = {}
    for n in sorted(world.npcs.values(), key=lambda p: p.id):
        if content.classes[n.cls].get("caste") == "combat" and world.regions[n.region].owner in world.factions:
            by_region.setdefault(n.region, []).append(n)
    if not by_region:
        raise SystemExit("no combat-caste people to form a party")
    region = max(sorted(by_region), key=lambda r: len(by_region[r]))
    members = by_region[region][:size]
    for m in members:
        initialise(m, content.classes[m.cls], world, content, level)
        m.rank = rank
    dungeon = create(world, content, "dungeon_god", theme, spend, seed, created=0)
    dungeon.expires = 10**9  # the campaign, not the clock, decides when it ends
    party = form_party(world, content, [m.id for m in members])
    lines = [f"campaign: {theme} dungeon, rank {dungeon.rank}, spend {spend:g}; party of {len(members)} "
             f"at level {level}, rank {rank}"]
    result = "not cleared"
    for attempt in range(1, attempts + 1):
        alive = [m for m in members if m.power > 0]
        if not alive:
            result = "the party is dead"
            break
        party.members = [m.id for m in alive]
        record = run(world, content, dungeon, party, random.Random(f"{seed}:campaign:{attempt}"), cycle=attempt)
        _grant_xp(world, content, attempt)
        levels = ", ".join(f"{m.name} {m.level}" for m in members if m.power > 0) or "none"
        lines.append(f"  attempt {attempt:2d}: {record['outcome']:9s} {record['rooms_cleared']} rooms, "
                     f"{record['xp'] / max(1, len(members)):.0f} xp each, died {len(record['died'])} | levels: {levels}")
        if record["outcome"] == "cleared":
            result = f"cleared on attempt {attempt}"
            break
        if record["outcome"] == "refused":
            result = "refused: the party's rank is below the dungeon's"
            break
        for m in members:  # rest fully at the guild between attempts
            if m.power > 0:
                m.hp = -1.0
    lines.append(f"{result}; {sum(1 for m in members if m.power <= 0)} of {len(members)} died; "
                 f"final levels {', '.join(f'{m.name} {m.level}' for m in members if m.power > 0) or 'none'}")
    return "\n".join(lines)
