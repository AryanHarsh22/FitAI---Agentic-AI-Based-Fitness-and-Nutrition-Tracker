# FitAI – Implementation Plan

**Version:** 1.0
**Project Type:** Agentic AI / Full-Stack Development / Health & Fitness

---

## Problem Statement

Build a full-stack Agentic AI fitness assistant where users log meals and workouts in natural language, track calories, macros, and exercise history against personal goals, and receive AI-driven progress analysis and recommendations — all powered by a LangGraph multi-agent backend (FastAPI + PostgreSQL) and a React/Tailwind dashboard.

---

## Requirements Summary

- **Full MVP scope** — all 16 MVP items from the PRD
- **Project location** — `d:\AI Projects\FitAI\`
- **LLM** — provider-agnostic abstraction (OpenAI default), swappable via `.env`
- **Auth** — Firebase Authentication (email/password for MVP)
- **Database** — PostgreSQL 19 (locally installed), SQLAlchemy ORM, Alembic migrations
- **Nutrition data** — USDA FoodData Central (primary) + Open Food Facts (fallback) + seeded Indian food table
- **Frontend** — React + Vite + Tailwind CSS + Recharts
- **Agents** — 6 LangGraph agents: Profile, Nutrition, Workout, Progress, Recommendation, Conversational

---

## Pre-Development Setup

> Complete these steps before starting Task 1.

1. Install **Python 3.12** from [python.org](https://www.python.org/downloads/windows/) — check **"Add Python to PATH"** during setup
2. Fix npm in PowerShell (run once in an elevated terminal):
   ```powershell
   Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser
   ```
3. Add PostgreSQL to PATH (run once in an elevated terminal):
   ```powershell
   [System.Environment]::SetEnvironmentVariable("PATH", $env:PATH + ";C:\Program Files\PostgreSQL\19\bin", "Machine")
   ```
4. Create a **Firebase project** at [console.firebase.google.com](https://console.firebase.google.com) → enable Email/Password auth → download the service account JSON
5. Get a **USDA FoodData Central API key** from [fdc.nal.usda.gov](https://fdc.nal.usda.gov) (free, instant)
6. Get an **LLM API key** (OpenAI, Gemini, or Anthropic — your choice)

---

## Architecture Overview

```mermaid
graph TD
    User["User (Browser)"]
    FE["React Frontend\n(Vite + Tailwind + Recharts)"]
    FB["Firebase Auth\n(ID Token)"]
    API["FastAPI Backend\n(Python)"]
    LG["LangGraph Orchestrator"]
    A1["Profile Agent"]
    A2["Nutrition Agent"]
    A3["Workout Agent"]
    A4["Progress Agent"]
    A5["Recommendation Agent"]
    A6["Conversational Agent (Router)"]
    DB["PostgreSQL 19"]
    USDA["USDA FoodData Central API"]
    OFF["Open Food Facts API"]

    User --> FE
    FE --> FB
    FE --> API
    API --> FB
    API --> LG
    LG --> A6
    A6 --> A1
    A6 --> A2
    A6 --> A3
    A6 --> A4
    A6 --> A5
    A1 & A2 & A3 & A4 & A5 --> DB
    A2 --> USDA
    A2 --> OFF
```

---

## Folder Structure

```
FitAI/
├── backend/
│   ├── app/
│   │   ├── api/              # FastAPI routers
│   │   ├── agents/           # LangGraph agents
│   │   ├── models/           # SQLAlchemy ORM models
│   │   ├── schemas/          # Pydantic schemas
│   │   ├── services/         # Business logic, nutrition lookup, calcs
│   │   ├── db/               # Database session, Alembic config
│   │   └── core/             # Config, Firebase admin, LLM factory
│   ├── alembic/
│   ├── tests/
│   ├── .env
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── components/
    │   ├── pages/
    │   ├── hooks/
    │   ├── store/
    │   └── lib/
    ├── .env
    └── package.json
