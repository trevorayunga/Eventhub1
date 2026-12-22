import os
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.transport import requests
from google.oauth2 import id_token
from sqlalchemy.orm import Session

from .db import User, get_db

# local fallback only; set a real JWT_SECRET in production
SECRET = os.getenv("JWT_SECRET", "dev-only-secret-change-me-in-production")
bearer = HTTPBearer(auto_error=False)


def tokens(user_id: int) -> dict:
    """Create a short-lived access token and a longer refresh token."""
    def make(kind, life):
        exp = datetime.now(timezone.utc) + life
        return jwt.encode({"sub": str(user_id), "type": kind, "exp": exp}, SECRET, "HS256")

    return {
        "access_token": make("access", timedelta(minutes=30)),
        "refresh_token": make("refresh", timedelta(days=7)),
    }


def read_token(token: str, kind: str, db: Session) -> User:
    try:
        data = jwt.decode(token, SECRET, algorithms=["HS256"])
        user = db.get(User, int(data["sub"])) if data["type"] == kind else None
    except (jwt.InvalidTokenError, KeyError, ValueError):
        user = None
    if not user:
        raise HTTPException(401, "Invalid or expired token")
    return user


def current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    return read_token(cred.credentials if cred else "", "access", db)


def firebase_verifier():
    """A dependency, so tests can replace Firebase with a fake."""
    def verify(credential: str) -> dict:
        project_id = os.getenv("FIREBASE_PROJECT_ID")
        if not project_id:
            raise ValueError("Firebase is not configured")
        claims = id_token.verify_firebase_token(
            credential, requests.Request(), audience=project_id
        )
        if claims.get("iss") != f"https://securetoken.google.com/{project_id}":
            raise ValueError("Wrong token issuer")
        return claims

    return verify