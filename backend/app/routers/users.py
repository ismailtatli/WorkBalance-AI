"""Administrator identity lifecycle; historical ownership and audit rows are retained."""
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .. import models as m
from ..concurrency import check_version
from ..db import get_db
from ..dispatch.policy import scheduling_lock
from ..security import current_user, hasher
from ..services import audit
from ..user_schemas import UserCreate, UserUpdate

router = APIRouter(prefix='/api/admin/users')


def administrator(user=Depends(current_user), db: Session = Depends(get_db)):
    if user.role != 'ADMINISTRATOR':
        raise HTTPException(403, 'Kullanıcı yönetimi yalnızca yöneticilere açıktır.')
    db.info['authorized_roles'] = ('ADMINISTRATOR',)
    scheduling_lock(db)  # Rechecks a revoked/demoted actor after waiting.
    return user


def safe_user(user):
    return {key: getattr(user, key) for key in ('id', 'name', 'email', 'role', 'customer_id', 'active', 'version')}


@router.get('')
def users(user=Depends(administrator), db: Session = Depends(get_db)):
    return {'users': [safe_user(row) for row in db.scalars(select(m.User).order_by(func.lower(m.User.email)))],
        'customers': [{'id': row.id, 'name': row.name} for row in db.scalars(select(m.Customer).order_by(m.Customer.name))],
        'active_administrators': db.scalar(select(func.count()).select_from(m.User).where(m.User.role == 'ADMINISTRATOR', m.User.active == True))}


@router.post('', status_code=201)
def create_user(data: UserCreate, user=Depends(administrator), db: Session = Depends(get_db)):
    if db.scalar(select(m.User.id).where(func.lower(m.User.email) == data.email)):
        raise HTTPException(409, 'Bu e-posta adresiyle kayıtlı bir kullanıcı var.')
    if data.customer_id is not None and not db.get(m.Customer, data.customer_id):
        raise HTTPException(422, 'Seçilen müşteri kurumu bulunamadı.')
    target = m.User(name=data.name, email=data.email, role=data.role, active=data.active,
        customer_id=data.customer_id, password_hash=hasher.hash(data.password.get_secret_value()))
    try:
        db.add(target); db.flush()
        audit(db, user, target, 'USER_CREATED', {'after': safe_user(target), 'actor_role': 'ADMINISTRATOR'})
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'Kullanıcı kaydı çakışıyor. E-posta ve kurum bilgilerini kontrol edin.')
    return safe_user(target)


@router.patch('/{user_id}')
def update_user(user_id: int, data: UserUpdate, user=Depends(administrator), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    target = db.scalar(select(m.User).where(m.User.id == user_id).with_for_update().execution_options(populate_existing=True))
    if not target:
        raise HTTPException(404, 'Kullanıcı bulunamadı.')
    check_version(target, if_match)
    before = safe_user(target)
    values = data.model_dump(exclude_unset=True)
    role, active = values.get('role', target.role), values.get('active', target.active)
    if (target.role == 'CUSTOMER') != (role == 'CUSTOMER'):
        raise HTTPException(409, 'Müşteri sahipliği değiştirilemez. Diğer rol için ayrı bir hesap oluşturun.')
    if target.active and target.role == 'ADMINISTRATOR' and (not active or role != 'ADMINISTRATOR'):
        remaining = db.scalar(select(func.count()).select_from(m.User).where(m.User.active == True,
            m.User.role == 'ADMINISTRATOR', m.User.id != target.id))
        if not remaining:
            raise HTTPException(409, 'Son etkin yönetici devre dışı bırakılamaz veya başka role geçirilemez.')
    identity_changed = role != target.role or active != target.active
    for key, value in values.items():
        setattr(target, key, value)
    revoked = 0
    if identity_changed:
        revoked = db.execute(delete(m.Session).where(m.Session.user_id == target.id)).rowcount
    if safe_user(target) == before:
        return {**before, 'sessions_revoked': 0, 'requires_sign_in': False}
    db.flush()
    audit(db, user, target, 'USER_UPDATED', {'before': before, 'after': safe_user(target),
        'actor_role': 'ADMINISTRATOR', 'sessions_revoked': revoked})
    db.commit()
    return {**safe_user(target), 'sessions_revoked': revoked,
        'requires_sign_in': identity_changed and target.id == user.id}
