"""The result of a dungeon run, told to the player who led it (docs/GUIDANCE_G8.md, item 5).

Built on read from the run's own record (expedition.run keeps it in world.expeditions) and the character's rank now. Nothing here changes the
world, and nothing is stored. It carries what a player cares about, in plain words: whether the run was cleared, what it paid (coin, experience,
loot, chests), who fell or was hurt, and how far the next rank is. It carries no hit points and no power numbers.
"""
from __future__ import annotations

import string

from . import counter, ranks
from . import help as help_text


def _name(content, record: dict) -> str:
    if record.get("trial"):   # a goddess's trial (trials.py): the words are content's
        return ((content.config.get("trials") or {}).get("text") or {}).get("name", "Her trial")
    if record.get("halls"):   # a floor of the Proving Halls, or a fight in them (halls.py)
        return "a fight in the Halls" if record["halls"]["what"] == "fight" else f"floor {record['halls']['number']} of the Proving Halls"
    if record.get("depths"):   # a floor of the Depths, or a warden's hall (depths.py)
        rank = record["depths"]["rank"]
        return f"the {rank} warden's hall" if record["depths"]["what"] == "warden" else f"the {rank} floor of the Depths"
    theme = content.dungeons["themes"].get(record.get("theme"), {})
    return string.capwords(theme.get("label", str(record.get("theme", "")).replace("_", " ")))


