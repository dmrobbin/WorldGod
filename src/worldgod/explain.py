"""Explanations of a fighter's numbers, for the builder screens: where each damage number comes from, the chance a status
lands, what mitigates it, and what each stat does for the character. Reads the fighter and the config; changes nothing."""
from __future__ import annotations

STAT_NAMES = {"STR": "Strength", "DEX": "Dexterity", "CON": "Constitution", "INT": "Intelligence", "WIS": "Wisdom",
              "CHA": "Charisma"}
MAGIC = ("fire", "ice", "lightning", "poison", "arcane", "void", "force", "radiant", "necrotic", "psychic")
PHYSICAL = ("slashing", "piercing", "bludgeoning")


def cfg_speed(content, stat: str) -> str:
    """The share of speed a stat gives, as a percentage."""
    share = content.config["combat"]["speed_stats"].get(stat, 0.0)
    return f"{share * 100:.0f}%" if share else "none"


def granting_skill(content, person, ability_id: str):
    """The skill a person has that uses this ability: its name and description are what the player knows it by."""
    for sid in sorted(person.skills):
        sk = content.skills.get(sid, {})
        if sk.get("ability") == ability_id:
            return {"id": sid, "label": sk.get("label", sid), "description": sk.get("description", "")}
    return None


def _split_effects(effects):
    if isinstance(effects, dict):
        return list(effects.get("cleanse", []) or []), list(effects.get("apply", []) or [])
    return [], list(effects or [])


def ability(content, ct, spec: dict, ability_id: str) -> dict:
    """One ability as numbers: the damage it does and how each part of that number is made, the statuses it applies
    and the chance each lands, and what takes the damage down."""
    from .combat import ability_power
    cfg = content.config["combat"]
    stat = spec.get("stat")
    value = (ct.stats.get(stat, 0.0) or 0.0) if stat else 0.0
    scale = spec.get("scale", 1.0)
    dtype = spec.get("type")
    boost = ct.boost.get(dtype, 0.0) if dtype else 0.0
    focus = ct.focus.get(ability_id, 1.0)
    base = value * scale * ct.might * (1 + boost) * focus
    weapon = ct.weapon_bonus.get(dtype, 0.0) if dtype else 0.0
    total = ability_power(ct, spec) if spec.get("kind") in ("damage", "heal") else 0.0
    kind = spec.get("kind")
    out = {
        "id": ability_id, "label": spec.get("label", ability_id), "kind": kind, "type": dtype,
        "target": spec.get("target"), "mp": spec.get("mp"), "stat": stat, "scale": scale,
        "formula": (f"basic blow {ct.attack:.1f} × {float(spec['power']):g}" if "power" in spec else
                    f"{stat or 'no stat'} {value:.1f} × scale {scale:g} × might {ct.might:.2f} × (1 + type bonus {boost:.2f}) "
                    f"× focus {focus:.2f}" + (f" + weapon {weapon:.2f}" if weapon else "")),
        "parts": {"stat": stat, "stat_value": round(value, 2), "scale": scale, "might": round(ct.might, 3),
                  "type_bonus": round(boost, 3), "focus": round(focus, 3), "weapon_bonus": round(weapon, 2)},
        "damage": round(total, 2) if kind in ("damage", "heal") else None,
        "base_before_weapon": round(base, 2),
    }
    if kind == "damage":
        reduction = "armour" if dtype in PHYSICAL else "ward"
        out["mitigated_by"] = (f"the target's {reduction}: each point takes one point off the number. "
                               f"Blows also miss sometimes; the chance to hit is {hit_chance_text(content, ct)}.")
    # statuses: a damaging ability applies its effects when it hits; buffs, debuffs and cleanses act directly
    cleanse, applied = _split_effects(spec.get("effects", []))
    hit = _hit_chance(content, ct)
    rows = []
    for eff in applied:
        rows.append({"status": eff["status"], "turns": eff.get("turns"), "amount": eff.get("amount", 0.0),
                     "chance": round(hit, 3) if kind == "damage" else 1.0,
                     "when": "when it hits" if kind == "damage" else "always (no roll to hit)"})
    if cleanse:
        rows.append({"status": "cleanse", "removes": cleanse, "chance": 1.0, "when": "always"})
    out["statuses"] = rows
    out["skill"] = None  # filled in by the caller, which knows whose ability this is
    return out


