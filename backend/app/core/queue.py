from __future__ import annotations
import json
import logging
from typing import Any, Dict

from app.core.redis_client import get_redis

logger = logging.getLogger(__name__)


AUDIO_UPLOAD_QUEUE = "audio_upload_jobs"
ASR_DONE_QUEUE = "asr_done_jobs"
PITCH_QUEUE = "pitch_jobs"
SCORING_QUEUE = "scoring_jobs"
FEEDBACK_QUEUE = "feedback_jobs"


def enqueue(queue_name: str, payload: Dict[str, Any]) -> None:
    client = get_redis()
    client.lpush(queue_name, json.dumps(payload, ensure_ascii=False))


def blocking_dequeue(queue_name: str, timeout: int = 5) -> Dict[str, Any] | None:
    """
    Chờ tới timeout giây để lấy 1 job; trả về None nếu hết thời gian.
    """
    client = get_redis()
    result = client.brpop(queue_name, timeout=timeout)
    if result is None:
        return None
    _, raw = result
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error("Corrupt queue message in %s: %s", queue_name, exc)
        return None