```

---

## Task Breakdown

---

### Task 1: Project Scaffold and Environment Configuration

**Objective:** Create the full project folder structure, initialize both backend and frontend repositories, and confirm all tooling works end-to-end.

**Implementation guidance:**
- Rename the workspace folder to `FitAI` (or create `d:\AI Projects\FitAI\`)
- Create `backend/` and `frontend/` subdirectories
- In `backend/`: create a Python virtual environment (`python -m venv venv`), install initial packages (`fastapi uvicorn python-dotenv pydantic sqlalchemy psycopg2-binary alembic firebase-admin`), create `requirements.txt`
- In `frontend/`: scaffold with Vite React template (`npm create vite@latest frontend -- --template react`), install Tailwind CSS, configure `tailwind.config.js` and `postcss.config.js`
- Create `.env` files for both backend and frontend with placeholder keys (DB URL, Firebase config, LLM key, USDA key)
- Add `.gitignore` entries for `venv/`, `.env`, `node_modules/`
- Initialize a git repository at the project root with an initial commit

**Tests:** Confirm `uvicorn app.main:app --reload` starts without errors and returns `{"status": "ok"}` from a `/health` endpoint. Confirm `npm run dev` renders the Vite default page.

**Demo:** Both servers start cleanly. The `/health` endpoint responds. The browser shows the React app.

---

### Task 2: PostgreSQL Database Schema and Alembic Migrations

**Objective:** Define all 15 database tables from the PRD as SQLAlchemy models and apply them to PostgreSQL via Alembic.

**Implementation guidance:**
- Create a `fitai` PostgreSQL database and a dedicated `fitai_user` role
- Define SQLAlchemy models for all 15 tables: `users`, `fitness_profiles`, `fitness_goals`, `nutrition_targets`, `food_items`, `meals`, `meal_items`, `workout_plans`, `workout_days`, `exercises`, `workout_sessions`, `exercise_logs`, `body_metrics`, `ai_insights`, `conversation_history`
- Key field decisions:
  - `food_items`: `calories_per_100g NUMERIC(8,2)`, `protein_per_100g`, `carbs_per_100g`, `fats_per_100g`, `fibre_per_100g`, `source ENUM('usda','off','custom')`
  - `exercise_logs`: `sets JSONB` storing `[{set_number, reps, weight_kg}]` per exercise per session
  - `meal_items`: `quantity_grams NUMERIC(8,2)`, `calories NUMERIC(8,2)`, `protein`, `carbs`, `fats`
  - `conversation_history`: `role ENUM('user','assistant')`, `message TEXT`, `agent_used VARCHAR`
- All tables get `created_at TIMESTAMP` and `updated_at TIMESTAMP`; user-owned tables get `user_id UUID FK`
- Configure Alembic, run `alembic revision --autogenerate`, apply with `alembic upgrade head`
- Write a `seed_exercises.py` script that inserts ~100 common exercises with muscle group mappings

**Tests:** Write pytest fixtures that create and tear down test rows for each model. Assert foreign key constraints reject orphaned records.

**Demo:** `alembic upgrade head` completes with all 15 tables visible in `psql`. The seed script populates the exercises table.

---

### Task 3: Firebase Authentication Integration

**Objective:** Secure all backend API routes using Firebase ID token verification. Build the React login/register screens.

**Implementation guidance:**
- **Backend:** Initialize `firebase-admin` with the service account JSON in `backend/app/core/firebase.py`. Write a FastAPI dependency `get_current_user(token: str)` that calls `auth.verify_id_token(token)` and returns the Firebase UID. On first verified login, upsert a row into the `users` table using the Firebase UID as the primary key.
- **Backend:** Protect all non-health routes with this dependency using FastAPI's `Depends(get_current_user)`
- **Frontend:** Install `firebase` JS SDK. Create `lib/firebase.ts` with `initializeApp`, `getAuth`. Build `LoginPage` and `RegisterPage` components using `createUserWithEmailAndPassword` and `signInWithEmailAndPassword`. Store the ID token in memory (not localStorage) and attach it as a `Bearer` token on every API request via an Axios interceptor. Use `onAuthStateChanged` to manage auth state globally (React Context or Zustand).
- Create a protected `PrivateRoute` wrapper that redirects unauthenticated users to `/login`

**Tests:** Test that a request without a token returns HTTP 401. Test that a request with a valid mock token passes. Test that the frontend redirects correctly when unauthenticated.

**Demo:** Register a new user via the React UI → token is issued → the `/health` endpoint returns 200 with auth. Navigating to any protected page without login redirects to `/login`.

---

### Task 4: User Profile and Onboarding API

**Objective:** Build the profile creation flow — the first thing a new user completes after registering.

**Implementation guidance:**
- **Backend:** Create `POST /api/profile`, `GET /api/profile`, and `PATCH /api/profile` FastAPI routes. The POST creates rows in `fitness_profiles`, `fitness_goals`, and `nutrition_targets` together in one transaction.
- Accept: `age`, `height_cm`, `weight_kg`, `sex`, `activity_level` (enum: sedentary/lightly_active/moderately_active/very_active), `fitness_goal` (enum: muscle_building/fat_loss/recomposition/strength/general_fitness), `dietary_preferences` (array of strings), `workout_days_per_week`
- Automatically calculate `daily_calorie_target` using the Mifflin-St Jeor equation with the Harris-Benedict activity multiplier, then apply a goal-based adjustment (+300 kcal for muscle building, -500 for fat loss, 0 for maintenance). Calculate macro targets as: protein = 2.0g × lean body mass estimate, fats = 25% of calories, carbs = remainder.
- Store calculated targets in `nutrition_targets`
- **Frontend:** Build a multi-step onboarding form (3 steps: personal info → goal selection → dietary preferences). After submission, redirect to the main dashboard. Skip onboarding if profile already exists.

**Tests:** Unit test the calorie/macro calculation functions with known inputs and expected outputs. Test that the API rejects invalid activity levels.

**Demo:** A new user completes onboarding → profile is saved → navigating to `/api/profile` returns the correct calculated targets.

---

### Task 5: Nutrition Database Integration and Food Search Service

**Objective:** Build the food lookup service that all nutrition features depend on — USDA primary, Open Food Facts fallback, seeded Indian food table.

**Implementation guidance:**
- **USDA FoodData Central:** Implement `services/nutrition/usda.py` with a `search_food(query: str, quantity_g: float)` function that calls `https://api.nal.usda.gov/fdc/v1/foods/search?query=...&api_key=...` and parses the nutrients response (nutrient IDs: 1008=calories, 1003=protein, 1005=carbs, 1004=fats, 1079=fibre). Scale values from per-100g to the requested quantity.
- **Open Food Facts:** Implement `services/nutrition/off.py` as a fallback using `https://world.openfoodfacts.org/cgi/search.pl?search_terms=...&json=1`
- **Indian food seed table:** Create `seed_indian_foods.py` with ~80 common Indian foods (roti, dal, rice, paneer, chicken curry, etc.) with per-100g values sourced from IFCT or USDA data. These are inserted into the `food_items` table with `source='custom'`
- **Unified resolver:** `services/nutrition/resolver.py` — check `food_items` table first (custom/cached), then USDA, then OFF. Cache USDA/OFF results into `food_items` to avoid repeat API calls.
- Pydantic schema `NutritionResult` with `food_name`, `quantity_g`, `calories`, `protein_g`, `carbs_g`, `fats_g`, `fibre_g`, `source`

