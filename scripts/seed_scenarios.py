import sys
import json
from pathlib import Path

# Add backend to PYTHONPATH so imports work
ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND if BACKEND.exists() else ROOT))

from app.core.db import engine
from sqlalchemy.orm import sessionmaker
from app.repositories.scenario_repository import ScenarioRepository
from app.models.db_models import Scenario, Base

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# FE AI scenarios mock (stripped to essentials for DB seed)
# Copying exactly the shape needed
aiScenariosData = [
  {
    "id": "restaurant-order-n5",
    "title": "Đặt món ở nhà hàng",
    "title_ja": "レストランで注文",
    "level": "N5",
    "category": "Dining",
    "description": "Luyện tập đặt món ăn cơ bản tại nhà hàng Nhật Bản",
    "context": "Bạn đang ngồi tại một nhà hàng gia đình ấm cúng ở Tokyo. Menu có những món ăn đơn giản và phổ biến. Nhân viên phục vụ rất thân thiện và kiên nhẫn.",
    "background_image": "linear-gradient(135deg, #FFE8A3 0%, #A8D8EA 100%)",
    "ai_role": "Nhân viên phục vụ thân thiện",
    "user_role": "Khách hàng mới đến Nhật",
    "objectives": [
      "Chào hỏi lịch sự với nhân viên",
      "Đặt món ăn yêu thích",
      "Hỏi về đồ uống",
      "Cảm ơn và kết thúc cuộc trò chuyện"
    ],
    "duration": "10-15 phút",
    "difficulty": "Beginner",
    "steps": [
      {
        "id": "greeting",
        "userGoal": "Chào hỏi và được dẫn đến bàn",
        "aiPrompt": "いらっしゃいませ！何名様ですか？",
        "expectedKeywords": ["ひとり", "一人", "one person"],
        "hints": ['Nói bạn là một người: "ひとりです"']
      }
    ],
    "vocabulary": [
      { "word": "レストラン", "reading": "resutoran", "meaning": "nhà hàng" }
    ],
    "grammar": [
      { "pattern": "〜をください", "usage": "Xin/đặt món gì đó", "example": "ラーメンをください (Xin cho tôi ramen)" }
    ]
  }
]

def seed() -> None:
    # First ensure table exists (it should via init_db.py, but safe to call)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    repo = ScenarioRepository(db)
    
    for item in aiScenariosData:
        repo.upsert(item)
    
    print(f"Seeded {len(aiScenariosData)} scenarios")
    print(f"Total in db: {repo.count()}")
    db.close()

if __name__ == "__main__":
    seed()
