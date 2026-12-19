# Import all models here so Alembic autogenerate can detect them.
from app.models.user import User, FitnessProfile, FitnessGoal, NutritionTarget  # noqa: F401
from app.models.nutrition import FoodItem, Meal, MealItem  # noqa: F401
from app.models.workout import WorkoutPlan, WorkoutDay, Exercise, WorkoutSession, ExerciseLog  # noqa: F401
from app.models.metrics import BodyMetric, AIInsight, ConversationHistory  # noqa: F401
