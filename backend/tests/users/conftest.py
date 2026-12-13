"""Additive synthetic fixtures; no reset, truncate, seed or application connection."""
from pathlib import Path
from uuid import uuid4
import os

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text, update

from app import models as m
from app.db import engine, get_db, SessionLocal
from app.main import app
from app.security import hasher

PASSWORD = 'Synthetic-Testing-2026!'


@pytest.fixture(scope='session', autouse=True)
def migrate():
    assert engine.url.database in ('workbalance_users_test', 'workbalance_test')
    with engine.connect() as connection:
        database, identifier = connection.execute(text('SELECT current_database(), system_identifier FROM pg_control_system()')).one()
        assert database == engine.url.database
        if os.getenv('TEST_POSTGRES_SYSTEM_IDENTIFIER'):
            assert str(identifier) == os.environ['TEST_POSTGRES_SYSTEM_IDENTIFIER']
    config = Config(str(Path(__file__).parents[2] / 'alembic.ini'))
    config.set_main_option('script_location', str(Path(__file__).parents[2] / 'alembic'))
    if not inspect(engine).has_table('alembic_version'):
        command.upgrade(config, '82d15a1e61a0')
    with engine.begin() as connection:
        # The normal suite may have removed earlier synthetic fixtures. This
        # insert also works before the new column exists (its default is tested).
        if not connection.scalar(text("SELECT id FROM users WHERE email='Migration.Sentinel@example.test'")):
            cid = connection.scalar(text("INSERT INTO customers(name, synthetic) VALUES ('User migration sentinel', true) RETURNING id"))
            connection.execute(text("INSERT INTO users(email,name,password_hash,role,customer_id,active) VALUES ('Migration.Sentinel@example.test','Original identity','unchanged-hash','CUSTOMER',:id,false)"), {'id': cid})
    command.upgrade(config, 'head')
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def reset(migrate):
    # Explicitly override the parent suite's destructive reset fixture.
    def override():
        with SessionLocal() as session:
            yield session
    app.dependency_overrides[get_db] = override
    with SessionLocal() as session:
        first_id = session.scalar(select(m.User.id).order_by(m.User.id.desc()).limit(1)) or 0
        # A complete-suite run may leave a synthetic seeded administrator.
        # Suspend it temporarily so last-admin tests remain independent, and
        # restore its original state below without deleting records/sessions.
        previous_admins = list(session.scalars(select(m.User.id).where(m.User.role == 'ADMINISTRATOR', m.User.active == True)))
        if previous_admins:
            session.execute(update(m.User).where(m.User.id.in_(previous_admins)).values(active=False))
            session.commit()
    yield
    app.dependency_overrides.clear()
    # Retain identities/history, deactivate only this test's synthetic accounts.
    with SessionLocal.begin() as session:
        session.execute(update(m.User).where(m.User.id > first_id).values(active=False))
        if previous_admins:
            session.execute(update(m.User).where(m.User.id.in_(previous_admins)).values(active=True))


@pytest.fixture
def accounts(db):
    key = uuid4().hex
    customer = m.Customer(name='Users test ' + key, synthetic=True)
    db.add(customer); db.flush()
    result = {}
    for role in ('ADMINISTRATOR', 'SERVICE_MANAGER', 'TECHNICIAN', 'CUSTOMER'):
        row = m.User(email=role.lower() + key + '@example.test', name=role,
            role=role, customer_id=customer.id if role == 'CUSTOMER' else None,
            password_hash=hasher.hash(PASSWORD), active=True)
        db.add(row); db.flush(); result[role] = row
    db.commit()
    return result


def authenticate(account):
    client = TestClient(app)
    response = client.post('/api/auth/login', json={'email': account.email, 'password': PASSWORD})
    assert response.status_code == 200, response.text
    client.headers['X-CSRF-Token'] = client.cookies['wb_csrf']
    return client


@pytest.fixture
def clients(accounts):
    clients = {role: authenticate(account) for role, account in accounts.items()}
    yield clients
    for client in clients.values():
        client.close()
