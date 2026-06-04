from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.db_models import ProcessingMetric


class MetricsRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        audio_id: Optional[UUID],
        asr_latency_ms: Optional[int],
        feature_latency_ms: Optional[int],
        total_latency_ms: Optional[int],
        success_flag: bool,
        error_type: Optional[str],
    ) -> ProcessingMetric:
        record = ProcessingMetric(
            audio_id=audio_id,
            asr_latency_ms=asr_latency_ms,
            feature_latency_ms=feature_latency_ms,
            total_latency_ms=total_latency_ms,
            success_flag=success_flag,
            error_type=error_type,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

