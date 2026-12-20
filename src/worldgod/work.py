"""Odd jobs: a player's character does a shift for the person who runs the place they stand in, and is paid when it ends.

A shift is a block of time (config time.durations.work, four in-game hours by default) inside the working day. While it
runs the character takes no other choice (cycle._drop_for_workers). When it ends the wage is paid out of the treasury of the faction that
holds the land (the same transfer that pays the CPU's employees), and the log names the employer. A settlement's purse cannot fund it:
it only passes rent on to the king, about 35 coin a day in the capital. A daily budget (config location.work.fund) keeps shifts from
emptying a treasury. Coin only moves from one account to another, so the ledger still balances.

The CPU does not take odd jobs yet (G10): the `work` action has no targets for anyone who is not a player's character.
"""
from __future__ import annotations

from . import costs, locations, schedule, travel
from .gear import effective_stat
from .model import Event
from .money import coins, transfer


def config(content) -> dict:
    """location.work in config.yaml. A world saved before odd jobs existed has none, and then no place hires."""
    return content.config["location"].get("work") or {"kinds": {}}


def stat_at(content, kind: str) -> str | None:
    """The stat that suits the work at a kind of place, or None if the place does not hire."""
    return config(content)["kinds"].get(kind)


def employer_of(world, content, person, other) -> bool:
    """Whether `other` runs the place `person` stands in: they work there, are awake and in view, and the place hires."""
    place = world.places.get(person.place)
    return (place is not None and other.id != person.id and other.workplace == place.id and not other.hidden
            and not other.controlled_by and "wild" not in other.tags and other.asleep_until < 0
            and stat_at(content, place.kind) is not None)


def employers(world, content, person) -> list:
    """The people here a player could work for, by id."""
    if not person.place or "/home:" in person.place:
        return []
    return sorted(o.id for o in (world.npcs[i] for i in locations.people_at(world, person.place)) if employer_of(world, content, person, o))


def wage_for(world, content, person, place) -> float:
    """What one shift pays: the base wage, a little more for a character whose stat suits the work, a little less for one it does not."""
    cfg = config(content)
    fit = cfg["fit"]
    stat = stat_at(content, place.kind)
    edge = (effective_stat(world, person, stat) - fit["base"]) * fit["per_point"]
    return round(cfg["wage"] * (1 + max(-fit["cap"], min(fit["cap"], edge))), 2)


def owner_of(world, place):
    """The faction that holds the land the place stands on, if it has a treasury."""
    site = world.sites.get(place.site)
    zone = world.zones.get(site.zone) if site is not None else None
    region = world.regions.get(zone.region) if zone is not None else None
    return region.owner if region is not None and region.owner in world.factions else None


def open_day(world, content) -> None:
    """Fix the wage fund for the day that begins now: each faction's budget is a share of its treasury above a floor, as the treasury stands
    at this moment. Called when the world is built (day 0) and at the head of every slow tick (the day boundary), so the budget is a fact of
    the world's history. Nothing a player does, and no one's looking at the menu, can change it (the old lazy version set it on the first
    read of the day, so what a player had looked at, and when, changed the budget and a replay could differ)."""
    cfg = config(content).get("fund")
    if not cfg:
        return
    day = world.cycle // content.config["time"]["clocks"]["slow_every"]
    world.work_fund = {"day": day, **{fid: max(0.0, f.treasury - cfg["floor"]) * cfg["share"] for fid, f in sorted(world.factions.items())}}


def fund_left(world, content, faction: str) -> float:
    """What the faction's wage fund still has for today: the budget open_day fixed at the start of the day, less the shifts begun since.
    This is a read and changes nothing. (A world built by hand, or saved before the fund existed, has no budget for the day: then it is
    fixed from the treasury on the first ask, as it used to be. Worlds built by build_world never take that road.)"""
    state = world.__dict__.setdefault("work_fund", {})  # (a world saved before odd jobs has no such field yet)
    day = world.cycle // content.config["time"]["clocks"]["slow_every"]
    if state.get("day") != day or faction not in state:
        if state.get("day") != day:
            state.clear()
            state["day"] = day
        cfg = config(content)["fund"]
        state[faction] = max(0.0, world.factions[faction].treasury - cfg["floor"]) * cfg["share"]
    return state[faction]


