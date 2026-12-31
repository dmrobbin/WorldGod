"""Resolves one world cycle.

A cycle is one beat. Which systems run on it depends on the clocks (schedule.py): every beat, or on the action tick (every 12 beats), the slow tick (a
day), the strategic tick (three days) or the weekly tick (seven days). Order of play within a cycle:
  1. NPCs decide from the start-of-cycle state.
  2. Player collections are judged against the start-of-cycle state.
     (So a player who returns after a cycle sees the consequences of the last one.)
  3. All world-changing intents (player and NPC) apply in timestamp order.
     (So a theft during the day only takes effect at the boundary, as designed.)
  4. Balance, echo expiry, and invariants.
"""
from __future__ import annotations

import random
import string
import zlib
from dataclasses import dataclass

from .agents import blessing_changed, choose_action
from .goddess import blessing_goddess
from .balance import update_balance
from .factions import decide_orders, run_diplomacy
from .goddess import assess as goddess_assess
from .character import advance, xp_breakdown
from .economy import produce_and_eat
from .brood import queen_spawns
from .mana import regenerate
from .adventuring import adventure, fund_guilds
from .recruitment import regulate
from .names import title_case
from .roster import CROWN_GUARD_CLASS
from .dungeon_ops import expire_due, regenerate as regenerate_dungeons
from .gods import god_acts, spread_rumours
from .power import income
from .treasury import living_costs, open_subsidies, payroll, public_spending, remit
from .skills import skill_actions, update_passives
from .population import grow as grow_population
from .population import region_population
from .raids import spawn_and_expire
from .succession import doomed, resolve_deaths
from .invariants import check_invariants
from .model import Commission, Decision, Echo, Event, NPC, Player, Snapshot, Theft, World
from .money import coins
from .relations import decay_relations, shift_relation
from .rules import apply_effects, entity, requirements_met
from .locations import go_before


@dataclass
class Intent:
    actor_id: str
    kind: str                       # "action" | "deliver" | "collect"
    action_id: str | None = None
    target_id: str | None = None
    commission_id: str | None = None
    payload: dict | None = None
    timestamp: float = 0.5          # position within the cycle, 0..1
    source: str = "npc"             # "npc" | "player"
    player_id: str = ""             # the player who made this choice; empty for the CPU and for scripted intents


STAGE_COUNT = 11  # how many progress.stage() calls one cycle makes, for the progress bar


class _Progress:
    """Reports how far a cycle has got. The callback gets a label and a fraction from 0 to 1. Does nothing without one."""

    def __init__(self, callback):
        self.callback = callback
        self.index = -1

    def stage(self, label: str) -> None:
        self.index += 1
        self._emit(label, self.index / STAGE_COUNT)

    def within(self, label: str, done: int, total: int) -> None:
        if total:
            self._emit(f"{label} ({done} of {total})", (max(self.index, 0) + done / total) / STAGE_COUNT)

    def _emit(self, label: str, fraction: float) -> None:
        if self.callback is not None:
            self.callback(label, min(1.0, fraction))


