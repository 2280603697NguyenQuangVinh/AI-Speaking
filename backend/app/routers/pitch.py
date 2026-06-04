"""
routers/pitch.py — Workstream 3C + 4C

Endpoints:
  POST /api/v1/pitch/analyze                    — trigger pitch + scoring pipeline
  GET  /api/v1/pitch/{audio_id}/scoring         — get scoring breakdown
  GET  /api/v1/pitch/{audio_id}/analysis        — get pitch analysis detail
  GET  /api/v1/pitch/{audio_id}/feedback        — get LLM feedback
  GET  /api/v1/pitch/{analysis_id}/visualization — get cached visualization payload
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.core.queue import PITCH_QUEUE, enqueue
from app.logging.logger import get_logger
from app.models.db_models import AudioRecord, LLMFeedbackRecord, PitchAnalysisRecord, ScoringBreakdown
from app.routers.auth import get_current_user
from app.services.visualization_service import generate_visualization

router = APIRouter()
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Request / Response schemas
# ---------------------------------------------------------------------------

class AnalyzePitchRequest(BaseModel):
    audio_id: UUID
    transcript: Optional[str] = None          # optional override over ASR transcript
    word_start_ms: Optional[float] = None
    word_end_ms: Optional[float] = None


class AnalyzePitchResponse(BaseModel):
    status: str                             # "queued" | "processing" | "complete" | "skipped"
    audio_id: UUID
    pitch_analysis_id: Optional[UUID] = None
    message: str


class ComponentDetail(BaseModel):
    score: float
    norm: float
    weight: float
    contrib: float


class ScoringBreakdownResponse(BaseModel):
    audio_id: UUID
    overall_score: float
    breakdown: Dict[str, ComponentDetail]
    penalty_applied: bool
    pitch_was_skipped: bool
    created_at: str                         # ISO timestamp


class PitchAnalysisDetailResponse(BaseModel):
    audio_id: UUID
    word: Optional[str]
    reading: Optional[str]
    detected_accent_type: Optional[str]
    expected_accent_type: Optional[str]
    detected_hl_pattern: List[str]
    expected_hl_pattern: List[str]
    match_percent: Optional[float]
    pitch_score: Optional[float]
    mora_errors: List[Any]
    skip_reason: Optional[str]
    created_at: str                         # ISO timestamp


class FeedbackResponse(BaseModel):
    audio_id: UUID
    main_error: str
    correction_tip: str
    example: str
    encouragement: str
    improvement_score: int
    source: str                             # "llm" or "template"
    created_at: str                         # ISO timestamp


class F0ContourPoint(BaseModel):
    time_ms: float
    f0_hz: Optional[float]
    hl_label: Optional[str]


class MoraTimelineItem(BaseModel):
    mora: str
    index: int
    start_ms: float
    end_ms: float
    hl_expected: Optional[str]
    hl_detected: Optional[str]
    is_error: bool
    is_uncertain: bool


class ErrorHighlightItem(BaseModel):
    mora_index: int
    type: str
    severity: str


class VisualizationResponse(BaseModel):
    audio_id: UUID
    analysis_id: UUID
    waveform_data: List[float]
    f0_contour: List[F0ContourPoint]
    mora_timeline: List[MoraTimelineItem]
    error_highlights: List[ErrorHighlightItem]
    pitch_skipped: bool = False
    skip_reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_hl_pattern(pattern_str: str | None) -> list[str]:
    """Convert stored 'H-L-H' string back to list ['H', 'L', 'H']."""
    if not pattern_str:
        return []
    return [tok for tok in pattern_str.split("-") if tok]


# ---------------------------------------------------------------------------
# Endpoint 1: POST /analyze
# ---------------------------------------------------------------------------

@router.post(
    "/analyze",
    response_model=AnalyzePitchResponse,
    status_code=status.HTTP_200_OK,
    summary="Trigger pitch + scoring analysis for an audio record",
)
async def trigger_pitch_analysis(
    body: AnalyzePitchRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Logic:
    - Verify audio exists and status is COMPLETED or PITCH_COMPLETE or SCORING_COMPLETE
    - If pitch_analysis_records already exists → return status="complete"
    - Otherwise → enqueue pitch_jobs → return status="queued"
    """
    audio = db.get(AudioRecord, body.audio_id)
    if audio is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "AUDIO_NOT_FOUND", "message": "Audio record not found"}},
        )

    allowed_statuses = {"COMPLETED", "PITCH_COMPLETE", "SCORING_COMPLETE", "FEEDBACK_COMPLETE"}
    if audio.status not in allowed_statuses:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "error": {
                    "code": "AUDIO_NOT_READY",
                    "message": f"Audio status must be one of {allowed_statuses}, got '{audio.status}'",
                }
            },
        )

    # Check for existing pitch analysis record
    existing = (
        db.query(PitchAnalysisRecord)
        .filter(PitchAnalysisRecord.audio_id == body.audio_id)
        .first()
    )
    if existing is not None:
        return AnalyzePitchResponse(
            status="complete",
            audio_id=body.audio_id,
            pitch_analysis_id=existing.id,
            message="Pitch analysis already exists for this audio",
        )

    # Determine timestamps
    transcript = body.transcript or audio.transcript or ""
    word_start_ms = body.word_start_ms if body.word_start_ms is not None else 0.0
    word_end_ms = (
        body.word_end_ms
        if body.word_end_ms is not None
        else float(audio.duration or 0.0) * 1000.0
    )

    # Enqueue pitch job — scoring_worker will follow automatically via pitch_worker
    enqueue(
        PITCH_QUEUE,
        {
            "audio_id": str(body.audio_id),
            "user_id": str(audio.user_id),
            "local_path": audio.file_url,   # workers resolve the stored path
            "transcript": transcript,
            "word_timestamps": [
                {"start_ms": word_start_ms, "end_ms": word_end_ms}
            ],
        },
    )

    logger.info(
        "PITCH_ANALYSIS_QUEUED",
        extra={
            "extra": {
                "event": "PITCH_ANALYSIS_QUEUED",
                "audio_id": str(body.audio_id),
            }
        },
    )

    return AnalyzePitchResponse(
        status="queued",
        audio_id=body.audio_id,
        pitch_analysis_id=None,
        message="Pitch analysis job has been queued",
    )


