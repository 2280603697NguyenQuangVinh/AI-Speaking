"""
feedback_worker.py — Workstream 4B

Consume from Redis queue "feedback_jobs".
Payload: { audio_id, user_id }

Pipeline:
  1. Load pitch_analysis_records (first() — may not exist)
  2. Load scoring_breakdowns (first() — may not exist)
  3. Build FeedbackInput from records
  4. generate_feedback() — LLM or fallback template
  5. Persist LLMFeedbackRecord
  6. Update audio_records.status = "FEEDBACK_COMPLETE"
  7. (Bước 7A) Insert vào training_data_pool nếu đạt quality threshold
"""
from __future__ import annotations

import uuid as _uuid_mod
from typing import Any, Dict, List, Optional
from uuid import UUID

import numpy as np

from app.core.db import get_session
from app.core.llm_client import get_llm_client
from app.core.queue import FEEDBACK_QUEUE
from app.logging.logger import get_logger
from app.models.db_models import (
    AudioRecord,
    LLMFeedbackRecord,
    PitchAnalysisRecord,
    ScoringBreakdown,
    TrainingDataPool,
)
from app.services.feedback_service import (
    FeedbackInput,
    build_feedback_input_from_records,
    generate_feedback_sync,
    get_fallback,
)

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Bước 7A — Training pool helpers
# ---------------------------------------------------------------------------

_FEATURE_KEYS = [
    "f0_mean", "f0_std", "f0_slope", "f0_peak_position",
    "mora_count", "drop_position", "f0_range", "initial_direction",
]

_ASR_CONFIDENCE_THRESHOLD = 30.0   # asr_confidence_score < 30 → skip
_VOICED_RATIO_THRESHOLD   = 0.15   # voiced_ratio < 15% → skip


def _derive_f0_features(contour: List[dict], mora_segments: List[dict]) -> Optional[dict]:
    """Extract 8 tabular features from stored contour_data_json."""
    f0_vals = [pt["f0_hz"] for pt in contour if pt.get("f0_hz") is not None]
    if len(f0_vals) < 4:
        return None

    arr = np.array(f0_vals, dtype=np.float64)
    n = len(arr)

    slope = float(np.polyfit(np.arange(n), arr, 1)[0]) if n > 1 else 0.0
    peak_pos = float(np.argmax(arr) / max(n - 1, 1))

    labels = [pt.get("hl_label", "L") for pt in contour if pt.get("f0_hz") is not None]
    drop_pos = 0
    for i in range(1, len(labels)):
        if labels[i - 1] == "H" and labels[i] == "L":
            drop_pos = i
            break

    return {
        "f0_mean":            float(np.mean(arr)),
        "f0_std":             float(np.std(arr)),
        "f0_slope":           slope,
        "f0_peak_position":   peak_pos,
        "mora_count":         len(mora_segments) if mora_segments else 0,
        "drop_position":      drop_pos,
        "f0_range":           float(arr.max() - arr.min()),
        "initial_direction":  float(arr[1] - arr[0]) if n > 1 else 0.0,
    }


def _derive_f0_sequence(contour: List[dict]) -> List[float]:
    """Normalize F0 from contour and interpolate to 100 frames."""
    all_f0 = np.array([pt.get("f0_hz") or 0.0 for pt in contour], dtype=np.float32)
    mx = all_f0.max()
    if mx > 0:
        all_f0 = all_f0 / mx
    n = len(all_f0)
    seq = np.interp(
        np.linspace(0, max(n - 1, 1), 100),
        np.arange(n),
        all_f0,
    )
    return seq.tolist()


def _voiced_ratio_from_contour(contour: List[dict]) -> float:
    if not contour:
        return 0.0
    voiced = sum(1 for pt in contour if pt.get("f0_hz") is not None)
    return voiced / len(contour)