**Tests:** Unit test the USDA parser with a mocked API response. Test that the resolver checks the local table before making external calls. Test quantity scaling (200g chicken should return 2× the per-100g values).

**Demo:** `GET /api/foods/search?q=chicken+breast&quantity=200` returns a structured nutrition result with calories and macros.

---

### Task 6: Nutrition Tracking API — Meal Logging and Daily Totals

**Objective:** Build the REST endpoints for creating, reading, and totalling meals — the data layer the Nutrition Agent will write to.

**Implementation guidance:**
- `POST /api/meals` — accepts `meal_type` (breakfast/lunch/dinner/snack), `logged_at` (datetime, defaults to now), and `items: [{food_name, quantity_g}]`. For each item, call the food resolver from Task 5, compute nutrition, insert into `meals` and `meal_items`.
- `GET /api/meals?date=YYYY-MM-DD` — returns all meals and items for a given day
- `GET /api/nutrition/daily?date=YYYY-MM-DD` — returns aggregated totals: `{calories_consumed, protein_g, carbs_g, fats_g, fibre_g}` plus the user's targets from `nutrition_targets` and the remaining amounts
- `PATCH /api/meals/{meal_id}` — update a meal item's quantity, recalculate nutrition
- `DELETE /api/meals/{meal_id}` — soft-delete with `deleted_at` timestamp
- `GET /api/nutrition/weekly` — returns daily totals for the past 7 days (used by Recharts on the frontend)

