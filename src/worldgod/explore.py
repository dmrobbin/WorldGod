"""Explore: what a monster of the Depths does from a rest area instead of a plain hunt (docs/LABYRINTHS.md, step E2).

The monster goes looking (the hunt's own search time, config time.durations.hunt_wild). When the search ends it has found one of seventeen things, drawn by the floor's odds (config
`depths.explore.odds`, so the rare ones stay rare): a lone creature to hunt, a wounded giant, a baby, a clash of titans, a sleeping den, a rival, a stalker, an ambush, a guarded clutch, a
shed husk, a carcass, a swarm, two creatures at each other's throats, the warden's marks, surface scouts (C only), a glowing pool, or nothing. A result with a choice is kept on the
monster as a **card** (`person.depths["explore"]`, which says what was found, the choices and their reasons); the choice is an intent like any other (`depths.enter`, what "choose"), so
every result and every choice is logged and replays. A choice that ends in a fight starts it one beat later (a shift, as the hunt's search is) and the fight is the normal one
(`encounters.settle` with an `arena`: temporary allies, stunned foes, foes at part of their hit points, a status at the start); what else comes of a choice is paid at once. The result is told on
a short card (`depths["hunt_result"]`, the same one the hunt uses).

What a result leaves behind is kept on the monster until the matching fight (`depths["effects"]`: a lingering poison, a studied warden's weakness, a pool's blessing or curse) and shown on
the main screen, and an egg is held in `depths["egg"]` until it hatches into a member of the pack (`daily`). Nothing here is in the world: every draw is from the world's seed, the monster and the
beat, and a world with no monster player never reaches this file (the digests held).

Nothing in this file is shown to anyone but the monster's own player; the shapes of the card, the arena and the spec are written where they are made.
"""
from __future__ import annotations

import random

from .model import Event

ORDER = ["F", "E", "D", "C", "B", "A"]   # the ratings, weakest first (a giant is a stage of the rating above the floor's)

RESULTS = ("hunt", "wounded_giant", "baby", "titans", "den", "rival", "stalked", "ambushed", "clutch", "husk", "carcass", "swarm", "two_fighting", "marks", "scouts", "pool", "nothing")


# --- config, text, the records ----------------------------------------------------------------------------------------------------------------

def cfg(content) -> dict:
    return ((content.config.get("depths") or {}).get("explore")) or {}


def _text(content, rid: str) -> dict:
    return ((cfg(content).get("text") or {}).get(rid)) or {}


def _say(variants, rng) -> str:
    return str(rng.choice(variants)) if isinstance(variants, list) and variants else str(variants or "")


def _rank_value(content, table, rank: str, default=0.0):
    return (table or {}).get(rank, default)


def pending(person) -> dict | None:
    """The card of a result that waits on a choice, or None."""
    return (getattr(person, "depths", None) or {}).get("explore") or None


def effects_of(person) -> list:
    return list((getattr(person, "depths", None) or {}).get("effects") or [])


def egg_of(person) -> dict | None:
    return (getattr(person, "depths", None) or {}).get("egg") or None


def _stamp(person, beat: int) -> str:
    return f"{person.id}:{beat}"


# --- the odds ---------------------------------------------------------------------------------------------------------------------------------

def weights(content, person) -> dict:
    """The weight of each result for this floor: the config's, less the results the rules keep out: the warden's marks once this floor's warden is beaten, the scouts off the floors that are
    not `scouts_on`. A result with no weight is never drawn."""
    from . import depths
    rank = depths.rank_of(content, person)
    table = {k: float(v) for k, v in ((cfg(content).get("odds") or {}).get(rank) or {}).items() if k in RESULTS and float(v) > 0}
    if rank in (person.depths.get("wardens") or []):
        table.pop("marks", None)
    if rank not in (cfg(content).get("scouts_on") or []):
        table.pop("scouts", None)
    return table


def draw(world, content, person, began: int) -> str:
    """The result a search that began at `began` finds: one draw from the world's seed, the monster and the beat."""
    table = weights(content, person)
    rng = random.Random(f"{world.seed}:depths-explore:{_stamp(person, began)}:draw")
    ids = sorted(table)
    return rng.choices(ids, [table[i] for i in ids])[0]


# --- the pieces results are made of ------------------------------------------------------------------------------------------------------------

def _member(content, line_id: str, stage_id: str, level: int, pace: float) -> dict:
    """One creature as a hunt's record has it (wild._member), at this level and pace."""
    from . import depths, wild
    m = wild._member(content, depths.wild_kind_of(content, line_id, stage_id), stage_id, max(1, int(level)), "")
    m.update({"pace": float(pace), "band": "near", "warning": "", "adds": [], "surprise": False})
    return m


def _foe(content, rank: str, rng, level: int | None = None, pace: float | None = None, avoid: str = "") -> dict:
    """A creature of the floor: a stage of its rank that its themes hold, at the floor's foe level and hunt pace (a level and a pace may be given)."""
    from . import depths
    pool = [p for p in depths.hunt_pool(content, rank) if p[0] != avoid] or depths.hunt_pool(content, rank)
    line_id, stage_id = rng.choice(pool)
    return _member(content, line_id, stage_id, depths.floor_cfg(content, rank)["foe_level"] if level is None else level, depths.hunt_pace(content, rank) if pace is None else pace)


def _next_rating(rank: str) -> str:
    return ORDER[min(ORDER.index(rank) + 1, len(ORDER) - 1)]


def _stronger(content, rank: str, rng, level: int, pace: float) -> dict:
    """A creature of the rating above the floor's: any stage of that rating the wild table knows a creature of."""
    rating = _next_rating(rank)
    pool = sorted({(lid, st["id"]) for lid in content.monsters for st in content.monsters[lid]["stages"]
                   if st.get("rating") == rating and any(spec.get("line") == lid for spec in content.wild.values())})
    line_id, stage_id = rng.choice(pool)
    return _member(content, line_id, stage_id, level, pace)


