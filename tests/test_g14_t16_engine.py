"""G14 T16 (docs/CLASS_TREES_G14.md): what the Enchanter family needs of the fight and the shop, tested with stub abilities.

Charm as a stop that a blow breaks (Shackled Mind keeps it), a confused foe (Discord, Misdirection) and a puppet, immunity to named statuses (Song of Courage, Oathbound, Iron Will),
decoys that take blows (Mirror Image, Doppelganger, Hall of Mirrors), a first blow that misses once (Mass Invisibility), being chosen last (Unnoticed), foes that take more while held
(Nightmare, Rending Chains, Will Breaker), a blind or a confusion given by a miss (Shifting Shadows, Misdirection), buffs that last longer (Lingering Song), a spell that costs no mana
(Encore), control spells that land more often (Master Binding), an ability for foes under a share of their hit points (Absolute Command), and the prices (Haggler, Commanding Presence).
None of it is read for a fighter who holds none of it (the digest tests keep the old fights)."""
import copy
import random
from pathlib import Path

import pytest

from worldgod import combat
from worldgod.combat import Combatant, fight
from worldgod.content import build_world, load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def spell(label, **spec):
    return {"label": label, "kind": "damage", "type": "psychic", "stat": "CHA", "scale": 1.0, "target": "one_enemy", "mp": 0, "effects": [], "spell": True, **spec}


def go(content, party, foes, abilities=None, rounds=1, seed=1, **combat_cfg):
    live = {"log": []}
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0, **combat_cfg})
    for aid, spec in (abilities or {}).items():
        c.abilities[aid] = {**spec, "id": aid}
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live)
    return res, live


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "CHA": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def rec(status, turns=9, amount=1.0, **more):
    return {status: {"turns": turns, "amount": amount, **more}}


def test_charm_is_a_stop_and_a_blow_that_hurts_it_ends_the_charm(content):
    me = f("me", "party", attack=0.0, speed=2.0, status=rec("asleep"))                                           # (asleep: its own idle blow would end the charm)
    foe = f("foe", "foes", attack=50.0, speed=9.0, status=rec("charm"))
    res, live = go(content, [me], [foe], rounds=3)
    assert me.hp == pytest.approx(1000.0, abs=1.0) and any("is charmed and loses the turn" in line for line in live["log"])   # it did not fight for either side
    me = f("me", "party", attack=20.0, speed=9.0)
    foe = f("foe", "foes", attack=50.0, speed=2.0, status=rec("charm"))
    res, live = go(content, [me], [foe], rounds=2)
    assert "charm" not in foe.status and any("breaks the charm" in line for line in live["log"]) and me.hp < 1000.0       # the blow broke it, and it struck back


def test_shackled_mind_keeps_a_charmed_foe_charmed_when_it_is_hurt(content):
    me = f("me", "party", attack=20.0, speed=9.0, charm_hold=1.0)
    foe = f("foe", "foes", attack=50.0, speed=2.0, status=rec("charm"))
    res, live = go(content, [me], [foe], rounds=3)
    assert "charm" in foe.status and foe.hp < 1000.0 and me.hp == pytest.approx(1000.0, abs=1.0)
    me = f("me", "party", attack=20.0, speed=9.0, charm_hold=0.0)
    foe = f("foe", "foes", attack=50.0, speed=2.0, status=rec("charm"))
    go(content, [me], [foe], rounds=1)
    assert "charm" not in foe.status


def test_discord_sends_the_next_blow_at_a_random_fighter_its_own_side_included(content):
    victims = set()
    for seed in range(20):
        me = f("me", "party", attack=0.0, speed=2.0)
        mate = f("mate", "foes", attack=0.0, speed=2.0)
        foe = f("foe", "foes", attack=40.0, speed=9.0, status=rec("discord", turns=2))
        res, live = go(content, [me], [foe, mate], seed=seed)
        victims |= {line.split("strikes ")[1].rstrip(".") for line in live["log"] if "confused, strikes" in line}
        assert "discord" not in foe.status                                                                  # one blow only
    assert victims == {"me", "mate"}


