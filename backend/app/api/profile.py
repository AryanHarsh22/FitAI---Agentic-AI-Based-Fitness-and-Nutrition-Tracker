"""Profile API — POST /api/profile, GET /api/profile, PATCH /api/profile."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.firebase import get_current_user
from app.db.session import get_db
from app.models.user import FitnessProfile, FitnessGoal, NutritionTarget
from app.schemas.profile import (
    ProfileCreateRequest,
    ProfileUpdateRequest,
    ProfileResponse,
    FitnessProfileResponse,
    FitnessGoalResponse,
    NutritionTargetResponse,
)
from app.services.profile import calculate_nutrition_targets

router = APIRouter(prefix="/api/profile", tags=["profile"])


def _build_response(profile: FitnessProfile, goal: FitnessGoal, targets: NutritionTarget) -> ProfileResponse:
    return ProfileResponse(
        profile=FitnessProfileResponse.model_validate(profile),
        goal=FitnessGoalResponse.model_validate(goal),
        nutrition_targets=NutritionTargetResponse.model_validate(targets),
    )


@router.post("", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
def create_profile(
    body: ProfileCreateRequest,
    token: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uid: str = token["uid"]

    if db.query(FitnessProfile).filter_by(user_id=uid).first():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Profile already exists. Use PATCH to update.",
        )

    # Calculate targets from submitted data
    targets_data = calculate_nutrition_targets(
        sex=body.sex,
        weight_kg=body.weight_kg,
        height_cm=body.height_cm,
        age=body.age,
        activity_level=body.activity_level,
        goal_type=body.goal_type,
    )

    profile = FitnessProfile(
        user_id=uid,
        age=body.age,
        height_cm=body.height_cm,
        start_weight_kg=body.weight_kg,
        current_weight_kg=body.weight_kg,
        sex=body.sex,
        activity_level=body.activity_level,
        workout_days_per_week=body.workout_days_per_week,
        dietary_preferences=body.dietary_preferences or None,
    )
    goal = FitnessGoal(
        user_id=uid,
        goal_type=body.goal_type,
        target_weight_kg=body.target_weight_kg,
        target_body_fat_pct=body.target_body_fat_pct,
    )
    targets = NutritionTarget(user_id=uid, **targets_data)

    db.add_all([profile, goal, targets])
    db.commit()
    db.refresh(profile)
    db.refresh(goal)
    db.refresh(targets)

    return _build_response(profile, goal, targets)


@router.get("", response_model=ProfileResponse)
def get_profile(
    token: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uid: str = token["uid"]

    profile = db.query(FitnessProfile).filter_by(user_id=uid).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    goal = db.query(FitnessGoal).filter_by(user_id=uid, is_active=True).first()
    targets = db.query(NutritionTarget).filter_by(user_id=uid).first()

    if not goal or not targets:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile incomplete.")

    return _build_response(profile, goal, targets)


@router.patch("", response_model=ProfileResponse)
def update_profile(
    body: ProfileUpdateRequest,
    token: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    uid: str = token["uid"]

    profile = db.query(FitnessProfile).filter_by(user_id=uid).first()
    if not profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    goal    = db.query(FitnessGoal).filter_by(user_id=uid, is_active=True).first()
    targets = db.query(NutritionTarget).filter_by(user_id=uid).first()

    # Apply updates to profile
    for field in ("age", "height_cm", "activity_level", "workout_days_per_week", "dietary_preferences"):
        val = getattr(body, field)
        if val is not None:
            setattr(profile, field, val)

    if body.weight_kg is not None:
        profile.current_weight_kg = body.weight_kg

    # Apply goal updates
    if body.goal_type is not None:
        goal.goal_type = body.goal_type
    if body.target_weight_kg is not None:
        goal.target_weight_kg = body.target_weight_kg
    if body.target_body_fat_pct is not None:
        goal.target_body_fat_pct = body.target_body_fat_pct

    # Recalculate nutrition targets whenever any relevant field changes
    recalc_fields = {"age", "height_cm", "weight_kg", "activity_level", "goal_type"}
    if any(getattr(body, f) is not None for f in recalc_fields):
        new_targets = calculate_nutrition_targets(
            sex=profile.sex,
            weight_kg=profile.current_weight_kg,
            height_cm=profile.height_cm,
            age=profile.age,
            activity_level=profile.activity_level,
            goal_type=goal.goal_type,
        )
        for k, v in new_targets.items():
            setattr(targets, k, v)

    db.commit()
    db.refresh(profile)
    db.refresh(goal)
    db.refresh(targets)

    return _build_response(profile, goal, targets)