def _row(content, m: dict) -> dict:
    """A creature for a card: its name, line, rank and level."""
    from . import wild
    return {"name": m["label"], "line": wild.line_tag(wild.line_label(content, m.get("line") or ""), m["label"]), "rank": m["rating"], "level": m["level"]}


def _a(word: str) -> str:
    """The word with its article: "a chicken", "an ant"."""
    return ("an " if word[:1].lower() in "aeiou" else "a ") + word


def _status_text(s: dict) -> str:
    return {"bleed": "bleeding", "burn": "burning", "poison": "poisoned", "slow": "slowed", "weaken": "weakened", "vulnerable": "exposed", "stun": "stunned", "haste": "quickened",
            "shield": "shielded", "regenerate": "mending"}.get(s["status"], s["status"])


def _put_status(c, s: dict) -> None:
    """A status lands on a fighter at the start: `amount`, or for damage over time and a shield a `share` of its best hit points."""
    from .combat import _apply_status
    amount = float(s["amount"]) if "amount" in s else float(s.get("share", 0.0)) * c.max_hp
    _apply_status(c, s["status"], int(s.get("turns", 3)), amount)


def _choice(content, rid: str, cid: str, **fill) -> dict:
    spec = _text(content, rid).get(cid) or {}
    return {"id": cid, "label": str(spec.get("label", cid)).format(**fill), "hint": str(spec.get("hint", "")).format(**fill)}


def _card(content, rng, rid: str, began: int, choices: list, data: dict, **fill) -> dict:
    t = _text(content, rid)
    return {"id": rid, "title": str(t.get("title", rid)), "text": _say(t.get("intro"), rng).format(**fill), "choices": choices, "data": data, "beat": began}


def _spec(kind: str, choice: str, foes: list, narration: str, **kw) -> dict:
    """What a fight is, as a record (kept on the shift that holds the monster for the beat before it): `foes` are creature records; the rest are the fight's starting conditions."""
    spec = {"kind": kind, "choice": choice, "foes": foes, "narration": narration, "foe_hp": 1.0, "foe_status": [], "allies": [], "ally_hp": 1.0, "player_hp": 1.0, "player_status": [],
            "first": False, "human": None, "bio": 1.0, "bio_flat": None, "after": None, "after_data": {}, "title": "", "won": "", "lost": "", "can_flee": True}
    spec.update(kw)
    return spec


def _done(content, title: str, text: str, beat: int, xp: float = 0.0, biomass: float = 0.0, lines: list | None = None, foe: str = "") -> dict:
    """The short card of a result that needed no fight (or that ends in one): shown with Go on, like a hunt's."""
    return {"foe": foe, "line_label": "", "rank": "", "level": 0, "outcome": "done", "title": title, "text": text, "lines": list(lines or []), "xp": round(xp, 2), "biomass": round(biomass, 2),
            "beat": beat, "told": False}


# --- carried effects ----------------------------------------------------------------------------------------------------------------------------

def add_effect(person, eff: dict) -> None:
    person.depths.setdefault("effects", []).append(eff)


def take_effects(person, whens) -> list:
    """The effects waiting for a fight of this kind, removed from the monster: `whens` is the kinds the fight is ("fight", and "warden" for the warden's hall)."""
    state = getattr(person, "depths", None)
    if not state or not state.get("effects"):
        return []
    kept, taken = [], []
    for e in state["effects"]:
        (taken if e.get("when", "fight") in whens else kept).append(e)
    state["effects"] = kept
    return taken


def apply_effect(c, eff: dict) -> None:
    """A carried effect lands on the monster's fighter: some extra damage, and/or a status."""
    if eff.get("damage"):
        c.attack *= 1 + float(eff["damage"])
        c.might *= 1 + float(eff["damage"])
    if eff.get("status"):
        _put_status(c, eff)


def apply_effects(content, person, c, what: str) -> list:
    """A run on a floor or in the warden's hall takes the effects the monster carries (depths.finish_run, expedition.run): a warden's hall also takes the weakness it studied.
    Returns the effects it applied (the run keeps the damage ones, to give to the fighter it makes again after a level)."""
    effects = take_effects(person, {"fight", "warden"} if what == "warden" else {"fight"})
    for eff in effects:
        apply_effect(c, eff)
    return list(effects)


# --- starting a search -------------------------------------------------------------------------------------------------------------------------

def refusal(world, content, person) -> str:
    from . import depths
    if pending(person):
        return "decide what you found first"
    return depths.hunt_refusal(world, content, person)


def preview(world, content, person) -> dict:
    from . import costs, depths
    beats = costs.beats_of(content, "hunt_wild")
    why = refusal(world, content, person)
    return {"text": str((cfg(content).get("text") or {}).get("search", "")),
            "search": costs.duration_label(beats, content), "beats": beats, "eligible": not why, "reason": why, "flee": "You can break off a fight on your turn, and nothing is lost."}


def start(world, content, person, beat: int) -> dict:
    """Go looking from the rest area: the monster is held for the search, and what it finds is drawn when the search ends."""
    from . import activities, costs, depths
    rank = depths.rank_of(content, person)
    beats = costs.beats_of(content, "hunt_wild")
    depths.woke(person)
    person.depths.pop("hunt_result", None)
    out = activities.begin(world, content, person, "hunt", beats, f"Exploring the {rank} floor", "", began=beat, depths=True, explore="search")
    world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="explore", text=f"{person.name} goes exploring on the {rank} floor, and will be back by {out['until']}."))
    return {"outcome": "away", "what": "explore", "return_at": beat + beats}


