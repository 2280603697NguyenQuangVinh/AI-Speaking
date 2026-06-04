"""
scoring_worker.py — Workstream 3B

Consume from Redis queue "scoring_jobs".
Payload: { audio_id, user_id }

Pipeline:
  1. Load pitch_analysis_records (may not exist → handled gracefully)
  2. Load feature_records
  3. Build ScoringInput
  4. compute_score()
  5. Persist ScoringBreakdown
  6. Update audio_records.status = "SCORING_COMPLETE"
"""
from __future__ import annotations

import warnings
from typing import Any, Dict
from uuid import UUID

from app.core.db import get_session
from app.core.queue import FEEDBACK_QUEUE, SCORING_QUEUE, enqueue
from app.logging.logger import get_logger
from app.models.db_models import AudioRecord, FeatureRecord, PitchAnalysisRecord, ScoringBreakdown
from app.services.hybrid_scoring_service import ScoringInput, compute_score

logger = get_logger(__name__)

# DolphinSOE placeholder — midpoint of the 0.5–5.0 scale
# TODO: replace with real DolphinSOE model call
DOLPHIN_SOE_PLACEHOLDER: float = 3.0


def _build_scoring_input(
    pitch_record: PitchAnalysisRecord | None,
    feature_record: FeatureRecord,
) -> tuple[ScoringInput, bool]:
    """
    Build a ScoringInput from DB records.

    Returns
    -------
    (ScoringInput, pitch_was_skipped)
    """
    # --- pitch ---
    if pitch_record is not None and pitch_record.pitch_score is not None:
        pitch_rule_score = float(pitch_record.pitch_score)
        pitch_was_skipped = False
    else:
        pitch_rule_score = 0.0
        pitch_was_skipped = True

    # --- feature_vector JSONB — always use .get() to avoid KeyError / None crash ---
    feature_vector: dict = feature_record.feature_vector or {}

    # TODO: replace with composite fluency score when available
    fluency_score = float(feature_vector.get("speech_rate", 50.0))

    asr_avg_logprob = float(feature_vector.get("avg_logprob", -0.5))

    inp = ScoringInput(
        pitch_rule_score=pitch_rule_score,
        dolphin_soe_raw=DOLPHIN_SOE_PLACEHOLDER,   # TODO: replace with real DolphinSOE model call
        fluency_score=fluency_score,
        asr_avg_logprob=asr_avg_logprob,
    )
    return inp, pitch_was_skipped


def process_job(job: Dict[str, Any]) -> None:
    audio_id_str: str = job["audio_id"]
    user_id_str: str = job["user_id"]

    try:
        audio_id = UUID(audio_id_str)
        user_id = UUID(user_id_str)
    except ValueError as exc:
        logger.error(
            "SCORING_JOB_BAD_UUID",
            extra={"extra": {"event": "SCORING_JOB_BAD_UUID", "job": job, "error": str(exc)}},
        )
        return

    with get_session() as db:
        # 1. Verify audio record exists
        audio = db.get(AudioRecord, audio_id)
        if audio is None:
            logger.error(
                "SCORING_JOB_INVALID_AUDIO",
                extra={"extra": {"event": "SCORING_JOB_INVALID_AUDIO", "audio_id": audio_id_str}},
            )
            return

        # 2. Load pitch analysis record — use .first(), record may not exist
        pitch_record = (
            db.query(PitchAnalysisRecord)
            .filter(PitchAnalysisRecord.audio_id == audio_id)
            .first()
        )
        if pitch_record is None:
            logger.warning(
                "SCORING_NO_PITCH_RECORD",
                extra={
                    "extra": {
                        "event": "SCORING_NO_PITCH_RECORD",
                        "audio_id": audio_id_str,
                        "note": "pitch_was_skipped=True, score defaults to 0.0",
                    }
                },
            )

        # 3. Load feature record
        feature_record = (
            db.query(FeatureRecord)
            .filter(FeatureRecord.audio_id == audio_id)
            .first()
        )
        if feature_record is None:
            logger.error(
                "SCORING_NO_FEATURE_RECORD",
                extra={"extra": {"event": "SCORING_NO_FEATURE_RECORD", "audio_id": audio_id_str}},
            )
            return

        # 4. Build ScoringInput & compute
        inp, pitch_was_skipped = _build_scoring_input(pitch_record, feature_record)
        result = compute_score(inp, pitch_was_skipped=pitch_was_skipped)

        # Sanity check — clamp already applied in compute_score, but log if triggered
        if result.overall_score < 0.0 or result.overall_score > 100.0:
            warnings.warn(
                f"overall_score out of range: {result.overall_score} for audio_id={audio_id_str}",
                RuntimeWarning,
                stacklevel=2,
            )
            logger.warning(
                "SCORING_OVERALL_OUT_OF_RANGE",
                extra={
                    "extra": {
                        "event": "SCORING_OVERALL_OUT_OF_RANGE",
                        "audio_id": audio_id_str,
                        "overall_score": result.overall_score,
                    }
                },
            )

        # 5. Persist ScoringBreakdown
        breakdown = ScoringBreakdown(
            audio_id=audio_id,
            rule_pitch_score=result.pitch_norm,
            dolphin_soe_score=result.dolphin_norm,
            fluency_score=result.fluency_norm,
            asr_confidence_score=result.asr_norm,
            overall_score=result.overall_score,
            weights_json={
                "pitch_norm":       result.pitch_norm,
                "dolphin_norm":     result.dolphin_norm,
                "fluency_norm":     result.fluency_norm,
                "asr_norm":         result.asr_norm,
                "pitch_contrib":    result.pitch_contrib,
                "dolphin_contrib":  result.dolphin_contrib,
                "fluency_contrib":  result.fluency_contrib,
                "asr_contrib":      result.asr_contrib,
                "raw_weighted":     result.raw_weighted,
                "penalty_applied":  result.penalty_applied,
                "pitch_was_skipped": result.pitch_was_skipped,
                # Raw inputs for auditability
                "pitch_rule_score_raw": inp.pitch_rule_score,
                "dolphin_soe_raw":      inp.dolphin_soe_raw,
                "fluency_score_raw":    inp.fluency_score,
                "asr_avg_logprob_raw":  inp.asr_avg_logprob,
            },
        )
        db.add(breakdown)

        # 6. Update audio status
        audio.status = "SCORING_COMPLETE"
        db.commit()

        # 7. Enqueue feedback job for LLM feedback generation
        enqueue(
            FEEDBACK_QUEUE,
            {
                "audio_id": str(audio_id),
                "user_id": str(user_id),
            },
        )

        logger.info(
            "SCORING_JOB_COMPLETED",
            extra={
                "extra": {
                    "event": "SCORING_JOB_COMPLETED",
                    "audio_id": audio_id_str,
                    "overall_score": result.overall_score,
                    "penalty_applied": result.penalty_applied,
                    "pitch_was_skipped": result.pitch_was_skipped,
                }
            },
        )


def main() -> None:
    from workers.base import run_worker_loop

    run_worker_loop(
        queue_name=SCORING_QUEUE,
        worker_name="SCORING_WORKER",
        process_job=process_job,
    )


if __name__ == "__main__":
    main()
