from fastapi import FastAPI, Depends, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import logging

from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.metrics import metrics_router
from app.api.nutrition import router as nutrition_router, meals_router, nutrition_summary_router
from app.api.profile import router as profile_router
from app.api.workouts import exercises_router, workouts_router, plans_router
from app.core.firebase import get_current_user

logger = logging.getLogger(__name__)

app = FastAPI(
    title="FitAI API",
    version="0.1.0",
    description="Agentic AI fitness assistant backend",
)

# ── CORS ──────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Security headers ──────────────────────────────────────────────────────────

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response

# ── Request size limit (10 MB) ────────────────────────────────────────────────

_MAX_REQUEST_BYTES = 10 * 1024 * 1024  # 10 MB

@app.middleware("http")
async def limit_request_size(request: Request, call_next):
    content_length = request.headers.get("content-length")
    if content_length and int(content_length) > _MAX_REQUEST_BYTES:
        return JSONResponse(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            content={"detail": "Request body too large (max 10 MB)."},
        )
    return await call_next(request)

# ── Global exception handler ──────────────────────────────────────────────────

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error(
        "Unhandled exception on %s %s: %s",
        request.method,
        request.url.path,
        exc,
        exc_info=True,
    )
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An internal server error occurred. Please try again."},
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
app.include_router(chat_router)
app.include_router(profile_router)
app.include_router(nutrition_router)
app.include_router(meals_router)
app.include_router(nutrition_summary_router)
app.include_router(exercises_router)
app.include_router(workouts_router)
app.include_router(plans_router)
app.include_router(metrics_router)

