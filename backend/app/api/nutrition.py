"""Nutrition API router — food search and meal logging endpoints."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.firebase import get_current_user
from app.db.session import get_db
from app.models.nutrition import FoodItem, Meal, MealItem, MealType
from app.models.user import NutritionTarget
from app.schemas.nutrition import (
    DailyNutritionResponse,
    FoodSearchResponse,
    MealCreate,
    MealItemResponse,
    MealItemUpdate,
    MealResponse,
    WeeklyNutritionResponse,
)
from app.services.nutrition.resolver import resolve_food
from sqlalchemy import func as sa_func

router = APIRouter(prefix="/api/foods", tags=["nutrition"])
meals_router = APIRouter(prefix="/api/meals", tags=["nutrition"])
nutrition_summary_router = APIRouter(prefix="/api/nutrition", tags=["nutrition"])


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_meal_response(meal: Meal, items: list[MealItem]) -> MealResponse:
    """Build a MealResponse from an ORM Meal and its MealItem rows."""
    item_responses = [
        MealItemResponse(
            id=mi.id,
            food_name=mi.food_name,
            quantity_g=float(mi.quantity_grams),
            calories=float(mi.calories),
            protein_g=float(mi.protein),
            carbs_g=float(mi.carbs),
            fats_g=float(mi.fats),
            fibre_g=float(mi.fibre),
        )
        for mi in items
    ]
    return MealResponse(
        id=meal.id,
        meal_type=meal.meal_type.value,
        logged_at=meal.logged_at,
        items=item_responses,
        total_calories=sum(float(mi.calories) for mi in items),
        total_protein_g=sum(float(mi.protein) for mi in items),
        total_carbs_g=sum(float(mi.carbs) for mi in items),
        total_fats_g=sum(float(mi.fats) for mi in items),
    )


@router.get("/search", response_model=FoodSearchResponse)
async def search_food(
    q: str = Query(..., description="Food name to search for"),
    quantity: float = Query(100.0, gt=0, description="Quantity in grams"),
    db: Session = Depends(get_db),
    _current_user: dict = Depends(get_current_user),
) -> FoodSearchResponse:
    """Search for nutritional information for a food item.

    - **q**: food name (required, non-empty)
    - **quantity**: serving size in grams (default 100 g)

    Returns a `FoodSearchResponse` with up to one result drawn from the local
    cache, USDA FoodData Central, or Open Food Facts — in that order.
    """
    if not q.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query parameter 'q' must not be empty.",
        )
    if len(q) > 200:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Query parameter 'q' must not exceed 200 characters.",
        )

    result = await resolve_food(q.strip(), quantity, db)
    results = [result] if result is not None else []

    return FoodSearchResponse(
        query=q.strip(),
        results=results,
        total=len(results),
    )


@meals_router.post("", response_model=MealResponse, status_code=status.HTTP_201_CREATED)
async def log_meal(
    body: MealCreate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> MealResponse:
    """Log a meal with one or more food items.

    - **meal_type**: one of `breakfast`, `lunch`, `dinner`, `snack`
    - **logged_at**: ISO-8601 datetime; defaults to the current UTC time
    - **items**: list of `{food_name, quantity_g}` entries

    Nutrition for each item is resolved via the local cache → USDA → Open Food
    Facts chain.  Items whose food name cannot be resolved are skipped; if *no*
    items resolve successfully the request returns **422**.
    """
    # Validate meal_type against the enum
    try:
        meal_type_enum = MealType(body.meal_type)
    except ValueError:
        valid = [e.value for e in MealType]
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid meal_type '{body.meal_type}'. Must be one of: {valid}.",
        )

    logged_at = body.logged_at or datetime.now(timezone.utc)

    # Resolve nutrition for each item
    resolved_items: list[dict] = []
    unresolved: list[str] = []

    for item in body.items:
        nutrition = await resolve_food(item.food_name, item.quantity_g, db)
        if nutrition is None:
            unresolved.append(item.food_name)
            continue
        resolved_items.append({"request": item, "nutrition": nutrition})

    if not resolved_items:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Could not resolve nutrition data for any of the provided items: "
                f"{unresolved}. No meal was created."
            ),
        )

    # Persist the Meal row
    meal = Meal(
        user_id=current_user["uid"],
        meal_type=meal_type_enum,
        logged_at=logged_at,
    )
    db.add(meal)
    db.flush()  # get meal.id before inserting meal_items

    # Persist MealItem rows
    meal_item_rows: list[MealItem] = []
    for entry in resolved_items:
        req = entry["request"]
        n = entry["nutrition"]

        # resolve_food guarantees the food was just cached; look it up
        food_item = (
            db.query(FoodItem)
            .filter(sa_func.lower(FoodItem.name) == n.food_name.lower())
            .first()
        )
        if food_item is None:
            # Fallback: skip (shouldn't happen — resolver just cached it)
            unresolved.append(req.food_name)
            continue

        mi = MealItem(
            meal_id=meal.id,
            food_item_id=food_item.id,
            food_name=n.food_name,
            quantity_grams=Decimal(str(req.quantity_g)),
            calories=Decimal(str(n.calories)),
            protein=Decimal(str(n.protein_g)),
            carbs=Decimal(str(n.carbs_g)),
            fats=Decimal(str(n.fats_g)),
            fibre=Decimal(str(n.fibre_g)),
        )
        db.add(mi)
        meal_item_rows.append(mi)

    if not meal_item_rows:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                f"Could not persist any meal items. Unresolved foods: {unresolved}."
            ),
        )

    db.commit()
    db.refresh(meal)
    for mi in meal_item_rows:
        db.refresh(mi)

    # Build response
    item_responses = [
        MealItemResponse(
            id=mi.id,
            food_name=mi.food_name,
            quantity_g=float(mi.quantity_grams),
            calories=float(mi.calories),
            protein_g=float(mi.protein),
            carbs_g=float(mi.carbs),
            fats_g=float(mi.fats),
            fibre_g=float(mi.fibre),
        )
        for mi in meal_item_rows
    ]

    return MealResponse(
        id=meal.id,
        meal_type=meal.meal_type.value,
        logged_at=meal.logged_at,
        items=item_responses,
        total_calories=sum(float(mi.calories) for mi in meal_item_rows),
        total_protein_g=sum(float(mi.protein) for mi in meal_item_rows),
        total_carbs_g=sum(float(mi.carbs) for mi in meal_item_rows),
        total_fats_g=sum(float(mi.fats) for mi in meal_item_rows),
    )


@meals_router.get("", response_model=list[MealResponse])
def list_meals_by_date(
    date: date = Query(..., description="Date to fetch meals for (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[MealResponse]:
    """Return all non-deleted meals logged by the authenticated user on `date`.

    The filter uses a half-open interval `[date 00:00:00 UTC, date+1 00:00:00 UTC)`
    against `logged_at` so timezone arithmetic is correct regardless of the
    client's local time.
    """
    day_start = datetime(date.year, date.month, date.day, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    meals = (
        db.query(Meal)
        .filter(
            Meal.user_id == current_user["uid"],
            Meal.deleted_at.is_(None),
            Meal.logged_at >= day_start,
            Meal.logged_at < day_end,
        )
        .order_by(Meal.logged_at)
        .all()
    )

    responses: list[MealResponse] = []
    for meal in meals:
        items = (
            db.query(MealItem)
            .filter(MealItem.meal_id == meal.id)
            .all()
        )
        responses.append(_build_meal_response(meal, items))

    return responses


@meals_router.get("/{meal_id}", response_model=MealResponse)
def get_meal(
    meal_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> MealResponse:
    """Return a single meal by ID, or 404 if it doesn't exist or is soft-deleted."""
    meal = (
        db.query(Meal)
        .filter(
            Meal.id == meal_id,
            Meal.user_id == current_user["uid"],
            Meal.deleted_at.is_(None),
        )
        .first()
    )
    if meal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meal {meal_id} not found.",
        )

    items = db.query(MealItem).filter(MealItem.meal_id == meal.id).all()
    return _build_meal_response(meal, items)


