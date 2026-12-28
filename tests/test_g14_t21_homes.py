"""G14 T21: the High Priest, Inquisitor, Saint and Grand Inquisitor became combat classes, but the priests of rank keep the homes they had as noble classes
(places.yaml `homes.by_class` takes a `family`)."""
import copy
from pathlib import Path
from types import SimpleNamespace

import pytest

from worldgod.content import load_content
from worldgod.placebuild import home_kind_of
from worldgod.places import places_problems

CONTENT = load_content(Path(__file__).resolve().parents[1] / "content")


@pytest.mark.parametrize("cls,kind", [("saint", "manor"), ("grand_inquisitor", "manor"), ("high_priest", "townhouse"), ("inquisitor", "townhouse"), ("order_cleric", "cottage"),
                                      ("chaos_cleric", "cottage"), ("fighter", "cottage"), ("villager", "hovel"), ("evangelist", "townhouse")])
def test_the_home_of_a_class(cls, kind):
    assert home_kind_of(SimpleNamespace(cls=cls, base_wealth=0.0), CONTENT) == kind


def test_a_rule_naming_a_family_that_does_not_exist_is_refused():
    content = copy.deepcopy(CONTENT)
    content.places["homes"]["by_class"].insert(0, {"caste": "combat", "family": "no_such_family", "kind": "manor"})
    assert any("no_such_family" in line for line in places_problems(content))


def test_the_last_rule_may_not_name_a_family():
    content = copy.deepcopy(CONTENT)
    content.places["homes"]["by_class"][-1] = {"family": "faith", "kind": "hovel"}
    assert any("last by_class rule" in line for line in places_problems(content))