def finish(world, content, person, shift: dict, beat: int) -> None:
    """A shift of Explore is over (activities.finish): the search ends and what it found is made, a fight that a choice started is fought, or a wait is over."""
    stage = shift.get("explore")
    if stage == "fight":
        run_fight(world, content, person, shift["spec"], beat, shift["began"])
    elif stage == "wait":
        person.depths["hunt_result"] = shift["result"]
    else:
        found(world, content, person, shift["began"], beat)


def found(world, content, person, began: int, beat: int) -> None:
    """The search that began at `began` has found something: draw it, and either keep its card for the player's choice, fight at once, or tell what came of it."""
    from . import depths
    rid = draw(world, content, person, began)
    rank = depths.rank_of(content, person)
    rng = random.Random(f"{world.seed}:depths-explore:{_stamp(person, began)}:make")
    person.depths["last_explore"] = rid
    if rid == "hunt":
        depths.finish_hunt(world, content, person, {"rep": depths.hunt_rep(world, content, person, tag=f"explore-{began}"), "began": began}, beat)
        return
    kind, body = BUILD[rid](world, content, person, rng, rank, began, beat)
    if kind == "card":
        person.depths["explore"] = body
        world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="explore", text=f"{person.name} finds something: {body['title'].lower()}."))
    elif kind == "fight":
        world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="explore", text=f"{person.name} is caught by something on the {rank} floor."))
        run_fight(world, content, person, body, beat, began)
    else:
        _tell(world, content, person, body, beat)


def _tell(world, content, person, result: dict, beat: int, xp_for: float = 0.0, who: list | None = None) -> None:
    """A result with no fight is paid and told: experience to the monster and the pack (`xp` on the card is what each took), bio-mass to the monster."""
    from . import monster_pack as pack
    from .cycle import _grant_xp, queue_xp
    crew, kept = pack.ids_of(person), pack.levels(person)
    if result.get("xp"):
        for w in [person, *pack.members(person)]:
            queue_xp(world, content, w.id, float(result["xp"]), None, 1.0)
    if result.get("biomass") and person.power > 0:
        person.biomass += float(result["biomass"])
    person.depths["hunt_result"] = result
    _grant_xp(world, content, beat, only={person.id, *crew})
    if crew:
        pack.level_lines(person, kept)
        pack.grow(world, content, person, beat)


# --- the results ---------------------------------------------------------------------------------------------------------------------------------
# Each builder returns ("card", card) for a choice, ("fight", spec) for a fight at once, or ("done", result) for what needs neither.

def _b_nothing(world, content, person, rng, rank, began, beat):
    t = _text(content, "nothing")
    return "done", _done(content, str(t.get("title", "Nothing")), _say(t.get("intro"), rng), beat)


def _b_titans(world, content, person, rng, rank, began, beat):
    from . import wild
    c = cfg(content)
    t = _text(content, "titans")
    level = int(((c.get("giant") or {}).get("level") or {}).get(rank, 1))
    xp = wild.stage_xp(content, level, _next_rating(rank)) * float((c.get("titans") or {}).get("share", 0.6))
    return "done", _done(content, str(t.get("title", "")), _say(t.get("intro"), rng) + " " + str(t.get("done", "")), beat, xp=xp, lines=["Every one of you took the same lesson."] if person.depths.get("pack") else [])


def _b_ambushed(world, content, person, rng, rank, began, beat):
    c, t = cfg(content), _text(content, "ambushed")
    foe = _foe(content, rank, rng)
    hit = rng.choice(c.get("ambushed") or [{"hp": 0.7}])
    spec = _spec("ambushed", "", [foe], _say(t.get("intro"), rng), title=str(t.get("title", "Ambushed")), won="You fought your way out of the ambush.")
    if "hp" in hit:
        spec["player_hp"] = float(hit["hp"])
    else:
        spec["player_status"] = [hit]
    return "fight", spec


def _b_wounded_giant(world, content, person, rng, rank, began, beat):
    c = cfg(content)
    g = c.get("giant") or {}
    giant = _stronger(content, rank, rng, int((g.get("level") or {}).get(rank, 3)), float((g.get("pace") or {}).get(rank, 0.8)))
    status = dict(rng.choice(g.get("statuses") or [{"status": "bleed", "turns": 4, "share": 0.04}]))
    allies = [_foe(content, rank, rng) for _ in range(int(g.get("allies", 4)))]
    choices = [_choice(content, "wounded_giant", x) for x in ("steal", "raid", "leave")]
    card = _card(content, rng, "wounded_giant", began, choices, {"giant": giant, "status": status, "hp": float(g.get("hp", 0.5)), "allies": allies})
    card["foes"] = [_row(content, giant)]
    card["facts"] = [["Its state", f"{round(float(g.get('hp', 0.5)) * 100)}% of its hit points, and {_status_text(status)}"], ["Raid", f"{len(allies)} creatures of the floor are at it already"]]
    return "card", card


def _b_baby(world, content, person, rng, rank, began, beat):
    from . import depths
    pool = depths.hunt_pool(content, rank)
    line_id = rng.choice(sorted({lid for lid, _ in pool}))
    first = content.monsters[line_id]["stages"][0]
    baby = _member(content, line_id, first["id"], 1, 1.0)
    card = _card(content, rng, "baby", began, [_choice(content, "baby", "eat"), _choice(content, "baby", "recruit")], {"line": line_id, "stage": first["id"], "level": 1})
    card["foes"] = [_row(content, baby)]
    return "card", card


def _b_den(world, content, person, rng, rank, began, beat):
    c = cfg(content)
    n = int((c.get("den") or {}).get("count", 3))
    foes = [_foe(content, rank, rng) for _ in range(n)]
    card = _card(content, rng, "den", began, [_choice(content, "den", "attack"), _choice(content, "den", "steal")], {"foes": foes}, n=n)
    card["foes"] = [_row(content, m) for m in foes]
    return "card", card


