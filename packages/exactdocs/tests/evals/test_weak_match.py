"""Weak-match thresholds from recorded scores (#747)."""

import pytest

from weak_match import flagged, threshold


def test_the_threshold_flags_at_most_a_tenth_of_the_answerable_questions() -> None:
    answerable = [0.123, 0.5, 0.61, 0.7, 0.8, 0.85, 0.9, 0.91, 0.95, 0.97, 0.99]
    # 11 questions: one may fall under it, so it is the second lowest, floored to 0.5.
    assert threshold(answerable) == pytest.approx(0.5)
    assert flagged(answerable, 0.5) == pytest.approx(1 / 11)


def test_a_threshold_is_floored_to_two_decimals() -> None:
    assert threshold([0.8949, 0.9, 0.95]) == pytest.approx(0.89)
