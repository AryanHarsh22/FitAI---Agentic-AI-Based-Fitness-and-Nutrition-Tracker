"""Pydantic schemas for workout tracking."""
from __future__ import annotations

from datetime import date
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Exercise
# ---------------------------------------------------------------------------

class ExerciseResponse(BaseModel):
    id: UUID
    name: str
    muscle_group: str
    equipment: Optional[str] = None
    secondary_muscles: Optional[List[str]] = None

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Workout creation
# ---------------------------------------------------------------------------

class SetInput(BaseModel):
    reps: int
    weight_kg: float


class ExerciseInput(BaseModel):
    exercise_id: UUID
    sets: List[SetInput]


class WorkoutCreate(BaseModel):
    workout_date: date
    notes: Optional[str] = None
    exercises: List[ExerciseInput]


# ---------------------------------------------------------------------------
# Workout response
# ---------------------------------------------------------------------------

class SetDetail(BaseModel):
    set_number: int
    reps: int
    weight_kg: float


class ExerciseLogResponse(BaseModel):
    id: UUID
    exercise_id: UUID
    exercise_name: str
    sets: List[SetDetail]
    total_volume_kg: float
    is_pr: bool

    model_config = {"from_attributes": True}


class WorkoutSessionResponse(BaseModel):
    id: UUID
    workout_date: date
    notes: Optional[str]
    total_volume_kg: float
    exercises: List[ExerciseLogResponse]

    model_config = {"from_attributes": True}


class WorkoutSessionUpdate(BaseModel):
    notes: Optional[str] = None
    workout_date: Optional[date] = None


# ---------------------------------------------------------------------------
# Workout plans
# ---------------------------------------------------------------------------

class WorkoutDayInput(BaseModel):
    day_of_week: int  # 0=Monday, 6=Sunday
    muscle_groups: List[str]


class WorkoutPlanCreate(BaseModel):
    name: str
    days: List[WorkoutDayInput]


class WorkoutDayResponse(BaseModel):
    id: UUID
    day_of_week: int
    muscle_groups: List[str]

    model_config = {"from_attributes": True}


class WorkoutPlanResponse(BaseModel):
    id: UUID
    name: str
    is_active: bool
    days: List[WorkoutDayResponse]

    model_config = {"from_attributes": True}
