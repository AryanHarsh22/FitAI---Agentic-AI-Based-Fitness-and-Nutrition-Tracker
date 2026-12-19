"""Firebase Admin SDK initialisation and FastAPI auth dependency."""
import os
from functools import lru_cache

import firebase_admin
from firebase_admin import credentials, auth
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.core.config import get_settings

bearer_scheme = HTTPBearer()


@lru_cache(maxsize=1)
def _get_firebase_app() -> firebase_admin.App:
    """Initialise the Firebase Admin SDK once and cache the app instance."""
    settings = get_settings()
    sa_path = settings.FIREBASE_SERVICE_ACCOUNT_PATH

    # Resolve relative paths from the backend/ directory
    if not os.path.isabs(sa_path):
        base = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        sa_path = os.path.join(base, sa_path)

    if not os.path.exists(sa_path):
        raise RuntimeError(
            f"Firebase service account file not found at: {sa_path}. "
            "Set FIREBASE_SERVICE_ACCOUNT_PATH in backend/.env."
        )

    cred = credentials.Certificate(sa_path)
    # Avoid re-initialising if the default app already exists (e.g. during tests)
    try:
        return firebase_admin.get_app()
    except ValueError:
        return firebase_admin.initialize_app(cred)


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> dict:
    """
    FastAPI dependency.  Verifies the Firebase ID token from the Authorization
    header and returns the decoded token payload (contains uid, email, etc.).

    Raises HTTP 401 for missing, expired, or invalid tokens.
    """
    _get_firebase_app()  # ensure SDK is initialised

    token = credentials.credentials
    try:
        decoded = auth.verify_id_token(token)
        return decoded
    except auth.ExpiredIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except auth.InvalidIdTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid token: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Could not validate credentials: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )
