import pytest

from src.models import Priority, PriorityThresholds
from src.scoring import (REASON_INJECTION, REASON_LOW_CONFIDENCE, REASON_TRUNCATED, review_reasons,
                         urgency_to_priority)


@pytest.mark.parametrize("score,expected", [
    (100, Priority.CRITICAL), (85, Priority.CRITICAL), (84, Priority.HIGH), (60, Priority.HIGH),
    (59, Priority.MEDIUM), (30, Priority.MEDIUM), (29, Priority.LOW), (0, Priority.LOW),
])
def test_default_thresholds_cover_all_four_levels(score, expected):
    assert urgency_to_priority(score) == expected


def test_custom_thresholds_are_respected():
    t = PriorityThresholds(critical_min=95, high_min=70, medium_min=40)
    assert urgency_to_priority(90, t) == Priority.HIGH
    assert urgency_to_priority(39, t) == Priority.LOW


def test_scores_are_monotonic():
    order = [Priority.LOW, Priority.MEDIUM, Priority.HIGH, Priority.CRITICAL]
    ranks = [order.index(urgency_to_priority(s)) for s in range(101)]
    assert ranks == sorted(ranks)


def test_review_reasons():
    assert review_reasons(0.9, 0.7, False, False) == []
    assert review_reasons(0.7, 0.7, False, False) == []                       # equal to threshold is fine
    assert review_reasons(0.69, 0.7, False, False) == [REASON_LOW_CONFIDENCE]
    assert review_reasons(0.9, 0.7, True, True) == [REASON_INJECTION, REASON_TRUNCATED]
    assert review_reasons(0.1, 0.7, True, True) == [REASON_LOW_CONFIDENCE, REASON_INJECTION, REASON_TRUNCATED]
