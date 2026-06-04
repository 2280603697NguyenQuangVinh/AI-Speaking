"""Shared Pydantic schemas used across multiple routers."""
from __future__ import annotations

from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class UploadResponse(BaseModel):
    audio_id: UUID
    status: str


class StatusResponse(BaseModel):
    status: str


class F0Point(BaseModel):
    time_ms: float
    f0_hz: Optional[float]
    hl_label: Optional[str]
