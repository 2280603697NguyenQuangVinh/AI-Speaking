"""
routers/asr.py — Lightweight ASR endpoint cho scenario chat

POST /api/v1/asr/upload
  Upload audio, chạy Whisper inline, trả transcript ngay.
  Dùng để scenario play lấy transcript rồi gửi chat.
"""
from __future__ import annotations

import uuid
from pathlib import Path

from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_db
from app.core.minio_client import save_audio_object, upload_cleaned_audio
from app.logging.logger import get_logger
from app.models.db_models import AudioRecord
from app.routers.auth import get_current_user
from app.services.asr_service import ASRService

router = APIRouter()
logger = get_logger(__name__)

_asr: ASRService | None = None


def _get_asr() -> ASRService:
    global _asr
    if _asr is None:
        _asr = ASRService(settings.WHISPER_MODEL)
    return _asr



class AudioQualityIssue(BaseModel):
    type: str
    severity: str
    detail: str


class ASRResponse(BaseModel):
    audio_id: str
    transcript: str
    confidence: float
    audio_quality: Optional[dict] = None


@router.post("/upload", response_model=ASRResponse, status_code=status.HTTP_200_OK)
async def upload_for_asr(
    audio_file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    local_path, file_url, meta = await save_audio_object(current_user.id, audio_file)

    audio_record = AudioRecord(
        id=uuid.uuid4(),
        user_id=current_user.id,
        file_url=file_url,
        status="COMPLETED",
        size_bytes=meta["size_bytes"],
    )
    db.add(audio_record)
    db.commit()

    # Audio quality check + auto-fix
    from app.services.audio_quality_service import check_and_preprocess_audio
    cleaned_path, quality_report = await check_and_preprocess_audio(local_path, context="scenario")

    # Upload bản cleaned lên MinIO và cập nhật file_url
    cleaned_file_url = upload_cleaned_audio(file_url, cleaned_path)
    audio_record.file_url = cleaned_file_url
    db.add(audio_record)
    db.commit()

    audio_quality_payload = {
        "issues": [
            {"type": i.type, "severity": i.severity, "detail": i.detail}
            for i in quality_report.issues
            if i.severity in ("moderate", "severe")
        ],
        "feedback_vi": quality_report.feedback_vi,
    }

    _ASR_CONFIDENCE_THRESHOLD = 0.45

    try:
        asr_result = await _get_asr().transcribe(cleaned_path)
        transcript = asr_result.get("transcript", "")
        confidence = float(asr_result.get("confidence", 0.0))
    except Exception as exc:
        logger.warning("ASR_UPLOAD_FAILED", extra={"extra": {"error": str(exc)}})
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": {"code": "ASR_FAILED", "message": "Nhận dạng giọng nói thất bại"}},
        ) from exc
    finally:
        for p in (local_path, cleaned_path):
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:
                pass

    if not transcript.strip() or confidence < _ASR_CONFIDENCE_THRESHOLD:
        audio_record.status = "FAILED"
        db.add(audio_record)
        db.commit()
        logger.warning(
            "ASR_LOW_CONFIDENCE",
            extra={"extra": {"audio_id": str(audio_record.id), "confidence": confidence, "transcript": transcript}},
        )
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": {
                    "code": "ASR_LOW_CONFIDENCE",
                    "message": "Không nghe rõ giọng nói. Vui lòng nói lại rõ hơn.",
                    "confidence": confidence,
                }
            },
        )

    audio_record.transcript = transcript
    db.add(audio_record)
    db.commit()

    return ASRResponse(
        audio_id=str(audio_record.id),
        transcript=transcript,
        confidence=confidence,
        audio_quality=audio_quality_payload if audio_quality_payload["issues"] else None,
    )