def _b_rival(world, content, person, rng, rank, began, beat):
    from . import depths
    foe = _foe(content, rank, rng, level=max(1, int(person.level)))
    card = _card(content, rng, "rival", began, [_choice(content, "rival", x) for x in ("challenge", "ambush", "avoid")], {"foe": foe})
    card["foes"] = [_row(content, foe)]
    return "card", card


def _b_stalked(world, content, person, rng, rank, began, beat):
    foe = _foe(content, rank, rng)
    card = _card(content, rng, "stalked", began, [_choice(content, "stalked", "face"), _choice(content, "stalked", "lure")], {"foe": foe})
    card["foes"] = [_row(content, foe)]
    return "card", card


def _b_clutch(world, content, person, rng, rank, began, beat):
    guardian = _foe(content, rank, rng)
    card = _card(content, rng, "clutch", began, [_choice(content, "clutch", "sneak"), _choice(content, "clutch", "smash")], {"guardian": guardian})
    card["foes"] = [_row(content, guardian)]
    return "card", card


def _b_husk(world, content, person, rng, rank, began, beat):
    return "card", _card(content, rng, "husk", began, [_choice(content, "husk", "consume"), _choice(content, "husk", "leave")], {})


def _b_carcass(world, content, person, rng, rank, began, beat):
    foe = _foe(content, rank, rng)
    card = _card(content, rng, "carcass", began, [_choice(content, "carcass", "feed"), _choice(content, "carcass", "wait")], {"foe": foe})
    card["foes"] = [_row(content, foe)]
    return "card", card


def _b_swarm(world, content, person, rng, rank, began, beat):
    from . import depths
    c = (cfg(content).get("swarm") or {})
    low, high = c.get("count", [6, 8])
    n = rng.randint(int(low), int(high))
    level = max(1, int(depths.floor_cfg(content, rank)["foe_level"]) - int(c.get("levels_below", 4)))
    mult = c.get("pace_mult", 0.5)
    pace = depths.hunt_pace(content, rank) * float(mult.get(rank, 0.5) if isinstance(mult, dict) else mult)
    kind = _foe(content, rank, rng, level=level, pace=pace)   # a swarm is of one kind (and not a mix of every poison and bite of the floor)
    foes = [dict(kind) for _ in range(n)]
    card = _card(content, rng, "swarm", began, [_choice(content, "swarm", "wade"), _choice(content, "swarm", "hide")], {"foes": foes})
    card["foes"] = [_row(content, foes[0])]
    card["facts"] = [["The swarm", f"{n} creatures, about level {level}"]]
    return "card", card


def _b_two_fighting(world, content, person, rng, rank, began, beat):
    a = _foe(content, rank, rng)
    b = _foe(content, rank, rng, avoid=a["line"])
    choices = [_choice(content, "two_fighting", "help", name=a["label"]), _choice(content, "two_fighting", "help", name=b["label"])]
    choices[0]["id"], choices[1]["id"] = "help_a", "help_b"
    card = _card(content, rng, "two_fighting", began, choices, {"a": a, "b": b})
    card["foes"] = [_row(content, a), _row(content, b)]
    return "card", card


def _b_marks(world, content, person, rng, rank, began, beat):
    return "card", _card(content, rng, "marks", began, [_choice(content, "marks", "study"), _choice(content, "marks", "mark_over")], {})


def _b_scouts(world, content, person, rng, rank, began, beat):
    t = _text(content, "scouts")
    return "card", _card(content, rng, "scouts", began, [_choice(content, "scouts", "hide"), _choice(content, "scouts", "ambush")], {"lore": rng.randrange(max(1, len(t.get("lore") or [1])))})


def _b_pool(world, content, person, rng, rank, began, beat):
    return "card", _card(content, rng, "pool", began, [_choice(content, "pool", "drink"), _choice(content, "pool", "leave")], {})


BUILD = {"nothing": _b_nothing, "titans": _b_titans, "ambushed": _b_ambushed, "wounded_giant": _b_wounded_giant, "baby": _b_baby, "den": _b_den, "rival": _b_rival, "stalked": _b_stalked,
         "clutch": _b_clutch, "husk": _b_husk, "carcass": _b_carcass, "swarm": _b_swarm, "two_fighting": _b_two_fighting, "marks": _b_marks, "scouts": _b_scouts, "pool": _b_pool}


# --- choosing -----------------------------------------------------------------------------------------------------------------------------------

def choice_reason(world, content, person, card: dict, cid: str) -> str:
    """"" if this choice of the card may be taken now, else why not."""
    from . import monster_pack as pack
    if cid not in {c["id"] for c in card["choices"]}:
        return "that is not a choice here"
    if (card["id"], cid) in (("baby", "recruit"), ("rival_won", "recruit"), ("ally_joins", "joins")):
        return pack.room_refusal(content, person)
    if (card["id"], cid) == ("clutch", "sneak") and egg_of(person):
        return str(_text(content, "clutch").get("held", "you are already carrying an egg"))
    return ""


def choose_refusal(world, content, person, cid: str) -> str:
    from . import depths
    card = pending(person)
    if not card:
        return "there is nothing to decide"
    if not depths.is_below(person):
        return "you are not in the Depths"
    why = depths._busy(world, person)
    if why:
        return why
    return choice_reason(world, content, person, card, cid)