@meals_router.patch("/{meal_id}", response_model=MealResponse)
def update_meal_item(
    meal_id: UUID,
    body: MealItemUpdate,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> MealResponse:
    """Update the quantity of a single item within a meal.

    - **meal_id**: the meal that owns the item
    - **item_id**: the specific ``MealItem`` to update
    - **quantity_g**: the new quantity in grams; nutrition is recalculated from
      the food item's per-100g values stored in the ``food_items`` table

    Returns the full updated ``MealResponse``, or 404 if the meal or item is
    not found / doesn't belong to the authenticated user.
    """
    # Load meal — must belong to current user and not be soft-deleted
    meal = (
        db.query(Meal)
        .filter(
            Meal.id == meal_id,
            Meal.user_id == current_user["uid"],
            Meal.deleted_at.is_(None),
        )
        .first()
    )
    if meal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meal {meal_id} not found.",
        )

    # Load the specific MealItem within that meal
    meal_item = (
        db.query(MealItem)
        .filter(MealItem.id == body.item_id, MealItem.meal_id == meal_id)
        .first()
    )
    if meal_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"MealItem {body.item_id} not found in meal {meal_id}.",
        )

    # Load the referenced FoodItem for per-100g values
    food_item = db.get(FoodItem, meal_item.food_item_id)
    if food_item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"FoodItem for MealItem {body.item_id} no longer exists.",
        )

    # Recalculate nutrition for the new quantity
    new_qty = Decimal(str(body.quantity_g))
    factor = new_qty / Decimal("100")

    meal_item.quantity_grams = new_qty
    meal_item.calories = (food_item.calories_per_100g * factor).quantize(Decimal("0.01"))
    meal_item.protein = (food_item.protein_per_100g * factor).quantize(Decimal("0.01"))
    meal_item.carbs = (food_item.carbs_per_100g * factor).quantize(Decimal("0.01"))
    meal_item.fats = (food_item.fats_per_100g * factor).quantize(Decimal("0.01"))
    meal_item.fibre = (food_item.fibre_per_100g * factor).quantize(Decimal("0.01"))

    db.commit()
    db.refresh(meal_item)

    # Return full updated meal response
    all_items = db.query(MealItem).filter(MealItem.meal_id == meal.id).all()
    return _build_meal_response(meal, all_items)


