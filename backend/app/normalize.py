"""Normalization (pipeline step 2): canonical entity names, predicates, values and contexts.

Without this step, "Prod Server 01" and "prod-server-01" would be two different servers, and
"python_version" and "runs_python_version" two different properties, so the contradiction
engine would never see that they talk about the same thing.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.config import THRESHOLDS
from app.models import Cardinality

# Characters that may separate a general value from a more specific one: "3" -> "3.12"
_REFINE_SEPARATORS = frozenset(".-/ :,")


def to_snake_case(text: str) -> str:
    """'Runs Python Version' / 'runs-python-version' -> 'runs_python_version'"""
    return re.sub(r"[^a-z0-9]+", "_", text.strip().lower()).strip("_")


def normalize_entity_name(name: str) -> str:
    """'Prod Server 01' / 'prod_server_01' / ' PROD-server-01 ' -> 'prod-server-01'"""
    name = re.sub(r"[\s_]+", "-", name.strip().lower())
    return re.sub(r"-{2,}", "-", name).strip("-")


def normalize_value(value: str) -> str:
    """Case- and whitespace-insensitive form of a value, used for comparisons only."""
    return " ".join(value.casefold().split())


def values_equal(a: str, b: str) -> bool:
    return normalize_value(a) == normalize_value(b)


def normalize_context(context: dict[str, str]) -> dict[str, str]:
    """Snake-case the keys, normalize the values, drop empty entries."""
    return {
        to_snake_case(key): normalize_value(str(value))
        for key, value in context.items()
        if str(value).strip()
    }


def contexts_overlap(a: dict[str, str], b: dict[str, str]) -> bool:
    """Two contexts overlap unless they disagree on a key that both of them specify.

    {"env": "prod"} vs {"env": "staging"} -> False (different worlds, both facts can be true)
    {"env": "prod"} vs {}                 -> True  (an unscoped fact also applies to prod)
    """
    return all(a[key] == b[key] for key in a.keys() & b.keys())


def is_more_specific(specific: str, general: str) -> bool:
    """True if `specific` extends `general` at a boundary.

    "3" -> "3.12" and "python 3" -> "python 3.12" are refinements.
    "3.1" -> "3.12" is NOT: 3.1 and 3.12 are different versions, not a more precise 3.1.
    """
    s, g = normalize_value(specific), normalize_value(general)
    if not g or len(s) <= len(g) or not s.startswith(g):
        return False
    return s[len(g)] in _REFINE_SEPARATORS


# --------------------------------------------------------------------------- predicate registry


@dataclass(frozen=True)
class PredicateSpec:
    name: str
    cardinality: Cardinality
    description: str
    synonyms: tuple[str, ...] = ()


DEFAULT_PREDICATES: tuple[PredicateSpec, ...] = (
    PredicateSpec(
        "runs_python_version",
        Cardinality.SINGLE,
        "Python version a host or service runs",
        ("python_version", "runs_python", "uses_python", "uses_python_version"),
    ),
    PredicateSpec(
        "runs_os", Cardinality.SINGLE, "Operating system of a host", ("os", "operating_system")
    ),
    PredicateSpec(
        "has_version",
        Cardinality.SINGLE,
        "Deployed or released version of a software component",
        ("version", "current_version", "is_version"),
    ),
    PredicateSpec(
        "has_team_lead",
        Cardinality.SINGLE,
        "Person who leads a team",
        ("team_lead", "lead", "led_by", "is_led_by", "team_lead_is"),
    ),
    PredicateSpec("has_owner", Cardinality.SINGLE, "Owner of something", ("owner", "owned_by")),
    PredicateSpec(
        "located_in",
        Cardinality.SINGLE,
        "Physical or cloud location / region",
        ("location", "region", "hosted_in", "deployed_in"),
    ),
    PredicateSpec("has_status", Cardinality.SINGLE, "Operational status", ("status", "state")),
    PredicateSpec(
        "works_on",
        Cardinality.MULTI,
        "Software that is compatible with / runs on a host",
        ("compatible_with", "runs_on", "supported_on"),
    ),
    PredicateSpec(
        "has_installed_package",
        Cardinality.MULTI,
        "Package installed on a host",
        ("installed_package", "has_package"),
    ),
    PredicateSpec("has_member", Cardinality.MULTI, "Member of a team", ("member", "team_member")),
)


class PredicateRegistry:
    """Maps raw predicates to canonical ones and knows each one's cardinality."""

    def __init__(
        self,
        specs: Iterable[PredicateSpec] = DEFAULT_PREDICATES,
        default_cardinality: Cardinality | None = None,
    ) -> None:
        self._specs: dict[str, PredicateSpec] = {}
        self._lookup: dict[str, str] = {}
        self._default_cardinality = default_cardinality or Cardinality(
            THRESHOLDS.default_cardinality
        )
        for spec in specs:
            self._specs[spec.name] = spec
            for word in (spec.name, *spec.synonyms):
                key = to_snake_case(word)
                if self._lookup.get(key, spec.name) != spec.name:
                    raise ValueError(f"'{word}' is a synonym of two predicates")
                self._lookup[key] = spec.name

    def canonical(self, raw: str) -> str:
        key = to_snake_case(raw)
        return self._lookup.get(key, key)

    def spec(self, predicate: str) -> PredicateSpec:
        name = self.canonical(predicate)
        if name in self._specs:
            return self._specs[name]
        return PredicateSpec(name, self._default_cardinality, "unregistered predicate")

    def all(self) -> list[PredicateSpec]:
        return list(self._specs.values())
