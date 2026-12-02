import pytest

from app.models import Cardinality
from app.normalize import (
    PredicateRegistry,
    PredicateSpec,
    contexts_overlap,
    is_more_specific,
    normalize_context,
    normalize_entity_name,
    to_snake_case,
    values_equal,
)


@pytest.mark.parametrize(
    "raw", ["prod-server-01", "Prod Server 01", "prod_server_01", "  PROD-server--01 "]
)
def test_entity_names_normalize_to_one_form(raw):
    assert normalize_entity_name(raw) == "prod-server-01"


def test_snake_case():
    assert to_snake_case("Runs Python-Version") == "runs_python_version"


def test_values_compare_case_and_space_insensitively():
    assert values_equal(" Meera ", "meera")
    assert not values_equal("3.1", "3.10")  # versions are strings, never floats


def test_synonyms_map_to_canonical_predicate():
    registry = PredicateRegistry()
    assert registry.canonical("python version") == "runs_python_version"
    assert registry.canonical("Team Lead") == "has_team_lead"
    assert registry.spec("installed_package").cardinality == Cardinality.MULTI


def test_unknown_predicate_defaults_to_single_value():
    spec = PredicateRegistry().spec("Favourite Colour")
    assert spec.name == "favourite_colour"
    assert spec.cardinality == Cardinality.SINGLE


def test_registry_refuses_ambiguous_synonyms():
    with pytest.raises(ValueError):
        PredicateRegistry(
            [
                PredicateSpec("a", Cardinality.SINGLE, "", ("x",)),
                PredicateSpec("b", Cardinality.SINGLE, "", ("x",)),
            ]
        )


def test_context_normalization():
    assert normalize_context({"Env": " PROD ", "team": ""}) == {"env": "prod"}


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        ({"env": "prod"}, {"env": "staging"}, False),
        ({"env": "prod"}, {"env": "prod"}, True),
        ({"env": "prod"}, {}, True),
        ({"env": "prod"}, {"region": "eu"}, True),
    ],
)
def test_contexts_overlap(a, b, expected):
    assert contexts_overlap(a, b) is expected


@pytest.mark.parametrize(
    ("specific", "general", "expected"),
    [
        ("3.12", "3", True),
        ("Python 3.12", "python 3", True),
        ("3.12", "3.1", False),  # 3.12 is not a more precise 3.1
        ("3", "3.12", False),
        ("3.12", "3.12", False),
    ],
)
def test_is_more_specific(specific, general, expected):
    assert is_more_specific(specific, general) is expected
