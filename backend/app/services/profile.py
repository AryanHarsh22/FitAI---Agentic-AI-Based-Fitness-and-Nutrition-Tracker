"""
Profile calculation service.

Implements:
- Mifflin-St Jeor BMR
- Harris-Benedict activity multiplier
- Goal-based calorie adjustment
- Macro targets (protein 2g/kg LBM, fats 25% kcal, carbs remainder)
"""
from app.models.user import ActivityLevel, FitnessGoalType, Sex

# ── Activity multipliers (Harris-Benedict) ────────────────────────────────────

ACTIVITY_MULTIPLIERS: dict[ActivityLevel, float] = {
    ActivityLevel.sedentary:          1.2,
    ActivityLevel.lightly_active:     1.375,
    ActivityLevel.moderately_active:  1.55,
    ActivityLevel.very_active:        1.725,
}

# ── Goal-based calorie adjustments (kcal/day) ─────────────────────────────────

GOAL_CALORIE_ADJUSTMENTS: dict[FitnessGoalType, float] = {
    FitnessGoalType.muscle_building: +300,
    FitnessGoalType.fat_loss:        -500,
    FitnessGoalType.recomposition:     0,
    FitnessGoalType.strength:        +200,
    FitnessGoalType.general_fitness:   0,
}


def calculate_bmr(sex: Sex, weight_kg: float, height_cm: float, age: int) -> float:
    """Mifflin-St Jeor BMR equation."""
    if sex == Sex.male:
        return 10 * weight_kg + 6.25 * height_cm - 5 * age + 5
    else:
        return 10 * weight_kg + 6.25 * height_cm - 5 * age - 161


def calculate_tdee(bmr: float, activity_level: ActivityLevel) -> float:
    """Total Daily Energy Expenditure = BMR × activity multiplier."""
    return bmr * ACTIVITY_MULTIPLIERS[activity_level]


def estimate_lean_body_mass(sex: Sex, weight_kg: float, height_cm: float) -> float:
    """
    Boer formula for LBM estimate.
    Used to anchor protein targets to lean mass rather than total weight.
    """
    if sex == Sex.male:
        return 0.407 * weight_kg + 0.267 * height_cm - 19.2
    else:
        return 0.252 * weight_kg + 0.473 * height_cm - 48.3


def calculate_nutrition_targets(
    sex: Sex,
    weight_kg: float,
    height_cm: float,
    age: int,
    activity_level: ActivityLevel,
    goal_type: FitnessGoalType,
) -> dict:
    """
    Returns a dict with keys:
        daily_calorie_target, protein_target_g, carbs_target_g,
        fats_target_g, fibre_target_g

    Protein logic:
    - muscle_building / strength: 2.0 g per kg total body weight
      (the gold-standard for hypertrophy and strength goals)
    - all other goals: 2.0 g per kg LBM (Boer formula)
      (sufficient for maintenance, fat loss, and recomposition)
    """
    bmr = calculate_bmr(sex, weight_kg, height_cm, age)
    tdee = calculate_tdee(bmr, activity_level)
    adjustment = GOAL_CALORIE_ADJUSTMENTS[goal_type]
    calories = round(tdee + adjustment, 1)

    high_protein_goals = {FitnessGoalType.muscle_building, FitnessGoalType.strength}
    if goal_type in high_protein_goals:
        protein_g = round(2.0 * weight_kg, 1)       # 2 g per kg body weight
    else:
        lbm = estimate_lean_body_mass(sex, weight_kg, height_cm)
        protein_g = round(2.0 * lbm, 1)              # 2 g per kg LBM

    fats_g    = round((calories * 0.25) / 9, 1)      # 25% of kcal ÷ 9 kcal/g
    carbs_kcal = calories - (protein_g * 4) - (fats_g * 9)
    carbs_g   = round(max(carbs_kcal / 4, 0), 1)     # never negative
    fibre_g   = 25.0  # standard recommendation

    return {
        "daily_calorie_target": calories,
        "protein_target_g":     protein_g,
        "carbs_target_g":       carbs_g,
        "fats_target_g":        fats_g,
        "fibre_target_g":       fibre_g,
    }
