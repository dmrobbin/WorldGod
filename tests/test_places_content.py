"""The places content (content/places.yaml and the `location:` section of config.yaml) and its checks.

The shipped content must validate. Each rule in docs/LOCATION_MODEL.md section 4.6 must catch a broken copy, with a message that
names the file and the record. A service must exist for every kind of person who provides one, and the class lists must not drift
from the ones the game reads (gear.enhancement.crafters and gear.enchantment.enchanters).
"""
import copy
from pathlib import Path

import pytest
import yaml

from worldgod.content import TARGET_KINDS, _UniqueKeyLoader, load_content, validate_content
from worldgod.places import (NOT_PROVIDER_TARGET_KINDS, PROVIDER_CLASS_PATHS, PROVIDER_TARGET_KINDS, places_problems)

CONTENT_DIR = Path(__file__).resolve().parents[1] / "content"
PLACES_TEXT = (CONTENT_DIR / "places.yaml").read_text(encoding="utf-8")
STYLE_PREFIXES = ("places.yaml", "config.yaml", "action ", "npc ", "region ")


@pytest.fixture(scope="module")
def shipped():
    content = load_content(CONTENT_DIR)
    content.places = yaml.load(PLACES_TEXT, Loader=_UniqueKeyLoader)   # the loader sets it itself once content.py reads the file
    return content


def broken(shipped, places=None, config=None, world=None, actions=None):
    """A copy of the shipped content with the given parts changed. Each argument is a function that edits its part in place."""
    content = copy.copy(shipped)
    for name, edit in (("places", places), ("config", config), ("world", world), ("actions", actions)):
        part = copy.deepcopy(getattr(shipped, name))
        if edit:
            edit(part)
        setattr(content, name, part)
    return content


def reports(content, *needles):
    errors = places_problems(content)
    for needle in needles:
        assert any(needle in e for e in errors), f"no error mentions {needle!r}; got:\n  " + "\n  ".join(errors or ["(none)"])
    return errors


# --- the shipped content -----------------------------------------------------------------------------------------------

def test_the_shipped_places_validate(shipped):
    assert places_problems(shipped) == []


def test_the_whole_content_validates_with_the_places_in_it(shipped):
    assert validate_content(shipped) == []


def test_places_yaml_has_no_repeated_key():
    with pytest.raises(ValueError, match="duplicate key 'smithy'"):
        yaml.load(PLACES_TEXT.replace("\n  workshop:\n", "\n  smithy:\n", 1), Loader=_UniqueKeyLoader)


def test_a_place_error_reaches_validate_content(shipped):
    content = broken(shipped, places=lambda p: p["kinds"]["smithy"].update(hours=[18, 8]))
    assert any("kind smithy" in e and "hours" in e for e in validate_content(content))


def test_every_problem_is_reported_together(shipped):
    def places(p):
        p["kinds"]["smithy"]["hours"] = [18, 8]
        p["weights"].pop("village")
        p["kinds"]["inn"]["staff"]["classes"].append("no_such_class")

    reports(broken(shipped, places=places), "kind smithy", "weights", "no_such_class")


def test_the_model_is_dormant_without_places_or_a_location_section(shipped):
    def config(c):
        c.pop("location")

    content = broken(shipped, config=config)
    content.places = None
    assert places_problems(content) == []
    del content.places
    assert places_problems(content) == []


def test_the_location_section_is_checked_even_when_places_are_missing(shipped):
    content = broken(shipped, config=lambda c: c["location"].update(slep=[22, 6]))
    content.places = None
    reports(content, "config.yaml location: unknown key 'slep'")


# --- each rule of 4.6 must catch a broken copy ------------------------------------------------------------------------

def _drop_kind(p):
    del p["kinds"]["gate"]


