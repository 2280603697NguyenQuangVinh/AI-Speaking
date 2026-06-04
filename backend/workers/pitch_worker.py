from __future__ import annotations

from typing import Any, Dict
from uuid import UUID

from app.core.db import get_session
from app.core.minio_client import download_audio_object
from app.core.queue import PITCH_QUEUE, SCORING_QUEUE, enqueue
from app.logging.logger import get_logger
from app.models.db_models import AudioRecord, PitchAnalysisRecord
from app.services.pitch_analysis_service import analyze_pitch


logger = get_logger(__name__)


def process_job(job: Dict[str, Any]) -> None:
    audio_id = UUID(job["audio_id"])
    user_id = UUID(job["user_id"])
    transcript = job.get("transcript", "")
    local_path = job["local_path"]
    timestamps = job.get("word_timestamps")

    with get_session() as db:
        audio = db.get(AudioRecord, audio_id)
        if audio is None:
            logger.error(
                "PITCH_JOB_INVALID_AUDIO",
                extra={"extra": {"event": "PITCH_JOB_INVALID_AUDIO", "audio_id": str(audio_id)}},
            )
            return

        start_ms = 0.0
        end_ms = float(audio.duration or 0.0) * 1000.0
        if timestamps and isinstance(timestamps, list):
            first = timestamps[0]
            start_ms = float(first.get("start_ms", start_ms))
            end_ms = float(first.get("end_ms", end_ms))

        if local_path.startswith("s3://"):
            local_path = download_audio_object(local_path)

        result = analyze_pitch(
            audio_path=local_path,
            transcript=transcript,
            word_start_ms=start_ms,
            word_end_ms=end_ms,
            asr_char_timestamps=timestamps if isinstance(timestamps, list) else None,
            db_session=db,
        )

        record = PitchAnalysisRecord(
            audio_id=audio_id,
            user_id=user_id,
            transcript=transcript,
            normalized_reading=result.reading,
            detected_accent_type=result.detected_accent_type,
            expected_accent_type=result.expected_accent_type,
            detected_hl_pattern="-".join(result.detected_hl_pattern),
            expected_hl_pattern="-".join(result.expected_hl_pattern),
            match_percent=result.match_percent,
            pitch_score=result.pitch_score,
            error_details_json={
                "mora_errors": result.mora_errors,
                "rule_results": [r.__dict__ for r in result.rule_results],
                "skip_reason": result.skip_reason,
            },
            contour_data_json=result.contour_data,
            mora_segments_json=result.mora_segments,
        )
        db.add(record)
        audio.status = "PITCH_COMPLETE"
        db.commit()

        enqueue(
            SCORING_QUEUE,
            {
                "audio_id": str(audio_id),
                "user_id": str(user_id),
                "pitch_analysis_id": str(record.id),
            },
        )
        logger.info(
            "PITCH_JOB_COMPLETED",
            extra={"extra": {"event": "PITCH_JOB_COMPLETED", "audio_id": str(audio_id)}},
        )


def main() -> None:
    from workers.base import run_worker_loop

    run_worker_loop(
        queue_name=PITCH_QUEUE,
        worker_name="PITCH_WORKER",
        process_job=process_job,
    )


if __name__ == "__main__":
    main()