def _day_end(content, place) -> int:
    """The hour a shift must be over by: the end of the working day, or the place's closing hour if that comes first."""
    close = content.places["kinds"][place.kind]["hours"][1]
    end = config(content)["hours"][1]
    return min(end, close) if close < 24 else end


def blocker(world, content, person, employer_id) -> tuple[str, str] | None:
    """(what, why) this person cannot start a shift for that employer now, or None if they can. `what` is the kind of block, so the menu can
    say what to do about it: "role", "busy", "hiring", "open", "early", "late", "land" or "fund"."""
    if not getattr(person, "controlled_by", ""):
        return "role", "only a player's character takes odd jobs for now"
    if person.shift:
        until = schedule.calendar_at(person.shift["until"], content).clock
        return "busy", f"you are already on a shift until {until}"
    if person.trip or person.asleep_until >= 0:
        return "busy", "you are busy"
    employer = world.npcs.get(employer_id)
    place = world.places.get(person.place)
    if employer is None or place is None or not employer_of(world, content, person, employer):
        return "hiring", "no one here is hiring"
    if not travel.is_open(world, content, place.id):
        return "open", f"the {content.places['kinds'][place.kind]['label'].lower()} is shut"
    cfg = config(content)
    now = schedule.calendar_at(world.cycle, content)
    start, end = cfg["hours"][0], _day_end(content, place)
    if now.hour < start:
        return "early", f"odd jobs start at {start:02d}:00"
    if now.hour >= end or schedule.beats_until(world.cycle, content, end % 24) < shift_beats(content):
        return "late", f"too late for a full shift: the work day ends at {end:02d}:00"
    wage = wage_for(world, content, person, place)
    faction = owner_of(world, place)
    if faction is None:
        return "land", "no realm holds this land to pay for odd jobs"
    if fund_left(world, content, faction) < wage:
        return "fund", f"{world.factions[faction].name} has spent its wage fund for odd jobs today"
    return None


def shift_beats(content) -> int:
    """How long a shift of odd jobs takes (config time.durations.work: four in-game hours)."""
    return costs.beats_of(content, "work")


def refusal(world, content, person, employer_id) -> str | None:
    """Why this person cannot start a shift for that employer now, or None if they can."""
    blocked = blocker(world, content, person, employer_id)
    return blocked[1] if blocked else None


def start(world, content, person, employer_id, beat: int) -> dict:
    """Begin a shift (the caller has checked `refusal`). Returns what the action log says about it."""
    place = world.places[person.place]
    wage = wage_for(world, content, person, place)
    until = beat + shift_beats(content)
    faction = owner_of(world, place)
    world.work_fund[faction] = fund_left(world, content, faction) - wage  # the day's budget is spent as the shift begins
    person.shift = {"employer": employer_id, "place": place.id, "wage": wage, "until": until, "fund": faction}
    return {"shift_until": schedule.calendar_at(until, content).clock, "wage": wage}


def finish_shifts(world, content, beat: int) -> None:
    """Every beat: a shift that has run its time is over, and the wage is paid."""
    for person in sorted((n for n in world.npcs.values() if n.shift), key=lambda n: n.id):
        shift = person.shift
        if beat < shift["until"]:
            continue
        person.shift = None
        if shift.get("kind", "work") != "work":  # a lesson, a treatment, a prayer: activities.py
            from . import activities
            activities.finish(world, content, person, shift, beat)
            continue
        employer = world.npcs.get(shift["employer"])
        place = world.places.get(shift["place"])
        if employer is None or place is None:
            world.events.append(Event(cycle=beat, kind="work", actor=person.id, action="work",
                                      text=f"{person.name}'s shift ends, but there is no one left to pay for it."))
            continue
        wage = shift["wage"]
        paid = transfer(world, ("treasury", shift["fund"]), ("person", person.id), wage, f"a shift's wage from {employer.name} (realm wage fund)")
        where = content.places["kinds"][place.kind]["label"].lower()
        short = f" (only {coins(paid)} of the {coins(wage)} owed: the treasury ran short)" if paid < wage - 1e-9 else ""
        world.events.append(Event(cycle=beat, kind="work", actor=person.id, action="work",
                                  text=f"{person.name} finishes a shift at the {where} for {employer.name} and is paid {coins(paid)} coin{short}."))