PLACES_CASES = [
    # 1: unknown keys are errors
    ("1 top key", lambda p: p.update(kindz={}), "places.yaml: unknown key 'kindz'"),
    ("1 kind key", lambda p: p["kinds"]["smithy"].update(hourz=[1, 2]), "kind smithy: unknown key 'hourz'"),
    ("1 staff key", lambda p: p["kinds"]["smithy"]["staff"].update(clases=["x"]), "kind smithy staff: unknown key 'clases'"),
    ("1 names key", lambda p: p["kinds"]["smithy"]["names"].update(adjectives=["x"]), "kind smithy names: unknown key 'adjectives'"),
    ("1 service key", lambda p: p["services"]["log_off"].update(fee=3), "service log_off: unknown key 'fee'"),
    ("1 homes key", lambda p: p["homes"].update(rich=1), "places.yaml homes: unknown key 'rich'"),
    ("1 features key", lambda p: p["features"].update(rech=1), "places.yaml features: unknown key 'rech'"),
    # 2: the places every settlement needs; homes are never places
    ("2 no gate kind", _drop_kind, "needs a 'gate' kind"),
    ("2 no mouth kind", lambda p: p["kinds"].pop("mouth"), "needs a 'mouth' kind"),
    ("2 plan without a square", lambda p: p["plans"]["town"].update(square=0), "plan town: needs at least one square"),
    ("2 plan without a gate", lambda p: p["plans"]["village"].pop("gate"), "plan village: needs at least one gate"),
    ("2 dungeon without a mouth", lambda p: p["plans"]["dungeon"].update(mouth=0), "plan dungeon: needs at least one mouth"),
    ("2 a home kind", lambda p: p["kinds"].update(home=copy.deepcopy(p["kinds"]["square"])), "kind home: homes are not places"),
    ("2 a plan lists homes", lambda p: p["plans"]["town"].update(homes=1), "plan town: homes are not places"),
    ("2 missing plan", lambda p: p["plans"].pop("city"), "plans: missing a plan for 'city'"),
    # 3: label, description and hours
    ("3 hours backwards", lambda p: p["kinds"]["smithy"].update(hours=[18, 8]), "kind smithy: hours must be"),
    ("3 hours past midnight", lambda p: p["kinds"]["smithy"].update(hours=[8, 25]), "kind smithy: hours must be"),
    ("3 hours not whole", lambda p: p["kinds"]["smithy"].update(hours=[8.5, 18]), "kind smithy: hours must be"),
    ("3 no hours", lambda p: p["kinds"]["smithy"].pop("hours"), "kind smithy: hours must be"),
    ("3 shift backwards", lambda p: p["kinds"]["inn"].update(shift=[24, 10]), "kind inn: shift must be"),
    ("3 no label", lambda p: p["kinds"]["smithy"].pop("label"), "kind smithy: needs a label"),
    ("3 no description", lambda p: p["kinds"]["smithy"].pop("description"), "kind smithy: needs a description"),
    ("3 no staff", lambda p: p["kinds"]["gate"].pop("staff"), "kind gate: needs staff"),
    # 4: staff selectors name things that exist
    ("4 class", lambda p: p["kinds"]["inn"]["staff"]["classes"].append("no_such_class"),
     "inn staff: classes names a class that does not exist: no_such_class"),
    ("4 archetype", lambda p: p["kinds"]["inn"]["staff"]["archetypes"].append("no_such_archetype"),
     "inn staff: archetypes names a archetype that does not exist: no_such_archetype"),
    ("4 tag", lambda p: p["kinds"]["trainer_hall"]["staff"]["tags"].append("no_such_tag"),
     "trainer_hall staff: tags names a tag that does not exist: no_such_tag"),
    ("4 exclude tag", lambda p: p["kinds"]["barracks"]["staff"]["exclude_tags"].append("no_such_tag"),
     "barracks staff: exclude_tags names a tag that does not exist: no_such_tag"),
    ("4 classes_from path", lambda p: p["kinds"]["smithy"]["staff"].update(classes_from="gear.nothing.here"),
     "smithy staff: classes_from 'gear.nothing.here' is not a list in config.yaml"),
    ("4 faction role", lambda p: p["kinds"]["hall"]["staff"].update(faction_role="no_such_role"),
     "hall staff: faction_role 'no_such_role' is not a factions.roles entry"),
    ("4 empty list", lambda p: p["kinds"]["inn"]["staff"].update(classes=[]), "inn staff: classes must be a non-empty list"),
    # 5: plans, services and kinds that must exist
    ("5 plan kind", lambda p: p["plans"]["town"].update(forge=1), "plan town: names a place kind that does not exist: forge"),
    ("5 negative count", lambda p: p["plans"]["town"].update(inn=-1), "plan town: inn must be a whole number"),
    ("5 fractional count", lambda p: p["plans"]["town"].update(inn=1.5), "plan town: inn must be a whole number"),
    ("5 kind service", lambda p: p["kinds"]["smithy"]["services"].append("no_such_service"),
     "kind smithy: offers unknown service 'no_such_service'"),
    ("5 per_staff", lambda p: p["kinds"]["smithy"].update(per_staff=0), "kind smithy: per_staff must be a whole number"),
    # 6: services run real actions and name real provider kinds
    ("6 action", lambda p: p["services"]["enhance_gear"].update(action="no_such_action"),
     "service enhance_gear: names an action that does not exist: no_such_action"),
    ("6 no action key", lambda p: p["services"]["log_off"].pop("action"), "service log_off: needs an action"),
    ("6 provider not a target kind", lambda p: p["services"]["enhance_gear"].update(provider_kind="smith_nearby"),
     "service enhance_gear: provider_kind 'smith_nearby' is not a target kind"),
    ("6 provider not a person", lambda p: p["services"]["enhance_gear"].update(provider_kind="gear_in_custody"),
     "service enhance_gear: provider_kind 'gear_in_custody' is not a person who provides a service"),
    ("6 action targets another kind", lambda p: p["services"]["enhance_gear"].update(action="commission_enchant"),
     "service enhance_gear: action commission_enchant targets 'enchanter_in_region', not 'smith_in_region'"),
    ("6 fee target", lambda p: p["services"]["sleep_at_inn"].update(fee_to="guild"), "service sleep_at_inn: fee_to must be keeper"),
    ("6 fee needs a keeper", lambda p: p["kinds"]["inn"].update(staff={}),
     "kind inn: offers sleep_at_inn, which pays a keeper, but nobody works here"),
    ("6 nobody offers it", lambda p: p["kinds"]["guild_hall"].update(services=[]), "service enlist_guild: no place kind offers it"),
    # 7: coverage of the person-provider target kinds
    ("7 the guild desk is offered", lambda p: [p["kinds"][k].update(services=[s for s in p["kinds"][k].get("services", []) if s != "reclass"]) for k in ("guild_hall", "trainer_hall", "hall")],
     "service reclass: no place kind offers it"),
    ("7 smith no place", lambda p: p["kinds"]["smithy"].update(services=[]),
     "target kind smith_in_region (used by commission_enhance) has no place"),
    ("7 enchanter no place", lambda p: p["kinds"]["workshop"].update(services=[]),
     "target kind enchanter_in_region (used by commission_enchant) has no place"),
    # 10: weights
    ("10 missing weight", lambda p: p["weights"].pop("village"), "weights: needs a weight for settlement kind 'village'"),
    ("10 unknown kind", lambda p: p["weights"].update(hamlet=1), "weights: 'hamlet' is not a settlement kind"),
    ("10 zero weight", lambda p: p["weights"].update(city=0), "weights: city must be a number above 0"),
    # 11: names enough for a kind that repeats
    ("11 few names", lambda p: p["kinds"]["smithy"]["names"].update(adjective=["Bent", "Grey"], noun=["Forge", "Anvil"]),
     "kind smithy: plain names can make only 4 different names"),
    ("11 few feature names", lambda p: p["kinds"]["inn"]["names"].update(with_feature=["The {feature} Inn"]),
     "kind inn: with_feature names can make only 1 different names"),
    ("11 repeats without names", lambda p: p["kinds"]["smithy"].pop("names"),
     "kind smithy: can have more than one place in a settlement, so it needs names"),
    ("11 a plan repeats it", lambda p: (p["plans"]["town"].update(gate=2), p["kinds"]["gate"].update(names=None)),
     "kind gate: can have more than one place in a settlement, so it needs names"),
    ("11 no feature pool", lambda p: p["kinds"]["smithy"]["names"].pop("with_feature"), "names: needs with_feature patterns"),
    ("11 no plain pool", lambda p: p["kinds"]["smithy"]["names"].pop("plain"), "names: needs plain patterns"),
    # 16: homes
    ("16 home description", lambda p: p["homes"]["kinds"]["cottage"].pop("description"), "home kind cottage: needs a description"),
    ("16 home label", lambda p: p["homes"]["kinds"]["cottage"].pop("label"), "home kind cottage: needs a label"),
    ("16 rank gap", lambda p: p["homes"]["kinds"]["manor"].update(rank=5), "homes: ranks must be 0, 1, 2"),
    ("16 rank repeat", lambda p: p["homes"]["kinds"]["manor"].update(rank=2), "homes: ranks must be 0, 1, 2"),
    ("16 last rule has a condition", lambda p: p["homes"]["by_class"][-1].update(caste="laborer"),
     "the last by_class rule must have no condition"),
    ("16 unknown home kind", lambda p: p["homes"]["by_class"][0].update(kind="palace"),
     "by_class rule 1: names a home kind that does not exist: palace"),
    ("16 unknown caste", lambda p: p["homes"]["by_class"][0].update(caste="merchant"),
     "by_class rule 1: names a caste that does not exist in classes.yaml: merchant"),
    ("16 unknown tier", lambda p: p["homes"]["by_class"][0].update(tier=["mythic"]),
     "by_class rule 1: names a tier that does not exist in classes.yaml: mythic"),
    ("16 wealth", lambda p: p["homes"].update(rich_base_wealth=-1), "homes: rich_base_wealth must be a number of 0 or more"),
    # 17: land features
    ("17 terrain", lambda p: p["features"]["kinds"]["wood"].update(terrain="jungle"),
     "feature kind wood: terrain 'jungle' is not a terrain in config.yaml"),
    ("17 min", lambda p: p["features"]["kinds"]["wood"].update(min=0), "feature kind wood: min must be a whole number of 1 or more"),
    ("17 titles", lambda p: p["features"]["kinds"]["wood"].pop("titles"), "feature kind wood titles: needs a non-empty list of patterns"),
    ("17 reach", lambda p: p["features"].update(reach=-1), "features: reach must be a whole number, 0 or more"),
    ("17 link gap", lambda p: p["features"].update(link_gap=2.5), "features: link_gap must be a whole number, 0 or more"),
    ("17 no kinds", lambda p: p["features"].update(kinds={}), "features: needs kinds"),
    # 18: syllables, names and patterns
    ("18 empty list", lambda p: p["features"]["syllables"].update(coda=[]),
     "syllables: coda must be a non-empty list of lower-case letters"),
    ("18 yaml bool", lambda p: p["features"]["syllables"].update(ending=["a", True]),
     "syllables: ending must be a non-empty list of lower-case letters (quote words YAML reads as true or false"),
    ("18 too few names", lambda p: p["features"]["syllables"].update(onset=["b", "d", "k"], nucleus=["a", "e"], coda=["l"], ending=["a", "an", "ar"]),
     "syllables: the lists can make at most 36 names"),
    ("18 unusable names", lambda p: p["features"]["syllables"].update(
        onset=["a"] * 10, nucleus=["a"] * 10, coda=["a"] * 10, ending=["a"] * 10),
     "syllables: the lists make only 0 usable names"),
    ("18 avoid", lambda p: p["features"].update(avoid=[5]), "features: avoid must be a list of names"),
    ("18 title token", lambda p: p["features"]["kinds"]["wood"].update(titles=["{colour} Wood"]),
     "feature kind wood titles: '{colour} Wood' uses {colour}, which is not known here"),
    ("18 title without a name", lambda p: p["features"]["kinds"]["wood"].update(titles=["The Wood"]),
     "feature kind wood titles: 'The Wood' must use {name}"),
    ("18 bad braces", lambda p: p["features"]["kinds"]["wood"].update(titles=["{name Wood"]),
     "feature kind wood titles: '{name Wood' is not a valid pattern"),
    ("18 place token", lambda p: p["kinds"]["smithy"]["names"].update(plain=["The {colour} {noun}"]),
     "kind smithy names plain: 'The {colour} {noun}' uses {colour}"),
    ("18 plain uses feature", lambda p: p["kinds"]["smithy"]["names"].update(plain=["The {feature} {noun}"]),
     "kind smithy names plain: 'The {feature} {noun}' uses {feature}"),
    ("18 with_feature without feature", lambda p: p["kinds"]["smithy"]["names"].update(with_feature=["The {noun}"]),
     "kind smithy names with_feature: 'The {noun}' must use {feature}"),
    ("18 missing word list", lambda p: p["kinds"]["smithy"]["names"].pop("noun"),
     "kind smithy names: a pattern uses {noun} but there is no noun list"),
    ("18 name token with a format spec", lambda p: p["kinds"]["smithy"]["names"].update(plain=["{adjective:>5} {noun}"]),
     "has a field that is not a plain {name}"),
]


