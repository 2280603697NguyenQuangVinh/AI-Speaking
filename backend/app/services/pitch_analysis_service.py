from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import median
from typing import Optional

import librosa
import numpy as np
from sqlalchemy.orm import Session

from app.logging.logger import get_logger
from app.models.db_models import PitchPattern
from app.services.mora_service import align_mora_timing, katakana_to_hiragana, tokenize_mora
from app.services.pitch_rule_service import (
    RuleResult,
    check_pitch_rules,
    compute_pitch_score,
    parse_hl_pattern,
)

logger = get_logger(__name__)


@dataclass
class PitchAnalysisResult:
    word: str
    reading: str
    detected_accent_type: str
    expected_accent_type: str
    detected_hl_pattern: list[str]
    expected_hl_pattern: list[str]
    match_percent: float
    pitch_score: float | None
    mora_errors: list[dict]
    rule_results: list[RuleResult]
    skip_reason: str | None
    contour_data: list[dict]
    mora_segments: list[dict]


def _classify_accent_type(drop: int, mora_count: int) -> str:
    if drop == 0:
        return "heiban"
    if drop == 1:
        return "atamadaka"
    if drop == mora_count:
        return "odaka"
    return "nakadaka"


def _detect_drop(hl: list[str]) -> int:
    for i in range(1, len(hl)):
        if hl[i - 1] == "H" and hl[i] == "L":
            return i
    return 0


def _median_smooth(values: np.ndarray, window: int = 3) -> np.ndarray:
    if len(values) == 0:
        return values
    out = values.copy()
    half = window // 2
    for i in range(len(values)):
        left = max(0, i - half)
        right = min(len(values), i + half + 1)
        chunk = values[left:right]
        chunk = chunk[~np.isnan(chunk)]
        if chunk.size > 0:
            out[i] = float(median(chunk.tolist()))
    return out


