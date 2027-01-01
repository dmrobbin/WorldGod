"""G14 T14 (docs/CLASS_TREES_G14.md): what the Warlock and the Voidweaver need of the fight, tested with stub abilities.

A pact paid in hit points (`hp_cost`), spells that do more for each debuff on the target (Feast of Misery), void spells that ignore part of the ward (Entropy), debuffs that last
longer (Lingering Curse), a mantle that weakens whoever misses the wearer (Shadow Mantle), spells that cost no mana for a while (Abyssal Pact), a blow that does more for each
debuff on its target (Soul Rend), one that gives what it takes to an ally (Void Siphon), one that tears blessings off (Event Horizon) and a shield that frightens the foes when it
breaks (Hollow Armour). None of it is read for a fighter who holds none of it (the digest tests keep the old fights as they were)."""
import copy
import random
from pathlib import Path

import pytest

from worldgod.combat import Combatant, ability_views, debuffs_on, fight, hp_short, spell_cost
from worldgod.content import load_content, validate_content as validate

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"


@pytest.fixture(scope="module")
def content():
    return load_content(CONTENT_DIR)


def spell(label, **spec):
    return {"label": label, "kind": "damage", "type": "void", "stat": "INT", "scale": 1.0, "target": "one_enemy", "mp": 4, "effects": [], "spell": True, **spec}


def go(content, party, foes, abilities, rounds=1, seed=1, tweak=None):
    live = {"log": []}
    c = copy.deepcopy(content)
    c.config["combat"].update({"max_rounds": rounds, "variance": 0.0, "crit_base_chance": 0.0, "hit_min": 1.0, "hit_max": 1.0, "hit_base": 1.0, "hit_per_speed": 0.0})
    for aid, spec in abilities.items():
        c.abilities[aid] = {**spec, "id": aid}
    if tweak:
        tweak(c)
    res = fight(c, random.Random(seed), party, foes, can_flee=False, live=live)
    return res, live


def f(key, side, hp=1000.0, attack=10.0, speed=5.0, **extra):
    extra.setdefault("stats", {"STR": 10.0, "INT": 10.0})
    return Combatant(key=key, name=key, side=side, hp=hp, max_hp=hp, attack=attack, armour=0.0, speed=speed, **extra)


def idle(**kw):
    return f("foe", "foes", attack=0.0, speed=1.0, **kw)


def caster(abilities, **kw):
    return f("me", "party", abilities=list(abilities), mp=100.0, mp_max=100.0, speed=9.0, **kw)


def test_a_pact_is_paid_in_hit_points_and_never_to_nothing(content):
    pact = spell("Pact", kind="buff", type="none", target="self", mp=0, hp_cost=0.25, effects=[{"status": "attack_up", "turns": 3, "amount": 0.2, "applies_to": ["spell"]}])
    me = caster(["t_pact"])
    res, live = go(content, [me], [idle()], {"t_pact": pact})
    assert res.hp["me"] == pytest.approx(750.0, abs=2.0) and res.mp["me"] == 100.0        # the idle foe's chip damage is at most a point or so
    assert any("pays 250.0 hit points" in line for line in live["log"])
    weak = caster(["t_pact"])
    weak.hp = 200.0
    assert hp_short(weak, pact) is True
    res, live = go(content, [weak], [idle()], {"t_pact": pact})
    assert res.hp["me"] == pytest.approx(200.0, abs=2.0)                                  # not paid: a pact that would leave nothing is refused
    assert not any("pays" in line for line in live["log"])


def test_the_view_greys_a_pact_the_caster_cannot_pay(content):
    pact = spell("Pact", kind="buff", type="none", target="self", mp=0, hp_cost=0.25, effects=[])
    weak = caster(["t_pact"])
    weak.hp = 200.0
    cfg = copy.deepcopy(content).config["combat"]
    view = ability_views({"t_pact": pact}, weak, [weak], [idle()], cfg=cfg)[0]
    assert view["usable"] is False and "hit points" in view["reason"]
    strong = caster(["t_pact"])
    assert ability_views({"t_pact": pact}, strong, [strong], [idle()], cfg=cfg)[0]["usable"] is True