def run_cycle(world: World, content, player_intents=(), progress=None) -> list[Event]:
    prog = _Progress(progress)
    world.cycle += 1
    n = world.cycle
    start = len(world.events)
    world.contested_this_cycle = set()
    world.drained_this_cycle = set()
    if n % content.config["time"]["clocks"]["action_every"] == 0:  # the first beat of a 12-beat window: CPU people act on staggered beats, so what they may do "once a cycle" is once a window
        world.contested_window = set()
        world.drained_window = set()
        world.laid_low = set()
    from .skills import apply_picks
    apply_picks(world, content, player_intents, n)  # every beat: answers to pending picks land before anything else
    from .schedule import due_clocks, week_days
    due = due_clocks(world, content)  # which slow systems are due on this beat (see schedule.py)
    prog.stage("Deaths and succession")
    if due.slow:
        resolve_deaths(world, content, n)  # the fallen are taken out of the world once a day (a person at the death threshold cannot decide or act in between:
                                           # commitments.alive, and gets no experience: _grant_xp)
        from .succession import ensure_heirs
        ensure_heirs(world, content, n)     # a realm with a king or queen always has a prince or princess to take the throne
    if due.action:
        regenerate(world, content)          # mana comes back; reserved mana does not
        from .combat import recover_wounds
        recover_wounds(world)               # hurt people recover a little each cycle
    prog.stage("Skills and passives")
    if due.action:
        for person, sid, on in update_passives(world, content, n):
            name = content.skills[sid]["label"]
            _event(world, n, "skill", f"{person.name} {'draws on' if on else 'lets go of'} {name}.", actor=person.id)
    prog.stage("Population, raids and recruits")
    if due.slow:
        spawn_and_expire(world, content, n)  # bandit raids come and go
        grow_population(world, content, n)   # people are born where there is room
        regulate(world, content, n)          # adventurers enter the realm while it is short of its ratio
        for queen in queen_spawns(world, content, n):  # the brood queen lays her clutch, costing no food
            _event(world, n, "brood", f"{queen.name} lays a clutch in {world.regions[queen.region].name}.",
                   actor=queen.id)
        from .brood import expand
        for creature in expand(world, content, n):  # a crowded brood spills into the land beside it
            _event(world, n, "brood", f"{creature.name} crosses into {world.regions[creature.region].name}.",
                   actor=creature.id)
    from .monsters import evolve_monsters
    prog.stage("Brood and monsters")
    if due.slow:
        evolve_monsters(world, content, n)   # monsters evolve once their bio-mass and requirements are met (daily; it was every strategic tick)
        for owner in [p for p in world.npcs.values() if (getattr(p, "depths", None) or {}).get("pack")]:   # a player's monster's pack grows by the same rules (monster_pack.py)
            from .monster_pack import grow as grow_pack
            grow_pack(world, content, owner, n)
        for owner in [p for p in world.npcs.values() if (getattr(p, "depths", None) or {}).get("egg")]:   # an egg a monster carries hatches when its day comes (explore.py)
            from .explore import daily as hatch_eggs
            hatch_eggs(world, content, owner, n)
    prog.stage("Payroll, food and taxes")
    if due.slow:
        from .work import open_day
        open_day(world, content)             # the day begins: odd jobs' wage fund is fixed from the treasuries as they stand now
        from .money import collect_levies
        collect_levies(world)                # levies that actions set up since the last slow tick are taken now
        payroll(world, content, n)           # employees are paid first; those unpaid refuse to work
        from .commitments import daily_check
        daily_check(world, content)          # the unpaid, and those with an empty purse, stop what they were committed to
        open_subsidies(world, content, week_days(content) if due.weekly else 1.0)  # realms set aside coin to help the specialists their people cannot pay (a week's worth on the weekly tick, when food is bought)
        if not due.weekly:                   # the other days of the week: set aside what the day's food and rent cost (the weekly tick pays the week's bill from it)
            from .treasury import set_aside
            set_aside(world, content)
        if due.weekly:                       # food, eating, famine, rent and tax are weekly: seven days' worth at once
            from .treasury import release_larders
            release_larders(world)
            days = week_days(content)
            from .stipend import pay_stipends
            pay_stipends(world, content, n, days)     # the realm pays those who cannot afford the week's food, through their settlement's leader (before the food is bought)
            produce_and_eat(world, content, n, days)  # land yields goods, and people buy and eat food
            living_costs(world, content, days)        # rent and tax are paid to the settlement
            from .commitments import weekly_check
            weekly_check(world, content)              # those the food left hungry stop what they were committed to
        remit(world, content)                # governors send the king's share to the treasury
        public_spending(world, content)      # and the realm spends its surplus on its people
        fund_guilds(world, content)          # the realm funds the adventurers' guilds, as a social service

    # Goddesses respond to the start-of-cycle realm, then leaders decide, then members act.
    prog.stage("Gods and goddesses")
    if due.strategic:
        for god in world.gods.values():  # gods gain their power each strategic tick; they do not act on people
            income(world, god.id, f"{god.name} gathers power")
        goddess_assess(world, content, n)
    if due.weekly:
        decide_orders(world, content, n)     # the faction leaders' orders and their diplomacy are weekly
        run_diplomacy(world, content, n)
    if due.strategic:
        spread_rumours(world, content)       # word of open dungeons reaches the next regions
        god_acts(world, content, n)          # the dungeon god, on its schedule, makes a dungeon where it can be cleared

    prog.stage("Deciding what people do")
    if due.action:
        from . import lod
        from .locations import settle
        lod.update(world, content, n)  # who the world is looking at, from the window's first beat (lod.py)
        settle(world, content)  # people are where the clock puts them before they decide (docs/LOCATION_MODEL.md, 6.2)
    npc_intents = _npc_intents(world, content, prog)  # the people whose own beat of the window this is decide (or repeat what they are committed to): commitments.py
    if due.action:
        from .work import crafter_intents
        npc_intents += crafter_intents(world, content, n)  # a smith works the pieces players have left with them
    # a faction that lays low this window generates less chaos and earns less coin
    world.laid_low |= {
        world.person(i.actor_id).faction for i in npc_intents
        if i.kind == "action" and "lay_low" in content.actions[i.action_id].get("effects", {})
        and world.person(i.actor_id) is not None and world.person(i.actor_id).faction
    }

    from .inputlog import record
    record(world, n, player_intents)  # every choice a player made for this cycle, keyed by player id
    for intent in player_intents:
        if intent.kind == "collect":
            _collect(intent, world, n)

    world_intents = [i for i in player_intents if i.kind != "collect"] + npc_intents
    world_intents = _drop_for_sleepers(world, world_intents, n)  # a sleeper takes no choice but to wake
    world_intents = _drop_for_workers(world, world_intents, n)   # a character on a shift finishes it first
    prog.stage("Applying actions")
    world_intents.sort(key=lambda i: (i.timestamp, i.actor_id))
    for intent in world_intents:
        if intent.kind == "action":
            # a player's town choices (piece, option, essence) travel with the intent, so nothing asks mid-cycle
            world.choices = dict((intent.payload or {}).get("choices") or {})
            try:
                done = _apply_action(intent, world, content, _Stream(world, n, f"{intent.actor_id}:{intent.action_id}"), n)
            finally:
                world.choices = {}
            if not done and intent.source == "npc":
                npc = world.npcs.get(intent.actor_id)
                if npc is not None:
                    npc.commit = None  # what they were doing cannot be done now: they decide afresh on their next beat
        elif intent.kind == "deliver":
            _deliver(intent, world, n)
        elif intent.kind == "pick":
            pass  # a pick answer: apply_picks has already applied it at the start of the cycle
        elif intent.kind == "enter":
            _enter(intent, world, content, n)
        elif intent.kind == "move":
            _move(intent, world, content, n)
        elif intent.kind in ("sleep", "wake"):
            _sleep(intent, world, content, n)
        else:
            raise ValueError(f"unknown intent kind {intent.kind!r}")

    from .sleeping import wake_due
    from .travel import advance_trips
    from .work import finish_shifts
    finish_shifts(world, content, n)  # every beat: a shift that has run its time is paid
    wake_due(world, content, n)  # every beat: those whose night is over wake rested (docs/LOCATION_MODEL.md, 6.6)
    advance_trips(world, content, n)  # every beat: the legs of a player's trip that fall due (docs/LOCATION_MODEL.md, 7.2)
    from . import quests
    if world.adv_quests or quests.system_templates(content):   # a quest a player took: a place reached, a deadline passed, a character gone; and the System's offers (quests.py; neither exists in a world no player is in)
        quests.sweep(world, content, n)
    if due.action or npc_intents:  # a few actions send a person somewhere: the second pass, for those who acted this beat
        from .locations import settle
        settle(world, content, {i.actor_id: (i.action_id, i.target_id) for i in npc_intents if i.kind == "action"})
    prog.stage("Adventurers and wild creatures")
    from .instance import come_back
    come_back(world, content, n)             # every beat: the parties whose time in a dungeon is up come out, and their runs are settled now
    if due.slow:
        adventure(world, content, n)         # guilds enlist, rest, send parties into dungeons, and buy their loot (daily; it was every action tick)
        resolve_deaths(world, content, n)
    from .wild import clash, resolve_wild, spawn_wild
    if due.slow:
        spawn_wild(world, content, n)        # wild creatures come and go outside the settlements
        resolve_wild(world, content, n)      # brood and guards hunt them: XP for the killer, meat for the brood
        clash(world, content, n)             # and now and then two kinds meet: the record of how far each line has grown moves (nothing else does)
    prog.stage("Experience and balance")
    if due.action:
        _grant_xp(world, content, n)  # only people who survived the action tick earn their experience
    if due.slow:
        messages, balance_record = update_balance(world, content)
        world.balance_log.append(balance_record)
        for message in messages:
            _event(world, n, "balance", message)
        regenerate_dungeons(world, content, n)  # scratch: treasure regrows in dungeons nobody has entered
        expire_due(world, n)                 # dungeons that were never cleared collapse, returning their power
    if due.weekly:
        decay_relations(world, 1 - (1 - content.config["relations"]["decay"]) ** week_days(content))  # the daily drift, compounded over the week
    if due.action:
        _expire_echoes(world, n)
    prog.stage("Checks")
    if due.slow:  # the invariant checks run on the slow tick; the snapshot is taken every beat
        for problem in check_invariants(world):
            _event(world, n, "invariant", problem)
    realm = content.config["factions"]["roles"]["realm"]
    world.snapshots.append(Snapshot(
        cycle=n,
        score=world.pressure.score,
        faction_power={f.id: world.faction_power(f.id) for f in world.factions.values()},
        region_owner={r.id: r.owner for r in world.regions.values()},
        relations=dict(world.relations),
        goddess_power={g.id: g.power for g in world.goddesses.values()},
        crown_members=sum(1 for n in world.npcs.values() if n.faction == realm),
        region_population={r.id: region_population(world, r.id) for r in world.regions.values()},
        crown_guards=sum(1 for n in world.npcs.values() if n.faction == realm and n.cls == CROWN_GUARD_CLASS),
    ))
    return world.events[start:]


