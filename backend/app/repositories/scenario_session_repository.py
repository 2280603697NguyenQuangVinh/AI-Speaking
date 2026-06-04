"""
scenario_session_repository.py — Persist scenario practice sessions/turns to PostgreSQL.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.db_models import ScenarioPracticeSession, ScenarioPracticeTurn


def create_db_session(
    db: Session,
    session_id: str,
    user_id: str,
    scenario_id: str,
) -> ScenarioPracticeSession:
    row = ScenarioPracticeSession(
        id=uuid.UUID(session_id),
        user_id=uuid.UUID(user_id),
        scenario_id=scenario_id,
        status="active",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def save_turn_row(db: Session, session_id: str, turn: Dict[str, Any]) -> None:
    audio_id = turn.get("audio_id")
    row = ScenarioPracticeTurn(
        id=uuid.uuid4(),
        session_id=uuid.UUID(session_id),
        exchange_index=int(turn.get("exchange_index", 0)),
        role=str(turn.get("role", "user")),
        transcript=str(turn.get("transcript", "")),
        audio_id=uuid.UUID(audio_id) if audio_id else None,
        sentence_type=turn.get("sentence_type"),
        semantic_score=turn.get("semantic_score"),
        semantic_ok=turn.get("semantic_ok"),
        semantic_feedback_vi=turn.get("semantic_feedback_vi"),
        prosody_score=turn.get("prosody_score"),
        prosody_confidence=turn.get("prosody_confidence"),
        low_confidence=bool(turn.get("low_confidence", False)),
        f0_user=turn.get("f0_user"),
        f0_reference=turn.get("f0_reference"),
        prosody_feedback_vi=turn.get("prosody_feedback_vi"),
        reference_source=turn.get("reference_source"),
        method=turn.get("method"),
        user_audio_file_url=turn.get("user_audio_file_url"),
        reference_audio_file_url=turn.get("reference_audio_file_url"),
        waveform_user=turn.get("waveform_user"),
        waveform_reference=turn.get("waveform_reference"),
    )
    db.add(row)
    db.commit()


def complete_db_session(
    db: Session,
    session_id: str,
    *,
    conversation_score: int,
    prosody_score: Optional[int],
    overall_score: int,
    overall_feedback_vi: str,
    result_json: Dict[str, Any],
) -> Optional[ScenarioPracticeSession]:
    row = (
        db.query(ScenarioPracticeSession)
        .filter(ScenarioPracticeSession.id == uuid.UUID(session_id))
        .first()
    )
    if row is None:
        return None
    row.status = "completed"
    row.conversation_score = conversation_score
    row.prosody_score = prosody_score
    row.overall_score = overall_score
    row.overall_feedback_vi = overall_feedback_vi
    row.result_json = result_json
    row.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row


def get_session_for_user(
    db: Session,
    session_id: str,
    user_id: str,
) -> Optional[ScenarioPracticeSession]:
    return (
        db.query(ScenarioPracticeSession)
        .filter(
            ScenarioPracticeSession.id == uuid.UUID(session_id),
            ScenarioPracticeSession.user_id == uuid.UUID(user_id),
        )
        .first()
    )


def list_turn_rows(db: Session, session_id: str) -> List[ScenarioPracticeTurn]:
    return (
        db.query(ScenarioPracticeTurn)
        .filter(ScenarioPracticeTurn.session_id == uuid.UUID(session_id))
        .order_by(ScenarioPracticeTurn.exchange_index, ScenarioPracticeTurn.created_at)
        .all()
    )


def count_sessions(db: Session) -> Dict[str, int]:
    total = db.query(ScenarioPracticeSession).count()
    active = (
        db.query(ScenarioPracticeSession)
        .filter(ScenarioPracticeSession.status == "active")
        .count()
    )
    completed = (
        db.query(ScenarioPracticeSession)
        .filter(ScenarioPracticeSession.status == "completed")
        .count()
    )
    return {"total_sessions": total, "active_sessions": active, "completed_sessions": completed}