**Tests:** Test that logging "200g chicken breast" creates the correct `meal_items` row with accurate macros. Test that the daily total aggregation sums all meals correctly. Test that deleting a meal reduces the daily total.

**Demo:** POST a meal with two food items → GET `/api/nutrition/daily` returns the correct calorie and macro totals with remaining amounts shown.

---

### Task 7: Workout Tracking API — Sessions, Exercises, and Volume

**Objective:** Build the REST endpoints for workout sessions and exercise logs — the data layer the Workout Agent will write to.

**Implementation guidance:**
- `GET /api/exercises?search=bench` — fuzzy search the exercises table (pg_trgm or ILIKE)
- `POST /api/workouts` — create a session with `workout_date`, `muscle_groups[]`, and `exercises: [{exercise_id, sets: [{reps, weight_kg}]}]`. Calculate `total_volume_kg = sum(reps × weight_kg)` per exercise and store it. Check for personal records: if the max weight for this exercise across all previous sessions is exceeded, flag it in `exercise_logs.is_pr = true`.
- `GET /api/workouts?start_date=...&end_date=...` — list sessions with exercise details
- `GET /api/workouts/{session_id}` — full session detail
- `GET /api/exercises/{exercise_id}/history` — all logged sets for one exercise, sorted by date (used for progression charts)
- `PATCH /api/workouts/{session_id}` — edit session
- `DELETE /api/workouts/{session_id}` — soft-delete
- `POST /api/workout-plans` and `GET /api/workout-plans` — CRUD for the weekly split (which muscle groups train on which days)

**Tests:** Test that volume is calculated correctly. Test that a new personal record is correctly flagged. Test that the exercise history endpoint returns sets in chronological order.

**Demo:** POST a chest workout with bench press 4×8 at 70kg → GET `/api/exercises/{id}/history` shows the session → volume = 4×8×70 = 2240kg.

---

### Task 8: Body Metrics API

**Objective:** Build the endpoint for logging and retrieving body measurements.

**Implementation guidance:**
- `POST /api/body-metrics` — log `weight_kg`, `body_fat_pct` (optional), `waist_cm`, `chest_cm`, `arm_cm`, `notes`, `measured_at` (datetime)
- `GET /api/body-metrics?start_date=...&end_date=...` — returns all entries in range, sorted by date
- `GET /api/body-metrics/latest` — the most recent entry (used by the dashboard widget)
- When a new weight is logged, update `fitness_profiles.current_weight_kg` as well

**Tests:** Test that posting a weight entry updates the profile. Test that the date-range filter returns only entries within range.

**Demo:** Log three body weight entries on different dates → GET with a date range returns all three in order → the dashboard widget shows the latest weight.

---

### Task 9: LangGraph Agent Foundation — Shared State, LLM Factory, and Tool Registry

**Objective:** Build the shared infrastructure all six agents depend on before implementing any agent.

