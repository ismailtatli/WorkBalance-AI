from datetime import timedelta
from ..security import DUMMY_HASH, create_session, digest, verify
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select, func, text, or_
from sqlalchemy.orm import Session as DBSession
from ..db import get_db
from .. import models as m, schemas as s, services
from ..security import current_user, admin, staff, portal
from ..presenters import plain, user_view, request_view

router = APIRouter()

@router.post('/api/auth/login')
def login(data: s.Login, request: Request, response: Response, db: DBSession = Depends(get_db)):
    email = data.email.strip().lower()
    # A database-backed throttle is shared across workers. Both email and IP are capped.
    keys = sorted([digest('email:' + email), digest('ip:' + (request.client.host if request.client else 'unknown'))])
    attempts = []
    for key in keys:
        db.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': int(key[:15], 16)})
        attempt = db.get(m.LoginAttempt, key)
        if not attempt:
            attempt = m.LoginAttempt(key=key, failures=0)
            db.add(attempt)
        if attempt.blocked_until and attempt.blocked_until > m.now():
            raise HTTPException(429, "Çok fazla giriş denemesi yapıldı. 15 dakika sonra yeniden deneyin.")
        if attempt.blocked_until:
            attempt.failures = 0
            attempt.blocked_until = None
        attempts.append(attempt)
    user = db.scalar(select(m.User).where(func.lower(m.User.email) == email))
    valid = verify(data.password, user.password_hash if user else DUMMY_HASH)
    if not user or not valid or not user.active:
        for attempt in attempts:
            attempt.failures += 1
            if attempt.failures >= 10:
                attempt.blocked_until = m.now() + timedelta(minutes=15)
        db.commit()
        raise HTTPException(401, "E-posta veya parola yanlış.")
    for attempt in attempts:
        attempt.failures = 0
    create_session(db, user, response)
    db.commit()
    return user_view(user)

@router.get('/api/auth/me')
def me(user=Depends(current_user)):
    return user_view(user)

@router.post('/api/auth/logout', status_code=204)
def logout(request: Request, response: Response, user=Depends(current_user), db: DBSession = Depends(get_db)):
    session = db.get(m.Session, digest(request.cookies.get('wb_session', '')))
    db.delete(session)
    db.commit()
    response.delete_cookie('wb_session', path='/')
    response.delete_cookie('wb_csrf', path='/')

