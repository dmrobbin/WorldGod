"""Taking up a new class at the guild desk. A character who qualifies for a class may take it: there is no master to find and none to wait for.

A player's character goes to the guild hall, signed on (the guild card), and picks a class from the desk's list: every class they qualify for,
and the next steps from the classes they have been in that they do not qualify for yet, greyed with what is missing. The fee is the class's
`training_cost`, paid to the guild. The lesson (half a day, `time.durations.learn_class`) is the same as it was with a master.
A CPU person does the same with `train_with`: it goes to the guild hall if its settlement has one, and takes up a next step it qualifies for. Where the
region has no guild the fee goes to the treasury (or the city's purse) instead: the desk is the rule, the guild's account is only where the fee lands.
The retired masters in the trainers' halls remain as people; they teach nothing and gate nothing. Nothing here draws a random number."""
from __future__ import annotations

from . import class_choice, counter
from .money import purse_of, treasury_of
from .progression import class_children, prerequisites_met, training_cost


def learnable(content, cls_id: str, person=None) -> bool:
    """A class a character can take: an ordinary one of a caste (a royal class is granted by proclamation, and the brood's classes have no caste). A special
    class a quest opens (`unlocked_by`, the Sacred Armsman) is taken here too, but only by the person it was opened to (sacred.unlock)."""
    spec = content.classes.get(cls_id)
    if spec is None or not spec.get("caste"):
        return False
    if spec.get("special"):
        from .sacred import unlocked
        return bool(spec.get("unlocked_by")) and person is not None and cls_id in unlocked(person)
    return True


def next_steps(world, content, person) -> list[str]:
    """The classes that grow out of the ones this person is in or has been in (a basic class's advanced classes, an advanced class's epic ones), by id.
    The page lists only these when the person does not qualify yet; a CPU person looks at only these."""
    def compute():
        held = {person.cls} | set(getattr(person, "class_history", None) or ())
        out = {kid for cls in held if cls in content.classes for kid in class_children(content, cls)}
        return sorted(kid for kid in out if kid != person.cls and learnable(content, kid))
    return world.memo(("next_steps", person.cls, tuple(sorted(getattr(person, "class_history", None) or ()))), compute)


DESKS = ("guild_hall", "trainer_hall", "hall")   # where a settlement's guild desk is, best first: a city's guild hall, a town's trainers' hall, a village's town hall


def desk_kinds(content) -> list[str]:
    """The kinds of place that keep a desk: those places.yaml gives the `reclass` service, best first."""
    offered = {k for k, spec in ((getattr(content, "places", None) or {}).get("kinds") or {}).items() if "reclass" in (spec.get("services") or [])}
    return [k for k in DESKS if k in offered]


def desk_place(world, content, site) -> str:
    """The place of this site that keeps the desk ("" if it has none)."""
    for kind in desk_kinds(content):
        found = next((p for p in site.places if world.places[p].kind == kind), "")
        if found:
            return found
    return ""


def desk_gap(world, content, person) -> str | None:
    """None if a player's character stands at a desk; else the kind of place to go to (the best desk of their settlement, else the first kind)."""
    kinds = desk_kinds(content)
    here = world.places.get(person.place)
    if not kinds or (here is not None and here.kind in kinds):
        return None
    site = world.sites.get(person.site)
    if site is not None:
        found = desk_place(world, content, site)
        if found:
            return world.places[found].kind
    return kinds[0]


def desk_refusal(world, content, person) -> str:
    """Why a player's character cannot use the guild desk at all, or "": they are signed on (the guild card, from the adventurers' guild)."""
    if not counter.signed_on(person):
        return "sign on at the guild first"
    return ""


def class_line(world, content, person) -> set | None:
    """The classes a CPU companion in a player's party may take: its own line only (the advanced classes of its basic class, the epic of its advanced),
    never a hybrid, so the line stops at epic. None for everyone else: a player's character, and a CPU person outside a party, choose as before."""
    if getattr(person, "controlled_by", ""):
        return None
    from . import party
    if not party.in_player_party(world, person.id):
        return None
    return {cid for cid in class_children(content, person.cls) if content.classes[cid].get("tier") != "hybrid"}


