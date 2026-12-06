"""What is offered to a player's character, to accept or decline at once (docs/SERVICES_G4.md, decision 2).

Today the one kind is a special class: a king or queen proclaims a noble heir, and a class like prince or princess is granted, never taught. For
the CPU that is done to them; a player's class is only ever their own choice, so the character is shown what it would do (the same preview as a
lesson's) and answers yes or no. Nothing changes until they answer. An offer is kept until it is answered.

An answer is an instant interaction (cycle.apply_instant, kind "offer"), logged with its beat so a replay makes the same choice.
"""
from __future__ import annotations

from .model import Event
from .progression import change_class, preview


def offer_class(world, content, person, cls: str, by_id: str, beat: int) -> bool:
    """Put a class in front of a controlled person. False if the same offer is already waiting."""
    if person.offers is None:
        person.offers = []
    oid = f"class:{cls}"
    if any(o["id"] == oid for o in person.offers):
        return False
    person.offers.append({"id": oid, "kind": "class", "cls": cls, "from": by_id, "beat": beat})
    by = world.npcs.get(by_id)
    world.events.append(Event(cycle=beat, kind="class", actor=person.id,
                              text=f"{by.name if by else 'The realm'} offers to name {person.name} a {cls.replace('_', ' ')}: accept or decline."))
    return True


def view(world, content, person) -> list:
    """The offers waiting, for the player view: [{"id", "kind", "cls", "label", "from": {"id", "name"}, "text", "preview"}]."""
    out = []
    for o in person.offers or []:
        if o["kind"] != "class" or o["cls"] not in content.classes:
            continue
        by = world.npcs.get(o["from"])
        label = o["cls"].replace("_", " ")
        out.append({"id": o["id"], "kind": "class", "cls": o["cls"], "label": label.title(), "from": {"id": o["from"], "name": by.name if by else ""},
                    "text": f"{by.name if by else 'The realm'} offers to name you {label}. Nothing changes until you answer.",
                    "preview": preview(world, content, person, o["cls"])})
    return out


def refusal(world, content, person, offer_id: str) -> str:
    if not any(o["id"] == offer_id for o in person.offers or []):
        return "there is no such offer"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "they are busy"
    return ""


def apply(world, content, person_id: str, offer_id: str, accept: bool) -> list:
    """Answer an offer: accepted, the class is taken (a level reset and the rest, as the preview said); declined, it is dropped."""
    person = world.npcs.get(person_id)
    start = len(world.events)
    if person is None or refusal(world, content, person, offer_id):
        return []
    offer = next(o for o in person.offers if o["id"] == offer_id)
    person.offers = [o for o in person.offers if o["id"] != offer_id]
    n = world.cycle
    if accept:
        change_class(world, content, person, offer["cls"], n)
    else:
        world.events.append(Event(cycle=n, kind="class", actor=person.id, text=f"{person.name} declines to be named {offer['cls'].replace('_', ' ')}."))
    return world.events[start:]
