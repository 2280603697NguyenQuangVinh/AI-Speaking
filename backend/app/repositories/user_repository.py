from __future__ import annotations
from typing import Optional
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.db_models import User


class UserRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, email: str, name: str | None, password_hash: str, avatar_url: str | None = None, jlpt_level: str | None = None) -> User:
        user = User(
            email=email,
            name=name,
            password_hash=password_hash,
            avatar_url=avatar_url,
            jlpt_level=jlpt_level,
        )
        self.db.add(user)
        self.db.commit()
        self.db.refresh(user)
        return user

    def get_by_email(self, email: str) -> Optional[User]:
        return self.db.query(User).filter(User.email == email).one_or_none()

    def get(self, user_id: UUID) -> Optional[User]:
        return self.db.get(User, user_id)
