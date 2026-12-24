"""Pydantic schemas for body metrics endpoints."""
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel


class BodyMetricCreate(BaseModel):
    weight_kg: float
    body_fat_pct: Optional[float] = None
    waist_cm: Optional[float] = None
    chest_cm: Optional[float] = None
    arm_cm: Optional[float] = None
    notes: Optional[str] = None
    measured_at: Optional[datetime] = None  # defaults to now if omitted


class BodyMetricResponse(BaseModel):
    id: UUID
    weight_kg: float
    body_fat_pct: Optional[float]
    waist_cm: Optional[float]
    chest_cm: Optional[float]
    arm_cm: Optional[float]
    notes: Optional[str]
    measured_at: datetime

    model_config = {"from_attributes": True}
