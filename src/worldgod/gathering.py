"""A player's gathering shift (T47, docs/LABOUR_PIPELINE.md): farming, mining, hunting and fishing put materials in the worker's own pack.

A computer worker's shift only adds to the region's stock and pays a coin, and still does (rules.apply_effects keeps that, so the world's digests do not move). A player's shift does the same for
the region, while the realm is short of the goods, and *on top of that* puts a haul in their pack: the action's `gather` amounts, scaled by the worker's own `yield` skills (the same numbers the
region adds up, up to `work.yield_cap`), rounded to whole units by a draw from the shift's own stream. The trade that suits the work (a farmer's fields, a smith's ore, a hunter's woods and
rivers) may turn up a rare find, and a villager finds the same by a small share of that chance; nobody else does. The card names every skill that added to the haul and any find.
"""
from __future__ import annotations


def config(content) -> dict:
    return content.config["work"]


def trade_of(content, person) -> str:
    """The archetype of the person's class: the trade they are in (farmer, hunter, blacksmith...), or the class's own name."""
    spec = content.classes.get(person.cls, {})
    return spec.get("archetype") or person.cls


def find_share(content, person, action_id: str) -> float:
    """How much of a rare find's chance this worker has in this kind of work: all of it in their own trade, a small share for the generalist, none for anyone else."""
    cfg = config(content)
    if trade_of(content, person) == (cfg.get("trade") or {}).get(action_id):
        return 1.0
    general = cfg.get("generalist") or {}
    return float(general.get("share", 0.0)) if person.cls == general.get("class") else 0.0


def multiplier(world, content, person) -> tuple[float, list]:
    """(the share a worker's own skills add to a haul, the skills that gave it), at most `work.yield_cap`."""
    from .skills import passive_sources
    sources = passive_sources(world, person, "yield")
    return min(float(config(content)["yield_cap"]), sum(amount for _, amount in sources)), sources


def _whole(amount: float, rng) -> int:
    """A fraction of a unit is a chance of one more: 4.4 is four, and two shifts in five five."""
    whole = int(amount)
    return whole + (1 if rng.random() < amount - whole else 0)


def gather(world, content, person, action: dict, base: dict, rng) -> dict:
    """Put one shift's haul in the person's pack. Returns {"items": {item: n}, "base": {item: n}, "bonus": share, "sources": [(skill, share)], "finds": {item: n}}."""
    action_id = next((k for k in config(content)["trade"] if content.actions.get(k) is action), "")
    bonus, sources = multiplier(world, content, person)
    items = {}
    for item, amount in base.items():
        items[item] = _whole(amount * (1.0 + bonus), rng)
    finds = {}
    share = find_share(content, person, action_id)
    if share > 0:
        for row in (config(content).get("finds") or {}).get(action_id, []):
            if rng.random() < float(row["chance"]) * share:
                finds[row["item"]] = finds.get(row["item"], 0) + int(row.get("qty", 1))
    for item, count in items.items():
        if count:
            person.inventory[item] = person.inventory.get(item, 0.0) + count
    for item, count in finds.items():
        person.inventory[item] = person.inventory.get(item, 0.0) + count
    return {"items": {k: v for k, v in items.items() if v}, "base": dict(base), "bonus": round(bonus, 4), "sources": [(n, round(a, 4)) for n, a in sources], "finds": finds}


def _units(counts: dict) -> str:
    return ", ".join(f"{n:g} {item.replace('_', ' ')}" for item, n in counts.items())


def text(got: dict) -> str:
    """The card's sentence: what went in the pack, what the skills added, and a find."""
    if not got["items"] and not got["finds"]:
        return ", and found nothing worth the carrying"
    out = f", and put {_units(got['items'])} in the pack" if got["items"] else ""
    if got["bonus"] and got["sources"]:
        out += " (" + ", ".join(f"+{round(a * 100):g}% from {name}" for name, a in got["sources"]) + ")"
    if got["finds"]:
        out += f"{', and found' if not out else '. A rare find:'} {_units(got['finds'])}"
    return out
