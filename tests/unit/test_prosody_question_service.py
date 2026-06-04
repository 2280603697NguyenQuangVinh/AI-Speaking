import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.services.prosody_question_service import QuestionContourEvaluator  # noqa: E402

evaluator = QuestionContourEvaluator()


# ---------------------------------------------------------------------------
# _compute_rise_presence
# ---------------------------------------------------------------------------

def test_rise_presence_strong_rise() -> None:
    # Last 30 frames have strong upward slope
    contour = [0.0] * 70 + list(np.linspace(0.0, 1.0, 30))
    result = evaluator._compute_rise_presence(contour)
    assert result == 1.0


def test_rise_presence_flat() -> None:
    contour = [0.5] * 100
    result = evaluator._compute_rise_presence(contour)
    assert result == 0.0


def test_rise_presence_slight_rise() -> None:
    contour = [0.0] * 70 + list(np.linspace(0.0, 0.05, 30))
    result = evaluator._compute_rise_presence(contour)
    assert result == 0.6


# ---------------------------------------------------------------------------
# _compute_rise_timing
# ---------------------------------------------------------------------------

def test_rise_timing_ideal_position() -> None:
    # Rise starts at frame 75 (0.75 proportion) → deviation ~0 → 1.0
    contour = [0.0] * 75 + list(np.linspace(0.0, 1.0, 25))
    result = evaluator._compute_rise_timing(contour)
    assert result >= 0.6


def test_rise_timing_no_rise() -> None:
    contour = [0.5] * 100
    result = evaluator._compute_rise_timing(contour)
    assert result == 0.0


def test_rise_timing_early_rise() -> None:
    # Rise starts very early (frame 10)
    contour = list(np.linspace(0.0, 2.0, 100))
    result = evaluator._compute_rise_timing(contour)
    assert result <= 0.6


# ---------------------------------------------------------------------------
# _compute_smoothness
# ---------------------------------------------------------------------------

def test_smoothness_perfectly_smooth() -> None:
    contour = list(np.linspace(0.0, 1.0, 100))
    result = evaluator._compute_smoothness(contour)
    assert result > 0.9


def test_smoothness_jagged() -> None:
    rng = np.random.default_rng(42)
    contour = list(rng.standard_normal(100) * 5.0)
    result = evaluator._compute_smoothness(contour)
    assert result < 0.3


# ---------------------------------------------------------------------------
# _compute_over_exaggeration
# ---------------------------------------------------------------------------

def test_over_exaggeration_normal_range() -> None:
    f0_raw = list(np.linspace(100.0, 150.0, 50))
    result = evaluator._compute_over_exaggeration(f0_raw)
    assert result == 0.0


def test_over_exaggeration_extreme_range() -> None:
    f0_raw = list(np.linspace(80.0, 350.0, 100))
    result = evaluator._compute_over_exaggeration(f0_raw)
    assert result == 1.0


def test_over_exaggeration_moderate_range() -> None:
    f0_raw = list(np.linspace(100.0, 250.0, 100))
    result = evaluator._compute_over_exaggeration(f0_raw)
    assert result == 0.5


def test_over_exaggeration_empty() -> None:
    assert evaluator._compute_over_exaggeration([]) == 0.0


def test_over_exaggeration_with_nan() -> None:
    f0_raw = [float("nan"), 100.0, 150.0, float("nan"), 120.0]
    result = evaluator._compute_over_exaggeration(f0_raw)
    assert result == 0.0


# ---------------------------------------------------------------------------
# evaluate() — full pipeline
# ---------------------------------------------------------------------------

def test_evaluate_good_question() -> None:
    # Simulate a good question contour: flat then rise in last 25%
    contour = [0.0] * 75 + list(np.linspace(0.0, 1.5, 25))
    f0_raw = list(np.linspace(130.0, 200.0, 100))
    result = evaluator.evaluate(contour, f0_raw, dtw_sim=0.8)
    assert "score" in result
    assert 0.0 <= result["score"] <= 1.0
    assert result["rise_presence"] > 0


def test_evaluate_flat_bad_question() -> None:
    contour = [0.5] * 100
    f0_raw = [150.0] * 100
    result = evaluator.evaluate(contour, f0_raw, dtw_sim=0.3)
    assert result["score"] < 0.5
    assert result["rise_presence"] == 0.0


# ---------------------------------------------------------------------------
# get_feedback_vi()
# ---------------------------------------------------------------------------

def test_feedback_high_score() -> None:
    result = {"score": 0.85, "rise_presence": 1.0,
              "rise_timing_match": 1.0, "contour_smoothness": 0.8,
              "over_exaggeration": 0.0, "dtw_sim": 0.9}
    feedback = evaluator.get_feedback_vi(result)
    assert "tự nhiên" in feedback


def test_feedback_low_rise() -> None:
    result = {"score": 0.3, "rise_presence": 0.2,
              "rise_timing_match": 0.5, "contour_smoothness": 0.8,
              "over_exaggeration": 0.0, "dtw_sim": 0.5}
    feedback = evaluator.get_feedback_vi(result)
    assert "lên giọng" in feedback.lower()


def test_feedback_bad_timing() -> None:
    result = {"score": 0.4, "rise_presence": 0.8,
              "rise_timing_match": 0.2, "contour_smoothness": 0.8,
              "over_exaggeration": 0.0, "dtw_sim": 0.5}
    feedback = evaluator.get_feedback_vi(result)
    assert "thời điểm" in feedback


def test_feedback_over_exaggerated() -> None:
    result = {"score": 0.4, "rise_presence": 0.8,
              "rise_timing_match": 0.8, "contour_smoothness": 0.8,
              "over_exaggeration": 0.8, "dtw_sim": 0.5}
    feedback = evaluator.get_feedback_vi(result)
    assert "quá mạnh" in feedback


def test_feedback_low_smoothness() -> None:
    result = {"score": 0.4, "rise_presence": 0.8,
              "rise_timing_match": 0.8, "contour_smoothness": 0.2,
              "over_exaggeration": 0.0, "dtw_sim": 0.5}
    feedback = evaluator.get_feedback_vi(result)
    assert "gấp" in feedback
