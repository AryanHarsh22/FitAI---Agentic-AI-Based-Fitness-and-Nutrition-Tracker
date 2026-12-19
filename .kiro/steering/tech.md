# FitAI – Tech Stack

## Backend

| Layer | Technology |
|---|---|
| Runtime | Python 3.15 (venv at `backend/venv/`) |
| Web framework | FastAPI 0.168 + Uvicorn |
| ORM | SQLAlchemy 2.1 |
| Migrations | Alembic 1.20 |
| Database | PostgreSQL 19 (local), psycopg2-binary driver |
| Auth | Firebase Admin SDK 7.8 (ID token verification) |
| AI agents | LangGraph (planned) with LangChain tool wrappers |
| LLM | Provider-agnostic via `LLM_PROVIDER` env var — Gemini default, OpenAI/Anthropic supported |
| Validation | Pydantic v2 + pydantic-settings |
| Config | `python-dotenv` / `pydantic-settings` loading `backend/.env` |

## Frontend

| Layer | Technology |
|---|---|
| Framework | React 18 + TypeScript |
| Build tool | Vite 5 (dev server on port 5173) |
| Styling | Tailwind CSS v4 (via `@tailwindcss/vite` plugin) |
| Charts | Recharts (planned) |
| State | Zustand (planned) |
| Data fetching | React Query / TanStack Query (planned) |
| Auth | Firebase JS SDK |

## External APIs

- **USDA FoodData Central** – primary nutrition lookup
- **Open Food Facts** – fallback nutrition lookup
- **Firebase Authentication** – email/password auth, ID tokens

## Common Commands

### Backend

```powershell
# From backend/
cd "d:\AI Projects\FitAI\backend"

# Activate virtualenv
.\venv\Scripts\Activate.ps1

# Start dev server
uvicorn app.main:app --reload

# Run migrations
alembic upgrade head

# Generate a new migration
alembic revision --autogenerate -m "description"

# Run tests
pytest
```

### Frontend

```powershell
# From frontend/
cd "d:\AI Projects\FitAI\frontend"

# Dev server (proxies /api → http://localhost:8000)
npm run dev

# Type-check + production build
npm run build

# Lint
npm run lint

# Preview production build
npm run preview
```

## Environment Variables

Backend (`backend/.env`):
- `DATABASE_URL` – PostgreSQL connection string
- `FIREBASE_SERVICE_ACCOUNT_PATH` – path to Firebase service account JSON
- `LLM_PROVIDER` – `gemini` | `openai` | `anthropic`
- `GEMINI_API_KEY` / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`
- `USDA_API_KEY`

Settings are loaded via `app/core/config.py` using `pydantic-settings` with an `@lru_cache` singleton (`get_settings()`). Always use `get_settings()` rather than reading `os.environ` directly.