@pytest.mark.parametrize("case", PLACES_CASES, ids=[c[0] for c in PLACES_CASES])
def test_a_broken_places_file_is_caught(shipped, case):
    _name, edit, needle = case
    errors = reports(broken(shipped, places=edit), needle)
    assert all(e.startswith(STYLE_PREFIXES) for e in errors), errors   # every message begins with its file or record


def _settlement_names_auto(world):
    world["regions"]["ashford"]["settlements"][1]["name"] = "auto"   # Stonebridge: no one's `site:` points at it


def _rm_wood(p):
    p["features"]["settlement_names"].pop("wood")


def test_an_auto_settlement_needs_names_for_every_feature_kind_and_a_plain_one(shipped):
    reports(broken(shipped, places=_rm_wood, world=_settlement_names_auto), "settlement_names: needs patterns for 'wood'")
    reports(broken(shipped, places=lambda p: p["features"]["settlement_names"].pop("plain"), world=_settlement_names_auto),
            "settlement_names: needs patterns for 'plain'")
    reports(broken(shipped, places=lambda p: p["features"].pop("settlement_names"), world=_settlement_names_auto),
            "settlement_names: missing, but 1 settlement(s) in world.yaml are set to name: auto")
    # with no auto settlement the patterns are not required (the demo keeps its authored names)
    assert places_problems(broken(shipped, places=_rm_wood)) == []