def test_feast_of_misery_adds_a_share_for_each_debuff_on_the_target(content):
    bolt = spell("Bolt", type="necrotic", scale=1.0, mp=0)
    plain = f("foe", "foes", attack=0.0, speed=1.0)
    res, live = go(content, [caster(["t_bolt"], misery=0.05)], [plain], {"t_bolt": bolt})
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0)                                  # no debuff, no more
    marked = f("foe", "foes", attack=0.0, speed=1.0, status={"weaken": {"turns": 3, "amount": 0.1}, "poison": {"turns": 3, "amount": 0.0}, "slow": {"turns": 3, "amount": 0.2}})
    assert debuffs_on(marked) == 3
    res, live = go(content, [caster(["t_bolt"], misery=0.05)], [marked], {"t_bolt": bolt})
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0 * 1.15)
    res, live = go(content, [caster(["t_bolt"])], [f("foe", "foes", attack=0.0, speed=1.0, status={"slow": {"turns": 3, "amount": 0.2}})], {"t_bolt": bolt})
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0)                                  # a fighter without the passive gets nothing


def test_entropy_ignores_part_of_the_ward_of_a_void_spell_only(content):
    void = spell("Void", type="void", scale=2.0, mp=0)
    ice = spell("Ice", type="ice", scale=2.0, mp=0)
    for aid, spec, ignored in (("t_void", void, True), ("t_ice", ice, False)):
        res, live = go(content, [caster([aid], ward_pierce=0.5)], [idle(ward=10.0)], {aid: spec})
        assert 1000.0 - res.hp["foe"] == pytest.approx(20.0 - (5.0 if ignored else 10.0)), aid
    res, live = go(content, [caster(["t_void"])], [idle(ward=10.0)], {"t_void": void})
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0)


def test_lingering_curse_lengthens_every_harmful_status_it_inflicts(content):
    from worldgod.combat import _longer_of
    longer = _longer_of({"debuff_longer": 1, "burn_longer": 1})
    assert longer["weaken"] == 1 and longer["root"] == 1 and longer["burn"] == 2 and "stagger" not in longer and "freeze" not in longer
    curse = spell("Curse", kind="debuff", type="none", mp=0, effects=[{"status": "weaken", "turns": 2, "amount": 0.1}])
    me = caster(["t_curse"], longer=longer)
    foe = idle()
    go(content, [me], [foe], {"t_curse": curse})
    held = foe.status["weaken"]
    assert held["turns"] == 3 - 1 or held["turns"] == 3 or held["turns"] == 2                     # 3 turns when cast; counted down once by the end of the round (checked exactly below)
    plain = idle()
    go(content, [caster(["t_curse"])], [plain], {"t_curse": curse})
    assert foe.status["weaken"]["turns"] == plain.status["weaken"]["turns"] + 1


def test_shadow_mantle_weakens_whoever_misses_the_wearer(content):
    def tweak(c):
        c.config["combat"].update({"hit_min": 0.0, "hit_max": 0.0, "hit_base": 0.0})
    hitter = f("hitter", "foes", attack=50.0, speed=1.0)
    wearer = f("me", "party", attack=0.0, speed=9.0, status={"weaken_on_miss": {"turns": 3, "amount": 0.15}})
    res, live = go(content, [wearer], [hitter], {}, tweak=tweak)
    assert hitter.status["weaken"]["amount"] == pytest.approx(0.15)
    unguarded = f("me", "party", attack=0.0, speed=9.0)
    other = f("hitter", "foes", attack=50.0, speed=1.0)
    go(content, [unguarded], [other], {}, tweak=tweak)
    assert "weaken" not in other.status


def test_abyssal_pact_makes_every_spell_free_while_it_lasts():
    me = f("me", "party", status={"spells_free": {"turns": 3, "amount": 0.0}})
    assert spell_cost(me, spell("Bolt", mp=10)) == 0.0
    assert spell_cost(me, {"label": "Cut", "kind": "damage", "type": "slashing", "mp": 10, "spell": False}) == 10
    assert spell_cost(f("plain", "party"), spell("Bolt", mp=10)) == 10


