"""Goddesses: divine powers who gain power each day and spend it on champions.

A goddess cannot change the world directly. Her levers are:
  - Blessings. She empowers champions in tiers (minor, herald, avatar). A blessing lasts until its
    champion dies, and only a fraction of the spent power comes back then. She can hold only
    max_active blessings at once, so every choice matters.
  - Favour. She favours one faction at a time, paying a small passive upkeep for a small boost to
    all of its members' actions.
  - Diminishing returns. Above her knee, her daily gain shrinks as her stockpile grows.

Order and chaos goddesses bless when the realm is dire for their side. Discord (see _assess_discord)
keeps her side until it reaches an extreme, then relents, and gives a smaller counter-blessing to
the other side whenever she gives a large one.
"""
from __future__ import annotations

from .model import Champion, Event, GoddessRecord, public_name
from .relations import allied, get_relation

ALIGNMENT_TAGS = {"order": ["order"], "chaos": ["chaos"]}
DISCORD = "discord"  # a goddess of discord favours whichever side the balance is pushing against


def _say(world, n: int, text: str, actor: str | None = None) -> None:
    world.events.append(Event(cycle=n, kind="goddess", text=text, actor=actor))


def share(world, alignment: str) -> float:
    """How much of the realm is on this alignment's side, 0..100."""
    order_share = (world.pressure.score + 100) / 2  # the score -100..100 as a 0..100 share of order
    return order_share if alignment == "order" else 100 - order_share


def champion_tags(world, npc_id: str) -> set[str]:
    tags: set[str] = set()
    for champ in world.champions:
        if champ.npc_id == npc_id:
            side = champ.side or world.goddesses[champ.goddess_id].alignment
            tags.update(ALIGNMENT_TAGS[side])
    return tags


def temple_strength(world, goddess_id: str) -> float:
    """Her temples' combined condition, each counted as 0..1. Her income is driven by this."""
    return sum(t.condition / 100 for t in world.temples.values() if t.goddess == goddess_id)


def champion_actions(world, npc) -> list[str]:
    """Extra actions a blessed person may take. The target rules check whose temples are rivals."""
    if blessing_goddess(world, npc) is None:
        return []
    return list(world.settings["goddesses"]["champion_actions"])


def goddess_by_alignment(world, alignment: str) -> str:
    return next(g.id for g in world.goddesses.values() if g.alignment == alignment)


def goddess_for_faction(world, faction_id: str) -> str:
    """A faction raises shrines to the goddess its desires point at; neutral factions serve discord."""
    faction = world.factions[faction_id]
    if faction.desired_score > 0:
        return goddess_by_alignment(world, "order")
    if faction.desired_score < 0:
        return goddess_by_alignment(world, "chaos")
    return goddess_by_alignment(world, "discord")


def blessing_goddess(world, npc) -> str | None:
    """The goddess whose blessing this person carries, if any."""
    for champ in world.champions:
        if champ.npc_id == npc.id:
            return champ.goddess_id
    return None


def diminish(power: float, knee: float) -> float:
    """Full gain up to the knee; beyond it, gain falls as knee / power."""
    return 1.0 if power <= knee else knee / power


def best_tier(power: float, tiers: dict) -> str | None:
    """The strongest blessing she can afford right now, or None."""
    affordable = [name for name, spec in tiers.items() if spec["cost"] <= power]
    return max(affordable, key=lambda name: tiers[name]["cost"]) if affordable else None


def active_blessings(world, goddess) -> int:
    """Her held big blessings. Proxies are counted separately, so they never block a dire blessing."""
    return sum(1 for c in world.champions if c.goddess_id == goddess.id and c.tier != "minor")


def _bless(world, goddess, npc, side: str, tier: str, cfg, n: int) -> Champion:
    spec = cfg["tiers"][tier]
    boost = spec["boost"] * bond(world, goddess.id, npc.faction)  # more temples in their land, more she gives
    goddess.power -= spec["cost"]
    npc.power += boost
    champ = Champion(
        npc_id=npc.id, goddess_id=goddess.id, cycle=n, expires_cycle=-1,
        boost=boost, side=side, tier=tier, cost=spec["cost"],
    )
    world.champions.append(champ)
    world.blessing_history.append((n, goddess.id, npc.id, tier, spec["cost"]))
    return champ


