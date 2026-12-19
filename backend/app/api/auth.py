"""Auth router — upserts the users table on first verified login."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.firebase import get_current_user
from app.db.session import get_db
from app.models.user import User

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(
    token_data: dict = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Called by the frontend after Firebase sign-in.
    Upserts a row in the users table using the Firebase UID as the PK.
    Returns the user record.
    """
    uid: str = token_data["uid"]
    email: str = token_data.get("email", "")
    name: str = token_data.get("name", "")

    user = db.query(User).filter_by(id=uid).first()
    if user is None:
        user = User(id=uid, email=email, display_name=name or None)
        db.add(user)
    else:
        # Update email/name in case they changed in Firebase
        user.email = email
        if name:
            user.display_name = name

    db.commit()
    db.refresh(user)
    return {"uid": user.id, "email": user.email, "display_name": user.display_name}


@router.get("/me")
def get_me(token_data: dict = Depends(get_current_user)):
    """Returns the decoded token payload — useful for frontend session checks."""
    return {
        "uid": token_data["uid"],
        "email": token_data.get("email"),
        "name": token_data.get("name"),
    }