def test_a_blow_does_more_for_each_debuff_gives_to_an_ally_and_tears_off_blessings(content):
    rend = spell("Rend", type="necrotic", scale=1.0, mp=0, per_debuff=0.25)
    foe = f("foe", "foes", attack=0.0, speed=1.0, status={"weaken": {"turns": 3, "amount": 0.1}, "slow": {"turns": 3, "amount": 0.2}})
    res, live = go(content, [caster(["t_rend"])], [foe], {"t_rend": rend})
    assert 1000.0 - res.hp["foe"] == pytest.approx(10.0 * 1.5)
    siphon = spell("Siphon", scale=2.0, mp=0, siphon=0.5)
    me = caster(["t_siphon"])
    hurt = f("ally", "party", attack=0.0, speed=1.0)
    hurt.hp = 100.0
    res, live = go(content, [me, hurt], [idle()], {"t_siphon": siphon})
    assert res.hp["ally"] == pytest.approx(100.0 + 0.5 * 20.0, abs=2.0)
    strip = spell("Horizon", scale=1.0, mp=0, target="all_enemies", strip=["shield", "attack_up"], effects=[{"status": "fear", "turns": 2, "amount": 1}])
    blessed = f("foe", "foes", attack=0.0, speed=1.0, status={"shield": {"turns": 3, "amount": 50.0}, "attack_up": {"turns": 3, "amount": 0.2}, "bleed": {"turns": 3, "amount": 1.0}})
    res, live = go(content, [caster(["t_strip"])], [blessed], {"t_strip": strip})
    assert "shield" not in blessed.status and "attack_up" not in blessed.status and "bleed" in blessed.status and "fear" in blessed.status


def test_hollow_armour_frightens_every_foe_when_it_breaks(content):
    armour = spell("Armour", kind="buff", type="none", target="self", mp=0, effects=[{"status": "shield", "turns": 5, "max_hp_share": 0.01, "fear_on_break": 2}])
    me = f("me", "party", abilities=["t_arm"], mp=50.0, mp_max=50.0, speed=9.0, hp=1000.0)
    hitter = f("hitter", "foes", attack=100.0, speed=1.0)
    other = f("other", "foes", attack=0.0, speed=0.5)
    res, live = go(content, [me], [hitter, other], {"t_arm": armour}, rounds=1)
    assert "fear" in other.status and "fear" in hitter.status


def test_lifesteal_can_be_limited_to_a_damage_type(content):
    from worldgod.combat import SCOPABLE
    assert "lifesteal" in SCOPABLE
    void = spell("Void", scale=1.0, mp=0)
    fire = spell("Fire", type="fire", scale=1.0, mp=0)
    for aid, spec, healed in (("t_void", void, True), ("t_fire", fire, False)):
        me = caster([aid])
        me.hp = 500.0
        me.scoped = [{"key": "lifesteal", "amount": 0.5, "applies_to": (), "delivery": (), "types": ("void",)}]
        res, live = go(content, [me], [idle()], {aid: spec})
        assert (res.hp["me"] > 500.0) is healed, aid


def test_the_validator_accepts_the_new_shapes_and_refuses_bad_ones(content):
    c = copy.deepcopy(content)
    c.abilities["t_good"] = {**spell("Good", per_debuff=0.25, siphon=0.5, strip=["shield"]), "id": "t_good"}
    c.abilities["t_good2"] = {**spell("Good2", kind="buff", type="none", target="self", hp_cost=0.1, effects=[]), "id": "t_good2"}
    assert [e for e in validate(c) if "t_good" in e] == []
    for bad in ({"hp_cost": 0}, {"hp_cost": 1}, {"hp_cost": "a lot"}, {"per_debuff": 0}, {"siphon": 2}, {"siphon": 0.5, "target": "all_enemies"}, {"strip": []}, {"strip": ["nonsense"]}, {"strip": "shield"}):
        c.abilities["t_bad"] = {**spell("Bad"), **bad, "id": "t_bad"}
        assert any("t_bad" in e for e in validate(c)), bad