def _maybe_add_to_training_pool(
    audio_id: UUID,
    pitch_record: Optional[PitchAnalysisRecord],
    scoring_record: Optional[ScoringBreakdown],
    db,
) -> None:
    """
    Insert 1 record into training_data_pool after FEEDBACK_COMPLETE.
    Silent on all errors — must not affect main pipeline.
    """
    try:
        if pitch_record is None or scoring_record is None:
            return

        error_details: dict = pitch_record.error_details_json or {}
        if error_details.get("skip_reason"):
            logger.info(
                "TRAINING_POOL_SKIP_REASON",
                extra={"extra": {"event": "TRAINING_POOL_SKIP_REASON", "audio_id": str(audio_id)}},
            )
            return

        if pitch_record.pitch_score is None:
            return

        asr_confidence_score = float(scoring_record.asr_confidence_score or 0.0)
        if asr_confidence_score < _ASR_CONFIDENCE_THRESHOLD:
            logger.info(
                "TRAINING_POOL_LOW_ASR",
                extra={
                    "extra": {
                        "event": "TRAINING_POOL_LOW_ASR",
                        "audio_id": str(audio_id),
                        "asr_score": asr_confidence_score,
                    }
                },
            )
            return

        contour: List[dict] = pitch_record.contour_data_json or []
        mora_segs: List[dict] = pitch_record.mora_segments_json or []

        voiced_ratio = _voiced_ratio_from_contour(contour)
        if voiced_ratio < _VOICED_RATIO_THRESHOLD:
            logger.info(
                "TRAINING_POOL_LOW_VOICED",
                extra={
                    "extra": {
                        "event": "TRAINING_POOL_LOW_VOICED",
                        "audio_id": str(audio_id),
                        "voiced_ratio": voiced_ratio,
                    }
                },
            )
            return

        f0_features = _derive_f0_features(contour, mora_segs)
        if f0_features is None:
            return

        f0_seq = _derive_f0_sequence(contour)
        quality = (asr_confidence_score / 100.0) * voiced_ratio

        record = TrainingDataPool(
            id=_uuid_mod.uuid4(),
            audio_id=audio_id,
            f0_features_json=f0_features,
            f0_sequence_json=f0_seq,
            pseudo_label=pitch_record.detected_accent_type or "heiban",
            user_confirmed_label=None,
            quality_score=round(quality, 4),
            is_synthetic=False,
            is_used_in_training=False,
        )
        db.add(record)
        db.commit()

        logger.info(
            "TRAINING_POOL_INSERTED",
            extra={
                "extra": {
                    "event": "TRAINING_POOL_INSERTED",
                    "audio_id": str(audio_id),
                    "quality_score": quality,
                    "pseudo_label": record.pseudo_label,
                }
            },
        )
    except Exception as exc:
        logger.warning(
            "TRAINING_POOL_INSERT_FAILED",
            extra={"extra": {"event": "TRAINING_POOL_INSERT_FAILED", "audio_id": str(audio_id), "error": str(exc)}},
        )


# ---------------------------------------------------------------------------


def _build_feedback_input(
    pitch_record: PitchAnalysisRecord | None,
    scoring_record: ScoringBreakdown | None,
) -> FeedbackInput:
    """
    Build FeedbackInput from DB records.
    Gracefully handles missing pitch or scoring records.
    """
    overall_score = float(scoring_record.overall_score or 0.0) if scoring_record else 0.0

    if pitch_record is None:
        return build_feedback_input_from_records(
            transcript=None,
            normalized_reading=None,
            detected_accent_type=None,
            expected_accent_type=None,
            detected_hl_pattern=None,
            expected_hl_pattern=None,
            match_percent=None,
            pitch_score=None,
            error_details_json=None,
            overall_score=overall_score,
            pitch_was_skipped=True,
        )

    # Determine if pitch was actually skipped from stored error details
    error_details: dict = pitch_record.error_details_json or {}
    pitch_was_skipped = (
        pitch_record.pitch_score is None
        or bool(error_details.get("skip_reason"))
    )

    return build_feedback_input_from_records(
        transcript=pitch_record.transcript,
        normalized_reading=pitch_record.normalized_reading,
        detected_accent_type=pitch_record.detected_accent_type,
        expected_accent_type=pitch_record.expected_accent_type,
        detected_hl_pattern=pitch_record.detected_hl_pattern,
        expected_hl_pattern=pitch_record.expected_hl_pattern,
        match_percent=pitch_record.match_percent,
        pitch_score=pitch_record.pitch_score,
        error_details_json=pitch_record.error_details_json,
        overall_score=overall_score,
        pitch_was_skipped=pitch_was_skipped,
    )


