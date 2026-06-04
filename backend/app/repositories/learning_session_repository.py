from __future__ import annotations
from typing import Optional
from uuid import UUID
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.models.db_models import LearningSession

class LearningSessionRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, user_id: UUID, scenario_id: str) -> LearningSession:
        session = LearningSession(user_id=user_id, scenario_id=scenario_id, status="active", current_step_index=0)
        try:
            self.db.add(session)
            self.db.commit()
            self.db.refresh(session)
            return session
        except IntegrityError:
            self.db.rollback()
            raise

    def get_active(self, user_id: UUID, scenario_id: str) -> Optional[LearningSession]:
        return self.db.query(LearningSession).filter(
            LearningSession.user_id == user_id,
            LearningSession.scenario_id == scenario_id,
            LearningSession.status == "active"
        ).first()

    def get_by_id(self, session_id: UUID) -> Optional[LearningSession]:
        return self.db.get(LearningSession, session_id)
