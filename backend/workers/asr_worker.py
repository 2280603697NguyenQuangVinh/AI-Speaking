import asyncio
import time
from typing import Any, Dict
from uuid import UUID

from app.core.db import get_session
from app.core.config import settings
from app.core.queue import AUDIO_UPLOAD_QUEUE, ASR_DONE_QUEUE, enqueue
from app.logging.logger import get_logger
from app.models.db_models import AudioRecord
from app.repositories.metrics_repository import MetricsRepository
from app.services.asr_service import ASRService


logger = get_logger(__name__)
asr_service = ASRService(model_name=settings.WHISPER_MODEL)


def process_job(job: Dict[str, Any]) -> None:
    audio_id = UUID(job["audio_id"])
    user_id = UUID(job["user_id"])
    local_path = job["local_path"]
    attempt = int(job.get("attempt", 0))
    max_attempts = int(job.get("max_attempts", 3))

    with get_session() as db:
        audio = db.get(AudioRecord, audio_id)
        if audio is None:
            logger.error(
                "ASR_JOB_INVALID_AUDIO",
                extra={
                    "extra": {
                        "event": "ASR_JOB_INVALID_AUDIO",
                        "audio_id": audio_id,
                    }
                },
            )
            return
        audio.status = "PROCESSING_ASR"
        db.commit()

    try:
        # chạy hàm async trong worker sync
        asr_result = asyncio.run(asr_service.transcribe(local_path))
    except Exception as exc:  # noqa: BLE001
        if attempt + 1 < max_attempts:
            backoff_s = min(30, 2 ** attempt)
            logger.warning(
                "ASR_JOB_RETRY",
                extra={
                    "extra": {
                        "event": "ASR_JOB_RETRY",
                        "audio_id": str(audio_id),
                        "user_id": str(user_id),
                        "attempt": attempt + 1,
                        "backoff_s": backoff_s,
                        "error_type": "ASR_ERROR",
                        "error_msg": str(exc),
                    }
                },
            )
            time.sleep(backoff_s)
            enqueue(
                AUDIO_UPLOAD_QUEUE,
                {
                    "audio_id": str(audio_id),
                    "user_id": str(user_id),
                    "local_path": local_path,
                    "attempt": attempt + 1,
                    "max_attempts": max_attempts,
                },
            )
            return

        with get_session() as db:
            metrics_repo = MetricsRepository(db)
            metrics_repo.create(
                audio_id=audio_id,
                asr_latency_ms=None,
                feature_latency_ms=None,
                total_latency_ms=None,
                success_flag=False,
                error_type="ASR_ERROR",
            )
            audio = db.get(AudioRecord, audio_id)
            if audio is not None:
                audio.status = "FAILED"
                db.commit()
        logger.error(
            "ASR_JOB_FAILED",
            extra={
                "extra": {
                    "event": "ASR_JOB_FAILED",
                    "audio_id": str(audio_id),
                    "user_id": str(user_id),
                    "error_type": "ASR_ERROR",
                    "error_msg": str(exc),
                }
            },
        )
        return

    enqueue(
        ASR_DONE_QUEUE,
        {
            "audio_id": str(audio_id),
            "user_id": str(user_id),
            "local_path": local_path,
            "asr": asr_result,
            "word": job.get("word"),
            "reading": job.get("reading"),
        },
    )

    logger.info(
        "ASR_JOB_COMPLETED",
        extra={
            "extra": {
                "event": "ASR_JOB_COMPLETED",
                "audio_id": str(audio_id),
                "user_id": str(user_id),
                "asr_latency_ms": asr_result["asr_latency"],
            }
        },
    )


def main() -> None:
    from workers.base import run_worker_loop

    run_worker_loop(
        queue_name=AUDIO_UPLOAD_QUEUE,
        worker_name="ASR_WORKER",
        process_job=process_job,
    )


if __name__ == "__main__":
    main()
