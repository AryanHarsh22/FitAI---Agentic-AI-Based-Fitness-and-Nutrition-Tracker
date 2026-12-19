# FitAI – Development Progress Report

**Date:** 19 December 2024
**Tasks completed:** 1 – 4 of 18
**Test suite:** 42 / 42 passing
**Git commits:** 5

---

## Project Overview

FitAI is an agentic AI fitness assistant that lets users log meals and workouts in natural language, tracks calories and macros against personalized goals, and delivers AI-driven progress analysis via a LangGraph multi-agent backend. The stack is FastAPI + PostgreSQL on the backend and React + Vite + Tailwind CSS on the frontend.

---

## Pre-Development Setup — Complete ✅

All environment prerequisites confirmed working before Task 1 began.

| Tool | Version | Status |
|---|---|---|
| Python | 3.15.3 | ✅ |
| npm | 11.21.3 | ✅ |
| PostgreSQL | 19.0 | ✅ (added to PATH) |
| Firebase service account JSON | `fitai-e3978-firebase-adminsdk-fbsvc-ae680ed153.json` | ✅ |
| USDA FoodData Central API key | Configured in `backend/.env` | ✅ |
| Gemini API key | Configured in `backend/.env` | ✅ |

---

## Task 1 — Project Scaffold and Environment Configuration ✅

**Commit:** `f005552`, `381e2d8`

### What was built

**Backend**
- Full folder structure created: `app/api/`, `app/agents/`, `app/models/`, `app/schemas/`, `app/services/`, `app/db/`, `app/core/`, `alembic/`, `tests/`
- Python virtual environment at `backend/venv/` with all initial packages installed
- `app/main.py` — FastAPI app with CORS middleware and `GET /health → {"status": "ok"}`
- `app/core/config.py` — `pydantic-settings` `Settings` class with `@lru_cache` singleton, loading from `backend/.env`
- `backend/.env` — placeholder keys for all services
- `backend/requirements.txt` — pinned dependency freeze

**Frontend**
- Vite 5 + React 18 + TypeScript scaffold at `frontend/`
- Tailwind CSS v4 installed via `@tailwindcss/vite` plugin (no `tailwind.config.js` needed)
- `vite.config.ts` — Tailwind plugin + `/api` proxy to `http://localhost:8000`
- `frontend/.env` — `VITE_*` placeholder vars for Firebase web config

**Repository**
- Git initialised at project root with `.gitignore` covering `venv/`, `.env`, `node_modules/`, Firebase JSON

### Tests / Demo
- `uvicorn app.main:app` → `GET /health` returned HTTP 200 ✅
- `npm run dev` → Vite server started at `localhost:5173` ✅

---

## Task 2 — PostgreSQL Database Schema and Alembic Migrations ✅

**Commit:** `7eea208`

### What was built

**Database setup**
- `fitai` database and `fitai_user` role created in PostgreSQL 19
- `fitai_test` database created for the test suite
- `app/db/session.py` — SQLAlchemy 2.1 engine (psycopg2 driver), `SessionLocal`, `get_db()` FastAPI dependency

**15 ORM models** across 3 domain files:

| File | Models |
|---|---|
| `app/models/user.py` | `User`, `FitnessProfile`, `FitnessGoal`, `NutritionTarget` |
| `app/models/nutrition.py` | `FoodItem`, `Meal`, `MealItem` |
| `app/models/workout.py` | `WorkoutPlan`, `WorkoutDay`, `Exercise`, `WorkoutSession`, `ExerciseLog` |
| `app/models/metrics.py` | `BodyMetric`, `AIInsight`, `ConversationHistory` |

**Key field decisions implemented as specified:**
- `food_items`: `calories_per_100g NUMERIC(8,2)`, all macro columns `NUMERIC(8,2)`, `source ENUM('usda','off','custom')`
- `exercise_logs`: `sets JSONB` storing `[{set_number, reps, weight_kg}]`
- `meal_items`: `quantity_grams NUMERIC(8,2)`, `calories NUMERIC(8,2)`, macro columns `NUMERIC(8,2)`
- `conversation_history`: `role ENUM('user','assistant')`, `message TEXT`, `agent_used VARCHAR`
- All tables have `created_at` / `updated_at` timestamps; user-owned tables have `user_id` with index

**Alembic**
- `alembic/env.py` wired to `get_settings()` — `DATABASE_URL` is the single source of truth
- Initial migration `9408981e0076_initial_schema_all_15_tables.py` generated and applied
- All 15 tables visible in `psql \dt`

**Seed script**
- `seed_exercises.py` — inserts 94 common exercises across 8 muscle groups (chest, back, shoulders, biceps, triceps, legs, glutes, core, cardio, full body) with equipment type and secondary muscle mappings

