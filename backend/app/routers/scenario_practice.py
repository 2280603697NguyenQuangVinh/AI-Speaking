"""
routers/scenario_practice.py — Chức năng 3: Luyện giao tiếp theo kịch bản

Endpoints:
  GET  /api/v1/scenarios/                             — list scenarios
  GET  /api/v1/scenarios/{id}                         — get scenario detail
  POST /api/v1/scenarios/{id}/sessions                — create session
  POST /api/v1/scenarios/sessions/{session_id}/chat  — send message (Ollama)
  POST /api/v1/scenarios/sessions/{session_id}/done  — finish + score (Ollama)
  GET  /api/v1/scenarios/sessions/{session_id}/result — session result (DB)
"""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.core.minio_client import presigned_audio_url
from app.logging.logger import get_logger
from app.repositories.scenario_session_repository import get_session_for_user, list_turn_rows
from app.routers.auth import get_current_user
from app.services import conversation_service

router = APIRouter()
logger = get_logger(__name__)

SCENARIOS_DIR = Path(__file__).parent.parent.parent / "data" / "scenarios"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_SAFE_SCENARIO_ID = re.compile(r"^[A-Za-z0-9_-]+$")


def _load_scenario_file(scenario_id: str) -> Dict[str, Any]:
    if not _SAFE_SCENARIO_ID.match(scenario_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_SCENARIO_ID", "message": "Invalid scenario ID format"}},
        )
    path = (SCENARIOS_DIR / f"{scenario_id}.json").resolve()
    if not str(path).startswith(str(SCENARIOS_DIR.resolve())):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"error": {"code": "INVALID_SCENARIO_ID", "message": "Invalid scenario ID"}},
        )
    if not path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "SCENARIO_NOT_FOUND", "message": f"Scenario '{scenario_id}' not found"}},
        )
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ScenarioSummary(BaseModel):
    id: str
    title_vi: str
    level: str
    group: str
    visual_type: str
    llm_speaks_first: bool
    timer_seconds: Optional[int]


class RuntimeDisplay(BaseModel):
    user_destination:    Optional[str] = None
    user_starting_point: Optional[str] = None
    user_order:          Optional[str] = None
    map_image:           Optional[str] = None
    menu_image:          Optional[str] = None


class CreateSessionResponse(BaseModel):
    session_id: str
    scene_intro: List[Dict[str, Any]]
    llm_opening_line: Optional[str] = None
    runtime_display: Optional[RuntimeDisplay] = None


class ChatRequest(BaseModel):
    message: str
    audio_id: Optional[str] = None


class OpeningScore(BaseModel):
    score: int
    feedback_vi: str


class TurnFeedbackOut(BaseModel):
    semantic_score: float
    semantic_ok: bool
    semantic_feedback_vi: str
    prosody_score: Optional[float] = None
    prosody_feedback_vi: str = ""
    low_confidence: bool = False
    sentence_type: str = "statement"


class ChatResponse(BaseModel):
    reply: str
    opening_score: Optional[OpeningScore]
    session_status: str
    timer_expired: bool
    turn_feedback: Optional[TurnFeedbackOut] = None


class DoneRequest(BaseModel):
    user_input: Optional[str] = None


class CriteriaScore(BaseModel):
    criteria: str
    score: int
    max_score: int
    feedback_vi: str


class ProsodyTurn(BaseModel):
    turn: int
    transcript: str
    sentence_type: str
    method: str
    score: Optional[float]
    confidence: float
    low_confidence: bool
    feedback_vi: str


class ProsodyReport(BaseModel):
    overall_prosody_score: Optional[float]
    confidence: float
    per_turn: List[Dict[str, Any]]
    summary_feedback: str


class TurnResult(BaseModel):
    turn: int
    transcript: str
    expected_transcript: Optional[str] = None
    asr_similarity: Optional[float] = None
    asr_warning: bool = False
    sentence_type: str
    semantic_score: Optional[float] = None
    semantic_ok: Optional[bool] = None
    semantic_feedback_vi: str = ""
    prosody_score: Optional[float] = None
    confidence: float = 0.0
    low_confidence: bool = False
    f0_user: List[float] = []
    f0_reference: List[float] = []
    feedback_vi: str = ""
    reference_source: Optional[str] = None
    method: Optional[str] = None
    user_audio_url: Optional[str] = None
    reference_audio_url: Optional[str] = None
    waveform_user: List[float] = []
    waveform_reference: List[float] = []


class DoneResponse(BaseModel):
    total_score: int
    conversation_score: int
    prosody_score: Optional[int] = None
    overall_score: int
    criteria_scores: List[CriteriaScore]
    overall_feedback_vi: str
    prosody_report: Optional[ProsodyReport] = None
    per_turn: List[TurnResult] = []
    asr_quality: Optional[Dict[str, Any]] = None


