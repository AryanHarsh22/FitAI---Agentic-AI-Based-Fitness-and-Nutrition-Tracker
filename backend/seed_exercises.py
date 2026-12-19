"""
Seed ~100 common exercises into the exercises table.
Run from backend/ with the venv active:
    python seed_exercises.py
"""
import sys
import os

sys.path.insert(0, os.path.dirname(__file__))

from app.db.session import SessionLocal
from app.models.workout import Exercise, MuscleGroup

EXERCISES = [
    # ── CHEST ──────────────────────────────────────────────────────────────
    ("Barbell Bench Press",        MuscleGroup.chest,     ["triceps", "shoulders"], "barbell"),
    ("Dumbbell Bench Press",       MuscleGroup.chest,     ["triceps", "shoulders"], "dumbbell"),
    ("Incline Barbell Press",      MuscleGroup.chest,     ["shoulders", "triceps"], "barbell"),
    ("Incline Dumbbell Press",     MuscleGroup.chest,     ["shoulders", "triceps"], "dumbbell"),
    ("Decline Bench Press",        MuscleGroup.chest,     ["triceps"],              "barbell"),
    ("Cable Fly",                  MuscleGroup.chest,     [],                       "cable"),
    ("Dumbbell Fly",               MuscleGroup.chest,     [],                       "dumbbell"),
    ("Push-Up",                    MuscleGroup.chest,     ["triceps", "shoulders"], "bodyweight"),
    ("Chest Dip",                  MuscleGroup.chest,     ["triceps"],              "bodyweight"),
    ("Machine Chest Press",        MuscleGroup.chest,     ["triceps"],              "machine"),
    # ── BACK ───────────────────────────────────────────────────────────────
    ("Pull-Up",                    MuscleGroup.back,      ["biceps"],               "bodyweight"),
    ("Chin-Up",                    MuscleGroup.back,      ["biceps"],               "bodyweight"),
    ("Barbell Deadlift",           MuscleGroup.back,      ["legs", "glutes"],       "barbell"),
    ("Romanian Deadlift",          MuscleGroup.back,      ["glutes", "legs"],       "barbell"),
    ("Barbell Row",                MuscleGroup.back,      ["biceps"],               "barbell"),
    ("Dumbbell Row",               MuscleGroup.back,      ["biceps"],               "dumbbell"),
    ("Seated Cable Row",           MuscleGroup.back,      ["biceps"],               "cable"),
    ("Lat Pulldown",               MuscleGroup.back,      ["biceps"],               "cable"),
    ("T-Bar Row",                  MuscleGroup.back,      ["biceps"],               "barbell"),
    ("Face Pull",                  MuscleGroup.back,      ["shoulders"],            "cable"),
    # ── SHOULDERS ──────────────────────────────────────────────────────────
    ("Overhead Press",             MuscleGroup.shoulders, ["triceps"],              "barbell"),
    ("Dumbbell Shoulder Press",    MuscleGroup.shoulders, ["triceps"],              "dumbbell"),
    ("Arnold Press",               MuscleGroup.shoulders, ["triceps"],              "dumbbell"),
    ("Lateral Raise",              MuscleGroup.shoulders, [],                       "dumbbell"),
    ("Front Raise",                MuscleGroup.shoulders, [],                       "dumbbell"),
    ("Reverse Pec Deck",           MuscleGroup.shoulders, ["back"],                 "machine"),
    ("Upright Row",                MuscleGroup.shoulders, ["biceps", "back"],       "barbell"),
    ("Cable Lateral Raise",        MuscleGroup.shoulders, [],                       "cable"),
    # ── BICEPS ─────────────────────────────────────────────────────────────
    ("Barbell Curl",               MuscleGroup.biceps,    [],                       "barbell"),
    ("Dumbbell Curl",              MuscleGroup.biceps,    [],                       "dumbbell"),
    ("Hammer Curl",                MuscleGroup.biceps,    ["forearms"],             "dumbbell"),
    ("Incline Dumbbell Curl",      MuscleGroup.biceps,    [],                       "dumbbell"),
    ("Preacher Curl",              MuscleGroup.biceps,    [],                       "barbell"),
    ("Cable Curl",                 MuscleGroup.biceps,    [],                       "cable"),
    ("Concentration Curl",         MuscleGroup.biceps,    [],                       "dumbbell"),
    ("EZ-Bar Curl",                MuscleGroup.biceps,    [],                       "barbell"),
    # ── TRICEPS ────────────────────────────────────────────────────────────
    ("Tricep Pushdown",            MuscleGroup.triceps,   [],                       "cable"),
    ("Skull Crusher",              MuscleGroup.triceps,   [],                       "barbell"),
    ("Overhead Tricep Extension",  MuscleGroup.triceps,   [],                       "dumbbell"),
    ("Close-Grip Bench Press",     MuscleGroup.triceps,   ["chest"],                "barbell"),
    ("Diamond Push-Up",            MuscleGroup.triceps,   ["chest"],                "bodyweight"),
    ("Tricep Dip",                 MuscleGroup.triceps,   [],                       "bodyweight"),
    ("Cable Overhead Extension",   MuscleGroup.triceps,   [],                       "cable"),
    ("Kickback",                   MuscleGroup.triceps,   [],                       "dumbbell"),
    # ── LEGS ───────────────────────────────────────────────────────────────
    ("Barbell Squat",              MuscleGroup.legs,      ["glutes", "core"],       "barbell"),
    ("Front Squat",                MuscleGroup.legs,      ["glutes", "core"],       "barbell"),
    ("Goblet Squat",               MuscleGroup.legs,      ["glutes"],               "dumbbell"),
    ("Leg Press",                  MuscleGroup.legs,      ["glutes"],               "machine"),
    ("Hack Squat",                 MuscleGroup.legs,      ["glutes"],               "machine"),
    ("Bulgarian Split Squat",      MuscleGroup.legs,      ["glutes"],               "dumbbell"),
    ("Lunge",                      MuscleGroup.legs,      ["glutes"],               "dumbbell"),
    ("Walking Lunge",              MuscleGroup.legs,      ["glutes"],               "dumbbell"),
    ("Leg Extension",              MuscleGroup.legs,      [],                       "machine"),
    ("Leg Curl",                   MuscleGroup.legs,      [],                       "machine"),
    ("Seated Leg Curl",            MuscleGroup.legs,      [],                       "machine"),
    ("Stiff-Leg Deadlift",         MuscleGroup.legs,      ["glutes"],               "barbell"),
    ("Calf Raise",                 MuscleGroup.legs,      [],                       "machine"),
    ("Seated Calf Raise",          MuscleGroup.legs,      [],                       "machine"),
    ("Box Jump",                   MuscleGroup.legs,      ["glutes"],               "bodyweight"),
    # ── GLUTES ─────────────────────────────────────────────────────────────
    ("Hip Thrust",                 MuscleGroup.glutes,    ["legs"],                 "barbell"),
    ("Glute Bridge",               MuscleGroup.glutes,    [],                       "bodyweight"),
    ("Cable Kickback",             MuscleGroup.glutes,    [],                       "cable"),
    ("Sumo Deadlift",              MuscleGroup.glutes,    ["legs", "back"],         "barbell"),
    ("Step-Up",                    MuscleGroup.glutes,    ["legs"],                 "dumbbell"),
    ("Abductor Machine",           MuscleGroup.glutes,    [],                       "machine"),
    # ── CORE ───────────────────────────────────────────────────────────────
    ("Plank",                      MuscleGroup.core,      [],                       "bodyweight"),
    ("Crunch",                     MuscleGroup.core,      [],                       "bodyweight"),
    ("Sit-Up",                     MuscleGroup.core,      [],                       "bodyweight"),
    ("Leg Raise",                  MuscleGroup.core,      [],                       "bodyweight"),
    ("Hanging Leg Raise",          MuscleGroup.core,      [],                       "bodyweight"),
    ("Russian Twist",              MuscleGroup.core,      [],                       "bodyweight"),
    ("Ab Wheel Rollout",           MuscleGroup.core,      [],                       "equipment"),
    ("Cable Crunch",               MuscleGroup.core,      [],                       "cable"),
    ("Side Plank",                 MuscleGroup.core,      [],                       "bodyweight"),
    ("Bicycle Crunch",             MuscleGroup.core,      [],                       "bodyweight"),
    ("Mountain Climber",           MuscleGroup.core,      ["cardio"],               "bodyweight"),
    # ── CARDIO ─────────────────────────────────────────────────────────────
    ("Treadmill Run",              MuscleGroup.cardio,    [],                       "machine"),
    ("Cycling",                    MuscleGroup.cardio,    [],                       "machine"),
    ("Rowing Machine",             MuscleGroup.cardio,    ["back", "legs"],         "machine"),
    ("Jump Rope",                  MuscleGroup.cardio,    [],                       "equipment"),
    ("Elliptical",                 MuscleGroup.cardio,    [],                       "machine"),
    ("Stair Climber",              MuscleGroup.cardio,    ["legs", "glutes"],       "machine"),
    ("Burpee",                     MuscleGroup.cardio,    ["chest", "legs"],        "bodyweight"),
    ("Battle Ropes",               MuscleGroup.cardio,    ["shoulders"],            "equipment"),
    # ── FULL BODY ──────────────────────────────────────────────────────────
    ("Power Clean",                MuscleGroup.full_body, ["back", "legs"],         "barbell"),
    ("Clean and Press",            MuscleGroup.full_body, ["shoulders", "legs"],    "barbell"),
    ("Kettlebell Swing",           MuscleGroup.full_body, ["glutes", "back"],       "kettlebell"),
    ("Thruster",                   MuscleGroup.full_body, ["shoulders", "legs"],    "barbell"),
    ("Snatch",                     MuscleGroup.full_body, ["back", "shoulders"],    "barbell"),
    ("Turkish Get-Up",             MuscleGroup.full_body, [],                       "kettlebell"),
    ("Bear Crawl",                 MuscleGroup.full_body, ["core"],                 "bodyweight"),
    ("Farmer's Carry",             MuscleGroup.full_body, ["forearms", "core"],     "dumbbell"),
    ("Sled Push",                  MuscleGroup.full_body, ["legs", "glutes"],       "equipment"),
    ("Box Step-Up with Press",     MuscleGroup.full_body, ["shoulders", "legs"],    "dumbbell"),
]


def seed():
    db = SessionLocal()
    try:
        existing = db.query(Exercise).count()
        if existing > 0:
            print(f"Exercises table already has {existing} rows — skipping seed.")
            return

        exercises = [
            Exercise(
                name=name,
                muscle_group=muscle_group,
                secondary_muscles=secondary if secondary else None,
                equipment=equipment,
            )
            for name, muscle_group, secondary, equipment in EXERCISES
        ]
        db.bulk_save_objects(exercises)
        db.commit()
        total = db.query(Exercise).count()
        print(f"Seeded {total} exercises successfully.")
    except Exception as e:
        db.rollback()
        print(f"Seed failed: {e}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