def queue_xp(world, content, person_id: str, amount: float, gid="", faith: float = 1.0) -> None:
    """Earn experience. A player's own character is paid at once, at the beat it was earned (hunt, prayer, an action, a dungeon run), so the level
    it brings is on the page straight away. Everyone else queues it for the action tick (`_grant_xp`), as before. The dead earn nothing either way
    (`_grant_xp` drops a dead person's share), and a character whose power is at the death threshold is not paid early."""
    world.pending_xp.append((person_id, amount, gid, faith))
    person = world.npcs.get(person_id)
    if person is not None and getattr(person, "controlled_by", "") and person_id not in world.dead and not doomed(content, person):
        _grant_xp(world, content, world.cycle, only={person_id})


def refresh_passives(world, content, person, n: int | None = None) -> None:
    """Switch a player's character's passives on or off now, from their gear, skills and class as they stand. It runs the moment any of those
    changes (an action, a pick, a level, a new class), so the page never shows a passive a beat behind. CPU people keep the action tick's pass."""
    if not getattr(person, "controlled_by", ""):
        return
    n = world.cycle if n is None else n
    for who, sid, on in update_passives(world, content, n, only=person):
        name = content.skills[sid]["label"]
        _event(world, n, "skill", f"{who.name} {'draws on' if on else 'lets go of'} {name}.", actor=who.id)


