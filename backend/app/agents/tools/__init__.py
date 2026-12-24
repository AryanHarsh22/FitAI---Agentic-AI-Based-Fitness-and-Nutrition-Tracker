"""LangChain @tool wrappers for the FitAI agent layer.

Each module exposes tools that call the service/model layer directly,
bypassing the HTTP API.  Tools create their own database sessions via
SessionLocal and close them after use.
"""
from app.agents.tools.nutrition_tools import (
    search_food,
    log_meal,
    get_daily_nutrition,
    get_weekly_nutrition,
)
from app.agents.tools.workout_tools import (
    log_workout_session,
    get_workout_history,
    get_exercise_history,
    search_exercise,
)
from app.agents.tools.profile_tools import (
    get_user_profile,
    get_body_metrics,
    log_body_metric,
)
from app.agents.tools.progress_tools import (
    get_weekly_nutrition_summary,
    get_workout_consistency,
    save_ai_insight,
)

__all__ = [
    # Nutrition
    "search_food",
    "log_meal",
    "get_daily_nutrition",
    "get_weekly_nutrition",
    # Workouts
    "log_workout_session",
    "get_workout_history",
    "get_exercise_history",
    "search_exercise",
    # Profile / metrics
    "get_user_profile",
    "get_body_metrics",
    "log_body_metric",
    # Progress / recommendations
    "get_weekly_nutrition_summary",
    "get_workout_consistency",
    "save_ai_insight",
]