def has_affinity(npc, alignment: str) -> bool:
    """A goddess can only bless people at least 50% aligned with her. Order affinity is 0..100."""
    return npc.order_affinity >= 50 if alignment == "order" else (100 - npc.order_affinity) >= 50


def _lean(faction) -> int:
    """Which side of the realm a faction wants: +1 order, -1 chaos, 0 neither (a desired score of 0)."""
    return 1 if faction.desired_score > 0 else -1 if faction.desired_score < 0 else 0


def _threat_faction(world, goddess):
    """The faction pushing hardest against her: the most extreme desire on the other side."""
    side = 1 if goddess.alignment == "order" else -1
    opposed = [f for f in world.factions.values() if not f.extinct and _lean(f) * side < 0]
    if not opposed:
        return None
    return max(opposed, key=lambda f: (abs(f.desired_score), world.faction_power(f.id), f.id))


def _borders(world, a: str, b: str) -> bool:
    """True if a faction holds a region next to one held by the other: it can reach them."""
    return any(
        world.regions[n].owner == b
        for region in world.regions.values() if region.owner == a
        for n in region.neighbors
    )


def cooperation(world, npc, side: str) -> float:
    """-1 to +1: how far this person's recent choices have served the side. Positive means cooperative."""
    window = world.settings["goddesses"]["cooperation_window"]
    recent = [d for d in world.decisions if d.npc_id == npc.id and d.chosen is not None][-window:]
    if not recent:
        return 0.0
    opposite = "chaos" if side == "order" else "order"
    score = 0
    for d in recent:
        tags = set(d.chosen_tags)
        if tags & set(ALIGNMENT_TAGS[side]):
            score += 1
        elif tags & set(ALIGNMENT_TAGS[opposite]):
            score -= 1
    return score / len(recent)


def bond(world, goddess_id: str, faction_id) -> float:
    """How strongly a goddess backs a faction: more of her temples in its land, a stronger blessing."""
    if not faction_id or faction_id not in world.factions:
        return 1.0
    owned = {r.id for r in world.regions.values() if r.owner == faction_id}
    temples = sum(1 for t in world.temples.values() if t.goddess == goddess_id and t.region in owned)
    return 1 + world.settings["goddesses"]["bond_per_temple"] * temples


def buff_holder(world, faction_id: str):
    """The one goddess currently buffing this faction, through a blessing or her favour, if any."""
    for champ in world.champions:
        npc = world.npcs.get(champ.npc_id)
        if npc is not None and npc.faction == faction_id:
            return champ.goddess_id
    for goddess in world.goddesses.values():
        # discord's favour is a side-taking, not a blessing: it does not stop order or chaos from blessing the same faction
        if faction_id in goddess.favoured and goddess.alignment != "discord":
            return goddess.id
    return None


def buff_ok(world, faction, goddess_id: str) -> bool:
    """A faction benefits from one goddess at a time: this goddess may bless it only if no other has."""
    return buff_holder(world, faction.id) in (None, goddess_id)


def _champion_from(world, faction, blessed, alignment):
    pool = [m for m in world.members(faction.id) if m.id not in blessed and has_affinity(m, alignment)]
    if not pool:
        return None
    return max(pool, key=lambda m: (cooperation(world, m, alignment), m.power, m.id))


def _pick_champion(world, goddess, exclude: set[str]):
    """Answer the threat first: bless the strongest faction hostile to the one pushing against her.

    If nobody hostile to the threat exists, fall back to her own side's factions that are
    furthest from their goal. Factions already buffed by another goddess are passed over.
    """
    exclude = set(exclude) | {f.id for f in world.factions.values() if not buff_ok(world, f, goddess.id)}
    blessed = {c.npc_id for c in world.champions}
    hostile_limit = world.settings["factions"]["hostile_threshold"]

    threat = _threat_faction(world, goddess)
    if threat is not None:
        alliance = world.settings["factions"]["alliance_threshold"]
        enemies = [
            f for f in world.factions.values()
            if not f.extinct and f.id != threat.id and f.id not in exclude
            and not allied(world, f.id, threat.id, alliance)
            and (get_relation(world, f.id, threat.id) <= hostile_limit or _borders(world, f.id, threat.id))
        ]
        for faction in sorted(enemies, key=lambda f: (-world.faction_power(f.id), f.id)):
            npc = _champion_from(world, faction, blessed, goddess.alignment)
            if npc is not None:
                return faction, npc

    score = world.pressure.score
    side = 1 if goddess.alignment == "order" else -1
    favoured = [f for f in world.factions.values()
                if not f.extinct and _lean(f) * side > 0 and f.id not in exclude]

    def shortfall(f) -> float:
        return abs(score - f.desired_score)

    for faction in sorted(favoured, key=lambda f: (-shortfall(f), f.id)):
        if shortfall(faction) <= faction.tolerance:
            continue  # she only intervenes where the faction is actually in trouble
        npc = _champion_from(world, faction, blessed, goddess.alignment)
        if npc is not None:
            return faction, npc
    return None, None


