"""
routers/word_practice.py — Chức năng 1: Luyện nói từ đơn

Endpoints:
  POST /api/v1/word-practice/upload          — upload audio + word + reading
  GET  /api/v1/word-practice/{audio_id}/status  — processing status
  GET  /api/v1/word-practice/{audio_id}/result  — full analysis result
"""
from __future__ import annotations

import uuid
from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.audio_utils import get_presigned_url, get_reference_url
from app.core.dependencies import get_db
from app.core.exceptions import get_user_audio_or_404, not_ready
from app.core.minio_client import save_audio_object, upload_cleaned_audio
from app.core.queue import AUDIO_UPLOAD_QUEUE, enqueue
from app.logging.logger import get_logger
from app.models.db_models import AudioRecord, LLMFeedbackRecord, PitchAnalysisRecord, ScoringBreakdown, TrainingDataPool
from app.routers.auth import get_current_user
from app.schemas.common import F0Point as F0PointSchema, StatusResponse, UploadResponse
from app.services.visualization_service import generate_visualization

router = APIRouter()
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class MoraBreakdownItem(BaseModel):
    mora: str
    index: int
    expected_hl: Optional[str]
    detected_hl: Optional[str]
    is_correct: bool
    is_uncertain: bool


class FeedbackDetail(BaseModel):
    main_error: str
    correction_tip: str
    example: str
    encouragement: str


class AudioUrls(BaseModel):
    user_url: Optional[str]
    reference_url: Optional[str]


class WaveformData(BaseModel):
    user: List[float]
    reference: List[float]


class PitchContourData(BaseModel):
    user: List[F0PointSchema]
    reference: List[F0PointSchema]


class WordPracticeResult(BaseModel):
    word: Optional[str]
    reading: Optional[str]
    score: Optional[float]
    audio: AudioUrls
    waveform: WaveformData
    pitch_contour: PitchContourData
    mora_breakdown: List[MoraBreakdownItem]
    feedback: Optional[FeedbackDetail]
    skip_reason: Optional[str]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_COMPLETED_STATUSES = {"COMPLETED", "PITCH_COMPLETE", "SCORING_COMPLETE", "FEEDBACK_COMPLETE"}



# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Upload audio file for word practice analysis",
)
async def upload_word_audio(
    audio_file: UploadFile = File(...),
    word: str = Form(...),
    reading: str = Form(...),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    local_path, file_url, meta = await save_audio_object(current_user.id, audio_file)

    # Audio quality check + auto-fix (trước khi enqueue)
    from app.services.audio_quality_service import check_and_preprocess_audio
    cleaned_path, _ = await check_and_preprocess_audio(local_path, context="word")

    # Upload bản cleaned lên MinIO; file_url trỏ tới bản cleaned
    cleaned_file_url = upload_cleaned_audio(file_url, cleaned_path)

    audio_record = AudioRecord(
        id=uuid.uuid4(),
        user_id=current_user.id,
        file_url=cleaned_file_url,
        status="PENDING",
        size_bytes=meta["size_bytes"],
        transcript=word,
    )
    db.add(audio_record)
    db.commit()

    enqueue(
        AUDIO_UPLOAD_QUEUE,
        {
            "audio_id": str(audio_record.id),
            "user_id": str(current_user.id),
            "local_path": cleaned_path,
            "word": word,
            "reading": reading,
        },
    )

    logger.info(
        "WORD_PRACTICE_UPLOAD",
        extra={"extra": {"event": "WORD_PRACTICE_UPLOAD", "audio_id": str(audio_record.id)}},
    )
    return UploadResponse(audio_id=audio_record.id, status="queued")


class WordItem(BaseModel):
    surface: str
    reading: str
    accent_type: str
    drop_position: int
    level: str


class WordsResponse(BaseModel):
    total: int
    words: List[WordItem]


@router.get(
    "/words",
    response_model=WordsResponse,
    status_code=status.HTTP_200_OK,
    summary="List words from pitch_patterns for practice selection",
)
async def get_words(
    level: Optional[str] = None,
    accent_type: Optional[str] = None,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    from app.models.db_models import PitchPattern
    from sqlalchemy import func as sqlfunc

    q = db.query(PitchPattern)
    if level:
        q = q.filter(PitchPattern.jlpt_level == level.upper())
    if accent_type:
        q = q.filter(PitchPattern.accent_type == accent_type)

    total = q.count()
    rows = q.order_by(sqlfunc.random()).limit(min(limit, 50)).all()

    return WordsResponse(
        total=total,
        words=[
            WordItem(
                surface=r.surface_form,
                reading=r.reading_kana,
                accent_type=r.accent_type,
                drop_position=r.drop_position,
                level=r.jlpt_level,
            )
            for r in rows
        ],
    )


@router.get(
    "/{audio_id}/status",
    response_model=StatusResponse,
    status_code=status.HTTP_200_OK,
    summary="Get processing status for a word practice audio",
)
async def get_word_practice_status(
    audio_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    audio = get_user_audio_or_404(db, audio_id, current_user.id)
    return StatusResponse(status=audio.status)


@router.get(
    "/{audio_id}/result",
    response_model=WordPracticeResult,
    status_code=status.HTTP_200_OK,
    summary="Get full result for a completed word practice session",
)
async def get_word_practice_result(
    audio_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    audio = get_user_audio_or_404(db, audio_id, current_user.id)
    if audio.status not in _COMPLETED_STATUSES:
        raise not_ready(audio.status)

    pitch_rec = (
        db.query(PitchAnalysisRecord)
        .filter(PitchAnalysisRecord.audio_id == audio_id)
        .order_by(PitchAnalysisRecord.created_at.desc())
        .first()
    )
    scoring_rec = (
        db.query(ScoringBreakdown)
        .filter(ScoringBreakdown.audio_id == audio_id)
        .order_by(ScoringBreakdown.created_at.desc())
        .first()
    )
    feedback_rec = (
        db.query(LLMFeedbackRecord)
        .filter(LLMFeedbackRecord.audio_id == audio_id)
        .order_by(LLMFeedbackRecord.created_at.desc())
        .first()
    )

    waveform_user: List[float] = []
    f0_user_raw: List[Dict[str, Any]] = []
    mora_timeline_raw: List[Dict[str, Any]] = []
    skip_reason: Optional[str] = None

    if pitch_rec is not None:
        error_details: dict = pitch_rec.error_details_json or {}
        skip_reason = error_details.get("skip_reason")

        try:
            viz = generate_visualization(
                audio_path=audio.file_url,
                analysis_record=pitch_rec,
            )
            waveform_user = viz.get("waveform_data", [])
            f0_user_raw = viz.get("f0_contour", [])
            mora_timeline_raw = viz.get("mora_timeline", [])
            skip_reason = viz.get("skip_reason") or skip_reason
        except Exception as exc:
            logger.warning(
                "VISUALIZATION_FAILED",
                extra={"extra": {"event": "VISUALIZATION_FAILED", "audio_id": str(audio_id), "error": str(exc)}},
            )

    return WordPracticeResult(
        word=audio.transcript,
        reading=pitch_rec.normalized_reading if pitch_rec else None,
        score=float(scoring_rec.overall_score) if scoring_rec and scoring_rec.overall_score is not None else None,
        audio=AudioUrls(
            user_url=get_presigned_url(audio.file_url),
            reference_url=get_reference_url(audio.transcript) if audio.transcript else None,
        ),
        waveform=WaveformData(user=waveform_user, reference=[]),
        pitch_contour=PitchContourData(
            user=[
                F0PointSchema(
                    time_ms=p["time_ms"],
                    f0_hz=p.get("f0_hz"),
                    hl_label=p.get("hl_label"),
                )
                for p in f0_user_raw
                if isinstance(p, dict)
            ],
            reference=[],
        ),
        mora_breakdown=[
            MoraBreakdownItem(
                mora=m.get("mora", ""),
                index=m.get("index", 0),
                expected_hl=m.get("hl_expected"),
                detected_hl=m.get("hl_detected"),
                is_correct=not m.get("is_error", False),
                is_uncertain=m.get("is_uncertain", False),
            )
            for m in mora_timeline_raw
            if isinstance(m, dict)
        ],
        feedback=FeedbackDetail(
            main_error=feedback_rec.main_error or "",
            correction_tip=feedback_rec.correction_tip or "",
            example=feedback_rec.example or "",
            encouragement=feedback_rec.encouragement or "",
        ) if feedback_rec else None,
        skip_reason=skip_reason,
    )


# ---------------------------------------------------------------------------
# Task 7D — User feedback endpoint
# ---------------------------------------------------------------------------

class UserFeedbackRequest(BaseModel):
    is_correct: bool
    note: Optional[str] = None


class UserFeedbackResponse(BaseModel):
    status: str
    audio_id: str


@router.post(
    "/{audio_id}/feedback",
    response_model=UserFeedbackResponse,
    status_code=status.HTTP_200_OK,
    summary="Submit user feedback on word practice result (updates training pool label)",
)
async def submit_user_feedback(
    audio_id: UUID,
    body: UserFeedbackRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    get_user_audio_or_404(db, audio_id, current_user.id)

    pool_record = (
        db.query(TrainingDataPool)
        .filter(TrainingDataPool.audio_id == audio_id)
        .first()
    )

    if pool_record is None:
        # No training pool record yet (audio may have been filtered out) — still 200
        return UserFeedbackResponse(status="no_pool_record", audio_id=str(audio_id))

    if body.is_correct:
        # User confirms the pseudo_label is correct → confirm it and boost quality
        pool_record.user_confirmed_label = pool_record.pseudo_label
        pool_record.quality_score = min(1.0, (pool_record.quality_score or 0.5) * 1.2)
    else:
        # User says the detected accent type was wrong — mark label as uncertain
        pool_record.user_confirmed_label = "uncertain"
        pool_record.quality_score = max(0.0, (pool_record.quality_score or 0.5) * 0.5)

    db.commit()

    logger.info(
        "USER_FEEDBACK_SUBMITTED",
        extra={
            "extra": {
                "event": "USER_FEEDBACK_SUBMITTED",
                "audio_id": str(audio_id),
                "is_correct": body.is_correct,
                "confirmed_label": pool_record.user_confirmed_label,
            }
        },
    )
    return UserFeedbackResponse(status="updated", audio_id=str(audio_id))
