"""
routers/admin.py — Admin dashboard endpoints

Endpoints:
  GET  /api/v1/admin/users          — list users (paginated)
  GET  /api/v1/admin/stats          — aggregate system stats
  GET  /api/v1/admin/model-registry — ML model registry
  POST /api/v1/admin/retrain        — trigger model retraining (stub)

All endpoints require admin access (email in ADMIN_EMAILS config).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import get_db
from app.logging.logger import get_logger
from app.models.db_models import (
    AudioRecord,
    ModelRegistry,
    ScenarioPracticeSession,
    ScoringBreakdown,
    TrainingDataPool,
    User,
)
from app.routers.auth import get_current_user

router = APIRouter()
logger = get_logger(__name__)


def require_admin(current_user=Depends(get_current_user)):
    admin_emails = {e.strip().lower() for e in settings.ADMIN_EMAILS.split(",")}
    if not current_user.email or current_user.email.lower() not in admin_emails:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"error": {"code": "FORBIDDEN", "message": "Admin access required"}},
        )
    return current_user


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class UserSummary(BaseModel):
    id: str
    email: Optional[str]
    name: Optional[str]
    jlpt_level: Optional[str]
    created_at: str


class DatasetBalance(BaseModel):
    jsut_samples: int = 402
    cv_samples: int = 1605
    learner_samples: int = 145
    training_pool_total: int = 0
    training_pool_synthetic_pct: float = 0.0


class SystemStats(BaseModel):
    total_users: int
    total_audio_records: int
    total_completed_audio: int
    total_scoring_records: int
    total_training_samples: int
    total_sessions: int
    active_sessions: int
    completed_sessions: int
    avg_overall_score: Optional[float]
    dataset_balance: DatasetBalance


class ModelRegistryItem(BaseModel):
    id: str
    model_type: str
    version: str
    accuracy: Optional[float]
    training_samples: Optional[int]
    model_path: str
    is_active: bool
    deployed_at: Optional[str]
    created_at: str


class RetrainResponse(BaseModel):
    status: str
    message: str
    samples_available: int


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get(
    "/users",
    response_model=List[UserSummary],
    status_code=status.HTTP_200_OK,
    summary="List all users",
)
async def list_users(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    current_user=Depends(require_admin),
):
    users = db.query(User).order_by(User.created_at.desc()).offset(offset).limit(limit).all()
    return [
        UserSummary(
            id=str(u.id),
            email=u.email,
            name=u.name,
            jlpt_level=u.jlpt_level,
            created_at=u.created_at.isoformat(),
        )
        for u in users
    ]


@router.get(
    "/stats",
    response_model=SystemStats,
    status_code=status.HTTP_200_OK,
    summary="Get aggregate system statistics",
)
async def get_stats(
    db: Session = Depends(get_db),
    current_user=Depends(require_admin),
):
    total_users = db.query(func.count(User.id)).scalar() or 0
    total_audio = db.query(func.count(AudioRecord.id)).scalar() or 0
    total_completed = (
        db.query(func.count(AudioRecord.id))
        .filter(AudioRecord.status.in_({"COMPLETED", "PITCH_COMPLETE", "SCORING_COMPLETE", "FEEDBACK_COMPLETE"}))
        .scalar() or 0
    )
    total_scoring = db.query(func.count(ScoringBreakdown.id)).scalar() or 0
    total_training = db.query(func.count(TrainingDataPool.id)).scalar() or 0
    avg_score_row = db.query(func.avg(ScoringBreakdown.overall_score)).scalar()
    avg_score = float(avg_score_row) if avg_score_row is not None else None

    total_sessions = db.query(func.count(ScenarioPracticeSession.id)).scalar() or 0
    active_sessions = (
        db.query(func.count(ScenarioPracticeSession.id))
        .filter(ScenarioPracticeSession.status == "active")
        .scalar()
        or 0
    )
    completed_sessions = (
        db.query(func.count(ScenarioPracticeSession.id))
        .filter(ScenarioPracticeSession.status == "completed")
        .scalar()
        or 0
    )
    scenario_avg = db.query(func.avg(ScenarioPracticeSession.overall_score)).filter(
        ScenarioPracticeSession.status == "completed"
    ).scalar()
    if scenario_avg is not None:
        avg_score = float(scenario_avg)

    pool_total = total_training
    synthetic_count = (
        db.query(func.count(TrainingDataPool.id))
        .filter(TrainingDataPool.is_synthetic.is_(True))
        .scalar()
        or 0
    )
    synthetic_pct = round((synthetic_count / pool_total) * 100, 1) if pool_total else 0.0

    return SystemStats(
        total_users=total_users,
        total_audio_records=total_audio,
        total_completed_audio=total_completed,
        total_scoring_records=total_scoring,
        total_training_samples=total_training,
        total_sessions=total_sessions,
        active_sessions=active_sessions,
        completed_sessions=completed_sessions,
        avg_overall_score=round(avg_score, 2) if avg_score is not None else None,
        dataset_balance=DatasetBalance(
            training_pool_total=pool_total,
            training_pool_synthetic_pct=synthetic_pct,
        ),
    )


@router.get(
    "/model-registry",
    response_model=List[ModelRegistryItem],
    status_code=status.HTTP_200_OK,
    summary="List ML models in the registry",
)
async def list_model_registry(
    db: Session = Depends(get_db),
    current_user=Depends(require_admin),
):
    models = db.query(ModelRegistry).order_by(ModelRegistry.created_at.desc()).all()
    return [
        ModelRegistryItem(
            id=str(m.id),
            model_type=m.model_type,
            version=m.version,
            accuracy=m.accuracy,
            training_samples=m.training_samples,
            model_path=m.model_path,
            is_active=m.is_active,
            deployed_at=m.deployed_at.isoformat() if m.deployed_at else None,
            created_at=m.created_at.isoformat(),
        )
        for m in models
    ]


@router.post(
    "/retrain",
    response_model=RetrainResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger model retraining immediately (background)",
)
async def trigger_retrain(
    current_user=Depends(require_admin),
):
    from workers.retraining_worker import retraining_worker

    samples = retraining_worker.new_real_sample_count()
    retraining_worker.trigger_now()

    logger.info(
        "ADMIN_RETRAIN_REQUESTED",
        extra={
            "extra": {
                "event": "ADMIN_RETRAIN_REQUESTED",
                "requested_by": str(current_user.id),
                "samples_available": samples,
            }
        },
    )
    return RetrainResponse(
        status="started",
        message="Retraining triggered in background. Check model_registry for results.",
        samples_available=samples,
    )


@router.get(
    "/prosody-stats",
    status_code=status.HTTP_200_OK,
    summary="Get prosody model statistics for ML visualization",
)
async def get_prosody_stats(
    current_user=Depends(require_admin),
) -> Dict[str, Any]:
    import json
    from pathlib import Path

    data_dir = Path(__file__).parent.parent.parent.parent / "data"

    mlp_path = data_dir / "models" / "prosody_mlp_results.json"
    abl_path = data_dir / "models" / "ablation_results.json"

    mlp = json.loads(mlp_path.read_text()) if mlp_path.exists() else {}
    abl = json.loads(abl_path.read_text()) if abl_path.exists() else {"experiments": []}

    exp_leakage = next(
        (e for e in abl.get("experiments", []) if "leakage" in e.get("config", "")),
        {"pearson_r": 0.9964},
    )
    exp_fixed = next(
        (e for e in abl.get("experiments", []) if "fixed" in e.get("config", "")),
        {"pearson_r": 0.2861},
    )

    return {
        "model": {
            "pearson_r": round(mlp.get("test_pearson_r", 0.2861), 4),
            "native_mean": round(mlp.get("native_mean", 0.674), 3),
            "native_std": 0.043,
            "learner_mean": round(mlp.get("learner_mean", 0.551), 3),
            "learner_std": 0.042,
            "gap": round(mlp.get("gap", 0.123), 3),
            "training_samples": mlp.get("training_samples", 1218),
        },
        "data": {
            "jsut_samples": 402,
            "cv_samples": 1605,
            "learner_samples": 145,
            "total_usable": 2007,
            "jsut_questions": 2,
            "jsut_statements": 400,
            "cv_questions": 374,
            "cv_statements": 1231,
        },
        "ablation": {
            "with_f0": {
                "pearson_r": exp_leakage.get("pearson_r", 0.9964),
                "label": "With F0 (leakage)",
                "color": "#EF4444",
            },
            "without_f0": {
                "pearson_r": exp_fixed.get("pearson_r", 0.2861),
                "label": "Without F0 (fixed)",
                "color": "#22C55E",
            },
        },
        "feature_separation": {
            "statement": {"corr": 0.811, "dtw_sim": 0.662, "pitch_range": 0.007, "slope": 0.100},
            "question": {"corr": 0.517, "dtw_sim": 0.628, "pitch_range": 0.445, "slope": 0.051},
        },
        "question_evaluator": {
            "method": "rule-based contour analysis",
            "components": [
                {"name": "rise_presence", "weight": 0.35},
                {"name": "rise_timing_match", "weight": 0.30},
                {"name": "contour_smoothness", "weight": 0.20},
                {"name": "dtw_similarity", "weight": 0.15},
                {"name": "over_exaggeration_penalty", "weight": -0.10},
            ],
            "justified_by": "Vietnamese learner L1 interference: question pitch_range 117Hz vs native 92Hz",
        },
        "pseudo_label_distribution": {
            "high_above_07": 798,
            "mid_04_to_07": 679,
            "low_below_04": 264,
        },
    }
