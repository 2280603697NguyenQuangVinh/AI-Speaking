"""
Tạo tất cả bảng trong Postgres theo SQLAlchemy models.

Chạy từ thư mục gốc project (sau khi set DATABASE_URL):
  PYTHONPATH=backend python scripts/init_db.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

from app.core.db import engine, Base
from app.models import db_models  # noqa: F401 - register tables


from sqlalchemy import text

def run_column_migrations() -> None:
    with engine.connect() as conn:
        conn.execute(text(
            """
            ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar_url VARCHAR;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS jlpt_level VARCHAR;
            ALTER TABLE users ADD COLUMN IF NOT EXISTS password_hash VARCHAR;
            """
        ))
        conn.commit()


def main() -> None:
    Base.metadata.create_all(bind=engine)
    run_column_migrations()
    Base.metadata.create_all(bind=engine)
    print("Tables created successfully.")


if __name__ == "__main__":
    main()