def test_settlement_name_patterns_are_checked(shipped):
    reports(broken(shipped, places=lambda p: p["features"]["settlement_names"].update(river=["{label}ford"])),
            "settlement_names river: '{label}ford' uses {label}")
    reports(broken(shipped, places=lambda p: p["features"]["settlement_names"].update(swamp=["{name}"])),
            "settlement_names: unknown key 'swamp'")


def test_an_auto_settlement_is_accepted_when_names_are_complete(shipped):
    assert places_problems(broken(shipped, world=_settlement_names_auto)) == []


# --- config.yaml location: --------------------------------------------------------------------------------------------

LOCATION_CASES = [
    ("1 location key", lambda c: c["location"].update(slep=[22, 6]), "config.yaml location: unknown key 'slep'"),
    ("1 travel key", lambda c: c["location"]["travel"].update(speed=1), "location.travel: unknown key 'speed'"),
    ("1 encounter key", lambda c: c["location"]["encounter"].update(odds=1), "location.encounter: unknown key 'odds'"),
    ("1 rules key", lambda c: c["location"]["rules"].update(npc={}), "location.rules: unknown key 'npc'"),
    ("1 inn key", lambda c: c["location"]["inn"].update(price=1), "location.inn: unknown key 'price'"),
    ("13 terrain missing", lambda c: c["location"]["travel"]["beats_per_zone"].pop("marsh"),
     "location.travel.beats_per_zone: missing terrain 'marsh'"),
    ("13 terrain cost 0", lambda c: c["location"]["travel"]["beats_per_zone"].update(plains=0),
     "location.travel.beats_per_zone.plains: must be a whole number of beats, 1 or more"),
    ("13 terrain cost fractional", lambda c: c["location"]["travel"]["beats_per_zone"].update(hills=2.5),
     "location.travel.beats_per_zone.hills: must be a whole number of beats"),
    ("13 unknown terrain", lambda c: c["location"]["travel"]["beats_per_zone"].update(lava=9),
     "beats_per_zone: 'lava' is not a terrain"),
    ("13 walk missing", lambda c: c["location"]["travel"]["walk_beats"].pop("city"),
     "location.travel.walk_beats: missing settlement kind 'city'"),
    ("13 walk zero", lambda c: c["location"]["travel"]["walk_beats"].update(town=0),
     "location.travel.walk_beats.town: must be a whole number of beats, 1 or more"),
    ("13 band missing", lambda c: c["location"]["encounter"]["chance"].pop("far"), "location.encounter.chance: missing band 'far'"),
    ("13 chance over 1", lambda c: c["location"]["encounter"]["chance"].update(near=1.5),
     "location.encounter.chance.near: must be a chance from 0 to 1"),
    ("13 chance negative", lambda c: c["location"]["encounter"]["chance"].update(mid=-0.1),
     "location.encounter.chance.mid: must be a chance from 0 to 1"),
    ("13 unknown band", lambda c: c["location"]["encounter"]["chance"].update(distant=0.5),
     "chance: 'distant' is not a band"),
    ("13 road death is gone", lambda c: c["location"]["encounter"].update(road_death=False), "unknown key 'road_death'"),
    ("14 unknown target kind", lambda c: c["location"]["rules"]["player"].update(smith_nearby="place"),
     "location.rules.player: 'smith_nearby' is not a target kind (or venue)"),
    ("14 unknown scope", lambda c: c["location"]["rules"]["cpu"].update(smith_in_region="room"),
     "location.rules.cpu.smith_in_region: scope must be one of region, zone, site, place"),
    ("14 rules not a mapping", lambda c: c["location"]["rules"].update(player=["place"]),
     "location.rules.player: must be a mapping"),
    ("arrival unknown kind", lambda c: c["location"].update(arrival="docks"), "location.arrival: 'docks' is not a place kind"),
    ("arrival not in every plan", lambda c: c["location"].update(arrival="smithy"),
     "location.arrival: the village plan has no smithy"),
    ("sleep hours", lambda c: c["location"].update(sleep=[22, 25]), "location.sleep: must be [from, to] hours"),
    ("sleep the same", lambda c: c["location"].update(sleep=[6, 6]), "location.sleep: must be [from, to] hours"),
    ("wake hour", lambda c: c["location"].update(wake_hour=24), "location.wake_hour: must be an hour from 0 to 23"),
    ("inn fee", lambda c: c["location"]["inn"].update(fee=-1), "location.inn.fee: must be a number of 0 or more"),
    ("walk to a door", lambda c: c["location"]["visit"].update(extra_walk_beats=-1),
     "location.visit.extra_walk_beats: must be a whole number, 0 or more"),
    ("enabled", lambda c: c["location"].update(enabled="yes"), "location.enabled: must be true or false"),
    # 15: the clocks that the placed-everyone check relies on
    ("15 slow clock", lambda c: c["time"]["clocks"].update(slow_every=250), "slow_every (250) must be a multiple of action_every (12)"),
    ("15 strategic clock", lambda c: c["time"]["clocks"].update(strategic_every=700),
     "strategic_every (700) must be a multiple of slow_every (240)"),
    ("15 zero clock", lambda c: c["time"]["clocks"].update(action_every=0), "action_every, slow_every and strategic_every must be whole numbers"),
]


