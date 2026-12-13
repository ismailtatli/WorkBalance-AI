"""All integration tests require the isolated PostgreSQL database, never SQLite."""
import os
from pathlib import Path
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient
from alembic import command
from alembic.config import Config

URL = os.getenv('TEST_DATABASE_URL', 'postgresql+psycopg://workbalance:isolated-test-only@localhost:5434/workbalance_test')
parsed = make_url(URL)
if parsed.get_backend_name() != 'postgresql' or not parsed.database.endswith('_test'):
    raise RuntimeError('Refusing to run tests: TEST_DATABASE_URL must be PostgreSQL with a database name ending in _test.')
os.environ['DATABASE_URL'] = URL
from app.db import Base, get_db
from app.main import app
from app.seed import seed
from app import models as m

engine = create_engine(URL, pool_pre_ping=True)
TestingSession = sessionmaker(engine, expire_on_commit=False)
PASSWORD = 'Synthetic-Testing-2026!'

@pytest.fixture(scope='session', autouse=True)
def migrate():
    config = Config(str(Path(__file__).parents[1] / 'alembic.ini'))
    config.set_main_option('script_location', str(Path(__file__).parents[1] / 'alembic'))
    command.upgrade(config, 'head')
    yield
    engine.dispose()

@pytest.fixture(autouse=True)
def reset(migrate):
    with engine.begin() as connection:
        names = ', '.join('"' + name + '"' for name in Base.metadata.tables)
        connection.execute(text('TRUNCATE ' + names + ' RESTART IDENTITY CASCADE'))
    with TestingSession() as db:
        seed(db, PASSWORD)
    def override_db():
        with TestingSession() as db:
            yield db
    app.dependency_overrides[get_db] = override_db
    yield
    app.dependency_overrides.clear()

@pytest.fixture
def db():
    with TestingSession() as session:
        yield session

@pytest.fixture
def client():
    with TestClient(app) as client:
        yield client

@pytest.fixture
def login(client):
    def authenticate(email='customer@marmara.test'):
        response = client.post('/api/auth/login', json={'email': email, 'password': PASSWORD})
        assert response.status_code == 200, response.text
        client.headers['X-CSRF-Token'] = client.cookies['wb_csrf']
        return client
    return authenticate

@pytest.fixture
def payload(db):
    machine = db.query(m.InstalledMachine).filter_by(asset_tag='CNC-014').one()
    template = db.query(m.ServiceTemplate).filter_by(model_id=machine.model_id, version=1).one()
    return {'machine_id': machine.id, 'template_id': template.id, 'summary': 'Spindle vibration / E204', 'description': 'Abnormal spindle vibration during production.', 'customer_urgency': 'CRITICAL', 'service_type': 'REPAIR', 'contact_name': 'Synthetic Contact', 'contact_email': 'contact@example.test', 'answers': {'fault_code': 'E204', 'machine_stopped': True}}
