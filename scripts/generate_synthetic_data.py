"""
generate_synthetic_data.py — WS6

Sinh 8,124 training samples tổng hợp từ 677 pitch_patterns × 4 personas × 3 takes.
Ghi vào bảng training_data_pool (is_synthetic=True).

Chạy:
  PYTHONPATH=backend python3 scripts/generate_synthetic_data.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

import os
import uuid
from typing import Any

import numpy as np

from app.core.db import get_session
from app.models.db_models import PitchPattern, TrainingDataPool
from app.services.mora_service import katakana_to_hiragana, tokenize_mora

# ---------------------------------------------------------------------------
# Persona profiles (4 speakers per architecture spec)
# ---------------------------------------------------------------------------

PERSONAS: list[dict[str, Any]] = [
    {
        "name": "n5_beginner",
        "base_f0": 220.0,
        "f0_range": 40.0,
        "noise_std": 15.0,
        "error_bias": "heiban",
        "error_rate": 0.60,
    },
    {
        "name": "n4_intermediate",
        "base_f0": 130.0,
        "f0_range": 50.0,
        "noise_std": 8.0,
        "drop_error_range": 1,
        "error_rate": 0.35,
    },
    {
        "name": "native",
        "base_f0": 240.0,
        "f0_range": 80.0,
        "noise_std": 3.0,
        "error_rate": 0.05,
    },
    {
        "name": "n3_advanced",
        "base_f0": 125.0,
        "f0_range": 65.0,
        "noise_std": 5.0,
        "confusion_pair": ("odaka", "heiban"),
        "error_rate": 0.20,
    },
]

TAKES_PER_PERSONA = 3
N_FRAMES = 100
F0_MIN, F0_MAX = 80.0, 400.0


# ---------------------------------------------------------------------------
# H/L pattern parser
# ---------------------------------------------------------------------------

def _parse_hl(hl_str: str | None, mora_count: int) -> list[str]:
    if not hl_str:
        return ["L"] + ["H"] * (mora_count - 1)
    tokens = [t for t in hl_str.split("-") if t in ("H", "L")]
    if len(tokens) == mora_count:
        return tokens
    if len(tokens) < mora_count:
        return tokens + ["L"] * (mora_count - len(tokens))
    return tokens[:mora_count]


# ---------------------------------------------------------------------------
# F0 synthesis
# ---------------------------------------------------------------------------

def _synthesize_f0(
    pattern: PitchPattern,
    hl_list: list[str],
    persona: dict[str, Any],
    rng: np.random.Generator,
) -> np.ndarray:
    mora_count = len(hl_list)
    base_f0 = persona["base_f0"]
    f0_range = persona["f0_range"]
    noise_std = persona["noise_std"]
    error_rate = persona["error_rate"]

    # Build ideal mora-level F0
    mora_f0 = np.array([
        base_f0 + f0_range if h == "H" else base_f0
        for h in hl_list
    ], dtype=float)

    # Apply persona errors
    if rng.random() < error_rate:
        error_bias = persona.get("error_bias")
        confusion_pair = persona.get("confusion_pair")
        drop_err = persona.get("drop_error_range", 0)

        if error_bias == "heiban":
            # flatten: all moras → midpoint
            mora_f0 = np.full(mora_count, base_f0 + f0_range * 0.5)

        elif confusion_pair and pattern.accent_type == confusion_pair[0]:
            # swap accent type (e.g. odaka → heiban)
            mora_f0 = np.full(mora_count, base_f0 + f0_range * 0.5)

        elif drop_err > 0 and pattern.drop_position > 0:
            # shift drop position by ±1 mora
            shift = rng.integers(-drop_err, drop_err + 1)
            new_drop = int(np.clip(pattern.drop_position + shift, 1, mora_count - 1))
            mora_f0 = np.array([
                base_f0 + f0_range if i < new_drop else base_f0
                for i in range(mora_count)
            ], dtype=float)

    # Interpolate from mora_count anchors to N_FRAMES
    x_mora = np.linspace(0, mora_count - 1, mora_count)
    x_frame = np.linspace(0, mora_count - 1, N_FRAMES)
    f0_interp = np.interp(x_frame, x_mora, mora_f0)

    # Add Gaussian noise
    f0_interp += rng.normal(0, noise_std, N_FRAMES)

    return np.clip(f0_interp, F0_MIN, F0_MAX)


# ---------------------------------------------------------------------------
# Feature extraction
# ---------------------------------------------------------------------------

def _extract_tabular(
    f0: np.ndarray,
    mora_count: int,
    drop_position: int,
) -> dict[str, float]:
    f0_slope = float(np.polyfit(np.arange(N_FRAMES), f0, 1)[0])
    peak_frame = int(np.argmax(f0))
    peak_mora_pos = peak_frame / N_FRAMES * mora_count

    return {
        "f0_mean": float(np.mean(f0)),
        "f0_std": float(np.std(f0)),
        "f0_slope": f0_slope,
        "f0_peak_position": peak_mora_pos,
        "mora_count": float(mora_count),
        "drop_position": float(drop_position),
        "f0_range": float(np.max(f0) - np.min(f0)),
        "initial_direction": float(f0[1] - f0[0]) if N_FRAMES > 1 else 0.0,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    rng = np.random.default_rng(seed=42)

    with get_session() as db:
        patterns: list[PitchPattern] = db.query(PitchPattern).all()
        print(f"Loaded {len(patterns)} pitch patterns")

        existing = db.query(TrainingDataPool).filter(
            TrainingDataPool.is_synthetic == True  # noqa: E712
        ).count()
        if existing > 0:
            print(f"Already have {existing} synthetic rows — skipping generation.")
            return

        rows: list[TrainingDataPool] = []
        for pattern in patterns:
            mora_count = pattern.mora_count or len(
                tokenize_mora(katakana_to_hiragana(pattern.reading_kana))
            )
            if mora_count < 1:
                continue

            hl_list = _parse_hl(pattern.hl_pattern, mora_count)

            for persona in PERSONAS:
                for _take in range(TAKES_PER_PERSONA):
                    f0 = _synthesize_f0(pattern, hl_list, persona, rng)
                    tabular = _extract_tabular(f0, mora_count, pattern.drop_position)

                    rows.append(
                        TrainingDataPool(
                            id=uuid.uuid4(),
                            audio_id=None,
                            f0_features_json=tabular,
                            f0_sequence_json=f0.tolist(),
                            pseudo_label=pattern.accent_type,
                            user_confirmed_label=None,
                            quality_score=1.0 - persona["noise_std"] / 20.0,
                            is_synthetic=True,
                            is_used_in_training=False,
                        )
                    )

        db.bulk_save_objects(rows)
        db.commit()
        print(f"Inserted {len(rows)} synthetic samples into training_data_pool.")


if __name__ == "__main__":
    main()
