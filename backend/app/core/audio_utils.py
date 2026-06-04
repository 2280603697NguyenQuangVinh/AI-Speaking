"""Shared audio URL helpers used by multiple routers."""
from __future__ import annotations

import logging
import re
from datetime import timedelta
from typing import Optional
from urllib.parse import urlparse

from app.core.config import settings
from app.core.minio_client import client as minio_client

logger = logging.getLogger(__name__)

_UNSAFE_CHARS = re.compile(r'[/\\:*?"<>|]')


def get_presigned_url(file_url: str, expires_hours: int = 1) -> Optional[str]:
    """
    Convert s3://bucket/object_name to a presigned GET URL.
    Falls back to the raw file_url if MinIO is unreachable.
    """
    if not file_url.startswith("s3://"):
        return file_url
    try:
        parsed = urlparse(file_url)
        bucket = parsed.netloc
        object_name = parsed.path.lstrip("/")
        return minio_client.presigned_get_object(
            bucket,
            object_name,
            expires=timedelta(hours=expires_hours),
        )
    except Exception as exc:
        logger.warning(
            "PRESIGNED_URL_FAILED",
            extra={"extra": {"event": "PRESIGNED_URL_FAILED", "error": str(exc)}},
        )
        return file_url


def get_reference_url(surface_form: str) -> Optional[str]:
    """
    Return a presigned URL for reference/{safe_name}.wav if it exists in MinIO.
    Returns None if the file has not been generated yet.
    """
    safe_name = _UNSAFE_CHARS.sub("_", surface_form)
    object_name = f"reference/{safe_name}.wav"
    try:
        minio_client.stat_object(settings.MINIO_BUCKET, object_name)
        return minio_client.presigned_get_object(
            settings.MINIO_BUCKET,
            object_name,
            expires=timedelta(hours=1),
        )
    except Exception as exc:
        logger.debug(
            "REFERENCE_AUDIO_NOT_FOUND",
            extra={"extra": {"event": "REFERENCE_AUDIO_NOT_FOUND",
                             "object_name": object_name, "error": str(exc)}},
        )
        return None