def _grant_xp(world, content, n: int, only: set | None = None) -> None:
    """Pay the experience waiting to be paid. With `only` (people's ids) just theirs is paid and the rest waits for the action tick: a player's dungeon
    run pays its members as they come out, so the level they earn is on the page straight after the run card, not up to 12 beats later."""
    kept = []
    from . import xp_rules
    boost = xp_rules.global_multiplier(content)   # config xp.global_multiplier: every gain, once, here
    for pid, amount, gid, faith in world.pending_xp:
        if only is not None and pid not in only:
            kept.append((pid, amount, gid, faith))
            continue
        if pid in world.dead:
            continue
        from . import levelup
        amount = amount * boost
        person = world.npcs.get(pid) or world.players.get(pid)
        if person is None and "-pack-" in pid:   # a member of a player's monster's pack (monster_pack.py): kept on the player, never in the world, and the world is told nothing of its levels
            from .monster_pack import member_of
            mate = member_of(world, pid)
            if mate is not None and mate.power > 0:
                mate.xp += amount / xp_rules.divider(content, mate)
                advance(mate, content, world)
            continue
        if person is None or (pid in world.npcs and doomed(content, person)):  # the dead do not level, nor one who has fallen but is not yet taken out of the world
            continue
        amount = amount / xp_rules.divider(content, person)  # a person with many levels behind them climbs a little slower (config xp.total_level_divider; off: 1)
        was = levelup.note_before(world, content, person, amount)   # a player's character that this takes up a level: how they stood (levelup.py)
        person.xp += amount
        if gid:  # record what she added, so the report can show her effect on growth
            world.xp_log.append((n, pid, gid, amount, amount / faith))
        known = set(getattr(person, "skills", []))
        for level in advance(person, content, world):
            who = "A hidden presence" if getattr(person, "hidden", False) else person.name
            cls = title_case(person.cls)
            _event(world, n, "level", f"{who} reached level {level} as a {cls}.", actor=pid)
        for sid in getattr(person, "skills", []):
            if sid not in known:
                who = "A hidden presence" if getattr(person, "hidden", False) else person.name
                _event(world, n, "skill", f"{who} learns {content.skills[sid]['label']}.", actor=pid)
        if getattr(person, "controlled_by", ""):
            levelup.note_after(world, content, person, was)
            refresh_passives(world, content, person, n)  # a new skill or class level may bring a passive
    world.pending_xp = kept


def _event(world: World, n: int, kind: str, text: str,
           actor: str | None = None, action: str | None = None) -> None:
    world.events.append(Event(cycle=n, kind=kind, text=text, actor=actor, action=action))


def _key(world: World, beat: int, who: str) -> int:
    """An integer seed for one person (or one intent) on one beat: a pure function of the world's seed, the beat and who. Integers, not
    strings: a string seed costs about 400 microseconds on PyPy (it is hashed in Python), an integer about 27 (docs/CPUS_G10.md, D8)."""
    return zlib.crc32(f"{world.seed}:{beat}:{who}".encode())


def _unit(world: World, beat: int, who: str) -> float:
    """A number in [0, 1) for one person on one beat, for the order their repeated action lands in. No random generator is built."""
    return _key(world, beat, who) / 4294967296.0


class _Stream:
    """The random stream an action's effects draw from: seeded from the world, the beat and who acts, so it does not depend on who else
    acted or in what order. The generator is built on the first draw (most actions draw nothing)."""

    def __init__(self, world: World, beat: int, who: str):
        self._seed, self._rng = _key(world, beat, who), None

    def __getattr__(self, name):
        if self._rng is None:
            self._rng = random.Random(self._seed)
        return getattr(self._rng, name)


def _npc_intents(world: World, content, prog=None) -> list[Intent]:
    """What the CPU people whose beat this is do: each either repeats what they are committed to, or chooses afresh (commitments.py). With
    npc.commit off, everyone chooses afresh on the action tick, as before."""
    from . import commitments
    beat = world.cycle
    if commitments.enabled(content):
        due = [n for n in world.npcs.values() if commitments.acts_this_beat(world, content, n, beat)]
    else:
        due = list(world.npcs.values()) if beat % content.config["time"]["clocks"]["action_every"] == 0 else []
    if not due:
        return []
    due.sort(key=lambda n: n.id)
    repeats, fresh = [], []
    for npc in due:
        if npc.controlled_by or doomed(content, npc):
            continue
        if npc.away:  # a party inside a dungeon does nothing in the world, and when it comes out it decides afresh
            commitments.interrupt(npc, "away")
            continue
        if npc.id in world.refusing:  # unpaid employees do not work this cycle
            continue
        if commitments.enabled(content) and commitments.active(npc, beat):
            repeats.append(npc)
        else:
            fresh.append(npc)
    intents = []
    for npc in repeats:  # still committed: do it again, as before, without scoring the options again
        c = npc.commit
        if c.get("lumped"):  # a far person's lump was applied for all of this stretch when they chose it (lod.py)
            commitments.STATS["lumped"] += 1
        elif c["action"]:
            commitments.STATS["repeated"] += 1
            intents.append(Intent(actor_id=npc.id, kind="action", action_id=c["action"], target_id=c["target"], timestamp=_unit(world, world.cycle, npc.id), source="npc",
                                  payload={"repeat": True}))
        else:
            commitments.STATS["idle"] += 1
    if fresh:
        intents += _decide(world, content, fresh, prog)
    return intents


def _decide(world: World, content, people: list, prog=None) -> list[Intent]:
    # Every faction's wage bill, worked out once. Nothing changes while NPCs choose, so one pass is enough.
    wages = content.config["economy"]["wages"]
    world.wage_bills = {f: 0.0 for f in world.factions}
    for n in world.npcs.values():
        if n.faction in world.wage_bills:
            world.wage_bills[n.faction] += wages.get(n.cls, 0.0)
    # Who is in each region, sorted by id, so choices look up a region's people instead of scanning everyone.
    world.region_npcs = {r: [] for r in world.regions}
    for n in sorted(world.npcs.values(), key=lambda n: n.id):
        if not n.away:  # the party inside a dungeon is not in the region (instance.py)
            world.region_npcs.setdefault(n.region, []).append(n)
    world.decision_memo = {}  # passive totals and worn gear, looked up once each for this phase
    try:
        return _choose_all(world, content, people, prog)
    finally:
        world.wage_bills = None
        world.region_npcs = None
        world.decision_memo = None