**Implementation guidance:**
- **LLM factory** (`core/llm.py`): reads `LLM_PROVIDER` from `.env` (openai/gemini/anthropic), instantiates the correct `langchain_*` chat model with the appropriate API key. Defaults to OpenAI `gpt-4o-mini`. This is the single place to swap providers.
- **Shared state** (`agents/state.py`): define a `FitAIState` TypedDict (LangGraph state schema) with fields: `user_id`, `user_message`, `intent`, `agent_outputs` (dict), `final_response`, `conversation_history` (last N messages), `active_date`, `needs_confirmation`, `confirmation_data`
- **Tool registry** (`agents/tools/`): wrap the Task 5–8 service functions as LangChain `@tool`-decorated functions. Each tool takes typed Pydantic arguments and returns structured data. Tools include: `get_daily_nutrition`, `log_meal`, `get_workout_history`, `log_workout_session`, `get_user_profile`, `get_exercise_history`, `get_body_metrics`, `log_body_metric`, `search_food`
- **Base agent class** (`agents/base.py`): shared prompt template structure, error handling wrapper, retry logic (3 attempts with exponential backoff on LLM calls)
- Implement `POST /api/chat` endpoint stub that accepts `{message: str}` and returns `{response: str}` — it will be wired to the full graph in Task 11

**Tests:** Test that the LLM factory returns the correct model class for each provider. Test that each tool function returns the correct Pydantic schema. Test that the state TypedDict validates correctly.

**Demo:** Call `POST /api/chat` with `{"message": "hello"}` and receive a stub response. The LLM factory correctly initializes with the configured provider.

---

### Task 10: Profile, Nutrition, and Workout Agents

**Objective:** Implement the three data-domain agents that read and write fitness records.

**Implementation guidance:**

**Profile Agent** (`agents/profile_agent.py`):
- System prompt focused on user profile management
- Bound tools: `get_user_profile`, `update_nutrition_targets`
- Handles intents: retrieve profile info, update goals, recalculate targets
- Returns structured profile data into `agent_outputs["profile"]`

**Nutrition Agent** (`agents/nutrition_agent.py`):
- System prompt instructs: extract food items and quantities from natural language, call `search_food` for each, call `log_meal` to save, never guess calorie values
- Bound tools: `search_food`, `log_meal`, `get_daily_nutrition`, `get_weekly_nutrition`
- For ambiguous quantities (e.g. "a bowl of dal"), the agent asks a clarifying question by setting `needs_confirmation = True` with the ambiguous item in `confirmation_data` before saving
- Returns structured nutrition summary into `agent_outputs["nutrition"]`

**Workout Agent** (`agents/workout_agent.py`):
- System prompt instructs: extract exercise names, sets, reps, weights; map exercises to muscle groups using the exercises table; call `log_workout_session`
- Bound tools: `search_exercise`, `log_workout_session`, `get_workout_history`, `get_exercise_history`
- Calculates and reports total volume and flags new PRs in its response
- Returns structured workout summary into `agent_outputs["workout"]`

**Tests:** Test the Nutrition Agent with the message "I ate 200g chicken and 2 rotis" — assert it calls `search_food` twice, then `log_meal`. Test the Workout Agent with "bench press 4x8 at 70kg" — assert it correctly parses sets=4, reps=8, weight=70. Use mocked tools to avoid live DB calls in tests.

**Demo:** Send "I had 60g oats and 250ml milk for breakfast" → agent identifies two food items, retrieves nutrition, saves the meal, and responds with a macro breakdown.

---

### Task 11: Progress, Recommendation, and Conversational Agents + LangGraph Graph

**Objective:** Implement the final three agents and wire all six into a working LangGraph graph with intent routing.

**Implementation guidance:**

**Progress Agent** (`agents/progress_agent.py`):
- Bound tools: `get_weekly_nutrition_summary`, `get_workout_consistency`, `get_exercise_progression`, `get_body_weight_trend`
- Compares actual data against targets; computes 7-day and 30-day averages; identifies trends
- Returns structured analysis into `agent_outputs["progress"]`

**Recommendation Agent** (`agents/recommendation_agent.py`):
- Receives `agent_outputs` from other agents already populated in state
- Synthesizes findings into actionable, conservative recommendations
- Never modifies the user's workout plan automatically — always phrases changes as suggestions
- Saves output to `ai_insights` table