def choose(world, content, person, cid: str, n: int) -> dict:
    """The monster takes a choice of the card it found (depths.enter, what "choose"). Returns {"outcome": "away" | "done", ...} or {"outcome": "refused", "reason"}."""
    from . import activities, depths
    why = choose_refusal(world, content, person, cid)
    if why:
        return {"outcome": "refused", "reason": why}
    card = person.depths.pop("explore")
    rng = random.Random(f"{world.seed}:depths-explore:{_stamp(person, card['beat'])}:{card['id']}:{cid}")
    rank = depths.rank_of(content, person)
    depths.woke(person)
    person.depths.pop("hunt_result", None)
    kind, *rest = RESOLVE[card["id"]](world, content, person, card, cid, rng, rank, n)
    if kind == "fight":
        spec = rest[0]
        beats = max(1, int(cfg(content).get("fight_beats", 1)))
        activities.begin(world, content, person, "hunt", beats, f"Exploring the {rank} floor", "", began=n, depths=True, explore="fight", spec=spec)
        return {"outcome": "away", "what": "explore", "return_at": n + beats}
    if kind == "wait":
        from . import costs
        beats = costs.beats_of(content, "hunt_wild")
        activities.begin(world, content, person, "hunt", beats, f"Waiting on the {rank} floor", "", began=n, depths=True, explore="wait", result=rest[0])
        return {"outcome": "away", "what": "explore", "return_at": n + beats}
    if kind == "card":
        person.depths["explore"] = rest[0]
        return {"outcome": "done"}
    _tell(world, content, person, rest[0], n)
    return {"outcome": "done"}


def _r_wounded_giant(world, content, person, card, cid, rng, rank, n):
    t = _text(content, "wounded_giant")
    d = card["data"]
    if cid == "leave":
        return "done", _done(content, card["title"], str(t.get("left", "")), n)
    giant = d["giant"]
    spec = _spec("wounded_giant", cid, [giant], card["text"], foe_hp=d["hp"], foe_status=[d["status"]], title=card["title"])
    if cid == "raid":
        spec["allies"] = d["allies"]
    return "fight", spec


def _r_baby(world, content, person, card, cid, rng, rank, n):
    from . import depths, monster_pack as pack
    c, t = cfg(content), _text(content, "baby")
    if cid == "eat":
        return "done", _done(content, card["title"], str(t.get("eaten", "")), n, biomass=float(((c.get("baby") or {}).get("eat") or {}).get(rank, 0.0)))
    got = pack.recruit(world, content, person, card["data"]["line"], card["data"]["stage"], 1)   # (choose_refusal has already seen that there is room)
    return "done", _done(content, card["title"], str(t.get("joined", "")).format(name=got["member"].name), n)


def _r_den(world, content, person, card, cid, rng, rank, n):
    c, t = cfg(content), _text(content, "den")
    den = c.get("den") or {}
    if cid == "steal":
        return "done", _done(content, card["title"], str(t.get("stolen", "")), n, biomass=float((den.get("food") or {}).get(rank, 0.0)))
    spec = _spec("den", cid, card["data"]["foes"], card["text"], foe_status=[{"status": "stun", "turns": int(den.get("stun_turns", 2))}], bio=1.0 + float(den.get("extra_biomass", 0.5)), title=card["title"])
    return "fight", spec


def _r_rival(world, content, person, card, cid, rng, rank, n):
    c, t = cfg(content), _text(content, "rival")
    if cid == "avoid":
        return "done", _done(content, card["title"], str(t.get("avoided", "")), n)
    foe = card["data"]["foe"]
    if cid == "ambush":
        return "fight", _spec("rival", cid, [foe], card["text"], foe_hp=float((c.get("rival") or {}).get("ambush_hp", 0.8)), title=card["title"])
    return "fight", _spec("rival", cid, [foe], card["text"], bio=0.0, after="rival_won", after_data={"foe": foe}, title=card["title"])


def _r_stalked(world, content, person, card, cid, rng, rank, n):
    foe = card["data"]["foe"]
    hp = float((cfg(content).get("stalked") or {}).get("lure_hp", 0.55)) if cid == "lure" else 1.0
    return "fight", _spec("stalked", cid, [foe], card["text"], foe_hp=hp, title=card["title"])


def _r_clutch(world, content, person, card, cid, rng, rank, n):
    from . import depths
    from .gear import effective_stat
    c, t = cfg(content), _text(content, "clutch")
    k = c.get("clutch") or {}
    guardian = card["data"]["guardian"]
    spec = _spec("clutch", cid, [guardian], card["text"], title=card["title"])
    if cid == "smash":
        spec["narration"] = str(t.get("smashed", ""))
        spec["bio_extra"] = float((k.get("smash") or {}).get(rank, 0.0))
        return "fight", spec
    dex = effective_stat(world, person, "DEX")
    chance = min(float(k.get("dex_cap", 0.9)), max(float(k.get("dex_floor", 0.15)), float(k.get("dex_base", 0.35)) + float(k.get("dex_per_point", 0.03)) * (dex - float(k.get("dex_from", 8)))))
    if rng.random() >= chance:
        spec["narration"] = str(t.get("caught", ""))
        return "fight", spec
    first = content.monsters[guardian["line"]]["stages"][0]
    days = int(k.get("egg_days", 2))
    person.depths["egg"] = {"line": guardian["line"], "stage": first["id"], "label": str(first.get("label", first["id"])), "hatch_day": depths.today(world, content) + days, "waiting": False}
    return "done", _done(content, card["title"], str(t.get("stolen", "")).format(days=days), n)


def _r_husk(world, content, person, card, cid, rng, rank, n):
    c, t = cfg(content), _text(content, "husk")
    if cid == "leave":
        return "done", _done(content, card["title"], str(t.get("left", "")), n)
    k = c.get("husk") or {}
    text = str(t.get("eaten", ""))
    if rng.random() < float(k.get("poison_chance", 0.25)):
        add_effect(person, {**(k.get("poison") or {"status": "poison", "turns": 3, "share": 0.04}), "id": "husk_poison", "when": "fight", "label": "Lingering poison",
                            "text": "Poison from a shed husk takes hold at the start of your next fight."})
        text += " " + str(t.get("poisoned", ""))
    return "done", _done(content, card["title"], text, n, biomass=float((k.get("consume") or {}).get(rank, 0.0)))