def _choose_all(world: World, content, people: list, prog=None) -> list[Intent]:
    """`people`: who chooses afresh now, sorted by id (they are not a player's, not away, not fallen, not unpaid: `_npc_intents`)."""
    from . import commitments, lod
    intents = []
    tiers = lod.active(world)  # with tiers, a far person's choice holds them for a day (lod.far_length), so they are scored about once in it
    for i, npc in enumerate(people):
        if prog is not None and i % 25 == 0:
            prog.within("Deciding what people do", i, len(people))
        commitments.STATS["decided"] += 1
        rng = random.Random(_key(world, world.cycle, npc.id))  # this person's own draws this beat: the noise of their scoring, then their place in the beat's order
        chosen, candidates = choose_action(npc, world, content, rng)
        world.decisions.append(Decision(
            cycle=world.cycle, npc_id=npc.id,
            threshold=content.config["npc"]["act_threshold"],
            candidates=candidates, chosen=chosen,
            blessing_changed=blessing_changed(candidates, chosen),
            blessed_by=blessing_goddess(world, npc) or "",
            chosen_tags=list(content.actions[chosen.action_id].get("tags", [])) if chosen else [],
        ))
        far = 0
        if commitments.enabled(content):
            far = lod.far_length(world, content, npc, npc.commit is None) if tiers and lod.tier_of(world, npc) == 2 else 0
            commitments.commit(world, content, npc, chosen.action_id if chosen else None, chosen.target_id if chosen else None, world.cycle, far)
        if chosen is None:
            continue
        payload = None
        if far and npc.commit and npc.commit["action"] == chosen.action_id:
            k = lod.lump_size(world, content, npc, chosen.action_id, npc.commit["until"], world.cycle)
            if k > 1:
                npc.commit["lumped"] = True
                payload = {"lump": k}
        intents.append(Intent(
            actor_id=npc.id, kind="action", action_id=chosen.action_id, target_id=chosen.target_id,
            timestamp=rng.random(), source="npc", payload=payload,
        ))
    return intents


def _describe(action: dict, actor, world: World, target_id: str | None) -> str:
    target_name = ""
    if target_id in world.gear:
        from .gear import label
        target_name = label(world.gear[target_id])
    elif target_id in world.npcs:
        target = world.npcs[target_id]
        target_name = "a hidden presence" if target.hidden else target.name
    elif target_id in world.regions:
        target_name = world.regions[target_id].name
    elif target_id in (((world.content.config.get("wild") or {}).get("hunt") or {}).get("bands") or {}):  # a hunt's band (activities.py)
        target_name = world.content.config["wild"]["hunt"]["bands"][target_id]
    elif target_id in ((world.content.config.get("market") or {}).get("base_prices") or {}):  # a material sold from the pack (counter.py)
        from .counter import label as material_label
        target_name = material_label(target_id).lower()
    elif target_id in ((world.content.config.get("knowledge") or {}).get("items") or {}):  # something read from the pack (lore.py)
        target_name = f"the {world.content.config['knowledge']['items'][target_id]['label'].lower()}"
    elif target_id in world.content.classes:  # a class taken up at the guild desk (reclass.py)
        target_name = title_case(target_id)
    # Player crimes are public news, so the thief stays anonymous. Hidden people stay unseen.
    if action.get("crime") and isinstance(actor, Player):
        actor_name = "A masked thief"
    elif isinstance(actor, NPC) and actor.hidden:
        actor_name = "A hidden presence"
    else:
        actor_name = actor.name
    text = f"{actor_name} {action['label'].format(target=target_name)}"
    if "{target}" not in action["label"]:
        text += f" in {world.regions[actor.region].name}"
    return text


