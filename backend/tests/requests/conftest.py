"""Additive request lifecycle fixtures in an explicitly isolated PostgreSQL DB."""
import json
import os
from pathlib import Path
from uuid import uuid4
import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from app import models as m
from app.db import engine, SessionLocal, get_db
from app.main import app
from app.security import hasher

PASSWORD = 'Synthetic-Testing-2026!'


@pytest.fixture(scope='session', autouse=True)
def migrate():
    assert engine.url.database in ('workbalance_requests_test', 'workbalance_test')
    with engine.connect() as connection:
        database, identifier = connection.execute(text('SELECT current_database(), system_identifier FROM pg_control_system()')).one()
        assert database == engine.url.database
        if os.getenv('TEST_POSTGRES_SYSTEM_IDENTIFIER'):
            assert str(identifier) == os.environ['TEST_POSTGRES_SYSTEM_IDENTIFIER']
    config = Config(str(Path(__file__).parents[2] / 'alembic.ini'))
    config.set_main_option('script_location', str(Path(__file__).parents[2] / 'alembic'))
    if not inspect(engine).has_table('alembic_version'):
        command.upgrade(config, '9a72f6d31b04')
    with engine.begin() as c:
        if not c.scalar(text("SELECT id FROM service_requests WHERE reference='SR-MIGRATION-REQUEST-SUBMITTED'")):
            customer = c.scalar(text("INSERT INTO customers(name,synthetic) VALUES ('Request migration sentinel',true) RETURNING id"))
            actor = c.scalar(text("INSERT INTO users(name,email,password_hash,role,customer_id,active) VALUES ('Legacy identity','request-migration@example.test','unchanged','CUSTOMER',:cid,false) RETURNING id"), {'cid': customer})
            site = c.scalar(text("INSERT INTO sites(customer_id,name,address) VALUES (:cid,'Legacy site','Legacy synthetic address') RETURNING id"), {'cid': customer})
            model = c.scalar(text("INSERT INTO machine_models(name,manufacturer) VALUES ('Request migration model','Synthetic') RETURNING id"))
            machine = c.scalar(text("INSERT INTO installed_machines(customer_id,site_id,model_id,asset_tag,serial_number,active) VALUES (:cid,:site,:model,'REQ-MIGRATION','REQ-MIGRATION',true) RETURNING id"), {'cid': customer, 'site': site, 'model': model})
            template = c.scalar(text("INSERT INTO service_templates(model_id,name,version,fields,active) VALUES (:model,'Legacy template',1,'[]',true) RETURNING id"), {'model': model})
            for status in ('SUBMITTED', 'ACCEPTED', 'REJECTED'):
                request_id = c.scalar(text("INSERT INTO service_requests(reference,customer_id,machine_id,model_id,template_id,template_snapshot,answers,summary,description,customer_urgency,manager_priority,status,created_by,created_at) VALUES (:ref,:cid,:machine,:model,:template,CAST(:snapshot AS json),'{}','Legacy summary','Legacy synthetic description','HIGH',:priority,:status,:actor,NOW()) RETURNING id"),
                    {'snapshot': json.dumps({'name': 'Legacy template', 'version': 1, 'fields': []}), 'ref': 'SR-MIGRATION-REQUEST-' + status, 'cid': customer, 'machine': machine, 'model': model, 'template': template, 'priority': None if status == 'SUBMITTED' else 'HIGH', 'status': status, 'actor': actor})
                if status == 'ACCEPTED':
                    c.execute(text("INSERT INTO work_orders(reference,request_id,status,created_at) VALUES ('WO-MIGRATION-REQUEST',:id,'OPEN',NOW())"), {'id': request_id})
        baseline = list(c.execute(text("SELECT to_jsonb(r) FROM service_requests r WHERE reference LIKE 'SR-MIGRATION-REQUEST-%' ORDER BY id")).scalars())
        order = c.scalar(text("SELECT to_jsonb(w) FROM work_orders w WHERE reference='WO-MIGRATION-REQUEST'"))
    command.upgrade(config, 'head')
    yield {'requests': baseline, 'order': order}
    engine.dispose()


@pytest.fixture(autouse=True)
def reset(migrate):
    # Override the parent reset: no truncate, deletion or reseeding.
    def override():
        with SessionLocal() as db:
            yield db
    app.dependency_overrides[get_db] = override
    yield
    app.dependency_overrides.clear()


@pytest.fixture
def case(db):
    key = uuid4().hex
    customer = m.Customer(name='Request customer ' + key, synthetic=True)
    other = m.Customer(name='Other request customer ' + key, synthetic=True)
    model = m.MachineModel(name='Request model ' + key, manufacturer='Synthetic')
    db.add_all([customer, other, model]); db.flush()
    actors = {}
    password_hash = hasher.hash(PASSWORD)
    for role in ('CUSTOMER', 'OTHER_CUSTOMER', 'SERVICE_MANAGER', 'ADMINISTRATOR', 'TECHNICIAN'):
        actor = m.User(name=role, email=role.lower() + key + '@example.test', role='CUSTOMER' if role == 'OTHER_CUSTOMER' else role,
            customer_id=other.id if role == 'OTHER_CUSTOMER' else customer.id if role == 'CUSTOMER' else None, password_hash=password_hash)
        db.add(actor); actors[role] = actor
    site = m.Site(customer_id=customer.id, name='Request site', address='Synthetic address')
    template = m.ServiceTemplate(model_id=model.id, name='Request form', version=1, fields=[
        {'key': 'fault', 'label': 'Arıza kodu', 'type': 'text', 'required': True, 'options': []},
        {'key': 'stopped', 'label': 'Makine durdu mu', 'type': 'boolean', 'required': True, 'options': []}])
    db.add_all([site, template]); db.flush()
    machine = m.InstalledMachine(customer_id=customer.id, site_id=site.id, model_id=model.id, asset_tag='REQ-' + key, serial_number=key)
    db.add(machine); db.commit()
    return dict(actors=actors, machine=machine, template=template, model=model, site=site)


@pytest.fixture
def clients(case):
    result = {}
    for role, actor in case['actors'].items():
        client = TestClient(app)
        assert client.post('/api/auth/login', json={'email': actor.email, 'password': PASSWORD}).status_code == 200
        client.headers['X-CSRF-Token'] = client.cookies['wb_csrf']
        result[role] = client
    yield result
    for client in result.values():
        client.close()


@pytest.fixture
def intake(case):
    return dict(machine_id=case['machine'].id, template_id=case['template'].id, summary='Sentetik servis talebi', description='Makine titreşim seviyesi arttı.',
        customer_urgency='HIGH', service_type='REPAIR', contact_name='Deniz Örnek', contact_email='deniz@example.test', contact_phone=None,
        answers={'fault': 'E204', 'stopped': False}, preferred_start='2027-01-15T09:00:00+03:00', preferred_end='2027-01-15T12:00:00+03:00')
