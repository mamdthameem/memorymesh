"""Confidence arithmetic (CLAUDE.md Section 5.3, "Confidence update").

Confidence is how much we believe a fact. It starts at the trust of the source that told us,
and moves when other sources agree (corroboration) or disagree (conflict).
"""

from app.config import THRESHOLDS, Thresholds


def corroborate(confidence: float, new_source_trust: float) -> float:
    """Another independent source says the same thing.

    c_new = 1 - (1 - c_old) * (1 - trust_new)
    Read it as: the fact is wrong only if *every* source is wrong. Two sources at 0.9 and 0.8
    give 1 - 0.1 * 0.2 = 0.98. Confidence never exceeds 1 and only grows.
    """
    return 1 - (1 - confidence) * (1 - new_source_trust)


def penalize(confidence: float, th: Thresholds = THRESHOLDS) -> float:
    """A credible source contradicts this fact: lower confidence, but never to zero."""
    return max(th.min_confidence, confidence * th.conflict_penalty)


def decay(confidence: float, hops: int, th: Thresholds = THRESHOLDS) -> float:
    """Something this fact depends on changed, `hops` steps away. Closer = bigger drop."""
    return max(th.min_confidence, confidence * th.dependency_decay**hops)