def _r_carcass(world, content, person, card, cid, rng, rank, n):
    c, t = cfg(content), _text(content, "carcass")
    if cid == "feed":
        return "done", _done(content, card["title"], str(t.get("fed", "")), n, biomass=float(((c.get("carcass") or {}).get("feed") or {}).get(rank, 0.0)))
    return "fight", _spec("carcass", cid, [card["data"]["foe"]], card["text"], first=True, title=card["title"])


def _r_swarm(world, content, person, card, cid, rng, rank, n):
    from . import costs
    c, t = cfg(content), _text(content, "swarm")
    if cid == "hide":
        return "wait", _done(content, card["title"], str(t.get("hid", "")), n)
    share = float((c.get("swarm") or {}).get("biomass_share", 0.25))
    return "fight", _spec("swarm", cid, card["data"]["foes"], card["text"], bio=share, title=card["title"])


def _r_two_fighting(world, content, person, card, cid, rng, rank, n):
    c = cfg(content)
    hp = float((c.get("two_fighting") or {}).get("hp", 0.7))
    a, b = card["data"]["a"], card["data"]["b"]
    friend, enemy = (a, b) if cid == "help_a" else (b, a)
    return "fight", _spec("two_fighting", cid, [enemy], card["text"], foe_hp=hp, allies=[friend], ally_hp=hp, after="ally_joins", after_data={"friend": friend}, title=card["title"])


def _r_marks(world, content, person, card, cid, rng, rank, n):
    from . import depths, wild
    c, t = cfg(content), _text(content, "marks")
    k = c.get("marks") or {}
    if cid == "mark_over":
        low, high = k.get("mark_over", [2, 3])
        foes = [_foe(content, rank, rng) for _ in range(rng.randint(int(low), int(high)))]
        return "fight", _spec("marks", cid, foes, card["text"], title=card["title"])
    warden = depths.warden_of(content, rank)
    boss = wild.combatant_of_stage(content, warden["line"], warden["stage"], "w", warden["label"], level=warden["level"])
    skills = [str(boss.ability_names.get(a) or content.abilities[a].get("label", a)) for a in boss.abilities if a in content.abilities]   # by the skill's name, as the fight shows it (K1)
    add_effect(person, {"id": "study", "when": "warden", "damage": float(k.get("study_damage", 0.10)), "label": "Warden studied",
                        "text": f"Your next fight with the {warden['label']} warden hits {round(float(k.get('study_damage', 0.10)) * 100)}% harder."})
    lines = [f"The {warden['label']} warden uses: " + (", ".join(skills) if skills else "its blows alone") + "."]
    return "done", _done(content, card["title"], str(t.get("studied", "")), n, lines=lines)


def _r_scouts(world, content, person, card, cid, rng, rank, n):
    c, t = cfg(content), _text(content, "scouts")
    lore = t.get("lore") or [""]
    if cid == "hide":
        return "done", _done(content, card["title"], str(lore[card["data"]["lore"] % len(lore)]), n)
    from . import depths
    level = max(1, int(person.level * float((c.get("scouts") or {}).get("level_share", 1.0))))
    stand_in = _foe(content, rank, rng, level=level)
    return "fight", _spec("scouts", cid, [], card["text"], human={"cls": rng.choice(["swordsman", "pikeman"]), "level": level, "seed": rng.randrange(10 ** 6)}, stand_in=stand_in,
                           bio_flat=float((c.get("scouts") or {}).get("biomass", 8.0)), title=card["title"])


def _r_pool(world, content, person, card, cid, rng, rank, n):
    from .mana import pool as mana_pool
    c, t = cfg(content), _text(content, "pool")
    if cid == "leave":
        return "done", _done(content, card["title"], str(t.get("left", "")), n)
    person.mp = mana_pool(world, person)
    k = c.get("pool") or {}
    text, roll = str(t.get("drank", "")), rng.random()
    if roll < float(k.get("buff_chance", 0.3)) and k.get("buffs"):
        e = dict(rng.choice(k["buffs"]))
        add_effect(person, {**e, "id": "pool_buff", "when": "fight", "text": f"{e.get('label', 'Blessed')}: the pool's water stays with you into your next fight."})
        text += f" {e.get('label', 'Blessed')}: it will stay with you into the next fight."
    elif roll < float(k.get("buff_chance", 0.3)) + float(k.get("status_chance", 0.15)) and k.get("statuses"):
        e = dict(rng.choice(k["statuses"]))
        add_effect(person, {**e, "id": "pool_status", "when": "fight", "text": f"{e.get('label', 'Cursed')}: the pool's water was not clean, and it stays with you into your next fight."})
        text += f" {e.get('label', 'Tainted')}: the water was not clean, and the taint will be with you in the next fight."
    return "done", _done(content, card["title"], text, n)


def _r_rival_won(world, content, person, card, cid, rng, rank, n):
    from . import monster_pack as pack, xp_rules
    t = _text(content, "rival")
    foe = card["data"]["foe"]
    if cid == "recruit":
        got = pack.recruit(world, content, person, foe["line"], foe["stage"], foe["level"])
        return "done", _done(content, card["title"], f"{got['member'].name} joins your pack." if got["outcome"] == "joined" else got["reason"], n)
    biomass = float(content.config["depths"]["biomass_per_kill"].get(foe["rating"], 0.0)) * xp_rules.punch_up_biomass(content, person, foe["level"])
    return "done", _done(content, card["title"], "You take what the rival was.", n, biomass=biomass)


def _r_ally_joins(world, content, person, card, cid, rng, rank, n):
    from . import monster_pack as pack
    if cid == "parts":
        return "done", _done(content, card["title"], "The creature watches you go, and does not follow.", n)
    friend = card["data"]["friend"]
    got = pack.recruit(world, content, person, friend["line"], friend["stage"], friend["level"])
    return "done", _done(content, card["title"], f"{got['member'].name} joins your pack." if got["outcome"] == "joined" else got["reason"], n)