@meals_router.delete("/{meal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meal(
    meal_id: UUID,
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> Response:
    """Soft-delete a meal by setting its `deleted_at` timestamp.

    Returns 204 No Content on success, or 404 if the meal doesn't exist,
    is already deleted, or belongs to a different user.
    """
    meal = (
        db.query(Meal)
        .filter(
            Meal.id == meal_id,
            Meal.user_id == current_user["uid"],
            Meal.deleted_at.is_(None),
        )
        .first()
    )
    if meal is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Meal {meal_id} not found.",
        )

    meal.deleted_at = datetime.now(timezone.utc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@nutrition_summary_router.get("/daily", response_model=DailyNutritionResponse)
def get_daily_nutrition(
    date: date = Query(..., description="Date to summarise (YYYY-MM-DD)"),
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> DailyNutritionResponse:
    """Return the authenticated user's nutrition totals for a given date.

    Aggregates all non-deleted `MealItem` rows whose parent `Meal` falls within
    `[date 00:00 UTC, date+1 00:00 UTC)`.  Targets come from the user's
    `NutritionTarget` row; if none exists every target field is returned as 0.
    """
    day_start = datetime(date.year, date.month, date.day, tzinfo=timezone.utc)
    day_end = day_start + timedelta(days=1)

    # Aggregate meal-item totals for the day
    totals = (
        db.query(
            sa_func.coalesce(sa_func.sum(MealItem.calories), 0).label("calories"),
            sa_func.coalesce(sa_func.sum(MealItem.protein), 0).label("protein"),
            sa_func.coalesce(sa_func.sum(MealItem.carbs), 0).label("carbs"),
            sa_func.coalesce(sa_func.sum(MealItem.fats), 0).label("fats"),
            sa_func.coalesce(sa_func.sum(MealItem.fibre), 0).label("fibre"),
        )
        .join(Meal, MealItem.meal_id == Meal.id)
        .filter(
            Meal.user_id == current_user["uid"],
            Meal.deleted_at.is_(None),
            Meal.logged_at >= day_start,
            Meal.logged_at < day_end,
        )
        .one()
    )

    calories_consumed = float(totals.calories)
    protein_consumed = float(totals.protein)
    carbs_consumed = float(totals.carbs)
    fats_consumed = float(totals.fats)
    fibre_consumed = float(totals.fibre)

    # Load the user's nutrition targets (may be absent)
    target = (
        db.query(NutritionTarget)
        .filter(NutritionTarget.user_id == current_user["uid"])
        .first()
    )

    if target is not None:
        calorie_target = float(target.daily_calorie_target)
        protein_target = float(target.protein_target_g)
        carbs_target = float(target.carbs_target_g)
        fats_target = float(target.fats_target_g)
    else:
        calorie_target = 0.0
        protein_target = 0.0
        carbs_target = 0.0
        fats_target = 0.0

    return DailyNutritionResponse(
        date=date,
        calories_consumed=calories_consumed,
        protein_g=protein_consumed,
        carbs_g=carbs_consumed,
        fats_g=fats_consumed,
        fibre_g=fibre_consumed,
        calorie_target=calorie_target,
        protein_target_g=protein_target,
        carbs_target_g=carbs_target,
        fats_target_g=fats_target,
        calories_remaining=calorie_target - calories_consumed,
        protein_remaining_g=protein_target - protein_consumed,
        carbs_remaining_g=carbs_target - carbs_consumed,
        fats_remaining_g=fats_target - fats_consumed,
    )


@nutrition_summary_router.get("/weekly", response_model=WeeklyNutritionResponse)
def get_weekly_nutrition(
    db: Session = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> WeeklyNutritionResponse:
    """Return the authenticated user's nutrition totals for today and the 6 preceding days.

    Uses a single SQL query that groups ``MealItem`` rows by UTC calendar day,
    so the database does the aggregation rather than issuing 7 separate queries.
    Days with no logged meals still appear with zero consumed values and the
    user's targets.  Results are sorted oldest first.
    """
    today = datetime.now(timezone.utc).date()
    week_start_date = today - timedelta(days=6)

    window_start = datetime(week_start_date.year, week_start_date.month, week_start_date.day, tzinfo=timezone.utc)
    window_end = datetime(today.year, today.month, today.day, tzinfo=timezone.utc) + timedelta(days=1)

    # Single aggregation query grouped by calendar day (UTC).
    # date_trunc('day', ...) is a PostgreSQL function that truncates a
    # timestamptz to midnight of the same day in UTC.
    from sqlalchemy import cast, Date as SADate
    from sqlalchemy.sql.expression import label

    rows = (
        db.query(
            cast(sa_func.date_trunc("day", Meal.logged_at), SADate).label("day"),
            sa_func.coalesce(sa_func.sum(MealItem.calories), 0).label("calories"),
            sa_func.coalesce(sa_func.sum(MealItem.protein), 0).label("protein"),
            sa_func.coalesce(sa_func.sum(MealItem.carbs), 0).label("carbs"),
            sa_func.coalesce(sa_func.sum(MealItem.fats), 0).label("fats"),
            sa_func.coalesce(sa_func.sum(MealItem.fibre), 0).label("fibre"),
        )
        .join(MealItem, MealItem.meal_id == Meal.id)
        .filter(
            Meal.user_id == current_user["uid"],
            Meal.deleted_at.is_(None),
            Meal.logged_at >= window_start,
            Meal.logged_at < window_end,
        )
        .group_by("day")
        .all()
    )

    # Index results by date for O(1) lookup when filling zero-days
    daily_map: dict[date, dict] = {
        row.day: {
            "calories": float(row.calories),
            "protein": float(row.protein),
            "carbs": float(row.carbs),
            "fats": float(row.fats),
            "fibre": float(row.fibre),
        }
        for row in rows
    }

    # Load user's nutrition targets once
    target = (
        db.query(NutritionTarget)
        .filter(NutritionTarget.user_id == current_user["uid"])
        .first()
    )
    if target is not None:
        calorie_target = float(target.daily_calorie_target)
        protein_target = float(target.protein_target_g)
        carbs_target = float(target.carbs_target_g)
        fats_target = float(target.fats_target_g)
    else:
        calorie_target = protein_target = carbs_target = fats_target = 0.0

    # Build one DailyNutritionResponse per day, oldest first
    day_responses: list[DailyNutritionResponse] = []
    for offset in range(6, -1, -1):  # 6 days ago … today
        d = today - timedelta(days=offset)
        consumed = daily_map.get(d, {"calories": 0.0, "protein": 0.0, "carbs": 0.0, "fats": 0.0, "fibre": 0.0})
        day_responses.append(
            DailyNutritionResponse(
                date=d,
                calories_consumed=consumed["calories"],
                protein_g=consumed["protein"],
                carbs_g=consumed["carbs"],
                fats_g=consumed["fats"],
                fibre_g=consumed["fibre"],
                calorie_target=calorie_target,
                protein_target_g=protein_target,
                carbs_target_g=carbs_target,
                fats_target_g=fats_target,
                calories_remaining=calorie_target - consumed["calories"],
                protein_remaining_g=protein_target - consumed["protein"],
                carbs_remaining_g=carbs_target - consumed["carbs"],
                fats_remaining_g=fats_target - consumed["fats"],
            )
        )

    return WeeklyNutritionResponse(days=day_responses)
