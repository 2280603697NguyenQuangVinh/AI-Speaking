from __future__ import annotations
from datetime import date
from typing import List
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.db_models import FeatureRecord, UserDailyStat


class StatsRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_last_7_days_scores(self, user_id: UUID) -> List[tuple[date, float]]:
        stmt = (
            select(FeatureRecord.created_at, FeatureRecord.score)
            .where(FeatureRecord.user_id == user_id)
            .order_by(FeatureRecord.created_at.desc())
            .limit(7)
        )
        rows = self.db.execute(stmt).all()
        return [(r[0].date(), float(r[1])) for r in rows if r[1] is not None]

    def upsert_daily_stat(
        self,
        user_id: UUID,
        day: date,
        avg_score_7d: float | None,
        consistency_score: float | None,
        engagement_score: float | None,
        churn_signal: float | None,
    ) -> UserDailyStat:
        stat = (
            self.db.query(UserDailyStat)
            .filter(UserDailyStat.user_id == user_id, UserDailyStat.date == day)
            .one_or_none()
        )
        if stat is None:
            stat = UserDailyStat(
                user_id=user_id,
                date=day,
                avg_score_7d=avg_score_7d,
                consistency_score=consistency_score,
                engagement_score=engagement_score,
                churn_signal=churn_signal,
            )
            self.db.add(stat)
        else:
            stat.avg_score_7d = avg_score_7d
            stat.consistency_score = consistency_score
            stat.engagement_score = engagement_score
            stat.churn_signal = churn_signal

        self.db.commit()
        self.db.refresh(stat)
        return stat

