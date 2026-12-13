"""Additive fixtures in a dedicated disposable DB; never truncate/reseed data."""
from datetime import datetime, time, timedelta
from pathlib import Path
import uuid

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text, inspect
from fastapi.testclient import TestClient

from app import models as m
from app.db import get_db, engine, SessionLocal as TestingSession
from app.main import app
from app.security import hasher
from app.dispatch.policy import utc, zone

PASSWORD = 'Synthetic-Testing-2026!'


@pytest.fixture(scope='session', autouse=True)
def migrate():
    assert engine.url.database in ('workbalance_test', 'workbalance_phase61_test', 'workbalance_phase61b_test', 'workbalance_replanning_test', 'workbalance_calendar_test')
    config = Config(str(Path(__file__).parents[2] / 'alembic.ini'))
    config.set_main_option('script_location', str(Path(__file__).parents[2] / 'alembic'))
    # Existing-row migration preservation is checked without a downgrade/reset.
    if not inspect(engine).has_table('alembic_version'):
        command.upgrade(config, '4977dcf39129')
        with engine.begin() as connection:
            cid = connection.scalar(text("INSERT INTO customers(name, synthetic) VALUES ('Phase 6 migration sentinel', true) RETURNING id"))
            connection.execute(text("INSERT INTO sites(customer_id, name, address) VALUES (:id, 'Migration sentinel', 'Synthetic test site')"), {'id': cid})
    command.upgrade(config, 'head')
    # The complete suite initializes the schema and resets earlier fixtures before
    # entering this additive subtree. Recreate only its isolated sentinel if absent.
    with engine.begin() as connection:
        present = connection.scalar(text("SELECT count(*) FROM sites WHERE name='Migration sentinel'"))
        if not present:
            cid = connection.scalar(text("INSERT INTO customers(name, synthetic) VALUES ('Phase 6 migration sentinel', true) RETURNING id"))
            connection.execute(text("INSERT INTO sites(customer_id, name, address) VALUES (:id, 'Migration sentinel', 'Synthetic test site')"), {'id': cid})
    yield
    engine.dispose()


@pytest.fixture(autouse=True)
def reset(migrate):
    # Override the parent suite's destructive reset fixture explicitly.
    def override_db():
        with TestingSession() as session:
            yield session
    app.dependency_overrides[get_db] = override_db
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def case(db):
    key = uuid.uuid4().hex
    customer = m.Customer(name='Stale test ' + key, synthetic=True)
    model = m.MachineModel(name='Test model ' + key, manufacturer='Synthetic')
    db.add_all([customer, model]); db.flush()
    actors = {}
    for role in ('SERVICE_MANAGER', 'ADMINISTRATOR', 'TECHNICIAN', 'CUSTOMER'):
        user = m.User(email=role.lower() + key + '@example.test', name=role,
            role=role, customer_id=customer.id if role == 'CUSTOMER' else None,
            password_hash=hasher.hash(PASSWORD))
        db.add(user); db.flush(); actors[role] = user
    site = m.Site(customer_id=customer.id, name='Synthetic site', address='Test address',
        service_region='TEST', location_code='SITE')
    template = m.ServiceTemplate(model_id=model.id, name='Test template', version=1, fields=[])
    db.add_all([site, template]); db.flush()
    machine = m.InstalledMachine(customer_id=customer.id, site_id=site.id, model_id=model.id,
        asset_tag='TEST-' + key, serial_number=key)
    tech = m.TechnicianProfile(user_id=actors['TECHNICIAN'].id, base_location='BASE',
        service_region='TEST', work_hours={str(i): ['08:00', '17:00'] for i in range(7)})
    skill = m.Skill(name='Skill ' + key, model_id=model.id)
    db.add_all([machine, tech, skill]); db.flush()
    req = m.ServiceRequest(reference='SR-' + key, customer_id=customer.id, machine_id=machine.id,
        model_id=model.id, template_id=template.id, template_snapshot={}, answers={}, summary='Synthetic fault',
        description='Synthetic test case', customer_urgency='HIGH', manager_priority='HIGH',
        status='ACCEPTED', created_by=actors['CUSTOMER'].id)
    db.add(req); db.flush()
    day = m.now().astimezone(zone('Europe/Istanbul')).date() + timedelta(days=1)
    start = utc(datetime.combine(day, time(10), tzinfo=zone('Europe/Istanbul')))
    order = m.WorkOrder(reference='WO-' + key, request_id=req.id, status='SCHEDULED',
        appointment_start=start, appointment_end=start + timedelta(hours=3))
    db.add(order); db.flush()
    claim = m.TechnicianSkill(technician_id=tech.id, skill_id=skill.id, level=4,
        verified_by=actors['SERVICE_MANAGER'].id, verified_at=m.now(), certification='TEST', valid_until=m.now()+timedelta(days=30))
    requirement = m.SkillRequirement(work_order_id=order.id, skill_id=skill.id, min_level=3, requires_certificate=True)
    booking = m.Booking(work_order_id=order.id, technician_id=tech.id, starts_at=order.appointment_start,
        ends_at=order.appointment_start+timedelta(hours=1), location_code='SITE', status='CONFIRMED')
    db.add_all([claim, requirement, booking,
        m.Availability(technician_id=tech.id, starts_at=start-timedelta(hours=2), ends_at=start+timedelta(hours=7)),
        m.TravelMatrix(version='phase6-test-' + key, description='Synthetic directed estimates.',
            minutes={'BASE': {'SITE': 20, 'BASE': 0}, 'SITE': {'BASE': 25, 'SITE': 0}})]); db.flush()
    visit = m.ServiceVisit(booking_id=booking.id, status='SCHEDULED')
    db.add(visit); db.commit()
    return dict(actors=actors, site=site, machine=machine, tech=tech, skill=skill, claim=claim,
        order=order, booking=booking, visit=visit, requirement=requirement)


@pytest.fixture
def clients(case):
    result = {}
    for role, user in case['actors'].items():
        client = TestClient(app)
        response = client.post('/api/auth/login', json={'email': user.email, 'password': PASSWORD})
        assert response.status_code == 200, response.text
        client.headers['X-CSRF-Token'] = client.cookies['wb_csrf']
        result[role] = client
    yield result
    for client in result.values():
        client.close()
