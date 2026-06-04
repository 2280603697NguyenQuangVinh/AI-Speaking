from __future__ import annotations
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.db_models import AudioRecord


class AudioRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(
        self,
        user_id: UUID,
        file_url: str,
        status: str,
        duration: float | None,
        size_bytes: int | None,
        sample_rate: int | None,
        language: str | None,
        transcript: str | None,
    ) -> AudioRecord:
        record = AudioRecord(
            user_id=user_id,
            file_url=file_url,
            status=status,
            duration=duration,
            size_bytes=size_bytes,
            sample_rate=sample_rate,
            language=language,
            transcript=transcript,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def get(self, audio_id: UUID) -> Optional[AudioRecord]:
        return self.db.get(AudioRecord, audio_id)

