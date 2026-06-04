"""
hybrid_scoring_service.py — Workstream 3A

Overall score formula:
  overall = (pitch_norm × 0.40) + (dolphin_norm × 0.30)
           + (fluency_norm × 0.20) + (asr_norm × 0.10)

Penalty: if pitch_norm < 40.0 → overall × 0.85
Clamp overall to [0.0, 100.0]
"""
from __future__ import annotations

import math
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Calibration constants — raw → normalized [0, 100]
# ---------------------------------------------------------------------------
CALIBRATION: dict[str, tuple[float, float]] = {
    "pitch_rule":     (0.0,   100.0),
    "dolphin_soe":    (0.5,   5.0),
    "fluency":        (0.0,   100.0),
    "asr_confidence": (0.0,   1.0),
}

# Component weights (must sum to 1.0)
WEIGHTS = {
    "pitch":   0.40,
    "dolphin": 0.30,
    "fluency": 0.20,
    "asr":     0.10,
}

# Pitch penalty threshold and multiplier
PITCH_PENALTY_THRESHOLD = 40.0
PITCH_PENALTY_MULTIPLIER = 0.85


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def normalize(value: float, raw_min: float, raw_max: float) -> float:
    """
    Min-max normalize `value` from [raw_min, raw_max] to [0, 100].
    Input is clamped to [raw_min, raw_max] before normalizing.
    """
    if raw_max <= raw_min:
        return 0.0
    clamped = max(raw_min, min(raw_max, float(value)))
    return (clamped - raw_min) / (raw_max - raw_min) * 100.0


def asr_logprob_to_confidence(avg_logprob: float) -> float:
    """
    Convert Whisper avg_logprob to a confidence in [0.0, 1.0].

    Sigmoid shift formula:  1 / (1 + exp(-3 * (logprob + 1)))

    Approximate outputs:
        0.0  → ~0.88
       -1.0  → ~0.50
       -2.0  → ~0.18

    Input is clamped to [-3.0, 0.0] before conversion.
    """
    clamped = max(-3.0, min(0.0, float(avg_logprob)))
    return 1.0 / (1.0 + math.exp(-3.0 * (clamped + 1.0)))


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------

@dataclass
class ScoringInput:
    """
    Raw inputs collected from DB records for one audio submission.

    Fields
    ------
    pitch_rule_score  : from pitch_analysis_records.pitch_score
                        If None (skipped) → caller sets 0.0 and pitch_was_skipped=True
    dolphin_soe_raw   : placeholder 3.0 (midpoint of 0.5–5.0 scale)
                        # TODO: replace with real DolphinSOE model call
    fluency_score     : proxy = feature_vector.get("speech_rate", 50.0)
                        # TODO: replace with composite fluency score
    asr_avg_logprob   : feature_vector.get("avg_logprob", -0.5)
    """
    pitch_rule_score: float
    dolphin_soe_raw: float
    fluency_score: float
    asr_avg_logprob: float


@dataclass
class ScoringBreakdownResult:
    """Full scoring breakdown with per-component details and final score."""
    # Normalized scores [0, 100]
    pitch_norm: float
    dolphin_norm: float
    fluency_norm: float
    asr_norm: float
    # Weighted contributions
    pitch_contrib: float
    dolphin_contrib: float
    fluency_contrib: float
    asr_contrib: float
    # Aggregation
    raw_weighted: float       # sum of contributions before penalty
    penalty_applied: bool
    overall_score: float      # clamped [0, 100]
    pitch_was_skipped: bool   # True when pitch_score was None from analysis


# ---------------------------------------------------------------------------
# Core scoring function
# ---------------------------------------------------------------------------

def compute_score(inp: ScoringInput, pitch_was_skipped: bool = False) -> ScoringBreakdownResult:
    """
    Compute the hybrid overall score from a ScoringInput.

    Parameters
    ----------
    inp               : ScoringInput with raw component values.
    pitch_was_skipped : Pass True when pitch_analysis_records.pitch_score was None.
    """
    # 1. Normalize each component to [0, 100]
    pitch_norm = normalize(
        inp.pitch_rule_score,
        *CALIBRATION["pitch_rule"],
    )

    dolphin_norm = normalize(
        inp.dolphin_soe_raw,
        *CALIBRATION["dolphin_soe"],
    )

    fluency_norm = normalize(
        inp.fluency_score,
        *CALIBRATION["fluency"],
    )

    # Convert logprob → confidence first, then normalize confidence [0,1] → [0,100]
    asr_confidence = asr_logprob_to_confidence(inp.asr_avg_logprob)
    asr_norm = normalize(
        asr_confidence,
        *CALIBRATION["asr_confidence"],
    )

    # 2. Weighted contributions
    pitch_contrib   = pitch_norm   * WEIGHTS["pitch"]
    dolphin_contrib = dolphin_norm * WEIGHTS["dolphin"]
    fluency_contrib = fluency_norm * WEIGHTS["fluency"]
    asr_contrib     = asr_norm     * WEIGHTS["asr"]

    raw_weighted = pitch_contrib + dolphin_contrib + fluency_contrib + asr_contrib

    # 3. Pitch penalty
    penalty_applied = pitch_norm < PITCH_PENALTY_THRESHOLD
    overall = raw_weighted * PITCH_PENALTY_MULTIPLIER if penalty_applied else raw_weighted

    # 4. Clamp to [0, 100]
    overall = max(0.0, min(100.0, overall))

    return ScoringBreakdownResult(
        pitch_norm=pitch_norm,
        dolphin_norm=dolphin_norm,
        fluency_norm=fluency_norm,
        asr_norm=asr_norm,
        pitch_contrib=pitch_contrib,
        dolphin_contrib=dolphin_contrib,
        fluency_contrib=fluency_contrib,
        asr_contrib=asr_contrib,
        raw_weighted=raw_weighted,
        penalty_applied=penalty_applied,
        overall_score=overall,
        pitch_was_skipped=pitch_was_skipped,
    )