def _hit_chance(content, ct) -> float:
    cfg = content.config["combat"]
    return max(cfg["hit_min"], min(cfg["hit_max"], cfg["hit_base"]))


def hit_chance_text(content, ct) -> str:
    cfg = content.config["combat"]
    return (f"{cfg['hit_base'] * 100:.0f}% against a foe of equal speed, rising {cfg['hit_per_speed'] * 100:.0f}% "
            f"for each point of speed you have above the foe's")


def statuses_on_you(ct) -> dict:
    """What your gear and passives do when you fight: the chance each status lands on a foe you hit, the chance a
    blow that strikes you applies a status to the attacker, and the chance a blow that strikes you gives you a status."""
    return {"on_hit": {s: round(v, 3) for s, v in ct.on_hit.items()},
            "on_struck": {s: round(v, 3) for s, v in ct.on_struck.items()},
            "when_struck": {s: round(v, 3) for s, v in ct.when_struck.items()},
            "poison_on_hit": round(ct.poison_on_hit, 3), "poison_retaliation": round(ct.poison_retaliation, 3)}


def mitigation(ct) -> dict:
    """What lowers the damage and effects you take: armour (physical), ward (magic), resists by type, dodge, poison."""
    return {"armour": round(ct.armour, 2), "ward": round(ct.ward, 2), "dodge": round(ct.dodge, 3),
            "resist": {t: round(v, 3) for t, v in ct.resist.items() if v},
            "poison_resist": round(ct.poison_resist, 3), "fire_resist": round(ct.fire_resist, 3),
            "cold_resist": round(ct.cold_resist, 3), "blind_resist": round(ct.blind_resist, 3)}


def stats(content, person, ct) -> list[dict]:
    """Each stat: its value, what it drives, and the number it gives you right now."""
    cfg = content.config["combat"]
    char = content.config["character"]
    level = person.level
    rows = []
    rows.append({"stat": "STR", "name": STAT_NAMES["STR"], "value": round(ct.stats.get("STR", 0.0), 1),
                 "drives": [f"basic blow attack: {cfg['attack_per_str']:g} per point (the weapon's stat is what counts for the blow)",
                            "every ability that scales on STR (its power grows with this letter)",
                            f"might: strength adds to every ability's power ({ct.might:.2f} now)"]})
    rows.append({"stat": "DEX", "name": STAT_NAMES["DEX"], "value": round(ct.stats.get("DEX", 0.0), 1),
                 "drives": [f"abilities that scale on DEX",
                            f"speed (the largest share, {cfg_speed(content, 'DEX')}): who acts first, and a faster fighter's blows land more often"]})
    rows.append({"stat": "CON", "name": STAT_NAMES["CON"], "value": round(ct.stats.get("CON", 0.0), 1),
                 "drives": [f"hit points: {cfg['hp_per_con']:g} per point, on top of the base {cfg['base_hp']:g} and "
                            f"{cfg['hp_per_level']:g} per level ({ct.max_hp:.1f} now)"]})
    rows.append({"stat": "INT", "name": STAT_NAMES["INT"], "value": round(ct.stats.get("INT", 0.0), 1),
                 "drives": ["abilities that scale on INT (most arcane damage)", "how well spells are cast"]})
    rows.append({"stat": "WIS", "name": STAT_NAMES["WIS"], "value": round(ct.stats.get("WIS", 0.0), 1),
                 "drives": [f"ward against magic: {cfg['ward_per_wis']:g} per point ({ct.ward:.1f} now, with the base)",
                            f"speed ({cfg_speed(content, 'WIS')} of it)",
                            "abilities that scale on WIS"]})
    rows.append({"stat": "CHA", "name": STAT_NAMES["CHA"], "value": round(ct.stats.get("CHA", 0.0), 1),
                 "drives": ["abilities that scale on CHA (heals, buffs and charms)", "persuasion and recruiting"]})
    return rows


def character(content, person, ct) -> dict:
    """The whole picture: stats, mitigation, what your gear and passives do on hit, and the level's growth."""
    return {"stats": stats(content, person, ct), "mitigation": mitigation(ct), "on_you": statuses_on_you(ct),
            "hit_chance": hit_chance_text(content, ct), "level": person.level}
