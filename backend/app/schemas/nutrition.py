"""Pydantic schemas for nutrition lookup and logging."""
from __future__ import annotations

from datetime import date, datetime
from typing import List, Optional
from uuid import UUID

from pydantic import BaseModel


# ---------------------------------------------------------------------------
# Food search
# ---------------------------------------------------------------------------

class NutritionResult(BaseModel):
    food_name: str
    quantity_g: float
    calories: float
    protein_g: float
    carbs_g: float
    fats_g: float
    fibre_g: float
    source: str  # "usda", "off", or "custom"


class FoodSearchResponse(BaseModel):
    results: List[NutritionResult]
    query: str
    total: int


# ---------------------------------------------------------------------------
# Meal logging — request schemas
# ---------------------------------------------------------------------------

class MealItemCreate(BaseModel):
    food_name: str
    quantity_g: float


class MealCreate(BaseModel):
    meal_type: str  # breakfast | lunch | dinner | snack
    logged_at: Optional[datetime] = None
    items: List[MealItemCreate]


# ---------------------------------------------------------------------------
# Meal logging — response schemas
# ---------------------------------------------------------------------------

class MealItemResponse(BaseModel):
    id: UUID
    food_name: str
    quantity_g: float
    calories: float
    protein_g: float
    carbs_g: float
    fats_g: float
    fibre_g: float

    model_config = {"from_attributes": True}


class MealResponse(BaseModel):
    id: UUID
    meal_type: str
    logged_at: datetime
    items: List[MealItemResponse]
    total_calories: float
    total_protein_g: float
    total_carbs_g: float
    total_fats_g: float

    model_config = {"from_attributes": True}


# ---------------------------------------------------------------------------
# Meal item update
# ---------------------------------------------------------------------------

class MealItemUpdate(BaseModel):
    item_id: UUID
    quantity_g: float  # new quantity in grams


# ---------------------------------------------------------------------------
# Daily summary
# ---------------------------------------------------------------------------

class DailyNutritionResponse(BaseModel):
    date: date
    calories_consumed: float
    protein_g: float
    carbs_g: float
    fats_g: float
    fibre_g: float
    calorie_target: float
    protein_target_g: float
    carbs_target_g: float
    fats_target_g: float
    calories_remaining: float
    protein_remaining_g: float
    carbs_remaining_g: float
    fats_remaining_g: float


# ---------------------------------------------------------------------------
# Weekly summary
# ---------------------------------------------------------------------------

class WeeklyNutritionResponse(BaseModel):
    days: List[DailyNutritionResponse]  # 7 entries, oldest first
