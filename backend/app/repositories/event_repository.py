from sqlalchemy.orm import Session

from app.models.db_models import EventLog


class EventRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, user_id, event_type: str, metadata: dict, timestamp) -> EventLog:
        record = EventLog(
            user_id=user_id,
            event_type=event_type,
            event_metadata=metadata,
            timestamp=timestamp,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