def _build_prompt_log(fi: FeedbackInput) -> str:
    """Build a short log of what was sent to LLM (for prompt_used column)."""
    return (
        f"word={fi.word!r} reading={fi.reading!r} "
        f"detected={fi.detected_accent_type} expected={fi.expected_accent_type} "
        f"match={fi.match_percent:.1f}% pitch_score={fi.pitch_score} "
        f"mora_errors={len(fi.mora_errors)} rule_results={len(fi.rule_results)} "
        f"overall_score={fi.overall_score:.1f} was_skipped={fi.was_skipped}"
    )


def process_job(job: Dict[str, Any]) -> None:
    audio_id_str: str = job["audio_id"]
    user_id_str: str = job["user_id"]

    try:
        audio_id = UUID(audio_id_str)
        user_id = UUID(user_id_str)
    except ValueError as exc:
        logger.error(
            "FEEDBACK_JOB_BAD_UUID",
            extra={"extra": {"event": "FEEDBACK_JOB_BAD_UUID", "job": job, "error": str(exc)}},
        )
        return

    with get_session() as db:
        # 1. Verify audio record exists
        audio = db.get(AudioRecord, audio_id)
        if audio is None:
            logger.error(
                "FEEDBACK_JOB_INVALID_AUDIO",
                extra={"extra": {"event": "FEEDBACK_JOB_INVALID_AUDIO", "audio_id": audio_id_str}},
            )
            return

        # 2. Load pitch_analysis_records — use .first(), may not exist
        pitch_record = (
            db.query(PitchAnalysisRecord)
            .filter(PitchAnalysisRecord.audio_id == audio_id)
            .first()
        )
        if pitch_record is None:
            logger.warning(
                "FEEDBACK_NO_PITCH_RECORD",
                extra={
                    "extra": {
                        "event": "FEEDBACK_NO_PITCH_RECORD",
                        "audio_id": audio_id_str,
                        "note": "will_use_skipped_fallback",
                    }
                },
            )

        # 3. Load scoring_breakdowns — use .first(), may not exist
        scoring_record = (
            db.query(ScoringBreakdown)
            .filter(ScoringBreakdown.audio_id == audio_id)
            .order_by(ScoringBreakdown.created_at.desc())
            .first()
        )

        # 4. Build FeedbackInput
        fi = _build_feedback_input(pitch_record, scoring_record)
        prompt_log = _build_prompt_log(fi)

        # 5. Get LLM client and generate feedback via sync wrapper
        llm_client = get_llm_client()
        try:
            result = generate_feedback_sync(fi, llm_client)
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "FEEDBACK_LLM_FAILED_FALLBACK",
                extra={
                    "extra": {
                        "event": "FEEDBACK_LLM_FAILED_FALLBACK",
                        "audio_id": audio_id_str,
                        "error": str(exc),
                    }
                },
            )
            result = get_fallback(fi.expected_accent_type, fi.was_skipped)

        # 6. Persist LLMFeedbackRecord
        feedback_record = LLMFeedbackRecord(
            audio_id=audio_id,
            user_id=user_id,
            main_error=result.main_error,
            correction_tip=result.correction_tip,
            example=result.example,
            encouragement=result.encouragement,
            improvement_score=result.improvement_score,
            source=result.source,
            prompt_used=prompt_log,
        )
        db.add(feedback_record)

        # 7. Update audio status
        audio.status = "FEEDBACK_COMPLETE"
        db.commit()

        # 8. (Bước 7A) Populate training_data_pool — non-blocking
        _maybe_add_to_training_pool(audio_id, pitch_record, scoring_record, db)

        logger.info(
            "FEEDBACK_JOB_COMPLETED",
            extra={
                "extra": {
                    "event": "FEEDBACK_JOB_COMPLETED",
                    "audio_id": audio_id_str,
                    "source": result.source,
                    "improvement_score": result.improvement_score,
                }
            },
        )


def main() -> None:
    from workers.base import run_worker_loop

    run_worker_loop(
        queue_name=FEEDBACK_QUEUE,
        worker_name="FEEDBACK_WORKER",
        process_job=process_job,
    )


if __name__ == "__main__":
    main()
