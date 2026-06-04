"""
turn_media_service.py — Waveform + reference audio URL cho scenario turns.
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

from app.core.config import settings
from app.core.minio_client import client as minio_client, presigned_audio_url
from app.logging.logger import get_logger
from app.services.visualization_service import (
    MAX_WAVEFORM_POINTS,
    _downsample_waveform,
    _load_audio_samples,
)

logger = get_logger(__name__)

_UNSAFE = re.compile(r'[/\\:*?"<>|]')


def extract_waveform(file_url: str, max_points: int = MAX_WAVEFORM_POINTS) -> List[float]:
    try:
        samples, _ = _load_audio_samples(file_url)
        return _downsample_waveform(samples, max_points)
    except Exception as exc:
        logger.warning("WAVEFORM_EXTRACT_FAILED: %s", exc)
        return []


def _safe_reference_key(transcript: str) -> str:
    safe = _UNSAFE.sub("_", transcript.strip())[:120]
    return f"reference/{safe}.wav"


def _minio_object_exists(bucket: str, object_name: str) -> bool:
    try:
        minio_client.stat_object(bucket, object_name)
        return True
    except Exception:
        return False


def resolve_reference_audio(
    transcript: str,
    sentence_type: str,
) -> Tuple[Optional[str], Optional[str], str]:
    """
    Priority 1: MinIO reference/{transcript}.wav (VoiceVox/native script)
    Priority 2: MinIO reference/_type_{question|statement}.wav nếu có
    Priority 3: jsut_cv_mean contour only (no audio URL)

    Returns: (presigned_url, s3_file_url, reference_source)
    """
    bucket = settings.MINIO_BUCKET
    candidates = [
        _safe_reference_key(transcript),
        f"reference/_scenario_{sentence_type}.wav",
    ]
    for key in candidates:
        if _minio_object_exists(bucket, key):
            s3_url = f"s3://{bucket}/{key}"
            return presigned_audio_url(s3_url), s3_url, "voicevox_or_native"

    return None, None, "jsut_cv_mean"
