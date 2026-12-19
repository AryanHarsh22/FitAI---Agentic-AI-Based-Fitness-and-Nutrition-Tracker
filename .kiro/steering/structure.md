# FitAI – Project Structure

```
FitAI/
├── .env                        # Root-level env (if any)
├── .gitignore
├── IMPLEMENTATION_PLAN.md      # Full task breakdown and architecture reference
├── backend/
│   ├── .env                    # Backend secrets (never commit)
│   ├── requirements.txt        # Pinned Python dependencies
│   ├── venv/                   # Python virtual environment (gitignored)
│   ├── alembic/                # Migration scripts and alembic.ini
│   ├── tests/                  # pytest test suite
│   └── app/
│       ├── main.py             # FastAPI app instance, CORS, router registration
│       ├── core/
│       │   ├── config.py       # pydantic-settings Settings class + get_settings()
│       │   ├── firebase.py     # Firebase Admin SDK init + get_current_user dependency
│       │   └── llm.py          # LLM factory (provider-agnostic)
│       ├── db/                 # SQLAlchemy engine, session factory, Base
│       ├── models/             # SQLAlchemy ORM models (one file per domain)
│       ├── schemas/            # Pydantic request/response schemas
│       ├── api/                # FastAPI routers (one file per domain)
│       ├── services/           # Business logic, nutrition lookup, calculations
│       │   └── nutrition/      # usda.py, off.py, resolver.py
│       └── agents/             # LangGraph agents
│           ├── state.py        # FitAIState TypedDict (shared graph state)
│           ├── graph.py        # StateGraph definition and compilation
│           ├── base.py         # Shared prompt templates, retry logic
│           ├── router.py       # Conversational Agent / intent classifier
│           ├── profile_agent.py
│           ├── nutrition_agent.py
│           ├── workout_agent.py
│           ├── progress_agent.py
│           ├── recommendation_agent.py
│           └── tools/          # @tool-decorated LangChain tool wrappers
└── frontend/
    ├── package.json
    ├── vite.config.ts          # Vite config; proxies /api → localhost:8000
    ├── .env                    # VITE_* public env vars (Firebase client config)
    └── src/
        ├── main.tsx            # React entry point
        ├── App.tsx             # Root component, router setup
        ├── lib/
        │   └── firebase.ts     # Firebase JS SDK init, getAuth
        ├── components/         # Reusable UI components
        ├── pages/              # Route-level page components
        │   ├── Dashboard.tsx
        │   ├── Nutrition.tsx
        │   ├── Workouts.tsx
        │   ├── Progress.tsx
        │   ├── Chat.tsx
        │   ├── Profile.tsx
        │   ├── LoginPage.tsx
        │   └── RegisterPage.tsx
        ├── hooks/              # Custom React hooks
        ├── store/              # Zustand stores (auth, UI state)
        └── assets/
```

## Key Conventions

- **API routes** live in `backend/app/api/`; each domain (nutrition, workouts, profile, etc.) has its own router file, registered in `main.py`.
- **Database models** (`backend/app/models/`) are SQLAlchemy declarative models. All user-owned tables carry `user_id UUID FK` and `created_at`/`updated_at` timestamps.
- **Schemas** (`backend/app/schemas/`) are Pydantic v2 models for request bodies and responses, kept separate from ORM models.
- **Services** (`backend/app/services/`) hold business logic and external API calls; they must not import from `app/api/`.
- **Agent tools** (`backend/app/agents/tools/`) wrap service functions as LangChain `@tool` functions with typed Pydantic arguments.
- **Config** is always accessed via `get_settings()` from `app/core/config.py` — never read `os.environ` directly.
- **Auth** on every protected endpoint uses `Depends(get_current_user)` from `app/core/firebase.py`.
- **Frontend pages** use React Query for server state and Zustand for client/auth state. Auth tokens are kept in memory, not localStorage, and attached to requests via an Axios interceptor.
- The Vite dev server proxies all `/api` requests to `http://localhost:8000`, so frontend code always calls `/api/...` without hardcoding the backend URL.
