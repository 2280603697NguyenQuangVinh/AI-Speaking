"""Shared FastAPI dependencies used across routers."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.db import get_session


def get_db() -> Session:  # type: ignore[misc]
    """Yield a SQLAlchemy session for request-scoped DB access."""
    with get_session() as s:
        yield s
