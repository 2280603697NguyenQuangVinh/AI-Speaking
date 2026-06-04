from __future__ import annotations

import asyncio
from typing import Any, Dict
from uuid import UUID

import librosa
from app.core.db import get_session
from app.core.queue import ASR_DONE_QUEUE, PITCH_QUEUE, enqueue
from app.logging.logger import get_logger
from app.repositories.audio_repository import AudioRepository
from app.repositories.feature_repository import FeatureRepository
from app.repositories.metrics_repository import MetricsRepository
from app.services.feature_service import FeatureService


logger = get_logger(__name__)
feature_service = FeatureService()


def _read_sample_rate(local_path: str) -> int | None:
    try:
        return int(librosa.get_samplerate(local_path))
    except Exception as exc:  # noqa: BLE001
        logger.warning("Failed to read sample rate from %s: %s", local_path, exc)
        return None


def process_job(job: Dict[str, Any]) -> None:
    audio_id = UUID(job["audio_id"])
    user_id = UUID(job["user_id"])
    asr = job["asr"]
    local_path = job.get("local_path", "")

    with get_session() as db:
        audio_repo = AudioRepository(db)
        feature_repo = FeatureRepository(db)
        metrics_repo = MetricsRepository(db)

        audio = audio_repo.get(audio_id)
        if audio is None:
            logger.error(
                "FEATURE_JOB_INVALID_AUDIO",
                extra={
                    "extra": {
                        "event": "FEATURE_JOB_INVALID_AUDIO",
                        "audio_id": audio_id,
                    }
                },
            )
            return

        # word-practice: dùng từ user cung cấp; fallback ASR transcript cho sentence/generic flow
        transcript = job.get("word") or asr["transcript"]
        duration = asr["duration"]
        language = asr["language"]
        sample_rate = _read_sample_rate(local_path)

        try:
            # update audio với thông tin từ ASR
            audio.duration = duration
            audio.language = language
            audio.transcript = transcript
            audio.sample_rate = sample_rate
            audio.status = "PROCESSING_FEATURE"
            db.commit()

            features_raw = asyncio.run(
                feature_service.extract_features(
                    local_path,
                    transcript,
                    asr_avg_logprobs=asr.get("avg_logprobs"),
                    sample_rate=sample_rate,
                )
            )

            normalized = {
                "speech_rate": features_raw["speech_rate"],
                "pause_ratio": features_raw["pause_ratio"],
                "pitch_range": features_raw["pitch_range"] / 200.0 * 100.0,
                "confidence_mean": features_raw["confidence_mean"] * 100.0,
            }

            score = 0.0       # old scoring removed; hybrid_scoring_service handles this
            level = "unknown"

            feature_repo.create(
                audio_id=audio.id,
                user_id=user_id,  # type: ignore[arg-type]
                feature_vector=features_raw,
                normalized_feature_vector=normalized,
                score=score,
                level=level,
            )

            metrics_repo.create(
                audio_id=audio.id,
                asr_latency_ms=asr["asr_latency"],
                feature_latency_ms=features_raw["feature_latency"],
                total_latency_ms=None,
                success_flag=True,
                error_type=None,
            )

            audio.status = "COMPLETED"
            db.commit()

            logger.info(
                "FEATURE_JOB_COMPLETED",
                extra={
                    "extra": {
                        "event": "FEATURE_JOB_COMPLETED",
                        "audio_id": str(audio.id),
                        "user_id": str(user_id),
                        "score": score,
                        "level": level,
                    }
                },
            )
            enqueue(
                PITCH_QUEUE,
                {
                    "audio_id": str(audio.id),
                    "user_id": str(user_id),
                    "transcript": transcript,
                    "word_timestamps": [],
                    "local_path": local_path,
                },
            )
        except Exception as exc:  # noqa: BLE001
            metrics_repo.create(
                audio_id=audio.id,
                asr_latency_ms=asr["asr_latency"],
                feature_latency_ms=None,
                total_latency_ms=None,
                success_flag=False,
                error_type="FEATURE_EXTRACTION_FAIL",
            )
            audio.status = "FAILED"
            db.commit()
            logger.error(
                "FEATURE_JOB_FAILED",
                extra={
                    "extra": {
                        "event": "FEATURE_JOB_FAILED",
                        "audio_id": str(audio.id),
                        "user_id": str(user_id),
                        "error_type": "FEATURE_EXTRACTION_FAIL",
                        "error_msg": str(exc),
                    }
                },
            )


def main() -> None:
    from workers.base import run_worker_loop

    run_worker_loop(
        queue_name=ASR_DONE_QUEUE,
        worker_name="FEATURE_WORKER",
        process_job=process_job,
    )


if __name__ == "__main__":
    main()
