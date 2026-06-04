from sqlalchemy.orm import Session
from uuid import UUID
from app.models.db_models import SessionMessage

class MessageRepository:
    def __init__(self, db: Session):
        self.db = db

    def add_message(self, session_id: UUID, step_index: int, role: str, content: str, is_step_complete: bool = False, score: float = None) -> SessionMessage:
        msg = SessionMessage(
            session_id=session_id,
            step_index=step_index,
            role=role,
            content=content,
            is_step_complete=is_step_complete,
            score=score
        )
        self.db.add(msg)
        self.db.commit()
        self.db.refresh(msg)
        return msg

    def list_by_session(self, session_id: UUID) -> list[SessionMessage]:
        return (
            self.db.query(SessionMessage)
            .filter(SessionMessage.session_id == session_id)
            .order_by(SessionMessage.created_at.asc())
            .all()
        )
