from uuid import UUID

from sqlalchemy.orm import Session

from app.models.db_models import FeatureRecord


class FeatureRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        audio_id: UUID,
        user_id: UUID,
        feature_vector: dict,
        normalized_feature_vector: dict,
        score: float,
        level: str,
    ) -> FeatureRecord:
        record = FeatureRecord(
            audio_id=audio_id,
            user_id=user_id,
            feature_vector=feature_vector,
            normalized_feature_vector=normalized_feature_vector,
            score=score,
            level=level,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

