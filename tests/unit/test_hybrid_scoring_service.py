import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.hybrid_scoring_service import (  # noqa: E402
    PITCH_PENALTY_MULTIPLIER,
    PITCH_PENALTY_THRESHOLD,
    ScoringBreakdownResult,
    ScoringInput,
    asr_logprob_to_confidence,
    compute_score,
    normalize,
)


# ---------------------------------------------------------------------------
# normalize()
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    ("value", "raw_min", "raw_max", "expected"),
    [
        (50.0, 0.0, 100.0, 50.0),
        (0.0, 0.0, 100.0, 0.0),
        (100.0, 0.0, 100.0, 100.0),
        (-10.0, 0.0, 100.0, 0.0),       # clamped low
        (200.0, 0.0, 100.0, 100.0),      # clamped high
        (0.5, 0.0, 1.0, 50.0),
        (3.0, 0.5, 5.0, pytest.approx(55.555, abs=0.01)),
    ],
)
def test_normalize(value, raw_min, raw_max, expected) -> None:
    assert normalize(value, raw_min, raw_max) == expected


def test_normalize_equal_bounds() -> None:
    assert normalize(5.0, 5.0, 5.0) == 0.0


def test_normalize_inverted_bounds() -> None:
    assert normalize(5.0, 10.0, 5.0) == 0.0


# ---------------------------------------------------------------------------
# asr_logprob_to_confidence()
# ---------------------------------------------------------------------------

def test_asr_logprob_zero() -> None:
    conf = asr_logprob_to_confidence(0.0)
    assert 0.85 < conf < 1.0


def test_asr_logprob_minus_one() -> None:
    conf = asr_logprob_to_confidence(-1.0)
    assert conf == pytest.approx(0.5, abs=0.01)


def test_asr_logprob_minus_two() -> None:
    conf = asr_logprob_to_confidence(-2.0)
    assert 0.0 < conf < 0.3


def test_asr_logprob_clamped_below() -> None:
    conf = asr_logprob_to_confidence(-10.0)
    assert conf == asr_logprob_to_confidence(-3.0)


def test_asr_logprob_clamped_above() -> None:
    conf = asr_logprob_to_confidence(5.0)
    assert conf == asr_logprob_to_confidence(0.0)


# ---------------------------------------------------------------------------
# compute_score()
# ---------------------------------------------------------------------------

def test_compute_score_returns_breakdown() -> None:
    inp = ScoringInput(
        pitch_rule_score=80.0,
        dolphin_soe_raw=3.0,
        fluency_score=70.0,
        asr_avg_logprob=-0.5,
    )
    result = compute_score(inp)
    assert isinstance(result, ScoringBreakdownResult)
    assert 0.0 <= result.overall_score <= 100.0
    assert not result.pitch_was_skipped


def test_compute_score_high_input_scores_high() -> None:
    inp = ScoringInput(
        pitch_rule_score=100.0,
        dolphin_soe_raw=5.0,
        fluency_score=100.0,
        asr_avg_logprob=0.0,
    )
    result = compute_score(inp)
    assert result.overall_score > 80.0
    assert not result.penalty_applied


def test_compute_score_low_pitch_triggers_penalty() -> None:
    inp = ScoringInput(
        pitch_rule_score=10.0,
        dolphin_soe_raw=3.0,
        fluency_score=50.0,
        asr_avg_logprob=-0.5,
    )
    result = compute_score(inp)
    assert result.penalty_applied
    assert result.overall_score == pytest.approx(
        result.raw_weighted * PITCH_PENALTY_MULTIPLIER, abs=0.01,
    )


def test_compute_score_no_penalty_at_threshold() -> None:
    inp = ScoringInput(
        pitch_rule_score=40.0,
        dolphin_soe_raw=3.0,
        fluency_score=50.0,
        asr_avg_logprob=-0.5,
    )
    result = compute_score(inp)
    assert not result.penalty_applied


def test_compute_score_pitch_was_skipped_flag() -> None:
    inp = ScoringInput(
        pitch_rule_score=0.0,
        dolphin_soe_raw=3.0,
        fluency_score=50.0,
        asr_avg_logprob=-0.5,
    )
    result = compute_score(inp, pitch_was_skipped=True)
    assert result.pitch_was_skipped


def test_compute_score_zero_inputs() -> None:
    inp = ScoringInput(
        pitch_rule_score=0.0,
        dolphin_soe_raw=0.5,
        fluency_score=0.0,
        asr_avg_logprob=-3.0,
    )
    result = compute_score(inp)
    assert result.overall_score >= 0.0


def test_compute_score_weights_sum() -> None:
    inp = ScoringInput(
        pitch_rule_score=100.0,
        dolphin_soe_raw=5.0,
        fluency_score=100.0,
        asr_avg_logprob=0.0,
    )
    result = compute_score(inp)
    total_contrib = (
        result.pitch_contrib
        + result.dolphin_contrib
        + result.fluency_contrib
        + result.asr_contrib
    )
    assert total_contrib == pytest.approx(result.raw_weighted, abs=0.01)
