"""Leadership: how many people a person can lead (docs/LEADERSHIP.md).

A person's party limit is `party.base_size` plus their leadership, and never more than `party.max_size` (party.limit); the leader counts as one member. Leadership is a
whole number that does not belong to the six core stats and never grows with level: it comes only from what a person holds, the passive skills and the worn gear (and the
enchantment on it) that carry `effect: {leadership: n}`, summed like any other fight effect (combat.fx). It is read when asked, so a reclass, a skill switched off or a piece
of gear taken off changes it at once. Nothing here draws a random number.
"""
from __future__ import annotations


def leadership(world, content, person) -> int:
    """The leadership of a person: a whole number from 0, from their switched-on passives and worn gear."""
    from .combat import fx
    return max(0, int(round(fx(world, person, "leadership"))))


def content_problems(content) -> list[str]:
    """What is wrong with a `leadership` effect in the content ("" when nothing): in a skill, a piece of gear's category or an enchantment it must be a whole number of 1 or
    more (a float, a negative or a zero is a mistake), and a skill that gives it is a passive (an active's effect is not a fight effect)."""
    errors = []
    party = content.config.get("party")
    least = (content.config.get("guild") or {}).get("min_party", 2)
    if not isinstance(party, dict) or not all(isinstance(party.get(k), int) and not isinstance(party.get(k), bool) for k in ("base_size", "max_size", "cpu_group_size")):
        errors.append("config party: base_size, max_size and cpu_group_size are whole numbers")
    elif not least <= party["base_size"] <= party["max_size"] or not least <= party["cpu_group_size"] <= party["max_size"]:
        errors.append(f"config party: base_size and cpu_group_size are from the guild's minimum party ({least}) to max_size")
    scaling = (content.config.get("dungeons") or {}).get("party_scaling")
    if not isinstance(scaling, dict) or scaling.get("mode") not in ("hp", "foes") or not isinstance(scaling.get("reference_size"), int) or scaling["reference_size"] < 1:
        errors.append("config dungeons.party_scaling: a mode (hp or foes) and a reference_size of 1 or more")

    def check(where: str, effect) -> None:
        if not isinstance(effect, dict) or "leadership" not in effect:
            return
        amount = effect["leadership"]
        if isinstance(amount, bool) or not isinstance(amount, int) or amount < 1:
            errors.append(f"{where}: leadership is a whole number of 1 or more, not {amount!r}")

    for sid, sk in (getattr(content, "skills", None) or {}).items():
        if isinstance(sk, dict) and "leadership" in (sk.get("effect") or {}):
            check(f"skill {sid}", sk.get("effect"))
            if sk.get("kind") != "passive":
                errors.append(f"skill {sid}: leadership belongs to a passive")
    gear = content.config.get("gear") or {}
    for cid, cat in (gear.get("categories") or {}).items():
        check(f"gear category {cid}", (cat or {}).get("effect"))
    for eid, ench in ((gear.get("enchantment") or {}).get("options") or {}).items():
        check(f"enchantment {eid}", (ench or {}).get("effect"))
    return errors