@pytest.mark.parametrize("case", LOCATION_CASES, ids=[c[0] for c in LOCATION_CASES])
def test_a_broken_location_section_is_caught(shipped, case):
    _name, edit, needle = case
    errors = reports(broken(shipped, config=edit), needle)
    assert all(e.startswith(STYLE_PREFIXES) for e in errors), errors


def test_player_rules_with_real_kinds_and_scopes_are_accepted(shipped):
    def config(c):
        c["location"]["rules"]["player"] = {"smith_in_region": "place", "hostile_in_region": "site", "venue": "place"}
        c["location"]["rules"]["cpu"] = {"enchanter_in_region": "zone"}

    assert places_problems(broken(shipped, config=config)) == []


# --- actions and world.yaml (rules 9 and 12) --------------------------------------------------------------------------

def test_an_action_venue_must_be_a_place_kind_or_a_venue_word(shipped):
    reports(broken(shipped, actions=lambda a: a["commission_enhance"].update(venue="forge")),
            "action commission_enhance: venue 'forge' is not a place kind in places.yaml or one of target, work, away")
    for venue in ("smithy", "market", "gate", "target", "work", "away"):
        assert places_problems(broken(shipped, actions=lambda a, v=venue: a["commission_enhance"].update(venue=v))) == []


def test_a_person_site_must_be_a_settlement_in_their_own_region(shipped):
    reports(broken(shipped, world=lambda w: w["npcs"]["brannoc"].update(site="capital-capital")),
            "npc brannoc: site 'capital-capital' is not a settlement in region 'ashford'")
    reports(broken(shipped, world=lambda w: w["npcs"]["brannoc"].update(site="nowhere")),
            "npc brannoc: site 'nowhere' is not a settlement")
    assert places_problems(broken(shipped, world=lambda w: w["npcs"]["brannoc"].update(site="ashford-ashford"))) == []


