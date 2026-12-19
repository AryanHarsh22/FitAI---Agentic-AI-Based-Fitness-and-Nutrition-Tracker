"""Task 2 — model and FK constraint tests."""
import uuid
from datetime import datetime, timezone, date
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError

from app.models.user import User, FitnessProfile, FitnessGoal, NutritionTarget, ActivityLevel, FitnessGoalType, Sex
from app.models.nutrition import FoodItem, Meal, MealItem, FoodSource, MealType
from app.models.workout import Exercise, WorkoutSession, ExerciseLog, WorkoutPlan, WorkoutDay, MuscleGroup
from app.models.metrics import BodyMetric, AIInsight, ConversationHistory, ConversationRole


# ── helpers ──────────────────────────────────────────────────────────────────

def make_user(uid: str = "test_uid_001") -> User:
    return User(id=uid, email=f"{uid}@test.com", display_name="Test User")


def make_food_item() -> FoodItem:
    return FoodItem(
        name="Chicken Breast",
        source=FoodSource.usda,
        calories_per_100g=Decimal("165.00"),
        protein_per_100g=Decimal("31.00"),
        carbs_per_100g=Decimal("0.00"),
        fats_per_100g=Decimal("3.60"),
        fibre_per_100g=Decimal("0.00"),
    )


# ── User table ───────────────────────────────────────────────────────────────

def test_user_create(db):
    user = make_user()
    db.add(user)
    db.flush()
    fetched = db.query(User).filter_by(id=user.id).first()
    assert fetched is not None
    assert fetched.email == "test_uid_001@test.com"


def test_user_email_unique(db):
    db.add(User(id="uid_a", email="duplicate@test.com"))
    db.flush()
    db.add(User(id="uid_b", email="duplicate@test.com"))
    with pytest.raises(IntegrityError):
        db.flush()


# ── FitnessProfile ───────────────────────────────────────────────────────────

def test_fitness_profile_create(db):
    db.add(make_user())
    db.flush()
    profile = FitnessProfile(
        user_id="test_uid_001",
        age=25,
        height_cm=175.0,
        start_weight_kg=80.0,
        current_weight_kg=80.0,
        sex=Sex.male,
        activity_level=ActivityLevel.moderately_active,
        workout_days_per_week=4,
        dietary_preferences=["vegetarian"],
    )
    db.add(profile)
    db.flush()
    assert db.query(FitnessProfile).filter_by(user_id="test_uid_001").count() == 1


# ── FitnessGoal ──────────────────────────────────────────────────────────────

def test_fitness_goal_create(db):
    db.add(make_user())
    db.flush()
    goal = FitnessGoal(user_id="test_uid_001", goal_type=FitnessGoalType.fat_loss, target_weight_kg=72.0)
    db.add(goal)
    db.flush()
    assert db.query(FitnessGoal).filter_by(user_id="test_uid_001").first().goal_type == FitnessGoalType.fat_loss


# ── NutritionTarget ──────────────────────────────────────────────────────────

def test_nutrition_target_unique_per_user(db):
    db.add(make_user())
    db.flush()
    t1 = NutritionTarget(user_id="test_uid_001", daily_calorie_target=2000, protein_target_g=150, carbs_target_g=200, fats_target_g=65)
    db.add(t1)
    db.flush()
    t2 = NutritionTarget(user_id="test_uid_001", daily_calorie_target=2200, protein_target_g=160, carbs_target_g=220, fats_target_g=70)
    db.add(t2)
    with pytest.raises(IntegrityError):
        db.flush()


# ── FoodItem ─────────────────────────────────────────────────────────────────

def test_food_item_create(db):
    item = make_food_item()
    db.add(item)
    db.flush()
    fetched = db.query(FoodItem).filter_by(name="Chicken Breast").first()
    assert fetched.calories_per_100g == Decimal("165.00")
    assert fetched.source == FoodSource.usda


# ── Meal and MealItem ────────────────────────────────────────────────────────

def test_meal_create(db):
    db.add(make_user())
    db.flush()
    meal = Meal(user_id="test_uid_001", meal_type=MealType.lunch, logged_at=datetime.now(timezone.utc))
    db.add(meal)
    db.flush()
    assert db.query(Meal).filter_by(user_id="test_uid_001").count() == 1


def test_meal_item_fk_requires_valid_meal(db):
    food = make_food_item()
    db.add(food)
    db.flush()
    item = MealItem(
        meal_id=uuid.uuid4(),   # non-existent meal
        food_item_id=food.id,
        food_name="Chicken Breast",
        quantity_grams=Decimal("200"),
        calories=Decimal("330"),
        protein=Decimal("62"),
        carbs=Decimal("0"),
        fats=Decimal("7.2"),
    )
    db.add(item)
    with pytest.raises(IntegrityError):
        db.flush()