**Tests:** 16 pytest tests covering create, unique constraints, FK rejection, cascade deletes, JSONB storage

---

## Task 3 — Firebase Authentication Integration ✅

**Commit:** `ca224da`

### What was built

**Backend**
- `app/core/firebase.py` — initialises Firebase Admin SDK once (LRU-cached), exposes `get_current_user` FastAPI dependency that verifies Bearer ID tokens and raises typed 401s for expired/invalid tokens
- `app/api/auth.py`
  - `POST /api/auth/login` — upserts a row in `users` on first sign-in using Firebase UID as PK
  - `GET /api/auth/me` — returns decoded token payload for session checks
- `app/main.py` — registers auth router; adds `GET /health/auth` as a protected demo endpoint

**Frontend**
- `src/lib/firebase.ts` — initialises Firebase app from `VITE_*` env vars, exports `auth`
- `src/lib/axios.ts` — Axios instance with request interceptor that attaches `Bearer <token>` to every API call; tokens kept in memory, never localStorage
- `src/store/authStore.ts` — Zustand store with `user` and `loading` state
- `src/pages/LoginPage.tsx` — email/password sign-in form with error handling
- `src/pages/RegisterPage.tsx` — registration form; calls `POST /api/auth/login` after Firebase sign-up to upsert the DB row
- `src/components/PrivateRoute.tsx` — redirects unauthenticated users to `/login`; shows spinner while Firebase resolves auth state
- `src/App.tsx` — full router setup with public and protected routes; `onAuthStateChanged` listener wires Firebase auth state into Zustand

**Firebase web config** — `frontend/.env` populated with real values from the `fitai-e3978` Firebase project

**Tests:** 7 auth tests (no-token 401, bad token 401, valid mock token 200, upsert, expired token, `/me` response)

---

## Task 4 — User Profile and Onboarding API ✅

**Commit:** `da38b75`

### What was built

**Backend**
- `app/services/profile.py` — full calculation pipeline:
  - **Mifflin-St Jeor BMR** (sex-specific formula)
  - **Harris-Benedict TDEE** (activity multiplier: 1.2 → 1.725)
  - **Goal-based adjustment**: muscle building +300 kcal, fat loss −500 kcal, strength +200 kcal, recomposition/general 0
  - **Boer LBM estimate** for protein targeting
  - **Macro split**: protein = 2.0g × LBM, fats = 25% of kcal ÷ 9, carbs = remainder (clamped ≥ 0)

- `app/schemas/profile.py` — Pydantic v2 request/response schemas with range validators:
  - `age: 10–120`, `height_cm: 50–300`, `weight_kg: 20–500`, `body_fat_pct: 1–70`, `workout_days_per_week: 1–7`

- `app/api/profile.py`
  - `POST /api/profile` — creates `FitnessProfile`, `FitnessGoal`, and `NutritionTarget` in one transaction; returns 409 if profile exists
  - `GET /api/profile` — returns all three records; 404 if incomplete
  - `PATCH /api/profile` — partial update; auto-recalculates targets when any calorie-relevant field changes

**Frontend**
- `src/pages/Onboarding.tsx` — 3-step onboarding form with progress indicator:
  - Step 1: age, sex, height, weight, workout days
  - Step 2: activity level, primary goal (card-style selector), optional target weight
  - Step 3: dietary preference chips (multi-select, optional)
  - On submit: `POST /api/profile` → redirect to `/dashboard`
- `src/pages/LoginPage.tsx` — updated to check `GET /api/profile` on login; routes to `/onboarding` if no profile exists, `/dashboard` if found
- `src/pages/RegisterPage.tsx` — redirects to `/onboarding` after registration

**Tests:** 19 tests (7 service unit tests with known-value assertions + 7 API integration tests)

---

## Current Codebase Summary

### Backend files (`backend/app/`)

```
app/
├── main.py                  FastAPI app, CORS, router registration
├── core/
│   ├── config.py            Settings (pydantic-settings, @lru_cache)
│   └── firebase.py          Firebase Admin SDK + get_current_user dependency
├── db/
│   └── session.py           SQLAlchemy engine, SessionLocal, get_db()
├── models/
│   ├── user.py              User, FitnessProfile, FitnessGoal, NutritionTarget
│   ├── nutrition.py         FoodItem, Meal, MealItem
│   ├── workout.py           WorkoutPlan, WorkoutDay, Exercise, WorkoutSession, ExerciseLog
│   └── metrics.py           BodyMetric, AIInsight, ConversationHistory
├── schemas/
│   └── profile.py           Pydantic request/response schemas for profile
├── services/
│   └── profile.py           BMR, TDEE, LBM, macro calculation functions
└── api/
    ├── auth.py              POST /api/auth/login, GET /api/auth/me
    └── profile.py           POST/GET/PATCH /api/profile
```

