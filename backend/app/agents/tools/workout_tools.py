"""LangChain tool wrappers for workout operations.

All tools interact with the database directly (no HTTP round-trip).
Each tool creates its own SessionLocal session and closes it in a finally block.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional
from uuid import UUID

from langchain_core.tools import tool
from sqlalchemy import func as sa_func

from app.db.session import SessionLocal
from app.models.workout import Exercise, ExerciseLog, WorkoutSession


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _session_to_dict(session: WorkoutSession, exercise_logs: list[ExerciseLog]) -> dict:
    """Serialise a WorkoutSession and its ExerciseLog rows to a plain dict."""
    return {
        "session_id": str(session.id),
        "workout_date": str(session.workout_date),
        "notes": session.notes,
        "total_volume_kg": float(session.total_volume_kg),
        "muscle_groups": session.muscle_groups,
        "exercises": [
            {
                "log_id": str(log.id),
                "exercise_id": str(log.exercise_id),
                "exercise_name": log.exercise_name,
                "sets": log.sets,
                "total_volume_kg": float(log.total_volume_kg),
                "is_pr": log.is_pr,
            }
            for log in exercise_logs
        ],
    }


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------

@tool
def log_workout_session(
    user_id: str,
    workout_date: str,
    exercises: List[dict],
    notes: Optional[str] = None,
) -> dict:
    """Log a new workout session with one or more exercises.

    Args:
        user_id: Firebase UID of the user.
        workout_date: Date string in YYYY-MM-DD format.
        exercises: List of dicts, each with keys:
            - ``exercise_id`` (str UUID)
            - ``sets``: list of dicts with keys ``reps`` (int) and ``weight_kg`` (float)
        notes: Optional free-text notes for the session.

    Returns:
        A dict describing the created session, or ``{"error": ...}`` on failure.
    """
    db = SessionLocal()
    try:
        try:
            workout_date_parsed: date = datetime.strptime(workout_date, "%Y-%m-%d").date()
        except ValueError as exc:
            return {"error": f"Invalid workout_date: {exc}. Expected YYYY-MM-DD."}

        # Validate all exercise IDs up-front
        for ex_input in exercises:
            ex_id = ex_input.get("exercise_id")
            if not ex_id:
                return {"error": "Each exercise entry must have an 'exercise_id' key."}
            exercise = db.get(Exercise, UUID(str(ex_id)))
            if exercise is None:
                return {"error": f"Exercise {ex_id} not found."}

        # Calculate total session volume
        total_volume = sum(
            sum(s.get("reps", 0) * s.get("weight_kg", 0.0) for s in ex.get("sets", []))
            for ex in exercises
        )

        session = WorkoutSession(
            user_id=user_id,
            workout_date=workout_date_parsed,
            notes=notes,
            total_volume_kg=Decimal(str(total_volume)),
            muscle_groups=[],
        )
        db.add(session)
        db.flush()

        muscle_groups_seen: list[str] = []
        exercise_logs: list[ExerciseLog] = []

        for ex_input in exercises:
            exercise: Exercise = db.get(Exercise, UUID(str(ex_input["exercise_id"])))

            mg = exercise.muscle_group.value if hasattr(exercise.muscle_group, "value") else str(exercise.muscle_group)
            if mg not in muscle_groups_seen:
                muscle_groups_seen.append(mg)

            sets_raw = ex_input.get("sets", [])
            sets_jsonb = [
                {
                    "set_number": i + 1,
                    "reps": s.get("reps", 0),
                    "weight_kg": s.get("weight_kg", 0.0),
                }
                for i, s in enumerate(sets_raw)
            ]
            ex_volume = sum(s.get("reps", 0) * s.get("weight_kg", 0.0) for s in sets_raw)

            # PR detection
            previous_logs: list[ExerciseLog] = (
                db.query(ExerciseLog)
                .join(WorkoutSession, ExerciseLog.session_id == WorkoutSession.id)
                .filter(
                    WorkoutSession.user_id == user_id,
                    ExerciseLog.exercise_id == UUID(str(ex_input["exercise_id"])),
                )
                .all()
            )
            previous_max: float = 0.0
            for log in previous_logs:
                for set_data in log.sets:
                    w = set_data.get("weight_kg", 0) if isinstance(set_data, dict) else 0
                    if w > previous_max:
                        previous_max = w

            new_max = max((s.get("weight_kg", 0.0) for s in sets_raw), default=0.0)
            is_pr = new_max > previous_max

            log_row = ExerciseLog(
                session_id=session.id,
                exercise_id=UUID(str(ex_input["exercise_id"])),
                exercise_name=exercise.name,
                sets=sets_jsonb,
                total_volume_kg=Decimal(str(ex_volume)),
                is_pr=is_pr,
            )
            db.add(log_row)
            exercise_logs.append(log_row)

        session.muscle_groups = muscle_groups_seen
        db.commit()
        db.refresh(session)
        for log_row in exercise_logs:
            db.refresh(log_row)

        return _session_to_dict(session, exercise_logs)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def get_workout_history(user_id: str, days: int = 30) -> dict:
    """Return a user's workout sessions from the past N days, newest first.

    Args:
        user_id: Firebase UID of the user.
        days: Number of days to look back (default 30).

    Returns:
        A dict with a ``sessions`` list.
    """
    db = SessionLocal()
    try:
        cutoff: date = (datetime.now(timezone.utc) - timedelta(days=days)).date()

        sessions: list[WorkoutSession] = (
            db.query(WorkoutSession)
            .filter(
                WorkoutSession.user_id == user_id,
                WorkoutSession.deleted_at.is_(None),
                WorkoutSession.workout_date >= cutoff,
            )
            .order_by(WorkoutSession.workout_date.desc())
            .all()
        )

        result = []
        for session in sessions:
            logs = (
                db.query(ExerciseLog)
                .filter(ExerciseLog.session_id == session.id)
                .all()
            )
            result.append(_session_to_dict(session, logs))

        return {"sessions": result, "total": len(result)}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def get_exercise_history(exercise_id: str, user_id: str) -> dict:
    """Return all logged sets for a specific exercise for a user, ordered oldest first.

    Args:
        exercise_id: UUID string of the exercise.
        user_id: Firebase UID of the user.

    Returns:
        A dict with an ``entries`` list of exercise log records, plus PR details.
    """
    db = SessionLocal()
    try:
        ex_uuid = UUID(exercise_id)

        exercise = db.get(Exercise, ex_uuid)
        if exercise is None:
            return {"error": f"Exercise {exercise_id} not found."}

        logs: list[ExerciseLog] = (
            db.query(ExerciseLog)
            .join(WorkoutSession, ExerciseLog.session_id == WorkoutSession.id)
            .filter(
                ExerciseLog.exercise_id == ex_uuid,
                WorkoutSession.user_id == user_id,
                WorkoutSession.deleted_at.is_(None),
            )
            .order_by(WorkoutSession.workout_date.asc())
            .all()
        )

        entries = []
        for log in logs:
            session: WorkoutSession = db.get(WorkoutSession, log.session_id)
            entries.append({
                "log_id": str(log.id),
                "workout_date": str(session.workout_date) if session else None,
                "sets": log.sets,
                "total_volume_kg": float(log.total_volume_kg),
                "is_pr": log.is_pr,
            })

        return {
            "exercise_id": exercise_id,
            "exercise_name": exercise.name,
            "muscle_group": exercise.muscle_group.value if hasattr(exercise.muscle_group, "value") else str(exercise.muscle_group),
            "entries": entries,
            "total_sessions": len(entries),
        }
    except ValueError as exc:
        return {"error": f"Invalid exercise_id UUID: {exc}"}
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()


@tool
def search_exercise(query: str) -> dict:
    """Search exercises by name (case-insensitive substring match).

    Args:
        query: Substring to search for in exercise names.

    Returns:
        A dict with a ``results`` list of matching exercises (up to 20).
    """
    db = SessionLocal()
    try:
        exercises: list[Exercise] = (
            db.query(Exercise)
            .filter(Exercise.name.ilike(f"%{query}%"))
            .order_by(Exercise.name)
            .limit(20)
            .all()
        )

        return {
            "query": query,
            "results": [
                {
                    "exercise_id": str(ex.id),
                    "name": ex.name,
                    "muscle_group": ex.muscle_group.value if hasattr(ex.muscle_group, "value") else str(ex.muscle_group),
                    "equipment": ex.equipment,
                    "secondary_muscles": ex.secondary_muscles,
                }
                for ex in exercises
            ],
            "total": len(exercises),
        }
    except Exception as exc:  # noqa: BLE001
        return {"error": str(exc)}
    finally:
        db.close()
