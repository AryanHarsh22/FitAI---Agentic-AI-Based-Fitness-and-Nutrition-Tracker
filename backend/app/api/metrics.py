"""Body metrics API router."""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.firebase import get_current_user
from app.db.session import get_db
from app.models.metrics import BodyMetric
from app.models.user import FitnessProfile
from app.schemas.metrics import BodyMetricCreate, BodyMetricResponse

metrics_router = APIRouter(prefix="/api/body-metrics", tags=["metrics"])


@metrics_router.post(
    "",
    response_model=BodyMetricResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_body_metric(
    body: BodyMetricCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> BodyMetricResponse:
    """Log a body metric reading for the authenticated user.

    - **weight_kg**: required; also updates ``FitnessProfile.current_weight_kg``
      if a profile exists.
    - **measured_at**: defaults to the current UTC time when omitted.
    """
    measured_at = body.measured_at or datetime.now(timezone.utc)

    metric = BodyMetric(
        user_id=current_user["uid"],
        weight_kg=body.weight_kg,
        body_fat_pct=body.body_fat_pct,
        waist_cm=body.waist_cm,
        chest_cm=body.chest_cm,
        arm_cm=body.arm_cm,
        notes=body.notes,
        measured_at=measured_at,
    )
    db.add(metric)

    # Keep FitnessProfile.current_weight_kg in sync
    profile = (
        db.query(FitnessProfile)
        .filter(FitnessProfile.user_id == current_user["uid"])
        .first()
    )
    if profile is not None:
        profile.current_weight_kg = body.weight_kg

    db.commit()
    db.refresh(metric)

    return BodyMetricResponse(
        id=metric.id,
        weight_kg=float(metric.weight_kg),
        body_fat_pct=metric.body_fat_pct,
        waist_cm=metric.waist_cm,
        chest_cm=metric.chest_cm,
        arm_cm=metric.arm_cm,
        notes=metric.notes,
        measured_at=metric.measured_at,
    )


@metrics_router.get("", response_model=list[BodyMetricResponse])
def list_body_metrics(
    start_date: date | None = Query(None, description="Inclusive start date (YYYY-MM-DD)"),
    end_date: date | None = Query(None, description="Inclusive end date (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[BodyMetricResponse]:
    """Return body metric entries for the authenticated user, ordered oldest first.

    Both ``start_date`` and ``end_date`` are optional.  When provided the
    filter is **inclusive** — start is treated as ``00:00:00`` and end as
    ``23:59:59`` UTC.
    """
    query = db.query(BodyMetric).filter(BodyMetric.user_id == current_user["uid"])

    if start_date is not None:
        window_start = datetime(
            start_date.year, start_date.month, start_date.day,
            0, 0, 0, tzinfo=timezone.utc,
        )
        query = query.filter(BodyMetric.measured_at >= window_start)

    if end_date is not None:
        window_end = datetime(
            end_date.year, end_date.month, end_date.day,
            23, 59, 59, tzinfo=timezone.utc,
        )
        query = query.filter(BodyMetric.measured_at <= window_end)

    metrics = query.order_by(BodyMetric.measured_at.asc()).all()

    return [
        BodyMetricResponse(
            id=m.id,
            weight_kg=float(m.weight_kg),
            body_fat_pct=m.body_fat_pct,
            waist_cm=m.waist_cm,
            chest_cm=m.chest_cm,
            arm_cm=m.arm_cm,
            notes=m.notes,
            measured_at=m.measured_at,
        )
        for m in metrics
    ]


@metrics_router.get("/latest", response_model=BodyMetricResponse)
def get_latest_body_metric(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> BodyMetricResponse:
    """Return the most recent body metric entry for the authenticated user.

    Returns 404 when no entries exist yet.
    """
    metric = (
        db.query(BodyMetric)
        .filter(BodyMetric.user_id == current_user["uid"])
        .order_by(BodyMetric.measured_at.desc())
        .first()
    )
    if metric is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No body metric entries found.",
        )

    return BodyMetricResponse(
        id=metric.id,
        weight_kg=float(metric.weight_kg),
        body_fat_pct=metric.body_fat_pct,
        waist_cm=metric.waist_cm,
        chest_cm=metric.chest_cm,
        arm_cm=metric.arm_cm,
        notes=metric.notes,
        measured_at=metric.measured_at,
    )
