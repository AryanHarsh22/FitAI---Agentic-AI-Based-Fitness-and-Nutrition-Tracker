from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.profile import router as profile_router
from app.core.firebase import get_current_user

app = FastAPI(
    title="FitAI API",
    version="0.1.0",
    description="Agentic AI fitness assistant backend",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Public routes ─────────────────────────────────────────────────────────────

@app.get("/health")
def health_check():
    return {"status": "ok"}


# ── Protected health check (demonstrates auth works) ─────────────────────────

@app.get("/health/auth", dependencies=[Depends(get_current_user)])
def health_check_auth():
    return {"status": "ok", "auth": True}


# ── Routers ───────────────────────────────────────────────────────────────────

app.include_router(auth_router)
app.include_router(profile_router)