**Conversational Agent / Router** (`agents/router.py`):
- First node in the LangGraph graph
- Classifies `user_message` into one of: `log_food`, `log_workout`, `query_nutrition`, `query_workout`, `progress_analysis`, `recommendation`, `profile_management`, `general_chat`
- Sets `intent` in state and routes to the appropriate agent node(s)
- After agent execution, generates the final natural language response from `agent_outputs`
- Maintains last 10 messages of `conversation_history` for follow-up context

**LangGraph Graph** (`agents/graph.py`):
- Define nodes: `router → [profile | nutrition | workout | progress | recommendation] → response_formatter`
- Use `StateGraph(FitAIState)` with conditional edges from the router based on `intent`
- Multi-agent paths: progress_analysis → runs nutrition + workout + progress + recommendation in sequence
- Wire the compiled graph to `POST /api/chat`

**Conversation history:** save each `(user_message, final_response, agent_used, user_id)` to `conversation_history` table after every turn. Load the last 10 entries at the start of each request to populate `conversation_history` in state.

**Tests:** Test that "How many calories today?" routes to the Nutrition Agent. Test that "Analyse my progress" triggers the multi-agent path. Test that follow-up "compare with yesterday" resolves using conversation history. Use mocked LLM calls.

**Demo:** Full conversation flow: "I ate 200g chicken" → meal saved, macro breakdown shown. "How much protein is left?" → retrieves today's total, calculates remainder. "What should I train tomorrow?" → checks workout split and recent sessions, suggests next muscle group.

---

### Task 12: React Dashboard — Layout, Navigation, and Daily Overview

**Objective:** Build the main application shell and the daily dashboard page.

**Implementation guidance:**
- Create a persistent sidebar layout with navigation links: Dashboard, Nutrition, Workouts, Progress, Chat, Profile
- **Dashboard page** (`/dashboard`):
  - Today's date header
  - Calorie ring chart (Recharts `RadialBarChart`) showing consumed vs target
  - Three macro progress bars (protein, carbs, fats) using `Progress` bar components
  - Today's workout status card (planned vs completed)
  - Latest body weight card
  - Quick-add buttons: "Log Meal" and "Log Workout" (open modal forms)
  - Recent AI insights panel (last entry from `ai_insights`)
- All data fetched from the Task 6–8 endpoints on page load
- Use React Query (`@tanstack/react-query`) for data fetching and caching
- Use Zustand for auth state and global UI state
- Tailwind dark-mode-ready colour scheme (dark background, accent colour configurable)

**Tests:** Component tests (Vitest + React Testing Library) for the calorie ring rendering correctly at 0%, 50%, 100% fill. Test that the dashboard shows "No workout logged yet" when no session exists for today.

**Demo:** Dashboard shows real data: today's calories consumed with the ring chart, macro bars, and the latest weight entry.

---

### Task 13: Nutrition Dashboard Page

**Objective:** Build the full nutrition tracking UI with meal history and weekly trend charts.

**Implementation guidance:**
- **Nutrition page** (`/nutrition`):
  - Date picker (default today) — changing it reloads all data for that date
  - Daily totals card: calories, protein, carbs, fats, fibre with target vs actual
  - Meal list: grouped by meal type (Breakfast / Lunch / Dinner / Snacks), each item showing food name, quantity, and calories. Edit and delete buttons per item.
  - "Add Meal" button — opens a modal form with meal type selector and free-text food input (routed through `POST /api/meals` directly, not through the AI chat for manual entry)
  - Weekly calorie trend: `LineChart` (Recharts) showing the last 7 days of daily calories with the target as a reference line
  - Weekly protein trend: same layout
- Inline edit: clicking a meal item quantity opens an inline input that calls `PATCH /api/meals/{id}`

**Tests:** Test that changing the date picker fetches data for the new date. Test that deleting a meal item calls the DELETE endpoint and removes it from the UI.

