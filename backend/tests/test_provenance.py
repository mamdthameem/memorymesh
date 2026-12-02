import pytest

from app.provenance import corroborate, decay, penalize


def test_corroboration_formula():
    # 1 - (1 - 0.9) * (1 - 0.8) = 0.98
    assert corroborate(0.9, 0.8) == pytest.approx(0.98)


def test_corroboration_never_lowers_confidence():
    assert corroborate(0.7, 0.0) == pytest.approx(0.7)


def test_conflict_penalty_has_a_floor():
    assert penalize(0.8) == pytest.approx(0.48)
    assert penalize(0.01) == pytest.approx(0.05)


def test_dependency_decay_grows_with_distance():
    assert decay(1.0, 1) == pytest.approx(0.8)
    assert decay(1.0, 2) == pytest.approx(0.64)
