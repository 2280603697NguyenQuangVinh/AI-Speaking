from __future__ import annotations
from typing import Optional, List
from sqlalchemy.orm import Session
from app.models.db_models import Scenario

class ScenarioRepository:
    def __init__(self, db: Session):
        self.db = db

    def get(self, scenario_id: str) -> Optional[Scenario]:
        return self.db.get(Scenario, scenario_id)

    def list(self, limit: int = 20, offset: int = 0, level: Optional[str] = None) -> List[Scenario]:
        query = self.db.query(Scenario)
        if level:
            query = query.filter(Scenario.level == level)
        return query.offset(offset).limit(limit).all()

    def count(self) -> int:
        return self.db.query(Scenario).count()

    def upsert(self, scenario_data: dict) -> Scenario:
        scenario = self.db.get(Scenario, scenario_data["id"])
        if scenario:
            for k, v in scenario_data.items():
                setattr(scenario, k, v)
        else:
            scenario = Scenario(**scenario_data)
            self.db.add(scenario)
        self.db.commit()
        self.db.refresh(scenario)
        return scenario
