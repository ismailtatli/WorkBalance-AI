from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException
from starlette.requests import Request

from app import models as m
from app.main import app
from app.routers import users
from app.db import SessionLocal
from app.security import current_user, digest, verify
from conftest import PASSWORD

PATH = '/api/admin/users'


def body(role='TECHNICIAN', **values):
    return dict(name='Yeni Kullanıcı', email=uuid4().hex + '@example.test', password=PASSWORD, role=role, **values)


def edit(client, account, **values):
    return client.patch(f'{PATH}/{account.id}', json=values, headers={'If-Match': f'"{account.version}"'})


def login(account):
    client = TestClient(app)
    result = client.post('/api/auth/login', json={'email': account.email, 'password': PASSWORD})
    assert result.status_code == 200, result.text
    client.headers['X-CSRF-Token'] = client.cookies['wb_csrf']
    return client


def test_migration_preserves_identity_and_unique_email(db):
    row = db.execute(text("SELECT email,name,password_hash,active,version,customer_id FROM users WHERE email='Migration.Sentinel@example.test'" )).one()
    assert tuple(row[:5]) == ('Migration.Sentinel@example.test', 'Original identity', 'unchanged-hash', False, 1)
    assert row.customer_id is not None
    assert db.scalar(text('SELECT version_num FROM alembic_version')) == 'c4a28f9d6e12'
    assert db.scalar(text("SELECT count(*) FROM pg_trigger WHERE tgrelid='users'::regclass AND tgname='record_version' AND tgenabled='O'")) == 1
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            db.add(m.User(email=row.email.lower(), name='Duplicate', role='TECHNICIAN', active=True, password_hash='not-a-secret'))
            db.flush()


@pytest.mark.parametrize('role', ['SERVICE_MANAGER', 'TECHNICIAN', 'CUSTOMER'])
def test_nonadministrators_cannot_list_create_or_update(clients, accounts, role):
    client = clients[role]
    assert client.get(PATH).status_code == 403
    assert client.post(PATH, json=body('ADMINISTRATOR')).status_code == 403
    assert edit(client, accounts[role], role='ADMINISTRATOR').status_code == 403


def test_anonymous_and_csrf_protection(clients, accounts):
    with TestClient(app) as client:
        assert client.get(PATH).status_code == 401
        assert client.post(PATH, json=body()).status_code == 401
    client = clients['ADMINISTRATOR']
    client.headers.pop('X-CSRF-Token')
    assert client.post(PATH, json=body()).status_code == 403
    assert edit(client, accounts['CUSTOMER'], active=False).status_code == 403


@pytest.mark.parametrize('role', ['ADMINISTRATOR', 'SERVICE_MANAGER', 'TECHNICIAN', 'CUSTOMER'])
def test_create_roles_hashes_secrets_and_audits(db, accounts, clients, role):
    payload = body(role, customer_id=accounts['CUSTOMER'].customer_id if role == 'CUSTOMER' else None)
    payload.update(email='  ' + payload['email'].upper() + ' ', password='  ' + PASSWORD + '  ')
    response = clients['ADMINISTRATOR'].post(PATH, json=payload)
    assert response.status_code == 201, response.text
    result = response.json()
    assert set(result) == {'id', 'name', 'email', 'role', 'customer_id', 'active', 'version'}
    assert result['email'] == payload['email'].strip().lower() and result['version'] == 1
    row = db.get(m.User, result['id'])
    assert verify(payload['password'], row.password_hash) and not verify(PASSWORD, row.password_hash)
    event = db.scalar(select(m.AuditEvent).where(m.AuditEvent.entity_type == 'users', m.AuditEvent.entity_id == row.id))
    assert event.actor_id == accounts['ADMINISTRATOR'].id and event.action == 'USER_CREATED'
    assert 'password' not in str(event.details) and PASSWORD not in response.text
    directory = clients['ADMINISTRATOR'].get(PATH)
    assert result in directory.json()['users'] and PASSWORD not in directory.text and 'password_hash' not in directory.text
    assert clients['ADMINISTRATOR'].post(PATH, json=payload).status_code == 409
    with TestClient(app) as created:
        assert created.post('/api/auth/login', json={'email': payload['email'], 'password': payload['password']}).status_code == 200