def discord_against(score: float) -> str:
    """The side the balance is pushing against, which discord favours when she first appears."""
    return "chaos" if score >= 0 else "order"


def _pick_proxy(world, goddess):
    """A weak, unblessed champion of a faction on her side: cheap, and a proxy when the realm is fine."""
    side = goddess.alignment
    want = 1 if side == "order" else -1
    blessed = {c.npc_id for c in world.champions}
    best = None
    for faction in world.factions.values():
        if faction.extinct or _lean(faction) != want or not buff_ok(world, faction, goddess.id):
            continue
        for member in world.members(faction.id):
            if member.id in blessed or not has_affinity(member, side):
                continue
            key = (member.power, member.id)
            if best is None or key < best[0]:
                best = (key, faction, member)
    return (best[1], best[2]) if best else (None, None)


def _assess_order_or_chaos(world, content, goddess, n: int) -> None:
    cfg = content.config["goddesses"]
    s = share(world, goddess.alignment)
    raw = (cfg["base_gain"] + cfg["temple_yield"] * temple_strength(world, goddess.id))         * world.settings["time"]["cycle_days"]
    gained = raw * diminish(goddess.power, cfg["knee"])
    goddess.power = (goddess.power + gained) * (1 - cfg["decay"])  # unspent power fades, so she levels off
    dire = s < cfg["dire_below"]

    action, detail = "waits", ""
    if not dire:
        detail = f"the realm is {s:.0f}% {goddess.alignment}, not dire: she keeps her power"
        proxies = [c for c in world.champions if c.goddess_id == goddess.id and c.tier == "minor"]
        if len(proxies) < cfg["proxy_slots"] and goddess.power >= cfg["proxy_reserve"]:
            faction, npc = _pick_proxy(world, goddess)
            if npc is not None:
                _bless(world, goddess, npc, goddess.alignment, "minor", cfg, n)
                action = "proxies"
                detail = (f"the realm is {s:.0f}% {goddess.alignment}, not dire: she keeps a proxy, "
                          f"{npc.name} of {faction.name}")
                _say(world, n, f"{goddess.name} quietly backs {public_name(npc)} of {faction.name}.", actor=npc.id)
    else:
        empowered = []
        while active_blessings(world, goddess) < cfg["max_active"]:
            tier = best_tier(goddess.power, cfg["tiers"])
            if tier is None:
                break
            faction, npc = _pick_champion(world, goddess, {f.id for _, f, _tier in empowered})
            if npc is None:
                break
            _bless(world, goddess, npc, goddess.alignment, tier, cfg, n)
            empowered.append((npc, faction, tier))
        if empowered:
            action = "empowers"
            names = ", ".join(f"{public_name(npc)} of {faction.name} ({tier})" for npc, faction, tier in empowered)
            detail = f"the realm is {s:.0f}% {goddess.alignment}, dire: empowers {names}"
            for npc, faction, tier in empowered:
                _say(world, n, f"{goddess.name} empowers {public_name(npc)} of {faction.name} ({tier}).", actor=npc.id)
        elif active_blessings(world, goddess) >= cfg["max_active"]:
            detail = f"the realm is dire at {s:.0f}% {goddess.alignment}, but all her blessings are still held"
        elif best_tier(goddess.power, cfg["tiers"]) is None:
            cheapest = min(spec["cost"] for spec in cfg["tiers"].values())
            detail = (f"the realm is dire at {s:.0f}% {goddess.alignment}, but she has {goddess.power:.1f} "
                      f"power and needs at least {cheapest:g} to bless anyone")
        else:
            detail = (f"the realm is dire at {s:.0f}% {goddess.alignment}, but no one on her side "
                      f"is in trouble enough to bless")

    _update_favour(world, content, goddess, n)
    world.goddess_log.append(GoddessRecord(
        cycle=n, goddess=goddess.id, share=s, dire=dire, gained=gained,
        power=goddess.power, action=action, detail=detail,
    ))


