# FitAI

An agentic AI fitness assistant that lets you log meals and workouts in plain language, tracks calories and macros against your personal goals, and delivers AI-driven progress analysis — all powered by a LangGraph multi-agent backend.

---

## What it does

- **Natural language logging** — describe a meal ("I had 200g chicken and 2 rotis") or a workout ("bench press 4×8 at 70kg") and the AI extracts and saves the structured data
- **Nutrition tracking** — daily calorie and macro (protein, carbs, fats, fibre) totals against personalized targets; 7-day trend charts
- **Workout tracking** — session logging with sets/reps/weight, volume calculations, personal record detection, and exercise progression charts
- **Body metrics** — weight and measurement history with trend charts
- **AI insights** — multi-agent progress analysis generates actionable weekly recommendations
- **Onboarding** — multi-step profile setup that auto-calculates calorie and macro targets using Mifflin-St Jeor + Harris-Benedict

---

## Tech stack

| Layer | Technology |
|---|---|
| Backend | FastAPI + Uvicorn (Python) |
| AI agents | LangGraph 1.3.5 + LangChain |
| LLM | Gemini 3.5 Flash Lite (default), swappable to OpenAI or Anthropic via env var |
| Database | PostgreSQL 19 + SQLAlchemy 2 + Alembic |
| Auth | Firebase Authentication (email/password) |
| Frontend | React 18 + TypeScript + Vite 5 |
| Styling | Tailwind CSS v4 |
| Charts | Recharts |
| State | Zustand + TanStack React Query |
| CI/CD | GitHub Actions + Docker |

---

## Agent architecture

Six LangGraph agents, all extending a shared `BaseAgent`, connected through an intent-classifying router:

```
User message
     │
     ▼
  Router (classify intent)
     │
     ├──► ProfileAgent       — profile queries, body metric logging
     ├──► NutritionAgent     — meal logging, daily/weekly nutrition queries
     ├──► WorkoutAgent       — workout logging, exercise history, PRs
     ├──► ProgressAgent      — 7-day nutrition + workout consistency analysis
     ├──► RecommendationAgent— synthesizes agent outputs → AI insight
     └──► General            — greetings, off-topic messages
```

The `NutritionAgent` runs up to 10 tool-call iterations to handle multi-item meals with retries. When a quantity is ambiguous (e.g. "a bowl of dal"), it pauses and sets a confirmation flag instead of guessing — the frontend renders a confirmation card for the user to resolve.

---

## Food lookup

Three-tier resolver, in priority order:

1. Local `food_items` table — 80 seeded Indian foods + API cache (case-insensitive match)
2. USDA FoodData Central API
3. Open Food Facts API

API results are back-calculated to per-100g and cached on first lookup to avoid repeat external calls.

---

## Project structure

```
FitAI/
├── backend/
│   ├── app/
│   │   ├── api/              # FastAPI routers (auth, profile, nutrition, workouts, metrics, chat)
│   │   ├── agents/           # LangGraph agents + tools + state + graph
│   │   ├── models/           # SQLAlchemy ORM models (15 tables)
│   │   ├── schemas/          # Pydantic request/response schemas
│   │   ├── services/         # Business logic (BMR/TDEE calc, nutrition resolver)
│   │   ├── db/               # SQLAlchemy engine + session
│   │   └── core/             # Config, Firebase admin, LLM factory
│   ├── alembic/              # Migration scripts
│   ├── tests/                # pytest suite (229 tests)
│   ├── seed_exercises.py     # Seeds 94 exercises
│   └── seed_indian_foods.py  # Seeds 80 Indian foods
└── frontend/
    └── src/
        ├── pages/            # Dashboard, Nutrition, Workouts, Chat, Progress, Profile
        ├── components/       # AppShell, PrivateRoute
        ├── hooks/            # React Query data hooks
        ├── store/            # Zustand auth store
        └── lib/              # Firebase init, Axios interceptor
```

---

## Getting started

### Prerequisites