@pytest.mark.parametrize('values', [
    {'role': 'SUPERADMIN'}, {'role': 'CUSTOMER'}, {'customer_id': 1},
    {'role': 'CUSTOMER', 'customer_id': 999999}, {'password': 'short'},
    {'name': ' '}, {'email': 'broken'}, {'active': 'false'}, {'password_hash': 'injected'},
])
def test_invalid_inputs_do_not_write_or_leak_secrets(db, clients, values):
    payload = body(); payload.update(values)
    before = db.scalar(select(func.count()).select_from(m.User))
    response = clients['ADMINISTRATOR'].post(PATH, json=payload)
    assert response.status_code == 422, response.text
    assert payload['password'] not in response.text and 'input' not in response.text
    assert db.scalar(select(func.count()).select_from(m.User)) == before


def test_activation_revokes_sessions_and_restoration_requires_new_login(db, accounts, clients):
    target = accounts['TECHNICIAN']; admin = clients['ADMINISTRATOR']; old = clients['TECHNICIAN']
    profile = m.TechnicianProfile(user_id=target.id, base_location='TEST', service_region='TEST', work_hours={})
    db.add(profile); db.commit()
    response = edit(admin, target, active=False)
    assert response.status_code == 200 and response.json()['sessions_revoked'] == 1
    assert old.get('/api/auth/me').status_code == 401
    with TestClient(app) as fresh:
        assert fresh.post('/api/auth/login', json={'email': target.email, 'password': PASSWORD}).status_code == 401
    db.refresh(target)
    assert edit(admin, target, active=True).status_code == 200
    assert old.get('/api/auth/me').status_code == 401
    with login(target) as new:
        assert new.get('/api/auth/me').status_code == 200
    assert db.get(m.TechnicianProfile, profile.id).user_id == target.id
    events = list(db.scalars(select(m.AuditEvent).where(m.AuditEvent.entity_type == 'users', m.AuditEvent.entity_id == target.id).order_by(m.AuditEvent.id)))
    assert len(events) == 2 and events[-1].details['after']['version'] == 3


def test_role_changes_revoke_sessions_and_enforce_new_permissions(db, accounts, clients):
    admin = clients['ADMINISTRATOR']; manager = accounts['SERVICE_MANAGER']
    profile = m.TechnicianProfile(user_id=accounts['TECHNICIAN'].id, base_location='TEST', service_region='TEST', work_hours={})
    db.add(profile); db.commit()
    assert edit(admin, manager, role='ADMINISTRATOR').status_code == 200
    assert clients['SERVICE_MANAGER'].get('/api/auth/me').status_code == 401
    with login(manager) as promoted:
        assert promoted.get(PATH).status_code == 200
        # No automatic private-report grant accompanies an administrator role.
        assert promoted.get(f'/api/reports/technicians/{profile.id}/snapshots').status_code == 403
        assert not promoted.get('/api/reports/capabilities').json()['can_manage_access']
        db.refresh(manager)
        assert edit(admin, manager, role='TECHNICIAN').status_code == 200
        assert promoted.get(PATH).status_code == 401
    with login(manager) as demoted:
        assert demoted.get(PATH).status_code == 403


def test_last_admin_and_fixed_customer_ownership(db, accounts, clients):
    admin = clients['ADMINISTRATOR']; target = accounts['ADMINISTRATOR']
    for values in ({'active': False}, {'role': 'SERVICE_MANAGER'}):
        assert edit(admin, target, **values).status_code == 409
    customer = accounts['CUSTOMER']
    assert edit(admin, customer, role='ADMINISTRATOR').status_code == 409
    assert edit(admin, accounts['TECHNICIAN'], role='CUSTOMER').status_code == 409
    assert edit(admin, customer, customer_id=999).status_code == 422
    assert edit(admin, customer, email='other@example.test').status_code == 422
    assert edit(admin, customer, active=False).status_code == 200
    db.refresh(customer)
    assert customer.customer_id is not None and customer.role == 'CUSTOMER'


def test_name_edits_noop_and_stale_precondition(db, accounts, clients):
    admin = clients['ADMINISTRATOR']; target = accounts['TECHNICIAN']
    assert edit(admin, target, name='Yeni Ad').json()['version'] == 2
    before = db.scalar(select(func.count()).select_from(m.AuditEvent))
    assert edit(admin, target, active=False).status_code == 409
    assert admin.patch(f'{PATH}/{target.id}', json={'active': False}).status_code == 409
    db.refresh(target)
    assert target.name == 'Yeni Ad' and target.active
    assert edit(admin, target, name=target.name).json()['version'] == 2
    assert db.scalar(select(func.count()).select_from(m.AuditEvent)) == before
    event = db.scalar(select(m.AuditEvent).where(m.AuditEvent.entity_type == 'users', m.AuditEvent.entity_id == target.id))
    assert event.details['after']['version'] == 2
    assert clients['TECHNICIAN'].get('/api/auth/me').status_code == 200