def _apply_action(intent: Intent, world: World, content, rng, n: int) -> bool:
    """Do one action. True if it was done, False if it could not be (the actor has fallen, the target cannot be affected, a requirement fails)."""
    action = content.actions[intent.action_id]
    if intent.actor_id not in world.npcs and intent.actor_id not in world.players:
        # a person who fell earlier this cycle (or was removed) cannot act on a choice queued before that
        _event(world, n, "failed", f"{intent.actor_id} could not act: they have fallen.",
               actor=intent.actor_id, action=intent.action_id)
        return False
    target = world.npcs.get(intent.target_id) if intent.target_id else None
    if target is not None and (getattr(target, "stand_in", False) or getattr(target, "asleep_until", -1) >= 0 or getattr(target, "away", "")):  # a stand-in, a sleeper or a party inside a dungeon cannot be affected by other people's actions
        _event(world, n, "failed", f"{intent.actor_id} could not act: {target.name} cannot be affected.",
               actor=intent.actor_id, action=intent.action_id)
        return False
    actor = entity(world, intent.actor_id)

    reason = requirements_met(action, actor, world, intent.target_id)
    if reason is not None:
        if intent.source == "player":
            _event(world, n, "failed", f"{actor.name} could not act: {reason}.",
                   actor=actor.id, action=intent.action_id)
        return False

    if intent.source == "player" and getattr(actor, "controlled_by", "") and not (intent.payload or {}).get("resume"):   # a gathering shift or a piece at the bench holds a player for its time, and is done when it ends
        from . import costs
        hold = costs.hold_beats(content, action, intent.action_id)
        if hold > 1:
            from .activities import begin
            from .rules import is_make
            taken = {}
            if is_make(action, actor):   # the materials are taken, and the shortfall paid for, as the work begins: the price on the card is the price paid (making.py)
                from . import making
                taken = {"made_from": making.take(world, content, actor, action, f"{actor.name}: {action['label']}")}
            began = begin(world, content, actor, "labour", hold, action.get("verb") or action["label"], "", action=intent.action_id, target=intent.target_id, **taken)
            _event(world, n, "action", f"{actor.name}: {action.get('verb') or action['label']}, until {began['until']}.", actor=actor.id, action=intent.action_id)
            return True
    contested_region = world.regions.get(intent.target_id)
    prior_owner = contested_region.owner if contested_region else None
    if intent.source == "npc":
        go_before(world, actor, action, intent.target_id)  # a CPU whose rule is the site goes to the person or the place first (G10)
    scale = int((intent.payload or {}).get("lump", 1))  # a far person's lump: one application for the repeats of their stretch (lod.py)
    result = apply_effects(action, actor, intent.target_id, world, rng, scale)
    amount, faith, gid = xp_breakdown(world, content, actor, action)
    queue_xp(world, content, actor.id, amount * scale, gid, faith)
    if getattr(actor, "sworn", ""):   # a character sworn at the Sacred Rite: her side's acts raise her favour, the other's lower it (sacred.py; only players swear)
        from .sacred import count_act
        count_act(world, content, actor, action, scale)
    system_answer = bool((action.get("effects") or {}).get("system_quest"))   # an answer to a System quest says its own sentence, whole (quests.system_apply), or nothing
    text = result.get("system_quest") or "" if system_answer else _describe(action, actor, world, intent.target_id)
    cfg = content.config["relations"]
    if result["contest"] == "won":
        text += f". {contested_region.name} changed hands"
    elif result["contest"] == "lost":
        text += ", but the attack was driven back"
    if result.get("refused"):
        text += f", but {result['refused']} would not be persuaded"
    if result.get("bought_potion"):
        text += result["bought_potion"]
    if result.get("heard"):
        text += f": {result['heard']}"
    for key in ("sold", "signed_on", "bought_kit", "bought_gear", "commissioned_gear", "finished_gear", "traded", "quest"):  # the counters (counter.py, shop.py, trade.py)
        if result.get(key):
            text += result[key]
    if result.get("hunt_until"):
        text += f", until {result['hunt_until']}"
        if result.get("hunt_warning"):
            text += f". {result['hunt_warning']}"
    if result.get("pray_until"):
        text += f", until {result['pray_until']}"
    if result.get("rite_until"):
        text += f", until {result['rite_until']}"
    if result.get("rest_until"):
        text += f", until {result['rest_until']}"
    if result.get("treat_until"):
        text += f", until {result['treat_until']} for {coins(result['treat_price'])} coin"
    if result.get("drank"):
        text += result["drank"]
    if result.get("put_away"):
        text += f", and put away {result['put_away']}"
    if result.get("lesson"):
        text += f": {result['lesson'].replace('_', ' ')}, until {result['lesson_until']}"
    for key in ("told", "bought_lore", "read_lore"):  # what a person told, what was bought, what a thing read said (lore.py)
        if result.get(key):
            text += f": {result[key]}"
    if result.get("shift_until"):
        text += f", a shift until {result['shift_until']} for {coins(result['wage'])} coin"
    if result.get("made_from"):   # a player's making: what it took from the pack and the market, and where the piece is (making.py)
        from .making import card as made_card
        text += made_card(world, actor, result)
    if result.get("gathered"):
        from .gathering import text as gathered_text
        text += gathered_text(result["gathered"])
    if result.get("masterwork"):
        text += f", and {result['masterwork']} is now a grade finer"
    if result.get("enhanced"):
        text += f", and it is now {result['enhanced']}"
    if result.get("enchanted"):
        text += f", and it now carries the {result['enchanted']} enchantment"
    if result.get("enchant_failed"):
        text += f", but the enchantment on {result['enchant_failed']} did not take and the coin is lost"
    if result.get("enhance_failed"):
        text += f", but the attempt on {result['enhance_failed']} failed and the coin is lost"
    if text:
        _event(world, n, "crime" if action.get("crime") else "action", text if text.endswith(".") else text + ".",  # (a rumour already ends its sentence)
               actor=actor.id, action=intent.action_id)

    if result["contest"] and isinstance(actor, NPC) and actor.faction and prior_owner:
        won = result["contest"] == "won"
        shift_relation(world, actor.faction, prior_owner,
                       cfg["raid_won"] if won else cfg["raid_lost"],
                       f"raid on {contested_region.name} ({'won' if won else 'driven back'})", n)

    if action.get("crime") and isinstance(actor, NPC) and intent.target_id in world.npcs:
        victim = world.npcs[intent.target_id]
        shift_relation(world, actor.faction, victim.faction, cfg["theft"],
                       f"theft from {victim.name}", n)

    if result["converted"]:
        _event(world, n, "turn", f"{result['converted']} has been turned to a new cause, without a word.",
               actor=actor.id, action=intent.action_id)

    target = world.npcs.get(intent.target_id)
    if target is not None and not target.faction and content.classes[target.cls].get("any_action"):
        from .character import _cfg
        # a villager who takes part in an action, even as its target, learns from it too
        share = _cfg(content)["xp_per_action"] * content.classes[target.cls].get("xp_multiplier", 1.0) * 0.5
        queue_xp(world, content, target.id, share, "", 1.0)

    loot = {item: amount for item, amount in result["taken"].items() if amount > 0}
    if action.get("crime") and isinstance(actor, Player) and loot:
        _spawn_echo(world, content, actor, intent.target_id, loot, n)
    if getattr(actor, "controlled_by", ""):
        refresh_passives(world, content, actor, n)  # gear put on or away, a class learnt: their passives follow now
    return True