- Python 3.12+
- Node 20+
- PostgreSQL 19
- A [Firebase project](https://console.firebase.google.com) with Email/Password auth enabled
- A Gemini, OpenAI, or Anthropic API key
- A [USDA FoodData Central API key](https://fdc.nal.usda.gov) (free)

### Backend setup

```powershell
cd backend

# Create and activate virtualenv
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Configure environment
copy .env.example .env
# Edit .env — fill in DATABASE_URL, FIREBASE_SERVICE_ACCOUNT_PATH, LLM keys

# Run migrations
alembic upgrade head

# Seed reference data (run once)
python seed_exercises.py
python seed_indian_foods.py

# Start the dev server
uvicorn app.main:app --reload
```

Backend runs at `http://localhost:8000`. Health check: `GET /health`.

### Frontend setup

```powershell
cd frontend

npm install

# Configure Firebase client keys
copy .env.example .env
# Edit .env — fill in VITE_FIREBASE_* vars

npm run dev
```

Frontend runs at `http://localhost:5173`. All `/api` requests proxy to `http://localhost:8000`.

### Environment variables

**`backend/.env`**

| Variable | Description |
|---|---|
| `DATABASE_URL` | PostgreSQL connection string (`postgresql+psycopg2://...`) |
| `FIREBASE_SERVICE_ACCOUNT_PATH` | Path to your Firebase service account JSON |
| `LLM_PROVIDER` | `gemini` \| `openai` \| `anthropic` (default: `gemini`) |
| `GEMINI_API_KEY` | Required if `LLM_PROVIDER=gemini` |
| `OPENAI_API_KEY` | Required if `LLM_PROVIDER=openai` |
| `ANTHROPIC_API_KEY` | Required if `LLM_PROVIDER=anthropic` |
| `USDA_API_KEY` | USDA FoodData Central key |

**`frontend/.env`**

| Variable | Description |
|---|---|
| `VITE_FIREBASE_API_KEY` | Firebase web app API key |
| `VITE_FIREBASE_AUTH_DOMAIN` | Firebase auth domain |
| `VITE_FIREBASE_PROJECT_ID` | Firebase project ID |
| `VITE_FIREBASE_APP_ID` | Firebase app ID |

> Do not wrap values in quotes — `pydantic-settings` reads them literally.

---

## Docker

Run the full stack (backend + frontend + PostgreSQL) with Docker Compose:

```bash
# Copy and fill in the required vars
cp .env.example .env

docker compose up
```

The frontend is served at `http://localhost:80`, the backend API at `http://localhost:8000`.

The compose file expects these variables to be set (in a `.env` file at the repo root or as shell exports):

```
POSTGRES_PASSWORD
FIREBASE_SA_PATH        # host path to your Firebase service account JSON
GEMINI_API_KEY          # or OPENAI_API_KEY / ANTHROPIC_API_KEY
USDA_API_KEY
VITE_FIREBASE_API_KEY
VITE_FIREBASE_AUTH_DOMAIN
VITE_FIREBASE_PROJECT_ID
VITE_FIREBASE_APP_ID
```

---

## Running tests

```powershell
cd backend
.\venv\Scripts\Activate.ps1
pytest
```

229 tests covering ORM models, auth, profile calculations, nutrition resolver, meal/workout/metrics APIs, LLM factory, all six agents, the LangGraph graph, and end-to-end security.

---

## CI

GitHub Actions runs on every push to `main` / `develop` and on pull requests:

- **Backend** — `pytest` against a PostgreSQL 16 service container
- **Frontend** — TypeScript type-check + Vite production build
- **Docker** — builds both images as a smoke test after the above pass

---

## Calorie and macro calculation

Targets are calculated at onboarding and stored in `nutrition_targets`:

- **BMR** — Mifflin-St Jeor (sex-specific)
- **TDEE** — BMR × Harris-Benedict activity multiplier (1.2 – 1.725)
- **Goal adjustment** — muscle building +300 kcal, fat loss −500 kcal, strength +200 kcal, all others ±0
- **Protein** — 2.0 g × body weight for muscle building / strength; 2.0 g × lean body mass (Boer formula) for all other goals
- **Fats** — 25% of total kcal ÷ 9
- **Carbs** — remainder of calories after protein and fats (clamped ≥ 0)

---

## License

MIT
