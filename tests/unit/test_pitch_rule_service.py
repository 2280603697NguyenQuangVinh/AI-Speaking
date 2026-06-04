import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.pitch_rule_service import (  # noqa: E402
    RuleResult,
    check_pitch_rules,
    compute_pitch_score,
    detect_drop_position,
    parse_hl_pattern,
)
from app.services.mora_service import Mora  # noqa: E402


# ---------------------------------------------------------------------------
# parse_hl_pattern
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("L-H-H-L", ["L", "H", "H", "L"]),
        ("H-L", ["H", "L"]),
        ("(L)-H-L", ["L", "H", "L"]),
        ("L - H - L", ["L", "H", "L"]),
        ("", []),
        ("L", ["L"]),
    ],
)
def test_parse_hl_pattern(raw: str, expected: list[str]) -> None:
    assert parse_hl_pattern(raw) == expected


# ---------------------------------------------------------------------------
# detect_drop_position
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("labels", "expected_pos"),
    [
        (["L", "H", "H", "L"], 3),
        (["H", "L"], 1),
        (["L", "H", "H", "H"], 0),
        (["L"], 0),
        ([], 0),
    ],
)
def test_detect_drop_position(labels: list[str], expected_pos: int) -> None:
    assert detect_drop_position(labels) == expected_pos


# ---------------------------------------------------------------------------
# check_pitch_rules
# ---------------------------------------------------------------------------

def _dummy_mora(n: int) -> list[Mora]:
    return [Mora(surface="あ", index=i) for i in range(n)]


def test_check_pitch_rules_perfect_heiban() -> None:
    detected = ["L", "H", "H", "H"]
    expected = ["L", "H", "H", "H"]
    results = check_pitch_rules(detected, expected, "heiban", _dummy_mora(4))
    assert all(r.passed for r in results)


def test_check_pitch_rules_atamadaka_first_H_ok() -> None:
    detected = ["H", "L", "L"]
    expected = ["H", "L", "L"]
    results = check_pitch_rules(detected, expected, "atamadaka", _dummy_mora(3))
    rule1 = next(r for r in results if r.rule_id == 1)
    assert rule1.passed


def test_check_pitch_rules_initial_lowering_fail() -> None:
    detected = ["H", "H", "L"]
    expected = ["L", "H", "L"]
    results = check_pitch_rules(detected, expected, "nakadaka", _dummy_mora(3))
    rule1 = next(r for r in results if r.rule_id == 1)
    assert not rule1.passed


def test_check_pitch_rules_mora2_rise_fail() -> None:
    detected = ["L", "L", "H"]
    expected = ["L", "H", "L"]
    results = check_pitch_rules(detected, expected, "odaka", _dummy_mora(3))
    rule2 = next(r for r in results if r.rule_id == 2)
    assert not rule2.passed


def test_check_pitch_rules_one_drop_rule_fail() -> None:
    detected = ["L", "H", "L", "H", "L"]
    expected = ["L", "H", "H", "H", "L"]
    results = check_pitch_rules(detected, expected, "odaka", _dummy_mora(5))
    rule3 = next(r for r in results if r.rule_id == 3)
    assert not rule3.passed


def test_check_pitch_rules_keep_low_after_drop_fail() -> None:
    detected = ["L", "H", "L", "H"]
    expected = ["L", "H", "L", "L"]
    results = check_pitch_rules(detected, expected, "nakadaka", _dummy_mora(4))
    rule4 = next(r for r in results if r.rule_id == 4)
    assert not rule4.passed


def test_check_pitch_rules_drop_position_accuracy_fail() -> None:
    detected = ["L", "H", "H", "H", "L"]
    expected = ["L", "H", "L", "L", "L"]
    results = check_pitch_rules(detected, expected, "nakadaka", _dummy_mora(5))
    rule5 = next(r for r in results if r.rule_id == 5)
    assert not rule5.passed


def test_check_pitch_rules_empty_detected() -> None:
    results = check_pitch_rules([], ["L", "H"], "heiban", _dummy_mora(2))
    assert results == []


def test_check_pitch_rules_returns_five_rules() -> None:
    results = check_pitch_rules(
        ["L", "H", "L"], ["L", "H", "L"], "nakadaka", _dummy_mora(3),
    )
    assert len(results) == 5
    rule_ids = {r.rule_id for r in results}
    assert rule_ids == {1, 2, 3, 4, 5}


# ---------------------------------------------------------------------------
# compute_pitch_score
# ---------------------------------------------------------------------------

def test_compute_pitch_score_all_passed() -> None:
    rules = [
        RuleResult(rule_id=i, rule_name="", passed=True,
                   mora_index=None, expected=None, detected=None,
                   explanation_vi="")
        for i in range(1, 6)
    ]
    assert compute_pitch_score(rules, 80.0) == 80.0


def test_compute_pitch_score_clamped_to_zero() -> None:
    rules = [
        RuleResult(rule_id=i, rule_name="", passed=False,
                   mora_index=0, expected="0", detected="0",
                   explanation_vi="")
        for i in range(1, 6)
    ]
    score = compute_pitch_score(rules, 30.0)
    assert score == 0.0


def test_compute_pitch_score_clamped_to_hundred() -> None:
    rules = [
        RuleResult(rule_id=i, rule_name="", passed=True,
                   mora_index=None, expected=None, detected=None,
                   explanation_vi="")
        for i in range(1, 6)
    ]
    assert compute_pitch_score(rules, 150.0) == 100.0


def test_compute_pitch_score_rule1_penalty() -> None:
    rules = [
        RuleResult(rule_id=1, rule_name="", passed=False,
                   mora_index=0, expected="L", detected="H",
                   explanation_vi=""),
    ]
    assert compute_pitch_score(rules, 80.0) == 65.0


def test_compute_pitch_score_rule5_large_offset_penalty() -> None:
    rules = [
        RuleResult(rule_id=5, rule_name="", passed=False,
                   mora_index=0, expected="1", detected="4",
                   explanation_vi=""),
    ]
    # off = |1 - 4| = 3 > 1 → penalty = 20
    assert compute_pitch_score(rules, 80.0) == 60.0