def test_a_regions_seat_zone_must_exist_and_belong_to_it(shipped):
    reports(broken(shipped, world=lambda w: w["regions"]["capital"].update(centre=[40, 3])), "region capital: centre [40, 3] is off the 20 by 14 map")
    reports(broken(shipped, world=lambda w: w["regions"]["capital"].pop("centre")), "region capital: needs a centre")
    reports(broken(shipped, world=lambda w: w["regions"]["capital"].update(centre=[6, 4])),
            "region capital: its seat zone z6-4 belongs to region ashford")
    reports(broken(shipped, world=lambda w: w["regions"]["capital"].update(centre=[2])), "region capital: centre needs [x, y]")


# --- what the shipped content must mean ------------------------------------------------------------------------------------

def test_every_person_provider_target_kind_is_covered_by_a_place(shipped):
    """An action that needs a smith, an enchanter or a healer must have a service, and a place that offers it."""
    used = {a["target"] for a in shipped.actions.values() if a.get("target") in PROVIDER_TARGET_KINDS}
    assert used == set(PROVIDER_TARGET_KINDS), "every provider target kind should be used by some action"
    kinds, services = shipped.places["kinds"], shipped.places["services"]
    for target in used:
        offered = [sid for sid, s in services.items() if s.get("provider_kind") == target]
        assert offered, f"{target} has no service"
        assert any(sid in k.get("services", []) for sid in offered for k in kinds.values()), f"no place offers {offered}"


