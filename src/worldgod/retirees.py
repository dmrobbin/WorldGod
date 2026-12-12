"""Retired adventurers: one per class family, at level 50, who train the advanced classes of their family.

A retiree is protected (no one may harm them), and lives in the first city, housed by its guild. They pay no rent,
tax or food: the guild keeps them, and spends only on them. A class of the basic tier needs no trainer; a class of
the advanced tier (or higher) needs a living trainer of its family in the realm.
"""
from __future__ import annotations

from .names import title_case
from .character import initialise
from .model import NPC


def trainer_for(world, cls_name: str):
    """A living trainer who can teach this class, or None. Basic classes need no trainer, so they always pass."""
    content = world.content
    spec = content.classes[cls_name]
    if spec.get("tier", "basic") == "basic":
        return True
    families = set(spec.get("families") or [])
    return next((p for p in world.npcs.values()
                 if "trainer" in p.tags and families & set(content.classes[p.cls].get("families") or [])), None)


def seed(world, content) -> list:
    """Make one retiree for each family, in the first city. Done once, when the world is made."""
    cfg = content.config["retirees"]
    cities = sorted(r.region for r in world.settlements.values() if r.kind == "city")
    home = cities[0] if cities else sorted(world.regions)[0]
    made = []
    for family in sorted(cfg["classes"]):
        cls = cfg["classes"][family]
        pid = f"retired-{family}"
        person = NPC(id=pid, name=f"Master {title_case(cls)}", faction=None, region=home,
                     archetype="villager", protected=True, cls=cls, order_affinity=50.0)
        initialise(person, content.classes[cls], world, content, start_level=cfg["level"])
        person.rank = content.config["ranks"]["letters"][-1]
        person.tags.extend(["retired", "trainer"])
        world.npcs[pid] = person
        made.append(person)
    return made


def _seats(world, content, kind: str) -> list:
    """The settlements (id order) whose plan starts with at least one place of this kind: [(settlement, how many)]."""
    plans = (content.places or {}).get("plans") or {}
    return [(s, plans.get(s.kind, {}).get(kind, 0)) for s in sorted(world.settlements.values(), key=lambda s: s.id) if plans.get(s.kind, {}).get(kind, 0) > 0]


def _new_master(world, content, pid: str, cls: str, level: int, site: str, tag: str, archetype: str | None = None, region: str | None = None):
    """A person made when the world is made, to live in a given settlement (the tag `at:<site>` is read by placebuild.pick_home) and work there."""
    from .names import name_person
    spec = content.classes[cls]
    person = NPC(id=pid, name=name_person(world, content, pid) or f"Master {title_case(cls)}", faction=None, region=region or world.settlements[site.split(":", 1)[1]].region,
                 archetype=archetype or spec.get("archetype", "villager"), protected=True, cls=cls, order_affinity=50.0)
    initialise(person, spec, world, content, start_level=level)
    person.rank = content.config["ranks"]["letters"][-1]
    person.tags.extend([tag, f"at:{site}"])
    world.npcs[pid] = person
    commoners = sorted((i for i in world.npcs if i.startswith(f"commoner-{person.region}-0-")), reverse=True)
    if commoners:  # they take the place of a villager, so the region is no fuller than the world file made it
        del world.npcs[commoners[0]]
    return person


def seed_services(world, content) -> list:
    """The people a player's services need that the world did not start with (docs/SERVICES_G4.md, S2 and S6): masters at the trainers' hall of every
    town and city (the retired five already teach in the first city), and an enchanter at each workshop. Both are settings in config
    (retirees.regional, gear.enchantment.seeded): leave either out and none are made. Done once, when the world is made, before places are built."""
    made = []
    regional = content.config["retirees"].get("regional")
    first = sorted(r.region for r in world.settlements.values() if r.kind == "city")
    first_region = first[0] if first else sorted(world.regions)[0]
    if regional:
        from .placebuild import site_id, SETTLEMENT
        k = 0
        for settlement, _ in _seats(world, content, "trainer_hall"):
            if settlement.region == first_region and settlement.kind == "city":
                continue  # the retired masters teach here
            for j in range(regional["per_hall"]):
                cls = regional["classes"][k % len(regional["classes"])]
                k += 1
                made.append(_new_master(world, content, f"master-{settlement.id}-{j + 1}", cls, regional["level"], site_id(SETTLEMENT, settlement.id), "trainer", archetype="villager"))
    seeded = content.config["gear"]["enchantment"].get("seeded")
    if seeded:
        from .placebuild import site_id, SETTLEMENT
        for settlement, workshops in _seats(world, content, "workshop"):
            for j in range(workshops * seeded["per_workshop"]):
                made.append(_new_master(world, content, f"enchanter-{settlement.id}-{j + 1}", seeded["class"], seeded["level"], site_id(SETTLEMENT, settlement.id), "enchanter"))
    return made


def is_retired(person) -> bool:
    return "retired" in person.tags