**Demo:** View today's meals broken down by type. Edit a quantity inline and see totals update. View the 7-day calorie trend chart.

---

### Task 14: Workout Dashboard Page

**Objective:** Build the full workout tracking UI with exercise history and progression charts.

**Implementation guidance:**
- **Workout page** (`/workouts`):
  - Weekly split view: a 7-day grid showing planned muscle groups per day (from `workout_plans`) and whether a session was completed that day (from `workout_sessions`)
  - Session history list: each session shows date, muscle groups, total volume, and an expand toggle that reveals the exercise breakdown (sets × reps × weight)
  - Personal records panel: top PRs per exercise (heaviest single set)
  - Exercise progression chart: select an exercise from a dropdown → `LineChart` (Recharts) plotting max weight per session over time, using the `/api/exercises/{id}/history` endpoint
  - "Log Workout" button: opens a structured form — select muscle groups, add exercises from the exercise library, add sets/reps/weight rows manually
  - Workout plan editor: a simple form to assign muscle groups to each weekday

**Tests:** Test that the weekly grid correctly marks a day as completed when a session exists. Test the progression chart renders with a minimum of one data point.

**Demo:** View this week's split with completed days highlighted. Select bench press and see a progression chart. Add a manual workout session through the form.

---

### Task 15: AI Chat Interface

**Objective:** Build the conversational chat UI that connects to the LangGraph backend.

**Implementation guidance:**
- **Chat page** (`/chat`):
  - Full-height message thread: user messages on the right, assistant on the left, Markdown rendering for assistant responses (`react-markdown`)
  - Input bar at the bottom with send button and Enter key support
  - Each assistant message shows which agent(s) handled it (small label: "Nutrition Agent", "Multi-agent" etc.) pulled from the API response metadata
  - Confirmation UI: when the backend sets `needs_confirmation = true` (e.g. ambiguous food quantity), the chat displays a confirmation card with "Confirm" and "Edit" buttons. "Confirm" re-sends the message with the confirmed data; "Edit" lets the user type a corrected quantity.
  - Success notification: when a meal or workout is saved, display a green "✓ Saved" toast
  - Load conversation history from `GET /api/chat/history` on page mount (last 20 messages)
  - Typing indicator (animated dots) while awaiting the backend response (streaming not required for MVP — standard async request is fine)

**Tests:** Test that sending a message calls `POST /api/chat` and renders the response. Test that the confirmation card appears when `needs_confirmation` is true.

**Demo:** Full end-to-end: type "I had oats and milk for breakfast" → agent responds with nutrition breakdown and confirmation → meal is saved → toast notification shown → "How much protein is left today?" → agent responds with remaining amount.

---

### Task 16: Progress Dashboard and Reports

**Objective:** Build the progress analytics page with body weight trends, workout consistency, and AI-generated weekly insights.

**Implementation guidance:**
- **Progress page** (`/progress`):
  - Body weight chart: `LineChart` (Recharts) over selectable period (7/30/90 days) using `GET /api/body-metrics`
  - Log weight button: opens a quick modal to add today's weight
  - Workout consistency: a heatmap-style calendar (or simple bar chart) showing workouts completed per week over the last 8 weeks. Use `GET /api/workouts` data.
  - Monthly exercise progression: a table of key exercises (bench press, squat, deadlift, etc.) showing current working weight vs 30 days ago
  - Nutrition consistency: weekly bar chart showing average daily calories vs target for the last 4 weeks
  - Goal progress card: shows start weight, current weight, target weight with a progress bar
  - Weekly insight card: displays the latest `ai_insights` entry with a "Generate New Insight" button that calls `POST /api/insights/generate` — this triggers the multi-agent progress + recommendation flow and saves a new insight
- `POST /api/insights/generate` backend endpoint: runs Progress Agent + Recommendation Agent, formats a summary, saves to `ai_insights`, returns the text

**Tests:** Test that the body weight chart renders with an empty state message when no metrics exist. Test that "Generate New Insight" calls the endpoint and updates the card.

