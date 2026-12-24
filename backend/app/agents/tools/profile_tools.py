"""LangChain tool wrappers for user profile and body-metric operations.

All tools interact with the database directly (no HTTP round-trip).
Each tool creates its own SessionLocal session and closes it in a finally block.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from langchain_core.tools import tool

from app.db.session import SessionLocal
from app.models.metrics import BodyMetric
from app.models.user import FitnessGoal, FitnessProfile, NutritionTarget


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@tool
def get_user_profile(user_id: str) -> dict:
    """Return the fitness profile, active goal, and nutrition targets for a user.

    Args:
        user_id: Firebase UID of the user.

    Returns:
        A dict with ``profile``, ``goal``, and ``nutrition_targets`` keys,
        or ``{"error": ...}`` if any component is missing.
    """
    db = SessionLocal()
    try:
        profile = (
            db.query(FitnessProfile)
            .filter(FitnessProfile.user_id == user_id)
            .first()
        )
        if profile is None:
            return {"error": f"No fitness profile found for user {user_id}."}

        goal = (
            db.query(FitnessGoal)
            .filter(FitnessGoal.user_id == user_id, FitnessGoal.is_active.is_(True))
            .order_by(FitnessGoal.created_at.desc())
            .first()
        )

        target = (
            db.query(NutritionTarget)
            .filter(NutritionTarget.user_id == user_id)
            .first()
        )

        return {
            "profile": {
                "id": str(profile.id),
                "age": profile.age,
                "height_cm": profile.height_cm,
                "start_weight_kg": profile.start_weight_kg,
                "current_weight_kg": profile.current_weight_kg,
                "sex": profile.sex.value if hasattr(profile.sex, "value") else str(profile.sex),
                "activity_level": (
                    profile.activity_level.value
                    if hasattr(profile.activity_level, "value")
                    else str(profile.activity_level)
                ),
                "workout_days_per_week": profile.workout_days_per_week,
                "dietary_preferences": profile.dietary_preferences or [],
            },
            "goal": (
                {
                    "id": str(goal.id),
                    "goal_type": (
                        goal.goal_type.value
                        if hasattr(goal.goal_type, "value")
                        else str(goal.goal_type)
                    ),
                    "target_weight_kg": goal.target_weight_kg,
                    "target_body_fat_pct": goal.target_body_fat_pct,
                    "is_active": goal.is_active,
                }
                if goal
                else None
            ),
            "nutrition_targets": (
                {
                    "id": str(target.id),
                    "daily_calorie_target": float(target.daily_calorie_target),
                    "protein_target_g": float(target.protein_target_g),
                    "carbs_target_g": float(target.carbs_target_g),
                    "fats_target_g": float(target.fats_target_g),
                    "fibre_target_g": float(target.fibre_target_g),
                }
                if target
                else None
            ),
        }
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def get_body_metrics(user_id: str, days: int = 30) -> dict:
    """Return body metric entries for a user over the past N days, oldest first.

    Args:
        user_id: Firebase UID of the user.
        days: Number of days to look back (default 30).

    Returns:
        A dict with an ``entries`` list and summary statistics.
    """
    db = SessionLocal()
    try:
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)

        metrics: list[BodyMetric] = (
            db.query(BodyMetric)
            .filter(
                BodyMetric.user_id == user_id,
                BodyMetric.measured_at >= cutoff,
            )
            .order_by(BodyMetric.measured_at.asc())
            .all()
        )

        entries = [
            {
                "id": str(m.id),
                "weight_kg": float(m.weight_kg),
                "body_fat_pct": m.body_fat_pct,
                "waist_cm": m.waist_cm,
                "chest_cm": m.chest_cm,
                "arm_cm": m.arm_cm,
                "notes": m.notes,
                "measured_at": m.measured_at.isoformat(),
            }
            for m in metrics
        ]

        # Basic summary
        weights = [e["weight_kg"] for e in entries]
        summary: dict = {
            "total_entries": len(entries),
            "earliest_weight_kg": weights[0] if weights else None,
            "latest_weight_kg": weights[-1] if weights else None,
            "weight_change_kg": round(weights[-1] - weights[0], 2) if len(weights) >= 2 else None,
        }

        return {"entries": entries, "summary": summary}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def log_body_metric(
    user_id: str,
    weight_kg: float,
    body_fat_pct: Optional[float] = None,
    waist_cm: Optional[float] = None,
    chest_cm: Optional[float] = None,
    arm_cm: Optional[float] = None,
    notes: Optional[str] = None,
    measured_at: Optional[str] = None,
) -> dict:
    """Log a body metric reading for a user.

    Also updates ``FitnessProfile.current_weight_kg`` if a profile exists.

    Args:
        user_id: Firebase UID of the user.
        weight_kg: Body weight in kilograms (required).
        body_fat_pct: Body fat percentage (optional).
        waist_cm: Waist circumference in cm (optional).
        chest_cm: Chest circumference in cm (optional).
        arm_cm: Upper-arm circumference in cm (optional).
        notes: Free-text notes (optional).
        measured_at: ISO-8601 datetime string; defaults to current UTC time.

    Returns:
        A dict describing the created metric entry, or ``{"error": ...}`` on failure.
    """
    db = SessionLocal()
    try:
        measured_at_dt = (
            datetime.fromisoformat(measured_at) if measured_at else datetime.now(timezone.utc)
        )

        metric = BodyMetric(
            user_id=user_id,
            weight_kg=Decimal(str(weight_kg)),
            body_fat_pct=body_fat_pct,
            waist_cm=waist_cm,
            chest_cm=chest_cm,
            arm_cm=arm_cm,
            notes=notes,
            measured_at=measured_at_dt,
        )
        db.add(metric)

        # Keep FitnessProfile.current_weight_kg in sync
        profile = (
            db.query(FitnessProfile)
            .filter(FitnessProfile.user_id == user_id)
            .first()
        )
        if profile is not None:
            profile.current_weight_kg = weight_kg

        db.commit()
        db.refresh(metric)

        return {
            "id": str(metric.id),
            "weight_kg": float(metric.weight_kg),
            "body_fat_pct": metric.body_fat_pct,
            "waist_cm": metric.waist_cm,
            "chest_cm": metric.chest_cm,
            "arm_cm": metric.arm_cm,
            "notes": metric.notes,
            "measured_at": metric.measured_at.isoformat(),
        }
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        return {"error": str(exc)}
    finally:
        db.close()
