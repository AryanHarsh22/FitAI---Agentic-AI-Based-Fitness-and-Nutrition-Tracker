"""LangChain tool wrappers for progress analysis.

These tools aggregate weekly workout and nutrition data for the ProgressAgent
and RecommendationAgent.  Like all agent tools, they create their own
SessionLocal sessions and return plain dicts.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from langchain_core.tools import tool
from sqlalchemy import func as sa_func

from app.db.session import SessionLocal
from app.models.metrics import AIInsight
from app.models.nutrition import Meal, MealItem
from app.models.user import NutritionTarget
from app.models.workout import ExerciseLog, WorkoutSession


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@tool
def get_weekly_nutrition_summary(user_id: str) -> dict:
    """Return a 7-day nutrition summary for use in progress and recommendation analysis.

    Aggregates total calories, protein, carbs, fats, and fibre consumed over the
    past 7 days (today inclusive).  Also includes per-day averages and the user's
    calorie and macro targets for context.

    Args:
        user_id: Firebase UID of the user.

    Returns:
        A dict with ``total``, ``average``, ``targets``, ``days_with_data``, and
        ``days`` (per-day breakdown), or ``{"error": ...}`` on failure.
    """
    db = SessionLocal()
    try:
        today = datetime.now(timezone.utc).date()
        week_start = datetime(today.year, today.month, today.day, tzinfo=timezone.utc) - timedelta(days=6)
        week_end = datetime(today.year, today.month, today.day, tzinfo=timezone.utc) + timedelta(days=1)

        # Per-day aggregation
        from sqlalchemy import case, cast, Date as SADate
        rows = (
            db.query(
                sa_func.date_trunc("day", Meal.logged_at).label("day"),
                sa_func.coalesce(sa_func.sum(MealItem.calories), 0).label("calories"),
                sa_func.coalesce(sa_func.sum(MealItem.protein), 0).label("protein"),
                sa_func.coalesce(sa_func.sum(MealItem.carbs), 0).label("carbs"),
                sa_func.coalesce(sa_func.sum(MealItem.fats), 0).label("fats"),
                sa_func.coalesce(sa_func.sum(MealItem.fibre), 0).label("fibre"),
            )
            .join(MealItem, MealItem.meal_id == Meal.id)
            .filter(
                Meal.user_id == user_id,
                Meal.deleted_at.is_(None),
                Meal.logged_at >= week_start,
                Meal.logged_at < week_end,
            )
            .group_by("day")
            .order_by("day")
            .all()
        )

        # Build a lookup by date string so we can zero-fill
        row_map: dict[str, dict] = {}
        for row in rows:
            day_str = row.day.date().isoformat() if hasattr(row.day, "date") else str(row.day)[:10]
            row_map[day_str] = {
                "date": day_str,
                "calories": float(row.calories),
                "protein_g": float(row.protein),
                "carbs_g": float(row.carbs),
                "fats_g": float(row.fats),
                "fibre_g": float(row.fibre),
            }

        days = []
        for offset in range(6, -1, -1):
            d = (today - timedelta(days=offset)).isoformat()
            days.append(
                row_map.get(
                    d,
                    {
                        "date": d,
                        "calories": 0.0,
                        "protein_g": 0.0,
                        "carbs_g": 0.0,
                        "fats_g": 0.0,
                        "fibre_g": 0.0,
                    },
                )
            )

        days_with_data = sum(1 for d in days if d["calories"] > 0)
        total = {
            "calories": round(sum(d["calories"] for d in days), 2),
            "protein_g": round(sum(d["protein_g"] for d in days), 2),
            "carbs_g": round(sum(d["carbs_g"] for d in days), 2),
            "fats_g": round(sum(d["fats_g"] for d in days), 2),
            "fibre_g": round(sum(d["fibre_g"] for d in days), 2),
        }
        divisor = max(days_with_data, 1)
        average = {k: round(v / divisor, 2) for k, v in total.items()}

        target = (
            db.query(NutritionTarget)
            .filter(NutritionTarget.user_id == user_id)
            .first()
        )
        targets = (
            {
                "daily_calorie_target": float(target.daily_calorie_target),
                "protein_target_g": float(target.protein_target_g),
                "carbs_target_g": float(target.carbs_target_g),
                "fats_target_g": float(target.fats_target_g),
            }
            if target
            else None
        )

        return {
            "days": days,
            "days_with_data": days_with_data,
            "total": total,
            "average": average,
            "targets": targets,
        }
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def get_workout_consistency(user_id: str) -> dict:
    """Return workout frequency and volume statistics for the past 4 weeks.

    Counts sessions per week, identifies the most-trained muscle groups, and
    flags the most-recent personal records.

    Args:
        user_id: Firebase UID of the user.

    Returns:
        A dict with ``sessions_last_7_days``, ``sessions_last_28_days``,
        ``total_volume_kg_last_7_days``, ``muscle_group_frequency``,
        ``recent_prs``, and ``weeks`` breakdown, or ``{"error": ...}`` on failure.
    """
    db = SessionLocal()
    try:
        today = datetime.now(timezone.utc).date()
        cutoff_28 = today - timedelta(days=28)
        cutoff_7 = today - timedelta(days=7)

        sessions: list[WorkoutSession] = (
            db.query(WorkoutSession)
            .filter(
                WorkoutSession.user_id == user_id,
                WorkoutSession.deleted_at.is_(None),
                WorkoutSession.workout_date >= cutoff_28,
            )
            .order_by(WorkoutSession.workout_date.asc())
            .all()
        )

        sessions_7 = [s for s in sessions if s.workout_date >= cutoff_7]
        sessions_28 = sessions

        volume_7 = round(sum(float(s.total_volume_kg) for s in sessions_7), 2)

        # Muscle group frequency over 28 days
        mg_freq: dict[str, int] = {}
        for s in sessions_28:
            for mg in (s.muscle_groups or []):
                mg_freq[mg] = mg_freq.get(mg, 0) + 1

        # Recent PRs (last 7 days)
        recent_session_ids = {s.id for s in sessions_7}
        pr_logs: list[ExerciseLog] = (
            db.query(ExerciseLog)
            .filter(
                ExerciseLog.session_id.in_(recent_session_ids),
                ExerciseLog.is_pr.is_(True),
            )
            .all()
        ) if recent_session_ids else []

        recent_prs = [
            {
                "exercise_name": log.exercise_name,
                "total_volume_kg": float(log.total_volume_kg),
            }
            for log in pr_logs
        ]

        # Weekly breakdown (4 weeks, newest first)
        weeks = []
        for week_offset in range(3, -1, -1):
            w_start = today - timedelta(days=today.weekday() + 7 * week_offset)
            w_end = w_start + timedelta(days=7)
            w_sessions = [
                s for s in sessions_28
                if w_start <= s.workout_date < w_end
            ]
            weeks.append(
                {
                    "week_start": w_start.isoformat(),
                    "week_end": (w_end - timedelta(days=1)).isoformat(),
                    "sessions": len(w_sessions),
                    "total_volume_kg": round(
                        sum(float(s.total_volume_kg) for s in w_sessions), 2
                    ),
                }
            )

        return {
            "sessions_last_7_days": len(sessions_7),
            "sessions_last_28_days": len(sessions_28),
            "total_volume_kg_last_7_days": volume_7,
            "muscle_group_frequency": mg_freq,
            "recent_prs": recent_prs,
            "weeks": weeks,
        }
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def save_ai_insight(user_id: str, content: str, agents_used: Optional[str] = None) -> dict:
    """Persist an AI-generated insight to the ``ai_insights`` table.

    Args:
        user_id: Firebase UID of the user.
        content: The insight text to save.
        agents_used: Comma-separated list of agent names that contributed (optional).

    Returns:
        A dict with the saved insight's ``id`` and ``created_at``, or
        ``{"error": ...}`` on failure.
    """
    db = SessionLocal()
    try:
        insight = AIInsight(
            user_id=user_id,
            content=content,
            insight_type="weekly",
            agents_used=agents_used,
        )
        db.add(insight)
        db.commit()
        db.refresh(insight)
        return {
            "id": str(insight.id),
            "content": insight.content,
            "insight_type": insight.insight_type,
            "agents_used": insight.agents_used,
            "created_at": insight.created_at.isoformat(),
        }
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        return {"error": str(exc)}
    finally:
        db.close()
