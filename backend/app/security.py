import hashlib
import os
import secrets
from datetime import timedelta
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError
from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session as DBSession
from .db import get_db
from .models import Session, User, now

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash(secrets.token_urlsafe(32))
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"
ALLOWED_ORIGINS = set(os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:8080,http://127.0.0.1:5173").split(","))

def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

def verify(password, encoded):
    try:
        return hasher.verify(encoded, password)
    except (VerifyMismatchError, InvalidHashError):
        return False

def current_user(request: Request, db: DBSession = Depends(get_db)):
    token = request.cookies.get("wb_session", "")
    session = db.get(Session, digest(token)) if token else None
    if not session or session.expires_at <= now():
        raise HTTPException(401, "Sign in to continue.")
    user = db.get(User, session.user_id)
    if not user or not user.active:
        raise HTTPException(401, "Account is inactive.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        csrf = request.headers.get("X-CSRF-Token", "")
        if not csrf or not secrets.compare_digest(digest(csrf), session.csrf_hash):
            raise HTTPException(403, "Invalid CSRF token.")
    return user

def roles(*allowed):
    def dependency(user=Depends(current_user)):
        if user.role not in allowed:
            raise HTTPException(403, "This action is not permitted for your role.")
        return user
    return dependency

staff = roles("ADMINISTRATOR", "SERVICE_MANAGER")
admin = roles("ADMINISTRATOR")
portal = roles("ADMINISTRATOR", "SERVICE_MANAGER", "CUSTOMER")

def create_session(db, user, response):
    token, csrf = secrets.token_urlsafe(48), secrets.token_urlsafe(32)
    db.add(Session(token_hash=digest(token), user_id=user.id, csrf_hash=digest(csrf), expires_at=now() + timedelta(hours=8)))
    response.set_cookie("wb_session", token, httponly=True, secure=COOKIE_SECURE, samesite="lax", max_age=28800, path="/")
    response.set_cookie("wb_csrf", csrf, httponly=False, secure=COOKIE_SECURE, samesite="lax", max_age=28800, path="/")