RESOLVE = {"wounded_giant": _r_wounded_giant, "baby": _r_baby, "den": _r_den, "rival": _r_rival, "stalked": _r_stalked, "clutch": _r_clutch, "husk": _r_husk, "carcass": _r_carcass,
           "swarm": _r_swarm, "two_fighting": _r_two_fighting, "marks": _r_marks, "scouts": _r_scouts, "pool": _r_pool, "rival_won": _r_rival_won, "ally_joins": _r_ally_joins}


def _after_card(content, rng, kind: str, data: dict, beat: int) -> dict:
    """The card of what follows a win: the rival that yields, the creature that offers to follow."""
    t = _text(content, "rival")
    if kind == "rival_won":
        foe = data["foe"]
        return {"id": "rival_won", "title": "The rival yields", "text": str(t.get("won", "")), "choices": [_choice(content, "rival", "recruit"), _choice(content, "rival", "eat")], "data": data, "beat": beat,
                "foes": [_row(content, foe)]}
    friend = data["friend"]
    t2 = _text(content, "two_fighting")
    return {"id": "ally_joins", "title": friend["label"] + " offers to follow", "text": str(t2.get("offer", "")).format(name=friend["label"]),
            "choices": [_choice(content, "two_fighting", "joins"), _choice(content, "two_fighting", "parts")], "data": data, "beat": beat, "foes": [_row(content, friend)]}


# --- the fight ----------------------------------------------------------------------------------------------------------------------------------

def _make_scout(world, content, person, human: dict):
    """A human adventurer of this class and level to fight (the existing builder: character.initialise, the class's kit), held by no one: not in the world's people, and its kit is taken
    back out of the world's gear when the fight is over."""
    from . import recruitment
    from .character import initialise
    from .gear import make_item
    from .model import NPC
    rng = random.Random(f"{world.seed}:scout:{human['seed']}")
    pid = f"{person.id}-scout-{human['seed']}"
    scout = NPC(id=pid, name=rng.choice(recruitment.NAMES), faction=None, region=person.region, archetype="villager", protected=False, cls=human["cls"], order_affinity=50.0)
    initialise(scout, content.classes[human["cls"]], world, content, start_level=int(human["level"]))
    scout.hp = -1.0
    for category, material, quality in recruitment.adventurer_kit(content, human["cls"]):
        make_item(world, scout.region, category, material, quality, owner=pid)
    return scout


def _drop_kit(world, owner: str) -> None:
    for gid in [g.id for g in world.gear.values() if g.owner == owner]:
        del world.gear[gid]