def test_puppet_strings_make_the_foe_strike_itself_once(content):
    me = f("me", "party", attack=0.0, speed=2.0)
    foe = f("foe", "foes", attack=40.0, speed=9.0, status=rec("puppet", turns=2))
    res, live = go(content, [me], [foe])
    assert foe.hp == pytest.approx(960.0, abs=3.0) and me.hp == pytest.approx(1000.0, abs=1.0)
    assert any("strikes itself" in line for line in live["log"])


def test_an_immunity_keeps_the_named_statuses_off_and_only_those(content):
    t = f("t", "party", status=rec("immune", turns=3, to=["fear", "charm"]))
    combat._apply_status(t, "fear", 2, 1.0)
    combat._apply_status(t, "charm", 2, 1.0)
    combat._apply_status(t, "stagger", 2, 1.0)
    assert "fear" not in t.status and "charm" not in t.status and "stagger" in t.status
    t = f("t", "party", status={"immune@fear": {"turns": 0, "amount": 1.0, "to": ["fear"]}})
    combat._apply_status(t, "fear", 2, 1.0)
    assert "fear" in t.status                                                                                  # an immunity that has run out keeps nothing off
    t = f("t", "party")
    combat._apply_status(t, "immune", 3, 1.0, to=["fear"])
    combat._apply_status(t, "immune", 3, 1.0, to=["stagger"])
    assert set(t.status) == {"immune@fear", "immune@stagger"}                                                      # two scopes, two records


def test_a_decoy_takes_a_blow_for_each_use_and_hall_of_mirrors_adds_a_copy(content):
    hold = f("hold", "party", attack=0.0, speed=2.0, status=rec("decoy", uses=2))
    res, live = go(content, [hold], [f("hit", "foes", attack=50.0, speed=9.0)], rounds=2)
    assert hold.hp == pytest.approx(1000.0, abs=1.0) and "decoy" not in hold.status                              # two blows taken by copies
    res, live = go(content, [hold], [f("hit", "foes", attack=50.0, speed=9.0)], rounds=1)
    assert hold.hp < 1000.0                                                                                    # the third lands
    mirror = spell("Mirror Image", kind="buff", type="none", target="self", effects=[{"status": "decoy", "turns": 3, "uses": 1, "copies": True}])
    for copies, uses in ((0, 1), (1, 2)):
        me = f("me", "party", attack=0.0, speed=9.0, abilities=["t_mirror"], mp=20.0, mp_max=20.0, mirror_copies=copies)
        go(content, [me], [f("idle", "foes", attack=0.0, speed=1.0, status=rec("asleep"))], {"t_mirror": mirror})
        assert me.status["decoy"]["uses"] == uses


def test_mass_invisibility_misses_the_first_blow_only(content):
    for once, second_lands in ((True, True), (False, False)):
        t = f("t", "party", attack=0.0, speed=2.0, status=rec("evasive", once=once) if once else rec("evasive"))
        if once:
            t.status["evasive"]["once"] = True
        res, live = go(content, [t], [f("hit", "foes", attack=50.0, speed=9.0)], rounds=2)
        assert (t.hp < 1000.0) is second_lands, once


def test_unnoticed_is_chosen_last_while_another_ally_stands(content):
    for seed in range(8):
        ghost = f("ghost", "party", hp=200.0, attack=0.0, speed=2.0, unnoticed=True)
        tank = f("tank", "party", hp=5000.0, attack=0.0, speed=2.0)
        res, live = go(content, [ghost, tank], [f("hit", "foes", attack=50.0, speed=9.0)], rounds=4, seed=seed)
        assert ghost.hp == 200.0 and tank.hp < 5000.0, seed
    ghost = f("ghost", "party", hp=200.0, attack=0.0, speed=2.0, unnoticed=True)
    res, live = go(content, [ghost], [f("hit", "foes", attack=50.0, speed=9.0)], rounds=1)
    assert ghost.hp < 200.0                                                                                    # alone, it is chosen all the same


