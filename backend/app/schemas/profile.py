"""Pydantic schemas for profile, goal, and nutrition target endpoints."""
from __future__ import annotations
import uuid
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

from app.models.user import ActivityLevel, FitnessGoalType, Sex


# ── Request schemas ───────────────────────────────────────────────────────────

class ProfileCreateRequest(BaseModel):
    age: int = Field(..., ge=10, le=120)
    height_cm: float = Field(..., ge=50, le=300)
    weight_kg: float = Field(..., ge=20, le=500)
    sex: Sex
    activity_level: ActivityLevel
    goal_type: FitnessGoalType
    target_weight_kg: Optional[float] = Field(None, ge=20, le=500)
    target_body_fat_pct: Optional[float] = Field(None, ge=1, le=70)
    dietary_preferences: List[str] = Field(default_factory=list)
    workout_days_per_week: int = Field(default=3, ge=1, le=7)


class ProfileUpdateRequest(BaseModel):
    age: Optional[int] = Field(None, ge=10, le=120)
    height_cm: Optional[float] = Field(None, ge=50, le=300)
    weight_kg: Optional[float] = Field(None, ge=20, le=500)
    activity_level: Optional[ActivityLevel] = None
    goal_type: Optional[FitnessGoalType] = None
    target_weight_kg: Optional[float] = Field(None, ge=20, le=500)
    target_body_fat_pct: Optional[float] = Field(None, ge=1, le=70)
    dietary_preferences: Optional[List[str]] = None
    workout_days_per_week: Optional[int] = Field(None, ge=1, le=7)


# ── Response schemas ──────────────────────────────────────────────────────────

class NutritionTargetResponse(BaseModel):
    id: uuid.UUID
    daily_calorie_target: float
    protein_target_g: float
    carbs_target_g: float
    fats_target_g: float
    fibre_target_g: float
    updated_at: datetime

    model_config = {"from_attributes": True}


class FitnessGoalResponse(BaseModel):
    id: uuid.UUID
    goal_type: FitnessGoalType
    target_weight_kg: Optional[float]
    target_body_fat_pct: Optional[float]
    is_active: bool

    model_config = {"from_attributes": True}


class FitnessProfileResponse(BaseModel):
    id: uuid.UUID
    age: int
    height_cm: float
    start_weight_kg: float
    current_weight_kg: float
    sex: Sex
    activity_level: ActivityLevel
    workout_days_per_week: int
    dietary_preferences: Optional[List[str]]
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProfileResponse(BaseModel):
    profile: FitnessProfileResponse
    goal: FitnessGoalResponse
    nutrition_targets: NutritionTargetResponse