def analyze_pitch(
    audio_path: str,
    transcript: str,
    word_start_ms: float,
    word_end_ms: float,
    asr_char_timestamps: list[dict] | None,
    db_session: Session,
) -> PitchAnalysisResult:
    duration_ms = word_end_ms - word_start_ms
    if duration_ms < 200:
        return PitchAnalysisResult(
            word=transcript,
            reading="",
            detected_accent_type="unknown",
            expected_accent_type="unknown",
            detected_hl_pattern=[],
            expected_hl_pattern=[],
            match_percent=0.0,
            pitch_score=None,
            mora_errors=[],
            rule_results=[],
            skip_reason="audio_too_short",
            contour_data=[],
            mora_segments=[],
        )

    normalized_word = katakana_to_hiragana(transcript.strip())
    pattern = (
        db_session.query(PitchPattern)
        .filter(
            (PitchPattern.surface_form == transcript.strip())
            | (PitchPattern.reading_kana == normalized_word)
        )
        .first()
    )
    if pattern is None:
        return PitchAnalysisResult(
            word=transcript,
            reading="",
            detected_accent_type="unknown",
            expected_accent_type="unknown",
            detected_hl_pattern=[],
            expected_hl_pattern=[],
            match_percent=0.0,
            pitch_score=None,
            mora_errors=[],
            rule_results=[],
            skip_reason="word_not_in_lexicon",
            contour_data=[],
            mora_segments=[],
        )

    moras = tokenize_mora(pattern.reading_kana)
    moras = align_mora_timing(moras, word_start_ms, word_end_ms, asr_char_timestamps)

    y, sample_rate = librosa.load(
        audio_path,
        sr=None,
        mono=True,
        offset=max(0.0, word_start_ms / 1000.0),
        duration=max(0.0, duration_ms / 1000.0),
    )
    f0, voiced_flag, _ = librosa.pyin(
        y,
        fmin=librosa.note_to_hz("C2"),
        fmax=librosa.note_to_hz("C7"),
        sr=sample_rate,
    )
    voiced_flag = np.where(np.isnan(voiced_flag), False, voiced_flag).astype(bool)
    if voiced_flag.mean() < 0.3:
        return PitchAnalysisResult(
            word=transcript,
            reading=pattern.reading_kana,
            detected_accent_type="unknown",
            expected_accent_type=pattern.accent_type,
            detected_hl_pattern=[],
            expected_hl_pattern=parse_hl_pattern(pattern.hl_pattern or ""),
            match_percent=0.0,
            pitch_score=None,
            mora_errors=[],
            rule_results=[],
            skip_reason="too_noisy",
            contour_data=[],
            mora_segments=[],
        )

    f0_smooth = _median_smooth(f0, window=3)
    voiced_f0 = f0_smooth[voiced_flag]
    mean_f0 = float(np.mean(voiced_f0))
    std_f0 = float(np.std(voiced_f0))
    f0_norm = (f0_smooth - mean_f0) / (std_f0 + 1e-8)
    labels = np.where(f0_norm > 0, "H", "L")
    times_ms = librosa.times_like(f0_smooth, sr=sample_rate) * 1000.0

    detected_hl: list[str] = []
    uncertain_indices: set[int] = set()
    contour_data: list[dict] = []
    for i, hz in enumerate(f0_smooth):
        contour_data.append(
            {
                "time_ms": float(times_ms[i] + word_start_ms),
                "f0_hz": None if np.isnan(hz) else float(hz),
                "hl_label": str(labels[i]),
            }
        )

    mora_segments: list[dict] = []
    expected_hl = parse_hl_pattern(pattern.hl_pattern or "")
    expected_hl_for_mora = expected_hl + ["L"] * max(0, len(moras) - len(expected_hl))

    for idx, mora in enumerate(moras):
        start = float(mora.start_ms or word_start_ms)
        end = float(mora.end_ms or word_end_ms)
        mask = (times_ms + word_start_ms >= start) & (times_ms + word_start_ms < end)
        if not np.any(mask):
            detected_hl.append("L")
            uncertain_indices.add(idx)
            hl = "L"
        else:
            voiced_in_mora = voiced_flag[mask]
            if np.any(voiced_in_mora):
                mora_labels = labels[mask]
                h_ratio = float(np.mean(mora_labels == "H"))
                hl = "H" if h_ratio > 0.5 else "L"
                detected_hl.append(hl)
            else:
                hl = "L"
                detected_hl.append(hl)
                uncertain_indices.add(idx)

        expected = expected_hl_for_mora[idx] if idx < len(expected_hl_for_mora) else "L"
        mora_segments.append(
            {
                "mora": mora.surface,
                "start_ms": start,
                "end_ms": end,
                "hl": hl,
                "is_error": expected != hl,
                "is_uncertain": idx in uncertain_indices,
            }
        )

    filtered_detected = [hl for i, hl in enumerate(detected_hl) if i not in uncertain_indices]
    filtered_expected = [hl for i, hl in enumerate(expected_hl_for_mora[: len(detected_hl)]) if i not in uncertain_indices]
    compared = min(len(filtered_detected), len(filtered_expected))
    if compared == 0:
        match_percent = 0.0
    else:
        matches = sum(1 for i in range(compared) if filtered_detected[i] == filtered_expected[i])
        match_percent = matches / compared * 100.0

    detected_drop = _detect_drop(filtered_detected) if filtered_detected else 0
    detected_type = _classify_accent_type(detected_drop, max(1, len(filtered_detected)))
    rules = check_pitch_rules(filtered_detected, filtered_expected, pattern.accent_type, moras)
    score = compute_pitch_score(rules, match_percent)

    # ML hybrid fusion (WS6): override rule result when rule is uncertain but ML is confident
    try:
        from app.services.ml_accent_service import MLAccentService
        _ml = MLAccentService.get()
        _tab = _ml.build_tabular_features(f0_smooth, len(moras), pattern.drop_position)
        _ml_accent, _ml_conf = _ml.predict(_tab, f0_smooth)
        if (match_percent / 100.0) < 0.8 and _ml_conf > 0.7:
            detected_type = _ml_accent
    except Exception as exc:
        logger.warning(
            "ML_ACCENT_OVERRIDE_FAILED",
            extra={
                "extra": {
                    "event": "ML_ACCENT_OVERRIDE_FAILED",
                    "error": str(exc),
                    "word": transcript,
                }
            },
        )
        # Rule engine result giữ nguyên khi ML fail

    mora_errors = []
    for i in range(min(len(detected_hl), len(expected_hl_for_mora))):
        if i in uncertain_indices:
            continue
        if detected_hl[i] != expected_hl_for_mora[i]:
            mora_errors.append(
                {
                    "mora_index": i,
                    "mora": moras[i].surface,
                    "expected": expected_hl_for_mora[i],
                    "detected": detected_hl[i],
                }
            )

    return PitchAnalysisResult(
        word=transcript,
        reading=pattern.reading_kana,
        detected_accent_type=detected_type,
        expected_accent_type=pattern.accent_type,
        detected_hl_pattern=detected_hl,
        expected_hl_pattern=expected_hl_for_mora[: len(detected_hl)],
        match_percent=match_percent,
        pitch_score=score,
        mora_errors=mora_errors,
        rule_results=rules,
        skip_reason=None,
        contour_data=contour_data,
        mora_segments=mora_segments,
    )


def pitch_result_to_record_payload(result: PitchAnalysisResult) -> dict:
    return {
        "detected_accent_type": result.detected_accent_type,
        "expected_accent_type": result.expected_accent_type,
        "detected_hl_pattern": "-".join(result.detected_hl_pattern),
        "expected_hl_pattern": "-".join(result.expected_hl_pattern),
        "match_percent": result.match_percent,
        "pitch_score": result.pitch_score,
        "error_details_json": result.mora_errors,
        "contour_data_json": result.contour_data,
        "mora_segments_json": result.mora_segments,
        "rule_results_json": [asdict(r) for r in result.rule_results],
        "skip_reason": result.skip_reason,
    }