def test_a_foe_held_by_control_takes_more_from_anyone(content):
    def lost(exposes, status):
        me = f("me", "party", attack=40.0, speed=9.0, exposes=exposes)
        foe = f("foe", "foes", attack=0.0, speed=1.0, status=status)
        go(content, [me], [foe])
        return 1000.0 - foe.hp
    plain = lost([], rec("root"))
    assert lost([(("root",), 0.10)], rec("root")) == pytest.approx(plain * 1.10, rel=0.02)
    assert lost([(combat.CONTROL, 0.15)], rec("root")) == pytest.approx(plain * 1.15, rel=0.02)
    assert lost([(("fear",), 0.15)], rec("root")) == pytest.approx(plain, rel=0.02)                              # a foe that holds none of its statuses takes the plain blow
    assert lost([(combat.CONTROL, 0.15)], {}) == pytest.approx(plain, rel=0.02)


def test_a_miss_confuses_the_attacker_and_a_miss_on_the_party_may_blind_it(content):
    t = f("t", "party", attack=0.0, speed=2.0, confuse_on_miss=True, status=rec("evasive"))
    hitter = f("hit", "foes", attack=50.0, speed=9.0)
    go(content, [t], [hitter])
    assert "discord" in hitter.status and hitter.status["discord"]["turns"] >= 1
    for chance, blind in ((1.0, True), (0.0, False)):
        t = f("t", "party", attack=0.0, speed=2.0, status=rec("evasive"))
        guard = f("guard", "party", attack=0.0, speed=2.0, miss_blind=chance, status=rec("evasive"))
        hitter = f("hit", "foes", attack=50.0, speed=9.0)
        go(content, [t, guard], [hitter])
        assert ("blind" in hitter.status) is blind, chance


def test_lingering_song_lengthens_the_buffs_a_caster_gives(content):
    song = spell("Song", kind="buff", type="none", target="all_allies", effects=[{"status": "attack_up", "turns": 3, "amount": 0.1}])
    turns = []
    for longer in (0, 1):
        me = f("me", "party", attack=0.0, speed=9.0, abilities=["t_song"], mp=20.0, mp_max=20.0, buff_turns=longer)
        ally = f("ally", "party", attack=0.0, speed=1.0)
        go(content, [me, ally], [f("idle", "foes", attack=0.0, speed=1.0, status=rec("asleep"))], {"t_song": song})
        turns.append(ally.status["attack_up"]["turns"])
    assert turns[1] == turns[0] + 1


def test_the_longer_keys_of_the_family_reach_the_statuses_inflicted(content):
    assert combat._longer_of({"blind_longer": 1, "fear_longer": 1}) == {"blind": 1, "fear": 1}
    assert combat._longer_of({"silence_longer": 1, "root_longer": 1, "charm_longer": 1}) == {"silence": 1, "root": 1, "charm": 1}
    blind = spell("Gloom", kind="debuff", effects=[{"status": "blind", "turns": 2, "amount": 0.3}])
    left = []
    for longer in ({}, {"blind": 1}):
        me = f("me", "party", attack=0.0, speed=9.0, abilities=["t_blind"], mp=20.0, mp_max=20.0, longer=dict(longer))
        foe = f("foe", "foes", attack=0.0, speed=1.0)
        go(content, [me], [foe], {"t_blind": blind})
        left.append(foe.status["blind"]["turns"])
    assert left[1] == left[0] + 1


def test_encore_makes_a_party_buff_free_and_only_that(content):
    song = spell("Song", kind="buff", type="none", target="all_allies", mp=5, effects=[{"status": "attack_up", "turns": 3, "amount": 0.1}])
    one = spell("Word", kind="buff", type="none", target="one_ally", mp=5, effects=[{"status": "attack_up", "turns": 3, "amount": 0.1}])
    for encore, spent in ((0.0, 5.0), (1.0, 0.0)):
        me = f("me", "party", attack=0.0, speed=9.0, abilities=["t_song"], mp=20.0, mp_max=20.0, encore=encore)
        go(content, [me], [f("idle", "foes", attack=0.0, speed=1.0, status=rec("asleep"))], {"t_song": song})
        assert 20.0 - me.mp == pytest.approx(spent)
    me = f("me", "party", attack=0.0, speed=9.0, abilities=["t_word"], mp=20.0, mp_max=20.0, encore=1.0)
    go(content, [me], [f("idle", "foes", attack=0.0, speed=1.0, status=rec("asleep"))], {"t_word": one})
    assert me.mp == pytest.approx(15.0)                                                                          # a buff for one ally is not a party buff