def run_fight(world, content, person, spec: dict, beat: int, began: int) -> None:
    """Fight what a result set up, as a hunt's fight is fought (encounters.settle, the seat, the flight), and settle what follows: bio-mass shared among those standing, the card of the result, the
    pack's fallen buried, the experience paid, a follow-up card when the win earns one. A loss is a fall."""
    from . import depths, encounters, fall, wild, xp_rules
    from . import monster_pack as pack
    from .combat import combatant_of_person
    from .cycle import _grant_xp
    from .dungeon import foe_names
    rank = depths.rank_of(content, person)
    rng = random.Random(f"{world.seed}:depths-explore:{_stamp(person, began)}:fight")
    stamp = f"x{began}"
    scout = None
    human = spec.get("human")
    if human:
        scout = _make_scout(world, content, person, human)
        foes = [combatant_of_person(world, scout, side="foes")]
        foes[0].key, foes[0].rank, foes[0].level = scout.id, rank, scout.level
        members = [spec["stand_in"]]
        foe_text = f"{_a(scout.cls)} called {scout.name}"
        foe_name = f"{scout.cls} {scout.name}"
        label = scout.name
    else:
        members = spec["foes"]
        names = foe_names([m["label"] for m in members])
        foes = [wild._fighter(content, m, f"{stamp}-{i + 1}", nm, "foes") for i, (m, nm) in enumerate(zip(members, names))]
        foe_text = _a(names[0].lower()) if len(names) == 1 else f"{len(names)} creatures: " + ", ".join(names[:-1]) + " and " + names[-1]
        foe_name = names[0].lower() if len(names) == 1 else "pack of creatures"
        label = names[0]
    allies = []
    if spec["allies"]:
        anames = foe_names([m["label"] for m in spec["allies"]])
        allies = [wild._fighter(content, m, f"{stamp}-ally-{i + 1}", nm, "party") for i, (m, nm) in enumerate(zip(spec["allies"], anames))]
    effs = take_effects(person, {"fight"})

    def setup(own, party, foe_list):
        for f in foe_list:
            if spec["foe_hp"] < 1.0:
                f.hp = max(0.01, f.max_hp * spec["foe_hp"])
            for s in spec["foe_status"]:
                _put_status(f, s)
        for a in allies:
            a.hp = max(0.01, a.max_hp * spec["ally_hp"])
        own.hp = max(1.0, min(own.hp, own.max_hp * spec["player_hp"]))
        for s in spec["player_status"]:
            _put_status(own, s)
        if spec["first"]:
            own.first_strike = True
        for e in effs:
            apply_effect(own, e)

    lead = dict(members[0])
    lead["warning"] = spec["narration"]
    lead["adds"] = []
    arena = {"foes": foes, "foe_text": foe_text, "foe_name": foe_name, "allies": allies, "setup": setup, "members": members, "share": 1.0, "learn": not human, "can_flee": bool(spec.get("can_flee", True))}
    crew, kept_levels, shared = pack.ids_of(person), pack.levels(person), {}
    try:
        winner = encounters.settle(world, content, person, lead, rng, "{name} faces {foe}.", underground=True, out=shared, arena=arena)
    finally:
        if scout is not None:
            _drop_kit(world, scout.id)
    biomass_table = {**(cfg(content).get("biomass_above") or {}), **content.config["depths"]["biomass_per_kill"]}
    top = max(members, key=lambda m: m["level"])
    result = {"foe": label if len(members) == 1 else foe_name, "line_label": wild.line_tag(wild.line_label(content, lead.get("line") or ""), lead["label"]) if len(members) == 1 and not human else "",
              "rank": top["rating"], "level": top["level"], "beat": beat, "told": False, "xp": 0.0, "biomass": 0.0, "title": spec.get("title") or "", "text": "", "lines": [], "kind": spec["kind"]}
    follow = None
    if winner == "party":
        sharers = list(shared.get("earners") or [person.id]) + list(shared.get("allies") or [])
        if human:
            kills = [(float(spec["bio_flat"]), sharers, xp_rules.punch_up_biomass(content, person, top["level"]))]
        else:
            kills = [(float(biomass_table.get(m["rating"], 0.0)) * float(spec["bio"]), sharers, xp_rules.punch_up_biomass(content, person, m["level"])) for m in members]
        if spec.get("bio_extra"):
            kills.append((float(spec["bio_extra"]), [person.id], 1.0))
        gained = pack.share_biomass(person, kills)
        if gained and person.power > 0:
            person.biomass += gained
        got = shared.get("gained", {}).get(person.id, 0.0)
        result.update(outcome="won", xp=round(got, 2), biomass=round(gained, 2), text=spec.get("won") or "")
        if shared.get("bonus", {}).get(person.id, 1.0) > 1.0 + 1e-9:
            result.update(bonus=round(shared["bonus"][person.id], 2), bonus_text=xp_rules.punch_up_text(shared["bonus"][person.id]))
        result["allies"] = len(shared.get("allies") or [])
        if shared.get("allies"):
            result["lines"].append(f"{len(shared['allies'])} of your allies in the fight took a share of the prize.")
        if crew:
            result["pack"] = [{"id": m.id, "name": m.name, "xp": round(shared.get("gained", {}).get(m.id, 0.0), 2), "died": m.power <= 0} for m in pack.members(person) if m.id in crew]
        world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="explore", text=f"{person.name} wins the fight and goes back to the rest area."))
        if spec.get("after") == "rival_won" and person.power > 0:
            follow = _after_card(content, rng, "rival_won", spec["after_data"], beat)
        elif spec.get("after") == "ally_joins" and shared.get("allies") and person.power > 0:
            follow = _after_card(content, rng, "ally_joins", spec["after_data"], beat)
    elif winner == "fled":
        result.update(outcome="fled", text="You broke off the fight and came back. Nothing was lost.")
        world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="explore", text=f"{person.name} breaks off and goes back to the rest area."))
    else:
        result.update(outcome="fell")
        foe = str(result["foe"]).lower()
        if fall.begin(world, content, person, "dungeon", f"beaten by the {foe} while exploring the Depths", f"You were beaten by the {foe} while exploring."):
            world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="explore", text=f"{person.name} is beaten by the {foe}."))
        else:
            person.hp = 1.0
    if crew and winner != "party":
        result["pack"] = [{"id": m.id, "name": m.name, "xp": 0.0, "died": m.power <= 0} for m in pack.members(person) if m.id in crew]
    pack.bury(world, content, person)
    person.depths["hunt_result"] = result
    if follow is not None:
        person.depths["explore"] = follow
    _grant_xp(world, content, beat, only={person.id, *pack.ids_of(person)})
    if crew:
        pack.level_lines(person, kept_levels)
        pack.grow(world, content, person, beat)


# --- eggs, and the daily pass ---------------------------------------------------------------------------------------------------------------------

def daily(world, content, person, beat: int) -> None:
    """The day's pass for a monster that holds an egg: when its day comes, the egg hatches into a member of the pack (level 1, the first stage of the guardian's line) if there is room; if the pack is
    full it waits, and the main screen says so."""
    from . import depths, monster_pack as pack
    egg = egg_of(person)
    if not egg or depths.today(world, content) < int(egg["hatch_day"]):
        return
    got = pack.recruit(world, content, person, egg["line"], egg["stage"], 1)
    if got["outcome"] == "joined":
        person.depths.pop("egg", None)
        pack._push(person, f"The egg hatches: {got['member'].name}, a level 1 {egg['label']}, joins your pack.")
        world.events.append(Event(cycle=beat, kind="depths", actor=person.id, action="hatch", text=f"{person.name}'s egg hatches."))
    else:
        egg["waiting"] = True


# --- what the page shows --------------------------------------------------------------------------------------------------------------------------

def view(world, content, person) -> dict:
    """Explore on the Depths' main screen: the search (what it is, how long, why not), the card that waits on a choice (each choice with its reason), what the monster carries into its next fight, and an egg."""
    from . import depths
    card = pending(person)
    shown = None
    if card:
        shown = {k: card[k] for k in ("id", "title", "text", "beat") if k in card}
        shown["foes"] = card.get("foes") or []
        shown["facts"] = card.get("facts") or []
        shown["choices"] = [{**c, "reason": choice_reason(world, content, person, card, c["id"]), "eligible": not choice_reason(world, content, person, card, c["id"])} for c in card["choices"]]
    egg = egg_of(person)
    days = max(0, int(egg["hatch_day"]) - depths.today(world, content)) if egg else 0
    return {**preview(world, content, person), "card": shown,
            "effects": [{"id": e.get("id", ""), "label": e.get("label", ""), "text": e.get("text", ""), "when": e.get("when", "fight")} for e in effects_of(person)],
            "egg": ({"label": f"{egg['label']} egg", "days": days, "waiting": bool(egg.get("waiting")),
                     "text": (f"Your egg has hatched, and waits for room in your pack." if egg.get("waiting") else f"Your egg hatches in {days} day{'s' if days != 1 else ''}." if days else "Your egg hatches at the next dawn.")} if egg else None)}