def apply_instant(world: World, content, intent: Intent, seq: int) -> list[Event]:
    """Resolve one player's counter transaction now, while the world stands between two beats (docs/TOWN_AND_TIME.md, T3a).

    It is the same code a beat runs for the same action (_apply_action), at the beat the world is at: no beat passes, no clock is due, no
    one else decides anything. Its randomness is its own stream, keyed by the beat and the interaction's number, so it never touches the
    beat's stream and a replay draws the same. Its events carry the beat the world stands at. Returns the events it made."""
    n = world.cycle
    start = len(world.events)
    if intent.kind == "offer":  # a player accepts or declines what has been offered them
        from . import offers
        return offers.apply(world, content, intent.actor_id, (intent.payload or {}).get("offer", ""), bool((intent.payload or {}).get("accept")))
    if intent.kind == "party":  # a player takes companions along (or goes on alone): no action, no randomness
        from . import party
        return party.apply(world, content, intent.actor_id, list((intent.payload or {}).get("companions") or []))
    if intent.kind == "pack":  # a player lets a member of their monster's pack go, or renames one (monster_pack.py): no action, no randomness
        from . import monster_pack as pack
        return pack.apply(world, content, intent.actor_id, dict(intent.payload or {}))
    if intent.kind == "relic":  # an admin puts a blessed weapon in a character's pack (gear.give_relic): no action, no randomness
        from .gear import give_relic
        return give_relic(world, content, intent.actor_id, str((intent.payload or {}).get("relic", "")))
    if intent.kind == "fall":  # a player answers their fallen character's screen: spin the wheel, or fade into history (fall.py)
        from . import fall
        return fall.apply(world, content, intent.actor_id, (intent.payload or {}).get("fall", ""), (intent.payload or {}).get("choice", ""))
    if intent.kind == "pick":  # a player answers a pending pick (a skill from a slot, a spell): it is learnt now, not at the next beat
        from .skills import apply_pick
        apply_pick(world, content, intent, n)
        return world.events[start:]
    rng = random.Random(f"{world.seed}:{n}:i{seq}")
    world.choices = dict((intent.payload or {}).get("choices") or {})
    try:
        _apply_action(intent, world, content, rng, n)
    finally:
        world.choices = {}
    return world.events[start:]


def _spawn_echo(world: World, content, thief: Player, victim_id: str, loot: dict, n: int) -> None:
    lifespan = content.config["echo"]["lifespan_cycles"]
    region = world.regions[thief.region]
    echo_id = f"echo-{n}-{len(world.echoes) + 1}"
    world.echoes[echo_id] = Echo(
        id=echo_id,
        name="Masked thief",
        region=thief.region,
        power=thief.power,
        loot=dict(loot),
        created_cycle=n,
        expires_cycle=n + lifespan,
        clue=f"Witnesses describe a masked figure in a lantern-blue cloak, last seen in {region.name}.",
        source_player=thief.id,
    )
    world.thefts.append(Theft(cycle=n, victim=victim_id, thief=thief.id, echo_id=echo_id))
    _event(world, n, "echo", f"Word spreads of a masked thief in {region.name}.", actor=thief.id)


def _enter(intent: Intent, world: World, content, n: int) -> None:
    """A controlled person enters a dungeon, with the companions and choices named on the intent (see dungeon_choices)."""
    from .dungeon_choices import enter_dungeon
    person = world.npcs.get(intent.actor_id)
    if person is None:
        _event(world, n, "failed", f"{intent.actor_id} could not enter a dungeon: they have fallen.",
               actor=intent.actor_id, action="enter")
        return
    payload = intent.payload or {}
    if payload.get("halls"):  # a player's adventurer in the Proving Halls: goes in, goes on, rests, searches, answers what it found, or leaves (halls.py)
        from . import halls
        record = halls.enter(world, content, person, payload["halls"], n, payload)
        if "reason" in record:
            _event(world, n, "failed", f"{person.name} could not do that in the Proving Halls: {record['reason']}.", actor=person.id, action="enter")
        return
    if payload.get("depths"):  # a player's monster goes down a floor of the Depths, or to its warden (depths.py): no dungeon of the world
        from . import depths
        record = depths.enter(world, content, person, payload["depths"], n, payload)
        if "reason" in record:
            _event(world, n, "failed", f"{person.name} could not go down: {record['reason']}.", actor=person.id, action="enter")
        return
    record = enter_dungeon(world, content, person, payload.get("dungeon", ""), payload.get("companions", []),
                           payload.get("choices", {}), n)
    if "reason" in record:
        _event(world, n, "failed", f"{person.name} could not enter: {record['reason']}.", actor=person.id, action="enter")
    else:
        dungeon = world.dungeons.get(record["dungeon"])  # the dungeon by name ("Sunken Crypt, rank F"), not by id (its site is gone once it is cleared)
        name = f"{string.capwords(content.dungeons['themes'].get(dungeon.theme, {}).get('label', dungeon.theme))}, rank {dungeon.rank}" if dungeon is not None else record["dungeon"]
        _event(world, n, "dungeon", f"{person.name} goes into {name}.", actor=person.id, action="enter")  # they are away from here: the run is played out when their time is up (instance.py)


def _drop_for_sleepers(world: World, intents: list, n: int) -> list:
    """A sleeping person's other choices are refused, with a word, so a player is not left wondering. Waking is always allowed."""
    kept = []
    for intent in intents:
        person = world.npcs.get(intent.actor_id)
        if intent.source == "player" and intent.kind != "wake" and person is not None and person.asleep_until >= 0:
            _event(world, n, "failed", f"{person.name} could not {intent.kind}: they are asleep.", actor=person.id, action=intent.kind)
            continue
        kept.append(intent)
    return kept


