"""Workout-related API routes."""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.firebase import get_current_user
from app.db.session import get_db
from app.models.workout import Exercise, ExerciseLog, WorkoutDay, WorkoutPlan, WorkoutSession
from app.schemas.workout import (
    ExerciseLogResponse,
    ExerciseResponse,
    WorkoutCreate,
    WorkoutPlanCreate,
    WorkoutPlanResponse,
    WorkoutSessionResponse,
    WorkoutSessionUpdate,
)

exercises_router = APIRouter(prefix="/api/exercises", tags=["workouts"])
workouts_router = APIRouter(prefix="/api/workouts", tags=["workouts"])
plans_router = APIRouter(prefix="/api/workout-plans", tags=["workouts"])


@exercises_router.get("", response_model=List[ExerciseResponse])
def search_exercises(
    search: str = Query(default="", description="Case-insensitive substring match on exercise name"),
    db: Session = Depends(get_db),
    _user: dict = Depends(get_current_user),
):
    """
    Return exercises matching the search term.
    - If *search* is provided, filters by name (case-insensitive, substring).
    - If *search* is empty, returns all exercises (capped at 100), ordered by name.
    """
    query = db.query(Exercise).order_by(Exercise.name)

    if search:
        query = query.filter(Exercise.name.ilike(f"%{search}%"))
    else:
        query = query.limit(100)

    return query.all()