def _map_turn(t: Dict[str, Any]) -> TurnResult:
    file_url = t.get("user_audio_file_url")
    user_url = presigned_audio_url(file_url) if file_url else None
    ref_file = t.get("reference_audio_file_url")
    ref_url = t.get("reference_audio_url")
    if not ref_url and ref_file:
        ref_url = presigned_audio_url(ref_file)
    return TurnResult(
        turn=int(t.get("turn", 0)),
        transcript=str(t.get("transcript", "")),
        expected_transcript=t.get("expected_transcript"),
        asr_similarity=t.get("asr_similarity"),
        asr_warning=bool(t.get("asr_warning", False)),
        sentence_type=str(t.get("sentence_type", "statement")),
        semantic_score=t.get("semantic_score"),
        semantic_ok=t.get("semantic_ok"),
        semantic_feedback_vi=str(t.get("semantic_feedback_vi", "")),
        prosody_score=t.get("prosody_score"),
        confidence=float(t.get("confidence", 0.0)),
        low_confidence=bool(t.get("low_confidence", False)),
        f0_user=list(t.get("f0_user", [])),
        f0_reference=list(t.get("f0_reference", [])),
        feedback_vi=str(t.get("feedback_vi", "")),
        reference_source=t.get("reference_source"),
        method=t.get("method"),
        user_audio_url=user_url,
        reference_audio_url=ref_url,
        waveform_user=list(t.get("waveform_user", [])),
        waveform_reference=list(t.get("waveform_reference", [])),
    )


def _map_prosody_report(report: Optional[Dict[str, Any]]) -> Optional[ProsodyReport]:
    if not report:
        return None
    fe_turns: List[Dict[str, Any]] = []
    for t in report.get("per_turn", []):
        fe_turns.append({
            "turn": t.get("turn", 0),
            "transcript": t.get("transcript", ""),
            "sentence_type": t.get("sentence_type", "statement"),
            "method": t.get("method", "unknown"),
            "score": t.get("prosody_score"),
            "confidence": t.get("confidence", 0.0),
            "low_confidence": t.get("low_confidence", False),
            "f0_user": t.get("f0_user", []),
            "f0_reference": t.get("f0_reference", []),
            "feedback_vi": t.get("feedback_vi", ""),
        })
    return ProsodyReport(
        overall_prosody_score=report.get("overall_prosody_score"),
        confidence=float(report.get("confidence", 0.0)),
        per_turn=fe_turns,
        summary_feedback=str(report.get("summary_feedback", "")),
    )


def _session_result_to_response(result) -> DoneResponse:
    per_turn = [_map_turn(t) for t in result.per_turn]
    return DoneResponse(
        total_score=result.total_score,
        conversation_score=result.conversation_score,
        prosody_score=result.prosody_score,
        overall_score=result.overall_score,
        criteria_scores=[
            CriteriaScore(
                criteria=cs.criteria,
                score=cs.score,
                max_score=cs.max_score,
                feedback_vi=cs.feedback_vi,
            )
            for cs in result.criteria_scores
        ],
        overall_feedback_vi=result.overall_feedback_vi,
        prosody_report=_map_prosody_report(result.prosody_report),
        per_turn=per_turn,
        asr_quality=getattr(result, "asr_quality", None),
    )


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/",
    response_model=List[ScenarioSummary],
    status_code=status.HTTP_200_OK,
    summary="List all available scenarios",
)
async def list_scenarios():
    summaries: List[ScenarioSummary] = []
    if not SCENARIOS_DIR.exists():
        return summaries

    for path in sorted(SCENARIOS_DIR.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            summaries.append(
                ScenarioSummary(
                    id=data["id"],
                    title_vi=data["title_vi"],
                    level=data["level"],
                    group=data["group"],
                    visual_type=data.get("visual", {}).get("type", "map"),
                    llm_speaks_first=data.get("llm_speaks_first", False),
                    timer_seconds=data.get("timer_seconds"),
                )
            )
        except Exception as exc:
            logger.warning(
                "SCENARIO_LOAD_ERROR",
                extra={"extra": {"file": str(path), "error": str(exc)}},
            )
    return summaries


@router.post(
    "/sessions/{session_id}/chat",
    response_model=ChatResponse,
    status_code=status.HTTP_200_OK,
    summary="Send a message in a scenario session",
)
async def chat(
    session_id: str,
    body: ChatRequest,
    current_user=Depends(get_current_user),
):
    result = await conversation_service.chat(
        session_id=session_id,
        message=body.message,
        audio_id=body.audio_id,
    )

    if result.session_status == "error":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "SESSION_NOT_FOUND", "message": "Session not found or expired"}},
        )

    tf = result.turn_feedback
    return ChatResponse(
        reply=result.reply,
        opening_score=OpeningScore(
            score=result.opening_score.score,
            feedback_vi=result.opening_score.feedback_vi,
        ) if result.opening_score else None,
        session_status=result.session_status,
        timer_expired=result.timer_expired,
        turn_feedback=TurnFeedbackOut(
            semantic_score=tf.semantic_score,
            semantic_ok=tf.semantic_ok,
            semantic_feedback_vi=tf.semantic_feedback_vi,
            prosody_score=tf.prosody_score,
            prosody_feedback_vi=tf.prosody_feedback_vi,
            low_confidence=tf.low_confidence,
            sentence_type=tf.sentence_type,
        ) if tf else None,
    )