# ---------------------------------------------------------------------------
# Endpoint 2: GET /{audio_id}/scoring
# ---------------------------------------------------------------------------

@router.get(
    "/{audio_id}/scoring",
    response_model=ScoringBreakdownResponse,
    status_code=status.HTTP_200_OK,
    summary="Get scoring breakdown for an audio record",
)
async def get_scoring_breakdown(
    audio_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Returns the full scoring breakdown from scoring_breakdowns table.
    404 if scoring not yet complete.
    """
    record = (
        db.query(ScoringBreakdown)
        .filter(ScoringBreakdown.audio_id == audio_id)
        .order_by(ScoringBreakdown.created_at.desc())
        .first()
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "SCORING_NOT_FOUND",
                    "message": "Scoring not yet complete for this audio",
                }
            },
        )

    weights_json: dict = record.weights_json or {}

    def _f(key: str, default: float = 0.0) -> float:
        return float(weights_json.get(key, default))

    breakdown = {
        "pitch": ComponentDetail(
            score=_f("pitch_rule_score_raw"),
            norm=_f("pitch_norm"),
            weight=0.40,
            contrib=_f("pitch_contrib"),
        ),
        "dolphin": ComponentDetail(
            score=_f("dolphin_soe_raw"),
            norm=_f("dolphin_norm"),
            weight=0.30,
            contrib=_f("dolphin_contrib"),
        ),
        "fluency": ComponentDetail(
            score=_f("fluency_score_raw"),
            norm=_f("fluency_norm"),
            weight=0.20,
            contrib=_f("fluency_contrib"),
        ),
        "asr": ComponentDetail(
            score=_f("asr_avg_logprob_raw"),
            norm=_f("asr_norm"),
            weight=0.10,
            contrib=_f("asr_contrib"),
        ),
    }

    return ScoringBreakdownResponse(
        audio_id=audio_id,
        overall_score=float(record.overall_score or 0.0),
        breakdown=breakdown,
        penalty_applied=bool(weights_json.get("penalty_applied", False)),
        pitch_was_skipped=bool(weights_json.get("pitch_was_skipped", False)),
        created_at=record.created_at.isoformat(),
    )


# ---------------------------------------------------------------------------
# Endpoint 3: GET /{audio_id}/analysis
# ---------------------------------------------------------------------------

@router.get(
    "/{audio_id}/analysis",
    response_model=PitchAnalysisDetailResponse,
    status_code=status.HTTP_200_OK,
    summary="Get pitch analysis detail for an audio record",
)
async def get_pitch_analysis_detail(
    audio_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Returns detailed pitch analysis from pitch_analysis_records.
    404 if no analysis record exists yet.
    """
    record = (
        db.query(PitchAnalysisRecord)
        .filter(PitchAnalysisRecord.audio_id == audio_id)
        .order_by(PitchAnalysisRecord.created_at.desc())
        .first()
    )
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "PITCH_ANALYSIS_NOT_FOUND",
                    "message": "No pitch analysis record found for this audio",
                }
            },
        )

    error_details: dict = record.error_details_json or {}
    mora_errors: list = error_details.get("mora_errors", [])
    skip_reason: str | None = error_details.get("skip_reason")

    return PitchAnalysisDetailResponse(
        audio_id=audio_id,
        word=record.transcript,
        reading=record.normalized_reading,
        detected_accent_type=record.detected_accent_type,
        expected_accent_type=record.expected_accent_type,
        detected_hl_pattern=_parse_hl_pattern(record.detected_hl_pattern),
        expected_hl_pattern=_parse_hl_pattern(record.expected_hl_pattern),
        match_percent=record.match_percent,
        pitch_score=record.pitch_score,
        mora_errors=mora_errors,
        skip_reason=skip_reason,
        created_at=record.created_at.isoformat(),
    )


