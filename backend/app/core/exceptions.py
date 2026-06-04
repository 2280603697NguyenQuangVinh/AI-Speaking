"""Shared HTTP exception helpers for consistent error responses."""
from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.db_models import AudioRecord


def audio_not_found() -> HTTPException:
    """Raise a 404 for missing or unauthorized audio records."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "error": {
                "code": "AUDIO_NOT_FOUND",
                "message": "Audio record not found",
            }
        },
    )


def not_ready(current_status: str) -> HTTPException:
    """Raise a 409 when audio processing is not yet complete."""
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail={
            "error": {
                "code": "NOT_READY",
                "message": f"Processing not complete, status: {current_status}",
            }
        },
    )


def get_user_audio_or_404(
    db: Session,
    audio_id: UUID,
    user_id: UUID,
) -> AudioRecord:
    """Fetch an AudioRecord owned by user_id or raise 404."""
    audio = db.get(AudioRecord, audio_id)
    if audio is None or audio.user_id != user_id:
        raise audio_not_found()
    return audio