@router.post(
    "/sessions/{session_id}/done",
    response_model=DoneResponse,
    status_code=status.HTTP_200_OK,
    summary="Finish a scenario session and receive score",
)
async def done(
    session_id: str,
    body: DoneRequest,
    current_user=Depends(get_current_user),
):
    result = await conversation_service.finish_session(
        session_id=session_id,
        user_input=body.user_input,
    )

    logger.info(
        "SCENARIO_SESSION_DONE",
        extra={
            "extra": {
                "event": "SCENARIO_SESSION_DONE",
                "session_id": session_id,
                "overall_score": result.overall_score,
            }
        },
    )

    return _session_result_to_response(result)


@router.get(
    "/sessions/{session_id}/result",
    response_model=DoneResponse,
    status_code=status.HTTP_200_OK,
    summary="Get persisted result for a completed scenario session",
)
async def get_session_result(
    session_id: str,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    row = get_session_for_user(db, session_id, str(current_user.id))
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "SESSION_NOT_FOUND", "message": "Session not found"}},
        )
    if row.status != "completed" or not row.result_json:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"error": {"code": "RESULT_NOT_READY", "message": "Session chưa hoàn thành hoặc chưa có kết quả"}},
        )

    stored = row.result_json
    per_turn_raw = stored.get("per_turn", [])
    if not per_turn_raw:
        for t in list_turn_rows(db, session_id):
            if t.role != "user":
                continue
            per_turn_raw.append({
                "turn": t.exchange_index,
                "transcript": t.transcript,
                "expected_transcript": None,
                "asr_similarity": None,
                "asr_warning": False,
                "sentence_type": t.sentence_type or "statement",
                "semantic_score": t.semantic_score,
                "semantic_ok": t.semantic_ok,
                "semantic_feedback_vi": t.semantic_feedback_vi or "",
                "prosody_score": t.prosody_score,
                "confidence": t.prosody_confidence or 0.0,
                "low_confidence": t.low_confidence,
                "f0_user": t.f0_user or [],
                "f0_reference": t.f0_reference or [],
                "feedback_vi": t.prosody_feedback_vi or "",
                "reference_source": t.reference_source,
                "method": t.method,
                "user_audio_file_url": t.user_audio_file_url,
                "reference_audio_file_url": t.reference_audio_file_url,
                "reference_audio_url": (
                    presigned_audio_url(t.reference_audio_file_url)
                    if t.reference_audio_file_url
                    else None
                ),
                "waveform_user": t.waveform_user or [],
                "waveform_reference": t.waveform_reference or [],
            })

    from types import SimpleNamespace

    criteria = [SimpleNamespace(**cs) for cs in stored.get("criteria_scores", [])]
    fake_result = SimpleNamespace(
        total_score=row.conversation_score or 0,
        conversation_score=row.conversation_score or 0,
        prosody_score=row.prosody_score,
        overall_score=row.overall_score or 0,
        criteria_scores=criteria,
        overall_feedback_vi=row.overall_feedback_vi or "",
        per_turn=per_turn_raw,
        prosody_report=stored.get("prosody_report"),
        asr_quality=stored.get("asr_quality"),
    )
    return _session_result_to_response(fake_result)


@router.get(
    "/{scenario_id}",
    status_code=status.HTTP_200_OK,
    summary="Get full scenario definition",
)
async def get_scenario(scenario_id: str) -> Dict[str, Any]:
    return _load_scenario_file(scenario_id)


@router.post(
    "/{scenario_id}/sessions",
    response_model=CreateSessionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new scenario practice session",
)
async def create_session(
    scenario_id: str,
    current_user=Depends(get_current_user),
):
    _load_scenario_file(scenario_id)  # validate exists before generating session_id

    session_id = str(uuid.uuid4())
    result = conversation_service.start_session(
        scenario_id=scenario_id,
        session_id=session_id,
        user_id=str(current_user.id),
    )

    logger.info(
        "SCENARIO_SESSION_CREATED",
        extra={
            "extra": {
                "event": "SCENARIO_SESSION_CREATED",
                "session_id": session_id,
                "scenario_id": scenario_id,
                "user_id": str(current_user.id),
            }
        },
    )
    rd = result.get("runtime_display") or {}
    return CreateSessionResponse(
        session_id=session_id,
        scene_intro=result["scene_intro"],
        llm_opening_line=result.get("llm_opening_line"),
        runtime_display=RuntimeDisplay(**rd) if rd else None,
    )
