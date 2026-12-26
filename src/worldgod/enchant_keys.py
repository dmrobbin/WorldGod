"""The effect keys an enchantment may use, and the checks that keep the enchantment catalogue to them.

An enchantment's effect is a mapping of key to amount (config.yaml, gear.enchantment.options). The key says what it does:

  <type>_bonus          adds this share to the power of abilities of that damage type
  <type>_resist         shrugs off this share of damage of that type taken
  lifesteal             takes back this share of the damage it lands
  <status>_on_hit       a blow it lands gives the target the status, with this chance
  <status>_on_struck    a blow that strikes the wearer gives the attacker the status, with this chance
  <status>_when_struck  a blow that strikes the wearer gives the wearer the status, with this chance
  <status>_resist       the chance the wearer shrugs off the status when it lands (not for poison, which is a damage type, nor blind)
  attack, armour, ward, dodge, crit_chance, crit_damage   the share added to each
  stat_<STR|DEX|CON|INT|WIS|CHA>                          a flat amount added to the stat
  poison_on_hit, poison_retaliation, poison_resist, fire_resist, cold_resist, blind_resist   the older keys

Damage types and statuses come from combat.py (DAMAGE_TYPES and STATUSES), so a new one there is offered here at once.
"""
from __future__ import annotations

from .combat import DAMAGE_TYPES as DAMAGE, STATUSES as STATUS  # the single lists: a new type or status is picked up here too

STATS = ("STR", "DEX", "CON", "INT", "WIS", "CHA")
PLAIN = ("attack", "armour", "ward", "dodge", "crit_chance", "crit_damage", "lifesteal", "poison_on_hit",
         "poison_retaliation", "poison_resist", "fire_resist", "cold_resist", "blind_resist")
KINDS = ("weapon", "armor", "other")


def known_key(key: str) -> bool:
    """Whether combat and the item text know this effect key."""
    if key in PLAIN:
        return True
    if key.startswith("stat_"):
        return key[5:] in STATS
    for t in DAMAGE:
        if key in (f"{t}_bonus", f"{t}_resist"):
            return True
    for s in STATUS:
        if key in (f"{s}_on_hit", f"{s}_on_struck", f"{s}_when_struck", f"{s}_resist"):
            return True
    return False


def enchant_problems(content) -> list[str]:
    """What is wrong with the enchantment catalogue, as readable lines. Empty means it is consistent."""
    cfg = content.config["gear"]["enchantment"]
    errors = []
    ids = set()
    labels = set()
    for oid, spec in cfg["options"].items():
        where = f"enchantment {oid}"
        if oid in ids:
            errors.append(f"{where}: repeated")
        ids.add(oid)
        if spec.get("label") in labels:
            errors.append(f"{where}: the label {spec.get('label')} is used by another enchantment")
        labels.add(spec.get("label"))
        if not spec.get("kinds") or any(k not in KINDS for k in spec["kinds"]):
            errors.append(f"{where}: kinds must be some of {', '.join(KINDS)}")
        if spec.get("rarity") not in cfg["success"]:
            errors.append(f"{where}: unknown rarity {spec.get('rarity')}")
        if not spec.get("description"):
            errors.append(f"{where}: needs a description")
        if not spec.get("effect"):
            errors.append(f"{where}: needs at least one effect")
        for key in spec.get("effect", {}):
            if not known_key(key):
                errors.append(f"{where}: unknown effect key {key}")
    return errors