def test_every_target_kind_is_classified_as_a_provider_or_not():
    """A new target kind must be put in one list or the other on purpose: the coverage check only knows the providers."""
    assert set(PROVIDER_TARGET_KINDS).isdisjoint(NOT_PROVIDER_TARGET_KINDS)
    assert set(PROVIDER_TARGET_KINDS) | set(NOT_PROVIDER_TARGET_KINDS) == set(TARGET_KINDS)


def _classes_offering(content, service):
    classes = set()
    for kind in content.places["kinds"].values():
        if service in kind.get("services", []):
            staff = kind["staff"]
            classes |= set(staff.get("classes", []))
            if "classes_from" in staff:
                node = content.config
                for part in staff["classes_from"].split("."):
                    node = node[part]
                classes |= set(node)
    return classes


def test_the_smith_and_enchanter_classes_do_not_drift_from_the_gear_config(shipped):
    assert _classes_offering(shipped, "enhance_gear") == set(shipped.config["gear"]["enhancement"]["crafters"])
    assert _classes_offering(shipped, "enchant_gear") == set(shipped.config["gear"]["enchantment"]["enchanters"])
    assert set(PROVIDER_CLASS_PATHS) == {"smith_in_region", "enchanter_in_region", "healer_in_region"}


def test_a_place_that_reads_the_config_list_cannot_drift_from_it(shipped):
    """classes_from is the one-list design: change the config and the places follow, so there is nothing to catch."""
    def lose_a_crafter(c):
        c["gear"]["enhancement"]["crafters"].remove("runesmith")

    assert places_problems(broken(shipped, config=lose_a_crafter)) == []


def test_drift_is_caught_when_a_place_copies_the_classes_into_its_own_list(shipped):
    def copy_the_smiths(p):
        p["kinds"]["smithy"]["staff"] = {"classes": ["blacksmith", "forgemaster", "runesmith", "rune_master"]}

    def copy_the_enchanters(p):
        p["kinds"]["workshop"]["staff"] = {"classes": ["enchanter", "forgemaster", "master_tailor", "runesmith", "rune_master"], "archetypes": ["tailor", "artificer"]}

    def lose_a_crafter(c):
        c["gear"]["enhancement"]["crafters"].remove("runesmith")

    def gain_an_enchanter(c):
        c["gear"]["enchantment"]["enchanters"].append("spellblade")

    assert places_problems(broken(shipped, places=copy_the_smiths)) == []   # a copy is fine while it still matches
    assert places_problems(broken(shipped, places=copy_the_enchanters)) == []
    reports(broken(shipped, places=copy_the_smiths, config=lose_a_crafter),
            "service enhance_gear: the classes of the places that offer it differ from gear.enhancement.crafters "
            "(missing none; extra runesmith)")
    reports(broken(shipped, places=copy_the_enchanters, config=gain_an_enchanter),
            "service enchant_gear: the classes of the places that offer it differ from gear.enchantment.enchanters "
            "(missing spellblade; extra none)")
    # naming the wrong classes in the place drifts too
    reports(broken(shipped, places=lambda p: p["kinds"]["smithy"]["staff"].update(classes=["tailor"])),
            "service enhance_gear: the classes of the places that offer it differ")


def test_the_gear_helpers_agree_with_the_places(shipped):
    """gear.can_enhance and can_enchant are the game's own rule: the smithy and workshop staff lists must say the same."""
    from worldgod.gear import can_enchant, can_enhance

    class Person:
        def __init__(self, cls):
            self.cls = cls

    for cls in shipped.classes:
        assert can_enhance(shipped, Person(cls)) == (cls in _classes_offering(shipped, "enhance_gear")), cls
        assert can_enchant(shipped, Person(cls)) == (cls in _classes_offering(shipped, "enchant_gear")), cls


