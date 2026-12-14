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
    session = db.get(Session, digest(token), populate_existing=True) if token else None
    if not session or session.expires_at <= now():
        raise HTTPException(401, "Oturumunuz sona erdi. Yeniden giriş yapın.")
    user = db.get(User, session.user_id, populate_existing=True)
    if not user or not user.active:
        raise HTTPException(401, "Hesap etkin değil. Yöneticinize başvurun.")
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        csrf = request.headers.get("X-CSRF-Token", "")
        if not csrf or not secrets.compare_digest(digest(csrf), session.csrf_hash):
            raise HTTPException(403, "Oturum doğrulanamadı. Sayfayı yenileyip yeniden deneyin.")
    db.info['authenticated_token'] = session.token_hash
    return user


def revalidate_authorization(db):
    """Recheck sessions/roles after waiting for the shared transaction lock."""
    token_hash = db.info.get('authenticated_token')
    if not token_hash:
        return  # Trusted internal workflows have no authenticated HTTP session.
    session = db.get(Session, token_hash, populate_existing=True)
    if not session or session.expires_at <= now():
        raise HTTPException(401, 'Oturumunuz sona erdi. Yeniden giriş yapın.')
    user = db.get(User, session.user_id, populate_existing=True)
    if not user or not user.active:
        raise HTTPException(401, 'Hesap etkin değil. Yeniden giriş yapın.')
    allowed = db.info.get('authorized_roles')
    if allowed and user.role not in allowed:
        raise HTTPException(403, 'Bu işlem için güncel rolünüzün yetkisi bulunmuyor.')

def roles(*allowed):
    def dependency(user=Depends(current_user), db: DBSession = Depends(get_db)):
        if user.role not in allowed:
            raise HTTPException(403, "Bu işlem için rolünüzün yetkisi bulunmuyor.")
        db.info['authorized_roles'] = allowed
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
