import json
import logging
from typing import Any, Optional

from app.core.redis_client import get_redis

logger = logging.getLogger(__name__)


def cache_get(key: str) -> Optional[Any]:
    client = get_redis()
    raw = client.get(key)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning("Corrupt cache entry for key=%s: %s", key, exc)
        return None


def cache_set(key: str, value: Any, ttl_seconds: int) -> None:
    client = get_redis()
    client.setex(key, ttl_seconds, json.dumps(value, ensure_ascii=False))