def test_master_binding_makes_a_control_spell_land_more_often(content):
    stun = spell("Lock", kind="debuff", effects=[{"status": "charm", "turns": 5, "amount": 1}])
    lands = []
    for more in (0.0, 0.4):
        n = 0
        for seed in range(160):
            me = f("me", "party", attack=0.0, speed=9.0, abilities=["t_lock"], mp=20.0, mp_max=20.0, control_land=more)
            foe = f("foe", "foes", attack=0.0, speed=1.0)
            go(content, [me], [foe], {"t_lock": stun}, seed=seed, hit_base=0.4, hit_min=0.0, hit_max=1.0)
            n += "charm" in foe.status
        lands.append(n)
    assert lands[1] > lands[0] + 30, lands


def test_only_below_limits_an_ability_to_foes_under_a_share_of_their_hit_points(content):
    command = spell("Command", kind="debuff", target="all_enemies", effects=[{"status": "charm", "turns": 2, "amount": 1}], sure=True, only_below=0.5)
    me = f("me", "party", attack=0.0, speed=9.0, abilities=["t_command"], mp=20.0, mp_max=20.0)
    weak = f("weak", "foes", hp=1000.0, attack=0.0, speed=1.0)
    weak.hp = 400.0
    strong = f("strong", "foes", hp=1000.0, attack=0.0, speed=1.0)
    go(content, [me], [weak, strong], {"t_command": command})
    assert "charm" in weak.status and "charm" not in strong.status


def test_content_validation_knows_the_new_effect_fields(content):
    bad = copy.deepcopy(content)
    bad.abilities["bad_immune"] = {**spell("x", kind="buff", type="none", target="all_allies", effects=[{"status": "immune", "turns": 2}]), "id": "bad_immune"}
    bad.abilities["bad_to"] = {**spell("x", kind="buff", type="none", target="all_allies", effects=[{"status": "haste", "turns": 2, "to": ["fear"]}]), "id": "bad_to"}
    bad.abilities["bad_below"] = {**spell("x", kind="buff", type="none", target="all_allies", effects=[], only_below=0.5), "id": "bad_below"}
    problems = " ".join(validate(bad))
    assert "bad_immune" in problems and "bad_to" in problems and "bad_below" in problems


class Always(random.Random):
    def __init__(self, value):
        super().__init__(0)
        self.value = value

    def random(self):
        return self.value


def test_haggler_prices(content):
    from worldgod import counter, shop
    world = build_world(content, "haggle")
    person = next(n for n in world.npcs.values() if n.faction)
    assert shop.haggled(world, person, 100.0) == 100.0
    plain = counter._unit(world, content, person, "iron", "market")
    guild_plain = counter._unit(world, content, person, "iron", "guild")
    assert plain > 0
    person.skills, person.active_skills = ["haggler"], ["haggler"]
    world.memo_clear() if hasattr(world, "memo_clear") else None
    assert shop.haggled(world, person, 100.0) == pytest.approx(95.0)                                       # buys for 5% less
    assert counter._unit(world, content, person, "iron", "market") == pytest.approx(plain * 1.05)          # sells for 5% more, at the market and at the guild
    assert counter._unit(world, content, person, "iron", "guild") == pytest.approx(guild_plain * 1.05)


def test_commanding_presence_cuts_what_a_recruit_costs_the_realm(content):
    from worldgod.rules import apply_effects
    action = {"label": "recruit", "effects": {"treasury_pay": 1.0, "recruit_commoner": True}, "requires": {}}
    paid = []
    for skills in ([], ["commanding_presence"]):
        world = build_world(content, "recruit-terms")
        member = next(n for n in world.npcs.values() if n.faction and n.faction in world.factions)
        member.role, member.wealth = "member", 0.0
        member.skills, member.active_skills = list(skills), list(skills)
        floor = content.config["economy"]["subsidy"]["treasury_floor"]
        world.factions[member.faction].treasury = floor + 50
        before = world.factions[member.faction].treasury
        other = next(n.id for n in world.npcs.values() if n.id != member.id)
        apply_effects(action, member, other, world, Always(0.0))
        paid.append(before - world.factions[member.faction].treasury)
    assert paid[0] == pytest.approx(1.0) and paid[1] == pytest.approx(0.9)