def _assess_discord(world, content, goddess, n: int) -> None:
    """Discord gains power from instability and pushes the realm toward an extreme on her side.

    She keeps her side until the balance reaches that side's extreme (-80 for chaos, +80 for order).
    Then she relents. She only switches sides once the balance swings back to the other side's
    threshold (+15 for chaos to become order, -15 for order to become chaos).
    Whenever she gives a herald or avatar blessing, she also gives a minor blessing to the other side.
    She never moves the score herself.
    """
    cfg = content.config["discord"]
    gcfg = content.config["goddesses"]
    score = world.pressure.score
    instability = abs(score) / 100  # 0 at the middle, 1 at either extreme
    raw = (cfg["base_gain"] + cfg["instability_gain"] * instability
           + gcfg["temple_yield"] * temple_strength(world, goddess.id)) * world.settings["time"]["cycle_days"]
    gained = raw * diminish(goddess.power, gcfg["knee"])
    goddess.power = (goddess.power + gained) * (1 - gcfg["decay"])

    if not goddess.side:
        goddess.side = discord_against(score)
        goddess.phase = "push"
    extreme, relent_at = cfg["extreme"], cfg["relent_at"]
    if goddess.phase == "push" and (
        (goddess.side == "chaos" and score <= -extreme) or (goddess.side == "order" and score >= extreme)
    ):
        goddess.phase = "relent"
    elif goddess.phase == "relent":
        if goddess.side == "chaos" and score >= relent_at:
            goddess.side, goddess.phase = "order", "push"
        elif goddess.side == "order" and score <= -relent_at:
            goddess.side, goddess.phase = "chaos", "push"
    side = goddess.side

    action, detail = "waits", ""
    if goddess.phase == "relent":
        swing = f"+{relent_at:g}" if side == "chaos" else f"-{relent_at:g}"
        detail = (f"the {side} side reached its extreme, so she relents until the balance swings to {swing}; "
                  f"the realm is at {score:.0f}")
    elif active_blessings(world, goddess) >= gcfg["max_active"]:
        detail = f"pushing toward {side} at {score:.0f}, but all her blessings are still held"
    elif best_tier(goddess.power, gcfg["tiers"]) is None:
        cheapest = min(spec["cost"] for spec in gcfg["tiers"].values())
        detail = (f"pushing toward {side} at {score:.0f}, but she has {goddess.power:.1f} power "
                  f"and needs at least {cheapest:g}")
    else:
        empowered = []
        blessed_now = set()
        while active_blessings(world, goddess) < gcfg["max_active"]:
            tier = best_tier(goddess.power, gcfg["tiers"])
            if tier is None:
                break
            pick = _pick_side(world, side, blessed_now, goddess.id)
            if pick is None:
                break
            faction, npc = pick
            _bless(world, goddess, npc, side, tier, gcfg, n)
            blessed_now.add(npc.id)
            empowered.append((npc, faction, tier, side))
            if tier in ("herald", "avatar") and active_blessings(world, goddess) < gcfg["max_active"]:
                opposite = "order" if side == "chaos" else "chaos"
                if goddess.power >= gcfg["tiers"]["minor"]["cost"]:
                    counter = _pick_side(world, opposite, blessed_now, goddess.id)
                    if counter is not None:
                        ofaction, onpc = counter
                        _bless(world, goddess, onpc, opposite, "minor", gcfg, n)
                        blessed_now.add(onpc.id)
                        empowered.append((onpc, ofaction, "minor", opposite))
            break  # one large blessing per cycle, with its counter, keeps the rhythm readable
        if empowered:
            action = "empowers"
            names = ", ".join(f"{public_name(npc)} of {faction.name} ({tier}, {s})"
                              for npc, faction, tier, s in empowered)
            detail = f"pushing toward {side} at {score:.0f}: {names}"
            for npc, faction, tier, s in empowered:
                _say(world, n, f"{goddess.name} empowers {public_name(npc)} of {faction.name} ({tier}).", actor=npc.id)
        else:
            detail = f"pushing toward {side} at {score:.0f}, but no one on that side can be blessed"

    _update_favour(world, content, goddess, n)
    world.goddess_log.append(GoddessRecord(
        cycle=n, goddess=goddess.id, share=score, dire=goddess.phase == "push", gained=gained,
        power=goddess.power, action=action, detail=detail,
    ))