def test_shops_close_at_night_and_the_inn_the_gate_the_guild_and_the_temple_stay_open(shipped):
    """Daryl's decision (docs/LOCATION_MODEL.md 13.1, number 5)."""
    kinds = shipped.places["kinds"]
    for name in ("smithy", "workshop", "market", "infirmary"):
        assert kinds[name]["hours"] == [8, 18], name
    for name in ("inn", "gate", "guild_hall", "temple", "square", "mouth"):
        assert kinds[name]["hours"] == [0, 24], name


def test_the_inn_pays_a_keeper_and_has_beds(shipped):
    inn = shipped.places["kinds"]["inn"]
    assert inn["lodging"] is True and "sleep_at_inn" in inn["services"] and "log_off" in inn["services"]
    assert shipped.places["services"]["sleep_at_inn"]["fee_to"] == "keeper"
    assert "innkeeper" in inn["staff"]["classes"]
    assert inn["shift"] == [10, 24]   # the keeper goes home after the inn closes its door to custom, but the beds stay open
    assert shipped.config["location"]["inn"]["fee"] == shipped.config["guild"]["inn_cost"]   # a first guess, kept equal for now


def test_the_first_kind_that_matches_is_the_workplace_so_specific_kinds_come_first(shipped):
    order = list(shipped.places["kinds"])
    assert order.index("trainer_hall") < order.index("temple"), "a retired saint teaches, he does not keep the temple"
    assert order.index("smithy") < order.index("workshop"), "a runesmith is a smith first"
    assert order.index("inn") < order.index("market"), "an innkeeper with the merchant archetype keeps the inn"


def _home_kind(content, cls):
    spec = content.classes[cls]
    for rule in content.places["homes"]["by_class"]:
        if "caste" in rule and rule["caste"] != spec.get("caste"):
            continue
        if "tier" in rule and spec.get("tier", "basic") not in rule["tier"]:
            continue
        return rule["kind"]


def test_homes_follow_social_class(shipped):
    assert _home_kind(shipped, "king") == "manor"
    assert _home_kind(shipped, "chancellor") == "manor"
    assert _home_kind(shipped, "steward") == "townhouse"
    assert _home_kind(shipped, "forgemaster") == "townhouse"
    assert _home_kind(shipped, "blacksmith") == "cottage"
    assert _home_kind(shipped, "fighter") == "cottage"
    assert _home_kind(shipped, "villager") == "hovel"
    assert _home_kind(shipped, "monster_queen") == "hovel"   # no caste: the last rule, which is also the brood's (they live nowhere)
    assert {_home_kind(shipped, cls) for cls in shipped.classes} == set(shipped.places["homes"]["kinds"])   # every kind is used


def test_every_place_kind_is_in_some_plan(shipped):
    planned = {kind for plan in shipped.places["plans"].values() for kind in plan}
    outside = {kind for kind, spec in shipped.places["kinds"].items() if spec.get("outside_plan")}   # a kind that says how it is built instead (the Proving Halls' door: halls.ensure_entrance)
    assert planned | outside == set(shipped.places["kinds"]), "a kind no plan lists would never be built unless staff asked for it"
    assert not planned & outside, "a kind with an outside_plan is built by its own code, not by a plan"


def test_every_name_pattern_makes_short_clean_names(shipped):
    for kind, spec in shipped.places["kinds"].items():
        names = spec.get("names")
        if not names:
            continue
        for key, feature in (("with_feature", "Axisford"), ("plain", "")):
            for pattern in names[key]:
                for adjective in names.get("adjective", ["x"]):
                    for noun in names.get("noun", ["x"]):
                        name = pattern.format(feature=feature, adjective=adjective, noun=noun)
                        assert len(name) <= 40 and "  " not in name and name == name.strip(), (kind, name)


def test_the_syllable_lists_are_quoted_so_yaml_cannot_turn_a_word_into_a_boolean(shipped):
    for key, words in shipped.places["features"]["syllables"].items():
        assert all(isinstance(w, str) for w in words), key
    assert "on" in shipped.places["features"]["syllables"]["ending"]


def test_the_feature_kinds_cover_every_terrain_that_can_hold_one(shipped):
    terrains = {spec["terrain"] for spec in shipped.places["features"]["kinds"].values()}
    assert terrains == set(shipped.config["terrain"]) - {"plains"}, "plains are the ground between features (docs 4.7)"
    assert set(shipped.places["features"]["settlement_names"]) == set(shipped.places["features"]["kinds"]) | {"plain"}