def test_simultaneous_edits_have_one_winner(db, accounts, clients):
    target = accounts['TECHNICIAN']; barrier = Barrier(2)
    def update(index):
        with login(accounts['ADMINISTRATOR']) as client:
            barrier.wait(timeout=10)
            return edit(client, target, name='Ad ' + str(index))
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(update, [1, 2]))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert db.scalar(select(func.count()).select_from(m.AuditEvent).where(m.AuditEvent.entity_type == 'users', m.AuditEvent.entity_id == target.id)) == 1


def test_two_admins_cannot_both_remove_themselves(db, accounts, clients):
    admin = accounts['ADMINISTRATOR']; other = accounts['SERVICE_MANAGER']
    assert edit(clients['ADMINISTRATOR'], other, role='ADMINISTRATOR').status_code == 200
    db.refresh(other)
    barrier = Barrier(2)
    def remove(target):
        with login(target) as client:
            barrier.wait(timeout=10)
            return edit(client, target, active=False)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(remove, [admin, other]))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert next(r for r in results if r.status_code == 200).json()['requires_sign_in']
    assert db.scalar(select(func.count()).select_from(m.User).where(m.User.role == 'ADMINISTRATOR', m.User.active == True)) == 1


def test_queued_admin_action_rechecks_revoked_authorization(db, accounts, clients, monkeypatch):
    admin = clients['ADMINISTRATOR']; other = accounts['SERVICE_MANAGER']
    assert edit(admin, other, role='ADMINISTRATOR').status_code == 200
    db.refresh(other)
    with login(other) as queued:
        token = digest(queued.cookies['wb_session'])
        waiting, release = Event(), Event()
        original = users.scheduling_lock
        def pause(session):
            if session.info.get('authenticated_token') == token:
                waiting.set(); assert release.wait(timeout=10)
            original(session)
        monkeypatch.setattr(users, 'scheduling_lock', pause)
        payload = body()
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(queued.post, PATH, json=payload)
            try:
                assert waiting.wait(timeout=10)
                assert edit(admin, other, role='TECHNICIAN').status_code == 200
            finally:
                release.set()
            assert pending.result(timeout=10).status_code == 401
        assert db.scalar(select(m.User.id).where(m.User.email == payload['email'])) is None


def test_initially_inactive_account_cannot_log_in(clients):
    payload = body(active=False)
    response = clients['ADMINISTRATOR'].post(PATH, json=payload)
    assert response.status_code == 201 and not response.json()['active']
    with TestClient(app) as client:
        assert client.post('/api/auth/login', json={'email': payload['email'], 'password': PASSWORD}).status_code == 401


def test_current_user_reloads_cached_role_and_active_state(db, accounts, clients):
    client = clients['SERVICE_MANAGER']; target = accounts['SERVICE_MANAGER']
    request = Request({'type': 'http', 'method': 'GET', 'headers': [(b'cookie', f"wb_session={client.cookies['wb_session']}".encode())]})
    assert current_user(request, db).role == 'SERVICE_MANAGER'
    # Simulate a concurrent committed change without deleting its session.
    with SessionLocal.begin() as other:
        other.execute(text("UPDATE users SET role='TECHNICIAN' WHERE id=:id"), {'id': target.id})
    assert current_user(request, db).role == 'TECHNICIAN'
    with SessionLocal.begin() as other:
        other.execute(text('UPDATE users SET active=false WHERE id=:id'), {'id': target.id})
    with pytest.raises(HTTPException) as denied:
        current_user(request, db)
    assert denied.value.status_code == 401


def test_audit_failure_rolls_back_identity_version_and_revocation(db, accounts, clients, monkeypatch):
    target = accounts['TECHNICIAN']
    def fail(*args, **kwargs):
        raise RuntimeError('Synthetic audit failure')
    monkeypatch.setattr(users, 'audit', fail)
    with pytest.raises(RuntimeError, match='Synthetic audit failure'):
        edit(clients['ADMINISTRATOR'], target, active=False)
    db.refresh(target)
    assert target.active and target.version == 1
    assert clients['TECHNICIAN'].get('/api/auth/me').status_code == 200
    assert not db.scalar(select(m.AuditEvent.id).where(m.AuditEvent.entity_type == 'users', m.AuditEvent.entity_id == target.id))
