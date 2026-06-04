"""
routers/users.py — User profile, progress, history
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.core.dependencies import get_db
from app.logging.logger import get_logger
from app.models.db_models import ScenarioPracticeSession, UserDailyStat
from app.routers.auth import get_current_user

SCENARIOS_DIR = Path(__file__).parent.parent.parent / "data" / "scenarios"
_SCENARIO_TITLE_CACHE: dict[str, str] = {}

router = APIRouter()
logger = get_logger(__name__)


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class ProfileResponse(BaseModel):
    id: UUID
    email: Optional[str]
    displayName: Optional[str]
    jlptLevel: Optional[str]
    avatarUrl: Optional[str]

    model_config = {"from_attributes": True}


class UpdateProfileRequest(BaseModel):
    displayName: Optional[str] = None
    jlptLevel: Optional[str] = None


class DailyStatItem(BaseModel):
    date: str
    score: Optional[float]
    sessions: int


class HistoryItem(BaseModel):
    session_id: str
    scenario_id: str
    scenario_title_vi: Optional[str] = None
    status: str
    overall_score: Optional[int] = None
    conversation_score: Optional[int] = None
    prosody_score: Optional[int] = None
    created_at: str


def _scenario_title(scenario_id: str) -> str:
    if scenario_id in _SCENARIO_TITLE_CACHE:
        return _SCENARIO_TITLE_CACHE[scenario_id]
    path = SCENARIOS_DIR / f"{scenario_id}.json"
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            title = str(data.get("title_vi", scenario_id))
            _SCENARIO_TITLE_CACHE[scenario_id] = title
            return title
        except (json.JSONDecodeError, OSError):
            pass
    return scenario_id


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/profile", response_model=ProfileResponse)
async def get_profile(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return ProfileResponse(
        id=current_user.id,
        email=current_user.email,
        displayName=current_user.name,
        jlptLevel=current_user.jlpt_level,
        avatarUrl=current_user.avatar_url,
    )


@router.put("/profile", response_model=ProfileResponse)
async def update_profile(
    body: UpdateProfileRequest,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    from app.models.db_models import User
    user = db.query(User).filter(User.id == current_user.id).first()
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if body.displayName is not None:
        user.name = body.displayName
    if body.jlptLevel is not None:
        user.jlpt_level = body.jlptLevel
    db.commit()
    db.refresh(user)
    logger.info("USER_PROFILE_UPDATED", extra={"extra": {"user_id": str(user.id)}})
    return ProfileResponse(
        id=user.id,
        email=user.email,
        displayName=user.name,
        jlptLevel=user.jlpt_level,
        avatarUrl=user.avatar_url,
    )


@router.get("/progress", response_model=List[DailyStatItem])
async def get_progress(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    rows = (
        db.query(UserDailyStat)
        .filter(
            UserDailyStat.user_id == current_user.id,
            UserDailyStat.created_at >= cutoff,
        )
        .order_by(UserDailyStat.date)
        .all()
    )
    return [
        DailyStatItem(
            date=str(row.date),
            score=float(row.avg_score_7d) if row.avg_score_7d is not None else None,
            sessions=1,
        )
        for row in rows
    ]


@router.get("/history", response_model=List[HistoryItem])
async def get_history(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    sessions = (
        db.query(ScenarioPracticeSession)
        .filter(ScenarioPracticeSession.user_id == current_user.id)
        .order_by(desc(ScenarioPracticeSession.started_at))
        .limit(20)
        .all()
    )

    return [
        HistoryItem(
            session_id=str(s.id),
            scenario_id=s.scenario_id,
            scenario_title_vi=_scenario_title(s.scenario_id),
            status=s.status,
            overall_score=s.overall_score,
            conversation_score=s.conversation_score,
            prosody_score=s.prosody_score,
            created_at=s.started_at.isoformat() if s.started_at else "",
        )
        for s in sessions
    ]
