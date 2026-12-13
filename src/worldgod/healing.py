"""Wounds and how a player's character is mended outside a fight (docs/SERVICES_G4.md, S3 and S4).

Hit points are kept on the person (`hp`, -1 for unhurt). In town a character is mended three ways: by sleeping (sleeping.py, all of it), by resting
an hour at an inn (a share of it), at the infirmary where a healer treats the wounds for a price by what is missing, or by drinking a potion from
the pack. The first two hold the character for a while (activities.begin); a potion is at once. Nothing here draws a random number.
"""
from __future__ import annotations

from .money import person_account, transfer
from .rules import coin_of


def _cfg(content) -> dict:
    return content.config.get("healing") or {}


def wounds(world, person) -> tuple[float, float]:
    """(hit points now, the most they can have)."""
    from .combat import combatant_of_person
    fighter = combatant_of_person(world, person)
    return fighter.hp, fighter.max_hp


def missing_hp(world, person) -> float:
    hp, most = wounds(world, person)
    return max(0.0, most - hp)


def heal(world, person, amount: float | None = None) -> float:
    """Give hit points back (all of them with no amount). Returns how many came back."""
    hp, most = wounds(world, person)
    gained = max(0.0, most - hp) if amount is None else min(max(0.0, most - hp), amount)
    person.hp = -1.0 if gained >= most - hp - 1e-9 else hp + gained  # full again is "unhurt"
    return gained


def treat_price(world, content, person) -> float:
    """What a healer asks to treat these wounds: the hit points missing at the config price each, never less than the minimum."""
    gone = missing_hp(world, person)
    if gone <= 1e-9:
        return 0.0
    cfg = _cfg(content)
    return round(max(cfg.get("min_price", 1.0), gone * cfg.get("price_per_hp", 0.3)), 1)


def treat_beats(content) -> int:
    from . import costs
    return costs.beats_of(content, "treat_wounds")


def treat_refusal(world, content, patient, healer) -> str:
    from . import potions
    if healer is None or not potions.can_sell(content, healer):
        return "no healer is treating here"
    if patient.shift or patient.trip is not None or patient.asleep_until >= world.cycle:
        return "you are busy"
    if missing_hp(world, patient) <= 1e-9:
        return "you are not hurt"
    if coin_of(world, patient) + 1e-9 < treat_price(world, content, patient):
        return "cannot afford it"
    return ""


def start_treatment(world, content, patient, healer) -> dict:
    """The coin goes to the healer now; the wounds close when the time is up (activities.finish)."""
    from . import activities
    price = treat_price(world, content, patient)
    transfer(world, person_account(world, patient), person_account(world, healer), price, f"{patient.name}'s wounds treated by {healer.name}")
    out = activities.begin(world, content, patient, "treat", treat_beats(content), f"Being treated by {healer.name}", healer.id, paid=price)
    return {"treat_until": out["until"], "treat_price": price}


def drink_refusal(world, content, person) -> str:
    item = content.config["combat"]["potion_item"]
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "you are busy"
    if missing_hp(world, person) <= 1e-9:
        return "you are not hurt"
    if int((person.inventory or {}).get(item, 0)) < 1:
        return "you carry no healing potion"
    return ""


def drink(world, content, person) -> str:
    """Drink a potion from the pack. Returns what the log says: ", 15 hit points back"."""
    item = content.config["combat"]["potion_item"]
    person.inventory[item] -= 1
    if person.inventory[item] <= 0:
        del person.inventory[item]
    gained = heal(world, person, float(content.config["combat"]["potion_heal"]))
    return f", {gained:g} hit points back"