@workouts_router.post("", response_model=WorkoutSessionResponse, status_code=201)
def create_workout(
    payload: WorkoutCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Log a new workout session with one or more exercises."""
    user_id: str = user["uid"]

    # ── Validate all exercise IDs up-front ───────────────────────────────────
    for ex_input in payload.exercises:
        exercise = db.get(Exercise, ex_input.exercise_id)
        if exercise is None:
            raise HTTPException(status_code=404, detail=f"Exercise {ex_input.exercise_id} not found")

    # ── Create the WorkoutSession row ─────────────────────────────────────────
    total_session_volume = sum(
        sum(s.reps * s.weight_kg for s in ex_input.sets)
        for ex_input in payload.exercises
    )

    session = WorkoutSession(
        user_id=user_id,
        workout_date=payload.workout_date,
        notes=payload.notes,
        total_volume_kg=total_session_volume,
        muscle_groups=[],  # filled in below after fetching exercise rows
    )
    db.add(session)
    db.flush()  # get session.id without committing

    # ── Build ExerciseLog rows ────────────────────────────────────────────────
    muscle_groups_seen: list[str] = []
    exercise_logs: list[ExerciseLog] = []

    for ex_input in payload.exercises:
        exercise: Exercise = db.get(Exercise, ex_input.exercise_id)  # already validated above

        # Collect muscle groups for the session
        mg = exercise.muscle_group.value if hasattr(exercise.muscle_group, "value") else str(exercise.muscle_group)
        if mg not in muscle_groups_seen:
            muscle_groups_seen.append(mg)

        # Build JSONB sets
        sets_jsonb = [
            {"set_number": i + 1, "reps": s.reps, "weight_kg": s.weight_kg}
            for i, s in enumerate(ex_input.sets)
        ]

        ex_total_volume = sum(s.reps * s.weight_kg for s in ex_input.sets)

        # PR detection: find max weight_kg across all previous logs for this user + exercise
        previous_logs: list[ExerciseLog] = (
            db.query(ExerciseLog)
            .join(WorkoutSession, ExerciseLog.session_id == WorkoutSession.id)
            .filter(
                WorkoutSession.user_id == user_id,
                ExerciseLog.exercise_id == ex_input.exercise_id,
            )
            .all()
        )

        previous_max_weight: float = 0.0
        for log in previous_logs:
            for set_data in log.sets:
                w = set_data.get("weight_kg", 0) if isinstance(set_data, dict) else 0
                if w > previous_max_weight:
                    previous_max_weight = w

        new_max_weight = max((s.weight_kg for s in ex_input.sets), default=0.0)
        is_pr = new_max_weight > previous_max_weight

        log_row = ExerciseLog(
            session_id=session.id,
            exercise_id=ex_input.exercise_id,
            exercise_name=exercise.name,
            sets=sets_jsonb,
            total_volume_kg=ex_total_volume,
            is_pr=is_pr,
        )
        db.add(log_row)
        exercise_logs.append(log_row)

    # Update session muscle_groups now that we know them
    session.muscle_groups = muscle_groups_seen

    db.commit()
    db.refresh(session)
    for log_row in exercise_logs:
        db.refresh(log_row)

    # Build response manually because WorkoutSession has no ORM relationship to ExerciseLog
    return WorkoutSessionResponse(
        id=session.id,
        workout_date=session.workout_date,
        notes=session.notes,
        total_volume_kg=float(session.total_volume_kg),
        exercises=[
            ExerciseLogResponse.model_validate(log_row) for log_row in exercise_logs
        ],
    )


# ── Helper ────────────────────────────────────────────────────────────────────

def _load_exercise_logs(db: Session, session: WorkoutSession) -> list[ExerciseLogResponse]:
    """Return ExerciseLogResponse items for every ExerciseLog in a session."""
    logs: list[ExerciseLog] = (
        db.query(ExerciseLog)
        .filter(ExerciseLog.session_id == session.id)
        .all()
    )
    return [ExerciseLogResponse.model_validate(log) for log in logs]


def _build_session_response(db: Session, session: WorkoutSession) -> WorkoutSessionResponse:
    return WorkoutSessionResponse(
        id=session.id,
        workout_date=session.workout_date,
        notes=session.notes,
        total_volume_kg=float(session.total_volume_kg),
        exercises=_load_exercise_logs(db, session),
    )


# ── Task 7.3 — GET /api/workouts ──────────────────────────────────────────────

@workouts_router.get("", response_model=List[WorkoutSessionResponse])
def list_workouts(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Return all workout sessions for the current user, newest first."""
    user_id: str = user["uid"]

    query = (
        db.query(WorkoutSession)
        .filter(
            WorkoutSession.user_id == user_id,
            WorkoutSession.deleted_at.is_(None),
        )
    )

    if start_date is not None:
        query = query.filter(WorkoutSession.workout_date >= start_date)
    if end_date is not None:
        query = query.filter(WorkoutSession.workout_date <= end_date)

    sessions = query.order_by(WorkoutSession.workout_date.desc()).all()
    return [_build_session_response(db, s) for s in sessions]


# ── Task 7.4 — GET /api/workouts/{session_id} ────────────────────────────────

@workouts_router.get("/{session_id}", response_model=WorkoutSessionResponse)
def get_workout(
    session_id: UUID,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Return a single workout session by ID."""
    user_id: str = user["uid"]

    session = (
        db.query(WorkoutSession)
        .filter(
            WorkoutSession.id == session_id,
            WorkoutSession.user_id == user_id,
            WorkoutSession.deleted_at.is_(None),
        )
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Workout session not found")

    return _build_session_response(db, session)


# ── Task 7.5 — GET /api/exercises/{exercise_id}/history ──────────────────────

@exercises_router.get("/{exercise_id}/history", response_model=List[ExerciseLogResponse])
def get_exercise_history(
    exercise_id: UUID,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Return all exercise logs for a given exercise, sorted by workout_date ascending."""
    user_id: str = user["uid"]

    logs = (
        db.query(ExerciseLog)
        .join(WorkoutSession, ExerciseLog.session_id == WorkoutSession.id)
        .filter(
            ExerciseLog.exercise_id == exercise_id,
            WorkoutSession.user_id == user_id,
            WorkoutSession.deleted_at.is_(None),
        )
        .order_by(WorkoutSession.workout_date.asc())
        .all()
    )
    return [ExerciseLogResponse.model_validate(log) for log in logs]


# ── Task 7.6 — PATCH /api/workouts/{session_id} ──────────────────────────────

@workouts_router.patch("/{session_id}", response_model=WorkoutSessionResponse)
def update_workout(
    session_id: UUID,
    payload: WorkoutSessionUpdate,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Update notes or workout_date on a session."""
    user_id: str = user["uid"]

    session = (
        db.query(WorkoutSession)
        .filter(
            WorkoutSession.id == session_id,
            WorkoutSession.user_id == user_id,
            WorkoutSession.deleted_at.is_(None),
        )
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Workout session not found")

    if payload.notes is not None:
        session.notes = payload.notes
    if payload.workout_date is not None:
        session.workout_date = payload.workout_date

    db.commit()
    db.refresh(session)
    return _build_session_response(db, session)


# ── Task 7.6 — DELETE /api/workouts/{session_id} ─────────────────────────────

from fastapi import Response  # noqa: E402  (import kept near its use for clarity)


@workouts_router.delete("/{session_id}", status_code=204)
def delete_workout(
    session_id: UUID,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Soft-delete a workout session."""
    user_id: str = user["uid"]

    session = (
        db.query(WorkoutSession)
        .filter(
            WorkoutSession.id == session_id,
            WorkoutSession.user_id == user_id,
            WorkoutSession.deleted_at.is_(None),
        )
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail="Workout session not found")

    session.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=204)


# ── Helper ────────────────────────────────────────────────────────────────────

def _build_plan_response(db: Session, plan: WorkoutPlan) -> WorkoutPlanResponse:
    """Return a WorkoutPlanResponse with days loaded from the database."""
    from app.schemas.workout import WorkoutDayResponse  # local to avoid circular

    days = (
        db.query(WorkoutDay)
        .filter(WorkoutDay.plan_id == plan.id)
        .order_by(WorkoutDay.day_of_week)
        .all()
    )
    return WorkoutPlanResponse(
        id=plan.id,
        name=plan.name,
        is_active=plan.is_active,
        days=[WorkoutDayResponse.model_validate(d) for d in days],
    )


# ── Task 7.7 — POST /api/workout-plans ───────────────────────────────────────

@plans_router.post("", response_model=WorkoutPlanResponse, status_code=201)
def create_workout_plan(
    payload: WorkoutPlanCreate,
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Create a new workout plan with its day structure."""
    user_id: str = user["uid"]

    plan = WorkoutPlan(
        user_id=user_id,
        name=payload.name,
        is_active=True,
    )
    db.add(plan)
    db.flush()  # get plan.id

    day_rows: list[WorkoutDay] = []
    for day_input in payload.days:
        day_row = WorkoutDay(
            plan_id=plan.id,
            day_of_week=day_input.day_of_week,
            muscle_groups=day_input.muscle_groups,
        )
        db.add(day_row)
        day_rows.append(day_row)

    db.commit()
    db.refresh(plan)
    for day_row in day_rows:
        db.refresh(day_row)

    return _build_plan_response(db, plan)


# ── Task 7.7 — GET /api/workout-plans ────────────────────────────────────────

@plans_router.get("", response_model=List[WorkoutPlanResponse])
def list_workout_plans(
    db: Session = Depends(get_db),
    user: dict = Depends(get_current_user),
):
    """Return all workout plans for the current user, newest first."""
    user_id: str = user["uid"]

    plans = (
        db.query(WorkoutPlan)
        .filter(WorkoutPlan.user_id == user_id)
        .order_by(WorkoutPlan.created_at.desc())
        .all()
    )
    return [_build_plan_response(db, p) for p in plans]