**Demo:** View 30-day body weight trend. Click "Generate New Insight" → the system analyses 30 days of nutrition and workout data and returns a personalized summary paragraph.

---

### Task 17: End-to-End Testing, Error Handling, and Security Hardening

**Objective:** Cover the full system with integration tests, harden error paths, and verify security constraints before deployment.

**Implementation guidance:**
- **Integration tests** (pytest): run against a test PostgreSQL database (separate `fitai_test` DB). Write tests for all 6 MVP success metrics from the PRD:
  - Food extraction: a set of 20 natural language meal inputs; assert ≥95% produce correct food items and quantities
  - Workout extraction: 20 natural language workout inputs; assert ≥95% parse correctly
  - Calorie calculation: 10 known food quantities with reference values; assert exact match
  - Duplicate prevention: submit the same meal twice; assert only one `meals` row is created
- **Error handling:**
  - USDA/OFF API failure → fall back gracefully, ask user to confirm food manually
  - LLM timeout → return a user-facing error message, do not crash
  - Unknown food item → agent asks for clarification rather than guessing
  - Ambiguous exercise name → agent presents top 3 matches and asks user to confirm
- **Security:**
  - Verify that `GET /api/nutrition/daily` for user A cannot return user B's data (test with two separate tokens)
  - Confirm all API keys are loaded from `.env` and never hard-coded
  - Add rate limiting to `POST /api/chat` (10 requests/minute per user) using `slowapi`
  - Validate all Pydantic schemas reject out-of-range values (negative weights, impossibly high calories)

**Tests:** The integration test suite itself is the deliverable here. All tests must pass.

**Demo:** Run `pytest tests/` and show a passing test report. Demonstrate that a request with user A's token cannot read user B's meals.

---

### Task 18: Deployment Configuration

**Objective:** Containerise the application with Docker Compose and prepare it for deployment to AWS EC2 or equivalent.

**Implementation guidance:**
- Write `Dockerfile` for the backend: Python 3.12 slim base, copy requirements, run Alembic migrations as the entrypoint, then start Uvicorn
- Write `Dockerfile` for the frontend: Node 20 build stage, Nginx serve stage
- Write `docker-compose.yml` with three services: `backend`, `frontend`, `postgres` (using the official Postgres 19 image). Mount a named volume for Postgres data. Set all secrets via environment variables from a `.env` file at the compose root.
- Add a `docker-compose.prod.yml` override for production: Uvicorn with 4 workers, Nginx reverse proxy for the frontend, no exposed dev ports
- Write a `deploy.sh` script: SSH to EC2, pull the latest git commit, run `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`
- Add a GitHub Actions workflow (`.github/workflows/deploy.yml`) that runs the pytest suite on every push to `main` and reports pass/fail (deployment step is manual for MVP)

**Tests:** Verify `docker compose up` builds both images successfully and all three containers start and pass health checks.

**Demo:** `docker compose up` starts the full stack. The frontend is accessible on `localhost:3000`, the API on `localhost:8000`, and the health endpoint returns 200.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | React 18, Vite, Tailwind CSS, Recharts, React Query, Zustand |
| Backend | Python 3.12, FastAPI, SQLAlchemy, Alembic, Pydantic |
| Agentic AI | LangGraph, LangChain, OpenAI / Gemini / Anthropic (configurable) |
| Database | PostgreSQL 19 |
| Auth | Firebase Authentication (email/password) |
| Nutrition Data | USDA FoodData Central, Open Food Facts, Custom Indian food seed |
| Deployment | Docker, Docker Compose, AWS EC2, GitHub Actions |

---

## Success Metrics

| Metric | Target |
|---|---|
| Food logging extraction accuracy | ≥ 95% on test dataset |
| Workout logging extraction accuracy | ≥ 95% on test dataset |
| Nutritional calculation accuracy | 100% against supplied reference values |
| Successful database operations | ≥ 99% |
| Average standard logging response | ≤ 5 seconds |
| Duplicate record prevention | ≥ 99% |
| User query intent classification | ≥ 90% |