### Frontend files (`frontend/src/`)

```
src/
├── App.tsx                  Router, auth state listener, QueryClientProvider
├── main.tsx                 React entry point
├── lib/
│   ├── firebase.ts          Firebase app init, auth export
│   └── axios.ts             Axios instance with Bearer token interceptor
├── store/
│   └── authStore.ts         Zustand: user, loading state
├── components/
│   └── PrivateRoute.tsx     Auth guard with spinner
└── pages/
    ├── LoginPage.tsx        Sign-in form → profile check → route
    ├── RegisterPage.tsx     Registration form → onboarding
    ├── Onboarding.tsx       3-step profile setup form
    ├── Dashboard.tsx        Stub (Task 12)
    ├── Nutrition.tsx        Stub (Task 13)
    ├── Workouts.tsx         Stub (Task 14)
    ├── Chat.tsx             Stub (Task 15)
    ├── Progress.tsx         Stub (Task 16)
    └── Profile.tsx          Stub (Task 4 update)
```

### Database

**15 tables** in PostgreSQL 19 (`fitai` database, `fitai_user` role):

| Table | Purpose |
|---|---|
| `users` | Firebase UID → email mapping |
| `fitness_profiles` | Age, height, weight, sex, activity level |
| `fitness_goals` | Goal type, target weight/body fat |
| `nutrition_targets` | Calculated daily calorie and macro targets |
| `food_items` | Nutrition data cache (USDA / OFF / custom) |
| `meals` | Meal sessions (breakfast/lunch/dinner/snack) |
| `meal_items` | Individual food items within a meal |
| `workout_plans` | Named weekly training splits |
| `workout_days` | Muscle groups per weekday within a plan |
| `exercises` | Exercise library (94 seeded entries) |
| `workout_sessions` | Logged workout sessions |
| `exercise_logs` | Sets/reps/weight per exercise per session (JSONB) |
| `body_metrics` | Weight, body fat, measurements over time |
| `ai_insights` | Generated AI recommendation text |
| `conversation_history` | Chat turn history per user |

### Test suite

| File | Tests | Coverage |
|---|---|---|
| `tests/test_models.py` | 16 | ORM create, unique constraints, FK rejection, cascade deletes, JSONB |
| `tests/test_auth.py` | 7 | 401/200 auth flow, upsert, expired token |
| `tests/test_profile.py` | 19 | BMR/TDEE/macro calculations, API create/get/patch/validate |
| **Total** | **42** | **42 / 42 passing** |

---

## Tasks Remaining

| Task | Description | Status |
|---|---|---|
| 5 | Nutrition database integration (USDA, Open Food Facts, Indian food seed) | ⬜ Next |
| 6 | Nutrition tracking API — meal logging and daily totals | ⬜ |
| 7 | Workout tracking API — sessions, exercises, volume | ⬜ |
| 8 | Body metrics API | ⬜ |
| 9 | LangGraph agent foundation — shared state, LLM factory, tool registry | ⬜ |
| 10 | Profile, Nutrition, and Workout agents | ⬜ |
| 11 | Progress, Recommendation, and Conversational agents + LangGraph graph | ⬜ |
| 12 | React Dashboard page | ⬜ |
| 13 | Nutrition dashboard page | ⬜ |
| 14 | Workout dashboard page | ⬜ |
| 15 | AI Chat interface | ⬜ |
| 16 | Progress dashboard and reports | ⬜ |
| 17 | End-to-end testing, error handling, security hardening | ⬜ |
| 18 | Deployment configuration (Docker, GitHub Actions) | ⬜ |

**14 tasks remaining out of 18 (22% complete)**

---

## Key Technical Decisions Made

| Decision | Rationale |
|---|---|
| `postgresql+psycopg2://` driver prefix | SQLAlchemy 2.1 defaults to psycopg3; psycopg2-binary is installed so the URL must be explicit |
| Tailwind CSS v4 via `@tailwindcss/vite` | v4 ships no `tailwind.config.js` — config lives in CSS via `@import "tailwindcss"` |
| Tokens in memory, not localStorage | Mitigates XSS token theft; Axios interceptor fetches a fresh token from `auth.currentUser` on every request |
| Boer formula for LBM | More accurate than simple weight-based protein targets; anchors protein to lean mass regardless of body fat |
| Timestamp-based UIDs in API tests | Avoids 409 conflicts when tests run repeatedly against the real DB (no test DB isolation for API tests yet) |
| `@lru_cache` on Firebase app init | Prevents re-initialisation on each request; `firebase_admin.get_app()` fallback handles test restarts |
