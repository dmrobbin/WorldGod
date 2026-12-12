"""What is offered to a player's character, to accept or decline at once (docs/SERVICES_G4.md, decision 2).

Today the one kind is a special class: a king or queen proclaims a noble heir, and a class like prince or princess is granted, never taught. For
the CPU that is done to them; a player's class is only ever their own choice, so the character is shown what it would do (the same preview as a
lesson's) and answers yes or no. Nothing changes until they answer. An offer is kept until it is answered.

The other kind is a hunt that has found an elder (docs/WILD_FIGHTS.md, 4.6): the search is over, and what it found is stronger than the hunter was led to expect. They are
shown it and answer "press on" (the fight begins when time next runs) or "turn back" (free, nothing is lost). The offer lapses if they walk away from the gate.

The third is the guild's sign-on: a character who stands in a guild hall unsigned is shown the card and its fee there, to sign on or put it off
(refusals.py sends them to a hall first, so a dungeon's door is never the first place they find out). It is worked out each time from where they stand,
not stored; only "not now" is kept, until they leave the hall.

An answer is an instant interaction (cycle.apply_instant, kind "offer"), logged with its beat so a replay makes the same choice.
"""
from __future__ import annotations

from .model import Event
from .progression import change_class, class_label, preview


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


def offer_hunt(world, content, person, rep: dict, began: int, beat: int) -> None:
    """The search has found an elder: put it to the character before the fight."""
    if person.offers is None:
        person.offers = []
    person.offers = [o for o in person.offers if o["kind"] != "hunt"]
    person.offers.append({"id": "hunt", "kind": "hunt", "rep": rep, "began": began, "beat": beat, "place": person.place})
    world.events.append(Event(cycle=beat, kind="encounter", actor=person.id, action="hunt",
                              text=f"{person.name} comes upon what left the tracks: {rep['name'].lower()}. Press on, or turn back."))


def lapse(person) -> None:
    """A hunt's offer, or a put-off sign-on, lapses when the character is no longer where it was made."""
    if person.offers:
        person.offers = [o for o in person.offers if o["kind"] not in ("hunt", "sign_on_later") or o.get("place") == person.place]


def sign_on_open(world, content, person) -> bool:
    """True when the character stands in a guild hall, is not signed on and has not put it off here: the sign-on card is theirs to answer."""
    from . import counter
    here = world.places.get(person.place)
    if here is None or here.kind != "guild_hall" or not counter.sign_on_cfg(content)["required"] or counter.signed_on(person):
        return False
    if counter.guild_of(world, person.region) is None:
        return False
    return not any(o["kind"] == "sign_on_later" and o.get("place") == person.place for o in person.offers or [])


def _sign_on_view(world, content, person) -> dict:
    from . import counter
    card, guild = counter.sign_on_card(content), counter.guild_of(world, person.region)
    fee = card["fee"]
    return {"id": "sign_on", "kind": "sign_on", "label": card["title"], "from": {"id": guild.id, "name": guild.name}, "preview": card,
            "text": f"You have not signed on with the guild. It is needed to go into a dungeon, and it {'costs nothing' if fee <= 0 else f'costs {fee:g} coin'}.",
            "choices": [{"answer": True, "label": "Sign on" if fee <= 0 else f"Sign on ({fee:g} coin)"}, {"answer": False, "label": "Not now"}]}


def _hunt_view(world, content, person, o) -> dict:
    from . import knowledge
    from .combat import combatant_of_person
    from .wild import foe_of
    own, foe = combatant_of_person(world, person), foe_of(content, o["rep"], "look")
    look = knowledge.look(content, own.max_hp * max(own.attack, 0.1), foe.max_hp * max(foe.attack, 0.0))
    return {"id": "hunt", "kind": "hunt", "label": o["rep"]["name"], "from": {"id": "", "name": ""}, "look": look,
            "text": f"The search has found a {o['rep']['name'].lower()}. It {look}. You can turn back now, and nothing is lost.",
            "choices": [{"answer": True, "label": "Press on"}, {"answer": False, "label": "Turn back (free)"}]}


def view(world, content, person) -> list:
    """The offers waiting, for the player view: [{"id", "kind", "cls", "label", "from": {"id", "name"}, "text", "preview"}], and for a hunt that
    found an elder {"id": "hunt", "kind": "hunt", "label", "look", "text", "choices": [{"answer", "label"}]}."""
    out = []
    lapse(person)
    for o in person.offers or []:
        if o["kind"] == "hunt":
            out.append(_hunt_view(world, content, person, o))
            continue
        if o["kind"] != "class" or o["cls"] not in content.classes:
            continue
        by = world.npcs.get(o["from"])
        label = o["cls"].replace("_", " ")
        out.append({"id": o["id"], "kind": "class", "cls": o["cls"], "label": class_label(o["cls"]), "from": {"id": o["from"], "name": by.name if by else ""},
                    "text": f"{by.name if by else 'The realm'} offers to name you {label}. Nothing changes until you answer.",
                    "preview": preview(world, content, person, o["cls"])})
    if sign_on_open(world, content, person):
        out.append(_sign_on_view(world, content, person))
    return out


def refusal(world, content, person, offer_id: str, accept: bool = True) -> str:
    lapse(person)
    if offer_id == "sign_on":
        if not sign_on_open(world, content, person):
            return "there is no such offer"
    elif not any(o["id"] == offer_id for o in person.offers or []):
        return "there is no such offer"
    if person.shift or person.trip is not None or person.asleep_until >= world.cycle:
        return "they are busy"
    if offer_id == "sign_on" and accept:
        from . import counter
        return counter.sign_on_refusal(world, content, person)
    return ""


def apply(world, content, person_id: str, offer_id: str, accept: bool) -> list:
    """Answer an offer: accepted, the class is taken (a level reset and the rest, as the preview said); declined, it is dropped."""
    person = world.npcs.get(person_id)
    start = len(world.events)
    if person is None or refusal(world, content, person, offer_id, accept):
        return []
    n = world.cycle
    if offer_id == "sign_on":
        if accept:
            from . import counter
            world.events.append(Event(cycle=n, kind="action", actor=person.id, action="sign_on_guild",
                                      text=f"{person.name} signed on with the adventurers' guild{counter.sign_on(world, content, person)}."))
        else:  # put off for this visit: the card comes back the next time they stand in a hall
            person.offers = [*(person.offers or []), {"id": "sign_on_later", "kind": "sign_on_later", "place": person.place, "beat": n}]
        return world.events[start:]
    offer = next(o for o in person.offers if o["id"] == offer_id)
    person.offers = [o for o in person.offers if o["id"] != offer_id]
    if offer["kind"] == "hunt":
        if accept:  # the fight begins on the next beat, as a hunt's does
            from .activities import begin
            begin(world, content, person, "hunt", 1, f"Closing in on the {offer['rep']['name'].lower()}", "", rep=offer["rep"], began=offer["began"], confirmed=True)
            world.events.append(Event(cycle=n, kind="encounter", actor=person.id, action="hunt", text=f"{person.name} presses on."))
        else:
            world.events.append(Event(cycle=n, kind="encounter", actor=person.id, action="hunt", text=f"{person.name} turns back to the gate. Nothing is lost."))
        return world.events[start:]
    if accept:
        change_class(world, content, person, offer["cls"], n)
    else:
        world.events.append(Event(cycle=n, kind="class", actor=person.id, text=f"{person.name} declines to be named {offer['cls'].replace('_', ' ')}."))
    return world.events[start:]