def _plural(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


def rank_progress(content, person, record: dict) -> dict:
    """Where the character stands on the guild's ladder after this run: {"rank", "clears", "needed", "next", "promoted", "line"}."""
    need = content.config["ranks"]["clears_to_promote"]
    order = ranks.letters(content)
    i = order.index(person.rank)
    promoted = any(person.name in line and "promoted" in line for line in record.get("log", []))
    nxt = order[i + 1] if i + 1 < len(order) else ""
    if promoted:
        line = f"The guild promotes you to rank {person.rank}."
    elif not nxt:
        line = f"You hold the guild's highest rank, {person.rank}."
    elif record.get("outcome") == "cleared" and record.get("dungeon_rank") != person.rank:
        line = f"That was a rank {record['dungeon_rank']} dungeon. Only dungeons of your own rank, {person.rank}, count toward rank {nxt}."
    else:
        left = max(0, need - person.clears)
        line = f"Clear {left} more rank {person.rank} dungeon{'' if left == 1 else 's'} to reach rank {nxt}."
    return {"rank": person.rank, "clears": person.clears, "needed": need, "next": nxt, "promoted": promoted, "line": line}


def summary(world, content, person, record: dict) -> dict:
    """{"dungeon", "rank", "outcome" (cleared | retreated | wiped | other), "title", "rooms": {"cleared", "seen"}, "coin" (the character's own share), "xp"
    (the character's own), "loot": [{"label", "amount"}], "kept" (carried out in the pack; else left with the market), "chests": {"opened", "skipped", "items": [text]},
    "fell": [names downed], "died": [names], "hurt": [names left wounded], "rank": rank_progress(...), "lines": [the same, as sentences]}."""
    name = _name(content, record)
    outcome = record.get("outcome") or "other"
    coin = float((record.get("coin_by") or {}).get(person.id, 0.0))
    xp = float((record.get("xp_by") or {}).get(person.id, 0.0))
    extra = float((record.get("xp_bonus") or {}).get(person.id, 0.0))   # of it, what the punch-up bonus added (xp_rules.punch_up_mult)
    bonus = xp / (xp - extra) if 0 < extra < xp else 1.0
    from . import xp_rules
    bonus_text = xp_rules.punch_up_text(bonus)
    loot = [{"label": counter.label(item), "amount": round(amount, 1)} for item, amount in sorted((record.get("loot") or {}).items()) if amount > 1e-9]
    rooms = record.get("rooms") or []
    opened = sum((r.get("chests") or {}).get("opened", 0) for r in rooms)
    skipped = sum((r.get("chests") or {}).get("skipped", 0) for r in rooms)
    # the pieces the party won from its chests (loot.py): "Iron martial weapon +1 (you)", "... (Jornel)"; a piece no one wanted is left behind
    items = [f"{w['label']} ({'you' if w['winner'] == person.id else w['winner_name']})" for w in record.get("won", [])]
    fell = [n for n in record.get("downed", []) if n != person.name and n not in record.get("died", [])]
    me_down = person.name in record.get("downed", []) and person.name not in record.get("died", [])
    died = list(record.get("died", []))
    hurt = [n for n in record.get("hurt", []) if n != person.name]
    me_hurt = person.name in record.get("hurt", [])
    progress = rank_progress(content, person, record) if person.id in (record.get("coin_by") or {}) else None

    title = {"cleared": f"Cleared {name}.", "retreated": f"You pulled out of {name}.", "wiped": f"The party was beaten in {name}."}.get(outcome, f"{name}: {outcome}.")
    depths = record.get("depths")
    hall = record.get("halls")
    if hall:   # a floor of the Proving Halls, or a fight in them
        title = ({"cleared": f"Floor {hall['number']} is clear." + (" The gate is open: you may leave, or go on." if hall.get("gate") else " Rest, then go on."), "wiped": f"Floor {hall['number']} beat you."}
                 if hall["what"] == "floor" else {"cleared": "You win the fight.", "wiped": "The fight beat you."}).get(outcome, f"{name}: {outcome}.")
    trial = record.get("trial")
    if trial:   # a goddess's trial pays nothing and sends no one down: the card says how it went, and how long they were away
        words = (content.config.get("trials") or {}).get("text") or {}
        title = words.get("won", "You have passed her trial") if trial.get("passed") else words.get("lost", "She has cast you out of her trial")
    if depths:   # a labyrinth's run: the floor, or the warden who keeps the way down
        title = {"floor": {"cleared": f"The {depths['rank']} floor is clear for today.", "retreated": f"You went back to the rest area.", "wiped": f"The {depths['rank']} floor beat you."},
                 "warden": {"cleared": "The warden falls." + (" The way to the surface is open." if record.get("emerged") else f" The way down to the {record['opened']} floor is open." if record.get("opened") else ""),
                            "retreated": "You turned back.", "wiped": "The warden beat you."}}[depths["what"]].get(outcome, f"{name}: {outcome}.")
    lines = [title]
    if outcome == "wiped" and not died:
        lines.append("Everyone was carried out alive.")
    paid = []
    if coin >= 0.05:
        paid.append(f"{counter.amount(coin)} coin")
    if xp >= 0.5:
        paid.append(f"{counter.amount(xp)} experience" + (f" ({bonus_text})" if bonus_text else ""))
    biomass = float(record.get("biomass") or 0.0)
    if depths:   # nothing underground pays coin: experience and bio-mass are the reward
        if biomass >= 0.05:
            paid.append(f"{counter.amount(biomass)} bio-mass")
        lines.append("You got " + " and ".join(paid) + "." if paid else "You got no experience or bio-mass from it.")
    else:
        lines.append("You got " + " and ".join(paid) + "." if paid else "You got no coin or experience from it.")
    crew = [c for c in (record.get("pack") or []) if not c.get("died")]   # a monster's pack (monster_pack.py): what each member who came back earned
    paid_crew = [f"{c['name']} earned {counter.amount(c['xp'])} experience" for c in crew if c.get("xp", 0.0) >= 0.5]
    if paid_crew:
        lines.append(", ".join(paid_crew) + ".")
    if loot:
        lines.append(("You carry out " if record.get("kept") else "The market takes ") + ", ".join(f"{l['label'].lower()} x{counter.amount(l['amount'])}" for l in loot) + ".")
    if opened or skipped:
        lines.append(f"You opened {_plural(opened, 'chest')}" + (f" and left {skipped} shut." if skipped else ".") + (f" Won: {', '.join(items)}." if items else ""))
    if died:
        lines.append(f"{', '.join(died)} did not come back.")
    if fell or me_down:
        who = (["You"] if me_down else []) + fell
        lines.append(f"{' and '.join([', '.join(who[:-1]), who[-1]] if len(who) > 1 else who)} fell and {'were' if len(who) > 1 or me_down else 'was'} carried out.")
    if hurt or me_hurt:
        who = (["You"] if me_hurt else []) + hurt
        lines.append(f"{' and '.join([', '.join(who[:-1]), who[-1]] if len(who) > 1 else who)} {'are' if len(who) > 1 or me_hurt else 'is'} hurt. Rest or mend before the next one.")
    if hall and hall["what"] == "floor" and outcome == "cleared":
        if hall.get("share", 1.0) < 0.999:
            lines.append(f"You have cleared this floor before this week: it paid {round(hall['share'] * 100)} percent of its experience and coin.")
        if hall.get("prize"):
            lines.append("The boss's prize: " + ", ".join(p["label"] for p in hall["prize"]) + ".")
        if hall.get("complete"):
            lines.append("You have cleared the Proving Halls.")
    if hall:
        progress = None
    if progress is not None:
        lines.append(progress["line"])
    if outcome == "cleared" and progress is not None and person.clears == 1 and not progress["promoted"]:
        first = help_text.first_hour_line(content, "after_first_clear")  # said on the card of the first clear
        if first:
            lines.append(first)
    away = record.get("away")
    gone = None
    if away:  # "While you were away": how long the world went on without them, and what it did (instance.news_while_away)
        from . import costs, schedule
        gone = {"beats": away["beats"], "label": costs.duration_label(away["beats"], content),
                "from": schedule.calendar_at(away["entered"], content).label, "to": schedule.calendar_at(away["returned"], content).label,
                "news": list(away.get("news") or [])}
        lines.insert(1, f"You were away {gone['label']}.")
    if depths:
        progress = None
    return {"dungeon": name, "rank": record.get("dungeon_rank", ""), "outcome": outcome, "title": title, "away": gone, "biomass": round(biomass, 1), "depths": bool(depths), "halls": hall or None, "trial": bool(trial),
            "rooms": {"cleared": record.get("rooms_cleared", 0), "seen": len([r for r in rooms if r.get("kind") != "start"])}, "coin": round(coin, 1), "xp": round(xp, 1), "xp_bonus": round(bonus, 2), "xp_bonus_text": bonus_text,
            "loot": loot, "kept": bool(record.get("kept")), "chests": {"opened": opened, "skipped": skipped, "items": items}, "fell": fell + (["You"] if me_down else []),
            "died": died, "pack": list(record.get("pack") or []), "hurt": hurt + (["You"] if me_hurt else []), "rank_progress": progress, "lines": lines, "beat": record.get("cycle", 0)}