def _drop_for_workers(world: World, intents: list, n: int) -> list:
    """A player's character on a shift of odd jobs takes no other choice until it ends, and is told so."""
    from . import schedule
    kept = []
    for intent in intents:
        person = world.npcs.get(intent.actor_id)
        if intent.source == "player" and person is not None and person.shift:
            until = schedule.calendar_at(person.shift["until"], world.content).clock
            _event(world, n, "failed", f"{person.name} could not {intent.kind}: they are on a shift until {until}.", actor=person.id, action=intent.kind)
            continue
        kept.append(intent)
    return kept


def _sleep(intent: Intent, world: World, content, n: int) -> None:
    """A controlled person goes to bed at an inn or at home, or wakes early."""
    from .sleeping import go_to_bed, wake_early
    person = world.npcs.get(intent.actor_id)
    if person is None:
        _event(world, n, "failed", f"{intent.actor_id} could not {intent.kind}: they have fallen.", actor=intent.actor_id, action=intent.kind)
        return
    reason = wake_early(world, content, person, n) if intent.kind == "wake" else go_to_bed(
        world, content, person, (intent.payload or {}).get("at", ""), n, (intent.payload or {}).get("evolve"), (intent.payload or {}).get("rest_until") or "")
    if reason:
        _event(world, n, "failed", f"{person.name} could not {intent.kind}: {reason}.", actor=person.id, action=intent.kind)


def _move(intent: Intent, world: World, content, n: int) -> None:
    """A controlled person sets off for a place, a home, a site or a zone, or stops (docs/LOCATION_MODEL.md, 7.3)."""
    from .travel import start_move
    person = world.npcs.get(intent.actor_id)
    if person is None:
        _event(world, n, "failed", f"{intent.actor_id} could not move: they have fallen.", actor=intent.actor_id, action="move")
        return
    reason = start_move(world, content, person, (intent.payload or {}).get("to") or {}, n)
    if reason:
        _event(world, n, "failed", f"{person.name} could not move: {reason}.", actor=person.id, action="move")


def _fallen(intent: Intent, world: World, n: int) -> bool:
    """True, with a logged failure, if the player who made this choice is no longer in the world."""
    if intent.actor_id in world.players:
        return False
    _event(world, n, "failed", f"{intent.actor_id} could not {intent.kind}: they have fallen.",
           actor=intent.actor_id, action=intent.kind)
    return True


def _deliver(intent: Intent, world: World, n: int) -> None:
    if _fallen(intent, world, n):
        return
    player = world.players[intent.actor_id]
    npc = world.npcs.get(intent.target_id)
    if npc is None:
        _event(world, n, "failed", f"{player.name} found no one to hand the materials to; they have fallen.",
               actor=player.id, action="deliver")
        return
    items: dict = intent.payload["items"]
    missing = [item for item, qty in items.items() if player.inventory.get(item, 0) < qty]
    if missing:
        _event(world, n, "failed", f"{player.name} does not have {', '.join(missing)} to hand over.",
           actor=player.id, action="deliver")
        return

    for item, qty in items.items():
        player.inventory[item] -= qty
        npc.inventory[item] = npc.inventory.get(item, 0) + qty
    from .commitments import interrupt
    interrupt(npc, "offer")  # a commission handed to them: they decide afresh (and take it up)

    offer = intent.payload["commission"]
    commission_id = f"com-{player.id}-{n}"
    world.commissions[commission_id] = Commission(
        id=commission_id,
        player_id=player.id,
        npc_id=npc.id,
        reward=offer["reward"],
        requires=dict(offer["requires"]),
        created_cycle=n,
    )
    _event(world, n, "commission",
           f"{npc.name} agrees to make {player.name} a {offer['reward']} in return for the materials.",
           actor=player.id, action="deliver")


def _collect(intent: Intent, world: World, n: int) -> None:
    if _fallen(intent, world, n):
        return
    commission = world.commissions[intent.commission_id]
    player = world.players[intent.actor_id]

    if commission.status != "open":
        _event(world, n, "failed", f"{player.name}'s commission is already settled.")
        return
    npc = world.npcs.get(commission.npc_id)
    if npc is None:
        commission.status = "lost"
        _event(world, n, "commission",
               f"{player.name}'s commission is lost: the one who promised the {commission.reward} has fallen.",
               actor=player.id, action="collect")
        return

    missing = [item for item, qty in commission.requires.items() if npc.inventory.get(item, 0) < qty]
    if not missing:
        for item, qty in commission.requires.items():
            npc.inventory[item] -= qty
        player.inventory[commission.reward] = player.inventory.get(commission.reward, 0) + 1
        commission.status = "fulfilled"
        _event(world, n, "commission", f"{npc.name} hands {player.name} the {commission.reward}, with thanks.",
               actor=player.id, action="collect")
        return

    commission.status = "robbed"
    theft = next(
        (t for t in reversed(world.thefts)
         if t.victim == npc.id and t.cycle >= commission.created_cycle),
        None,
    )
    world.quests.append({
        "player_id": player.id,
        "kind": "find_thief",
        "commission": commission.id,
        "echo_id": theft.echo_id if theft else None,
        "status": "open",
    })
    _event(world, n, "commission",
           f"{npc.name} apologises to {player.name}: he was robbed and is missing "
           f"{', '.join(missing)}. A new lead is open.", actor=player.id, action="collect")


def _expire_echoes(world: World, n: int) -> None:
    for echo in list(world.echoes.values()):
        if n >= echo.expires_cycle:
            del world.echoes[echo.id]
            _event(world, n, "echo", f"The masked thief in {world.regions[echo.region].name} has vanished.")
