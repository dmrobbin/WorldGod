"""The starting-kit check (docs/EQUIPMENT_G11.md, 3.11): a class's starting kit lets it use what it can do from the start.

For every class, `problems(content, cls)` says what is wrong, in words: a piece of the kit the class may not wear at full strength, and any skill the class
has at levels 1 to FIRST_SKILL_LEVEL whose gear the kit does not give (a shield skill with no shield, a focus skill with no focus). Reads only the content.
A class a player may start as is held to its starting kit exactly; any other class (a class taken later by reclassing, which carries what the character
has) only has to be satisfiable: some piece the class is proficient in gives each gear a first skill asks for.
"""
from __future__ import annotations

from .gear import covers, trained

FIRST_SKILL_LEVEL = 3   # a new character has the skills of its class up to here soon enough that they must work


def _kit_categories(content, cls: str) -> list[str]:
    from .creation import starting_kit
    return [entry["category"] for entry in starting_kit(content, cls)]


def _gives(content, categories: list[str], condition: str) -> bool:
    """Whether a set of categories gives a skill's gear condition (`gear:` in skills.yaml)."""
    cats = content.config["gear"]["categories"]
    if condition in ("any", "", None, "passive"):
        return True
    if condition == "shield":
        return any(cats[c].get("family") == "shield" for c in categories if c in cats)
    if condition == "heavy_armour":
        return any(c == "heavy_armour" or (cats[c].get("slot") == "torso" and cats[c].get("family") == "heavy") for c in categories if c in cats)
    if condition == "focus":
        return any(cats[c]["kind"] == "focus" for c in categories if c in cats)
    if condition == "light_weapon":
        return any(c == "light_weapon" or cats[c].get("family") == "light_martial" for c in categories if c in cats)
    if condition == "blade":
        return any(c == "light_weapon" or cats[c].get("family") in ("light_martial", "medium_martial") for c in categories if c in cats)
    return True


def first_skills(content, cls: str) -> list[tuple[str, str, int]]:
    """(skill id, its gear condition, its level) for each skill the class has at levels 1 to FIRST_SKILL_LEVEL that asks for gear."""
    return sorted((sid, s.get("gear", "any"), s.get("level", 1)) for sid, s in content.skills.items()
                  if s.get("class") == cls and s.get("level", 1) <= FIRST_SKILL_LEVEL and s.get("gear", "any") not in ("any", "passive"))


def problems(content, cls: str, starting: bool) -> list[str]:
    """What is wrong with this class's kit, as lines ([] if nothing). `starting` holds it to its starting kit; otherwise a class need only be able to
    be given, from the pieces it is proficient in, what its first skills ask for."""
    out = []
    info = content.classes[cls]
    if starting:
        kit = _kit_categories(content, cls)
        for category in kit:
            if covers(content, info.get("forbidden", []), category):
                out.append(f"{cls}: starts with {category}, which it may not wear")
    else:
        kit = [c for c in content.config["gear"]["categories"] if trained(content, info, c)]
    for sid, condition, level in first_skills(content, cls):
        if not _gives(content, kit, condition):
            where = "its starting kit" if starting else "the gear it is proficient in"
            out.append(f"{cls}: {sid} (level {level}) needs {condition}, which {where} does not give")
    return out


def report(content) -> list[str]:
    """Every problem of every class (the classes a player may start as are held to their kit)."""
    from .creation import starting_classes
    starting = set(starting_classes(content))
    lines = []
    for cls in sorted(content.classes):
        if content.classes[cls].get("special"):
            continue
        lines += problems(content, cls, cls in starting)
    return lines