def nobody_hiring(world, content, person) -> str:
    """The menu's word for a place that has no one to work for: where the odd jobs are."""
    kinds = sorted(content.places["kinds"][k]["label"].lower() for k in config(content)["kinds"]
                   if k in content.places["kinds"])
    return "no one here is hiring; try the " + ", ".join(kinds[:-1]) + " or " + kinds[-1] if len(kinds) > 1 else "no one here is hiring"


def view(world, content, person) -> dict | None:
    """The shift in progress, for the player view: who for, the wage, and when it ends."""
    shift = person.shift
    if not shift:
        return None
    employer = world.npcs.get(shift["employer"])
    return {"kind": shift.get("kind", "work"), "label": shift.get("label", ""),
            "employer": {"id": shift["employer"], "name": employer.name if employer else ""}, "wage": shift["wage"],
            "until": schedule.calendar_at(shift["until"], content).clock, "beats_left": max(0, shift["until"] - world.cycle)}


def crafter_intents(world, content, beat: int) -> list:
    """The action tick: a smith who holds a player's piece does the work once its turnaround has passed and the smithy is open. The
    CPU would pick the job only by chance (and a smith with a thin purse never), so a player's commission is not left to that. A smith
    does one piece a tick. If the owner can no longer pay, the piece goes back to them untouched, with a word."""
    from . import shop
    from .cycle import Intent
    from .gear import can_enchant, can_enhance, enhance_cost, label
    from .rules import coin_of, requirements_met
    turnaround = content.config["gear"]["enhancement"].get("turnaround_beats", 0)
    out, busy = [], set()
    for item in sorted((g for g in world.gear.values() if g.custody and not g.ready), key=lambda g: g.id):
        owner, smith = world.npcs.get(item.owner or ""), world.npcs.get(item.custody)
        enchanting = item.job == "enchant"  # (a piece handed in before jobs were kept is an enhancement)
        making = item.job == "make"  # an order for a new piece (shop.py): any maker of the counter can do it, not only a crafter who works gold into gear
        if owner is None or not owner.controlled_by or smith is None or not (making or (can_enchant(content, smith) if enchanting else can_enhance(content, smith))):
            continue
        if smith.id in busy or beat - item.commissioned < (shop.cfg(content)["commission_turnaround"] if making else turnaround) or smith.asleep_until >= 0:
            continue
        if not smith.workplace or smith.place != smith.workplace or not travel.is_open(world, content, smith.workplace):
            continue
        if making:  # the grade, the material and the owner's coin are settled when the keeper makes it (shop.finish): the order lapses at no cost if any has gone
            busy.add(smith.id)
            out.append(Intent(actor_id=smith.id, kind="action", action_id="finish_commission", target_id=item.id, source="npc"))
            continue
        if enchanting:  # the essence, the option and the coin are checked again now: if anything has gone, the piece goes back untouched, with a word
            world.choices = dict(item.wish or {})
            try:
                why = requirements_met(content.actions["enchant"], smith, world, item.id)
            finally:
                world.choices = {}
            if why:
                item.custody = None
                world.events.append(Event(cycle=beat, kind="work", actor=owner.id, action="enchant",
                                          text=f"{smith.name} gives {owner.name}'s {label(item)} back unworked: {why}."))
                continue
            busy.add(smith.id)
            out.append(Intent(actor_id=smith.id, kind="action", action_id="enchant", target_id=item.id, source="npc", payload={"choices": dict(item.wish or {})}))
            continue
        if coin_of(world, owner) < enhance_cost(content, item.enhancement, world, smith):
            item.custody = None
            world.events.append(Event(cycle=beat, kind="work", actor=owner.id, action="enhance",
                                      text=f"{smith.name} gives {owner.name}'s {label(item)} back unworked: the coin for it is gone."))
            continue
        busy.add(smith.id)
        out.append(Intent(actor_id=smith.id, kind="action", action_id="enhance", target_id=item.id, source="npc"))
    return out