def _pick_side(world, side: str, exclude: set[str], goddess_id: str):
    """The most cooperative unblessed person with the right affinity, from a faction that wants that side."""
    blessed = {c.npc_id for c in world.champions} | exclude
    want = 1 if side == "order" else -1
    for faction in sorted(world.factions.values(), key=lambda f: (-world.faction_power(f.id), f.id)):
        if faction.extinct or _lean(faction) != want or not buff_ok(world, faction, goddess_id):
            continue
        pool = [m for m in world.members(faction.id) if m.id not in blessed and has_affinity(m, side)]
        if pool:
            return faction, max(pool, key=lambda m: (cooperation(world, m, side), m.power, m.id))
    return None


def _update_favour(world, content, goddess, n: int) -> None:
    """Keep her favours she can pay for, drop the rest, and add one new favour when she can afford it.

    A goddess may favour as many factions as she likes, each at the upkeep. A faction can only be
    favoured by one goddess at a time.
    """
    cfg = content.config["goddesses"]
    goddess.favoured = [f for f in goddess.favoured
                        if f in world.factions and not world.factions[f].extinct]
    while goddess.favoured and goddess.power < cfg["favour_upkeep"] * len(goddess.favoured):
        dropped = goddess.favoured.pop()
        _say(world, n, f"{goddess.name}'s favour for {world.factions[dropped].name} lapses for want of power.")
    goddess.power -= cfg["favour_upkeep"] * len(goddess.favoured)
    if goddess.power < cfg["favour_upkeep"]:
        return
    side = goddess.side if goddess.alignment == DISCORD else goddess.alignment
    want = 1 if side == "order" else -1
    candidates = [f for f in world.factions.values()
                  if not f.extinct and _lean(f) == want and f.id not in goddess.favoured
                  and buff_ok(world, f, goddess.id)]
    if candidates:
        pick = max(candidates, key=lambda f: (world.faction_power(f.id), f.id))
        goddess.favoured.append(pick.id)
        _say(world, n, f"{goddess.name} takes {pick.name} under her favour.")


def favour_bonus(world, content, npc) -> float:
    """The score bonus from a goddess favouring this person's faction. A faction has at most one favour."""
    if not npc.faction:
        return 0.0
    for goddess in world.goddesses.values():
        if npc.faction in goddess.favoured:
            return content.config["goddesses"]["favour_bonus"] * bond(world, goddess.id, npc.faction)
    return 0.0


def _run_trials(world, content, goddess, n: int) -> None:
    """Put uncooperative champions through a trial. Survivors are moved toward her cause."""
    cfg = content.config["goddesses"]
    for champ in [c for c in world.champions if c.goddess_id == goddess.id]:
        npc = world.npcs.get(champ.npc_id)
        if npc is None:
            continue
        from .playerchar import untouchable
        if untouchable(npc):  # a held or stand-in character is not put through an ordeal
            continue
        if champ.ordeal_end != -1 and n >= champ.ordeal_end:
            step = cfg["convert_step"] if champ.side == "order" else -cfg["convert_step"]
            npc.order_affinity = max(0.0, min(100.0, npc.order_affinity + step))
            champ.ordeal_end = -1
            _say(world, n, f"{public_name(npc)} survives the trial of {goddess.name} and swears to her cause anew.",
                 actor=npc.id)
        elif champ.ordeal_end != -1:
            npc.cause_of_harm = f"from a trial set by {goddess.name}"
            npc.power = max(0.0, npc.power - cfg["ordeal_damage"])
            _say(world, n, f"{public_name(npc)} endures a trial set by {goddess.name}.", actor=npc.id)
        elif cooperation(world, npc, champ.side) <= cfg["ordeal_threshold"] and goddess.power >= cfg["ordeal_cost"]:
            goddess.power -= cfg["ordeal_cost"]
            champ.ordeal_end = n + cfg["ordeal_duration"]
            _say(world, n, f"{goddess.name} sends {public_name(npc)} into a trial: their deeds have not served her.",
                 actor=npc.id)


def assess(world, content, n: int) -> None:
    """Run once per cycle, before anyone acts, so goddesses respond to the start-of-cycle realm."""
    for goddess in sorted(world.goddesses.values(), key=lambda g: g.id):
        _run_trials(world, content, goddess, n)
        if goddess.alignment == DISCORD:
            _assess_discord(world, content, goddess, n)
        else:
            _assess_order_or_chaos(world, content, goddess, n)