def test_meal_delete_cascades_to_items(db):
    db.add(make_user())
    db.flush()
    food = make_food_item()
    db.add(food)
    db.flush()
    meal = Meal(user_id="test_uid_001", meal_type=MealType.breakfast, logged_at=datetime.now(timezone.utc))
    db.add(meal)
    db.flush()
    item = MealItem(
        meal_id=meal.id,
        food_item_id=food.id,
        food_name="Chicken Breast",
        quantity_grams=Decimal("150"),
        calories=Decimal("247.5"),
        protein=Decimal("46.5"),
        carbs=Decimal("0"),
        fats=Decimal("5.4"),
    )
    db.add(item)
    db.flush()
    db.delete(meal)
    db.flush()
    assert db.query(MealItem).filter_by(meal_id=meal.id).count() == 0


# ── Exercise ─────────────────────────────────────────────────────────────────

def test_exercise_create(db):
    ex = Exercise(name="Bench Press Test", muscle_group=MuscleGroup.chest, secondary_muscles=["triceps"], equipment="barbell")
    db.add(ex)
    db.flush()
    fetched = db.query(Exercise).filter_by(name="Bench Press Test").first()
    assert fetched.muscle_group == MuscleGroup.chest


# ── WorkoutSession and ExerciseLog ───────────────────────────────────────────

def test_workout_session_create(db):
    db.add(make_user())
    db.flush()
    session = WorkoutSession(
        user_id="test_uid_001",
        workout_date=date.today(),
        muscle_groups=["chest", "triceps"],
        total_volume_kg=Decimal("2240"),
    )
    db.add(session)
    db.flush()
    assert db.query(WorkoutSession).filter_by(user_id="test_uid_001").count() == 1


def test_exercise_log_fk_requires_valid_session(db):
    ex = Exercise(name="Test Exercise", muscle_group=MuscleGroup.chest)
    db.add(ex)
    db.flush()
    log = ExerciseLog(
        session_id=uuid.uuid4(),  # non-existent session
        exercise_id=ex.id,
        exercise_name="Test Exercise",
        sets=[{"set_number": 1, "reps": 8, "weight_kg": 70}],
        total_volume_kg=Decimal("560"),
    )
    db.add(log)
    with pytest.raises(IntegrityError):
        db.flush()


def test_exercise_log_sets_jsonb(db):
    db.add(make_user())
    db.flush()
    ws = WorkoutSession(user_id="test_uid_001", workout_date=date.today(), muscle_groups=["chest"])
    db.add(ws)
    ex = Exercise(name="Bench Press JSONB Test", muscle_group=MuscleGroup.chest)
    db.add(ex)
    db.flush()
    sets_data = [
        {"set_number": 1, "reps": 8, "weight_kg": 70},
        {"set_number": 2, "reps": 8, "weight_kg": 70},
        {"set_number": 3, "reps": 6, "weight_kg": 70},
        {"set_number": 4, "reps": 6, "weight_kg": 70},
    ]
    volume = sum(s["reps"] * s["weight_kg"] for s in sets_data)
    log = ExerciseLog(
        session_id=ws.id,
        exercise_id=ex.id,
        exercise_name="Bench Press JSONB Test",
        sets=sets_data,
        total_volume_kg=Decimal(str(volume)),
    )
    db.add(log)
    db.flush()
    fetched = db.query(ExerciseLog).filter_by(session_id=ws.id).first()
    assert len(fetched.sets) == 4
    # 4×8@70 = 2240  — fixed: 2×(8×70) + 2×(6×70) = 1120 + 840 = 1960
    assert fetched.total_volume_kg == Decimal("1960")


# ── BodyMetric ───────────────────────────────────────────────────────────────

def test_body_metric_create(db):
    db.add(make_user())
    db.flush()
    metric = BodyMetric(
        user_id="test_uid_001",
        weight_kg=Decimal("79.5"),
        body_fat_pct=15.2,
        measured_at=datetime.now(timezone.utc),
    )
    db.add(metric)
    db.flush()
    assert db.query(BodyMetric).filter_by(user_id="test_uid_001").first().weight_kg == Decimal("79.5")


# ── AIInsight ────────────────────────────────────────────────────────────────

def test_ai_insight_create(db):
    db.add(make_user())
    db.flush()
    insight = AIInsight(user_id="test_uid_001", content="You are on track this week.", insight_type="weekly")
    db.add(insight)
    db.flush()
    assert db.query(AIInsight).filter_by(user_id="test_uid_001").first().content.startswith("You are")


# ── ConversationHistory ───────────────────────────────────────────────────────

def test_conversation_history_create(db):
    db.add(make_user())
    db.flush()
    turn = ConversationHistory(user_id="test_uid_001", role=ConversationRole.user, message="I had 200g chicken", agent_used="nutrition_agent")
    db.add(turn)
    db.flush()
    assert db.query(ConversationHistory).filter_by(user_id="test_uid_001").first().role == ConversationRole.user
