"""The LLM judge: asked ONLY when no deterministic rule in resolution.py could decide.

It sees the two facts, the property's description and cardinality, dates, trust and confidence,
and must answer {"action", "reason", "confidence"}. resolution.ask_judge() validates the answer
and falls back to CONFLICT on any problem, so a bad or slow LLM can never corrupt memory.
"""

from __future__ import annotations

import json
from typing import Any

from app.llm import LLMClient
from app.models import Fact
from app.normalize import PredicateSpec

SYSTEM_PROMPT = """\
You are the tie-breaker of a memory system. Two facts about the SAME subject and property
disagree, and the deterministic rules could not decide. Choose exactly one action:
- SUPERSEDE: the new fact replaces the existing one (the value changed; new is more recent)
- HISTORICAL: the new fact is older information about the past (existing stays current)
- COEXIST: both can be true at once (different scope, or the property can hold several values)
- REFINE: the new value is a more precise form of the existing value
- DUPLICATE: they say the same thing in different words
- REJECT: the new fact is very likely wrong compared with the existing one
- CONFLICT: genuinely contradictory and you cannot tell which is right
If you are unsure, answer CONFLICT: a human will decide. Do not invent information.
Return ONLY JSON: {"action": "<one of the above>", "reason": "<one short sentence>",
"confidence": <number between 0 and 1>}"""


def _describe(fact: Fact, trust_or_confidence: float, label: str) -> dict[str, Any]:
    return {
        "value": fact.object,
        "context": fact.context,
        "valid_from": fact.valid_from.date().isoformat() if fact.valid_from else None,
        label: round(trust_or_confidence, 2),
    }


class LLMJudge:
    def __init__(self, llm: LLMClient) -> None:
        self.llm = llm

    def __call__(
        self, new: Fact, new_trust: float, candidate: Fact, spec: PredicateSpec
    ) -> dict[str, Any]:
        case = {
            "property": spec.name,
            "property_description": spec.description,
            "property_holds_one_value_at_a_time": spec.cardinality == "single",
            "existing_fact": _describe(candidate, candidate.confidence, "confidence"),
            "new_fact": _describe(new, new_trust, "source_trust"),
        }
        return self.llm.complete_json(SYSTEM_PROMPT, json.dumps(case, indent=1), max_tokens=512)