# ---------------------------------------------------------------------------
# Endpoint 4: GET /{audio_id}/feedback
# ---------------------------------------------------------------------------

@router.get(
    "/{audio_id}/feedback",
    response_model=FeedbackResponse,
    status_code=200,
    summary="Get LLM feedback for an audio record",
)
async def get_feedback(
    audio_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Returns LLM (or template fallback) feedback from llm_feedback_records.
    404 if feedback not yet generated.
    """
    record = (
        db.query(LLMFeedbackRecord)
        .filter(LLMFeedbackRecord.audio_id == audio_id)
        .order_by(LLMFeedbackRecord.created_at.desc())
        .first()
    )
    if record is None:
        raise HTTPException(
            status_code=404,
            detail={
                "error": {
                    "code": "FEEDBACK_NOT_FOUND",
                    "message": "Feedback not yet complete for this audio",
                }
            },
        )

    return FeedbackResponse(
        audio_id=audio_id,
        main_error=record.main_error or "",
        correction_tip=record.correction_tip or "",
        example=record.example or "",
        encouragement=record.encouragement or "",
        improvement_score=int(record.improvement_score or 0),
        source=record.source or "template",
        created_at=record.created_at.isoformat(),
    )


# ---------------------------------------------------------------------------
# Endpoint 5: GET /{analysis_id}/visualization
# ---------------------------------------------------------------------------

@router.get(
    "/{analysis_id}/visualization",
    response_model=VisualizationResponse,
    status_code=status.HTTP_200_OK,
    summary="Get cached visualization payload for a pitch analysis record",
)
async def get_visualization(
    analysis_id: UUID,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    """
    Returns visualization payload built only from cached pitch analysis data
    plus the stored audio object for waveform rendering.
    404 if the analysis record or linked audio record does not exist.
    """
    analysis_record = db.get(PitchAnalysisRecord, analysis_id)
    if analysis_record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "PITCH_ANALYSIS_NOT_FOUND",
                    "message": "No pitch analysis record found for this analysis_id",
                }
            },
        )

    audio_record = db.get(AudioRecord, analysis_record.audio_id)
    if audio_record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={
                "error": {
                    "code": "AUDIO_NOT_FOUND",
                    "message": "Audio record linked to this analysis was not found",
                }
            },
        )

    payload = generate_visualization(
        audio_path=audio_record.file_url,
        analysis_record=analysis_record,
    )
    return VisualizationResponse(**payload)