def options(world, content, person) -> list[str]:
    """The classes the desk lists for this person: for a player every class they qualify for and then the next steps they do not qualify for yet
    (nothing at all until they are signed on at a guild here); for a CPU person every class it qualifies for and can pay for."""
    if getattr(person, "controlled_by", ""):
        if desk_refusal(world, content, person):
            return []
        taking = [cid for cid in sorted(content.classes)
                  if cid != person.cls and learnable(content, cid, person) and prerequisites_met(world, person, cid) is None]
        return taking + [cid for cid in next_steps(world, content, person) if cid not in taking]
    taught = world.memo(("learnable",), lambda: sorted(cid for cid in content.classes if learnable(content, cid)))
    line = class_line(world, content, person)
    if line is not None:  # a companion in a player's party reclasses only within its own line
        taught = [cid for cid in taught if cid in line]
    purse = person.wealth
    if class_choice.enabled(content):  # a computer-played person settles first, thinks of a change only now and then, keeps coin in hand, and picks by taste (class_choice.py)
        if person.protected or not class_choice.settled(world, content, person) or not class_choice.considers(world, content, person):
            return []
        affordable = [cid for cid in taught if cid != person.cls and class_choice.comfortable(content, person, fee(content, cid)) and prerequisites_met(world, person, cid) is None]
        picked = class_choice.pick(world, content, person, affordable)
        return [picked] if picked else []
    return [cid for cid in taught if cid != person.cls and purse >= fee(content, cid) and prerequisites_met(world, person, cid) is None]


def fee(content, cls_id: str) -> float:
    return training_cost(content, cls_id)


def desk_account(world, region_id: str):
    """Where the fee lands: the region's guild, else the realm's treasury, else the city's purse."""
    guild = counter.guild_of(world, region_id)
    if guild is not None:
        return ("guild", guild.id)
    return treasury_of(world, region_id) or purse_of(world, region_id)


def pay(world, content, person, cls_id: str, reason: str) -> float:
    """The person pays the class's fee at the desk. Returns what was paid."""
    from .money import person_account, transfer
    cost = fee(content, cls_id)
    account = desk_account(world, person.region)
    if account is not None and cost > 0:
        transfer(world, person_account(world, person), account, cost, reason)
    return cost


def refund(world, content, person, amount: float) -> None:
    """A lesson that comes to nothing gives the fee back, as far as the desk still holds it."""
    from .money import _balance, person_account, transfer
    account = desk_account(world, person.region)
    if account is not None and amount > 0:
        transfer(world, account, person_account(world, person), min(amount, max(0.0, _balance(world, account))), "a lesson refunded")


BLURB_LIMIT = 110


def blurb(content, cls_id: str, limit: int = BLURB_LIMIT) -> str:
    """The class's own `description` as the desk's row says it, on one short line: the first sentence when it fits, else cut at a word with an ellipsis. "" while the class has none."""
    text = " ".join(str((content.classes.get(cls_id) or {}).get("description") or "").split())
    if len(text) <= limit:
        return text
    first = text[:limit + 1].rsplit(". ", 1)[0] if ". " in text[:limit + 1] else ""
    if first and len(first) + 1 <= limit:
        return first + "."
    return text[:limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-") + "\u2026"


def desk_rows(world, content, person) -> list[dict]:
    """The Reclass menu a player's character opens at the desk: every ordinary class (a royal class is granted, and the brood's have no caste) they can take now, of any caste, and every other
    class of their own caste they cannot take yet; the ones they can take now first and the rest after, each group alphabetical. A row is {"id", "label", "tier", "family", "price" (coin; 0 is free), "eligible", "reason" (what is missing,
    in words, for one that is not), "current" (their own class: it cannot be taken again), "description"}. The rules are the desk's own (rules.requirements_met), so a row is open exactly
    when the desk's menu row for that class is. Reads only."""
    from .progression import class_label, prerequisite_gaps
    from .rules import requirements_met
    caste = (content.classes.get(person.cls) or {}).get("caste", "")
    action = next((a for a in content.actions.values() if a.get("target") == "class_to_take" and a.get("effects", {}).get("lesson")), None)
    rows = []
    for cid in sorted(content.classes):
        spec = content.classes[cid]
        if not learnable(content, cid, person):   # (a class a quest opens is listed only for the one it was opened to)
            continue
        price = round(float(fee(content, cid)), 2)
        current = cid == person.cls
        reason = "" if action is None else (requirements_met(action, person, world, cid) or "")
        eligible = not current and not reason
        if spec.get("caste") != caste and not eligible:   # the "Not yet" list is the character's own caste; a class of another that the desk would teach them now (a noble basic class is open to anyone who can pay) is still listed
            continue
        if reason:
            gaps = [g["label"] for g in prerequisite_gaps(world, person, cid)]
            if gaps:
                reason = ". ".join(gaps)
                if person.wealth < price:
                    reason += f". Costs {price:g} coin (you have {person.wealth:.0f})"
            elif person.wealth < price:
                reason = f"Costs {price:g} coin (you have {person.wealth:.0f})"
            else:
                reason = reason[:1].upper() + reason[1:]
        rows.append({"id": cid, "label": class_label(cid), "tier": spec.get("tier", "basic"), "family": spec.get("family", ""), "families": list(spec.get("families") or []), "price": price, "eligible": eligible,
                     "reason": "" if eligible or current else reason, "current": current, "description": blurb(content, cid)})
    rows.sort(key=lambda r: (not r["eligible"], r["current"], r["label"].lower()))
    return rows
