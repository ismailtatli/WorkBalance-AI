"""Reset only the isolated test database before the browser suite."""
from conftest import engine, migrate, TestingSession, PASSWORD
from sqlalchemy import text
from app.db import Base
from app.seed_demo_tr import seed_demo_tr
from alembic import command
from alembic.config import Config

command.upgrade(Config('alembic.ini'), 'head')
with engine.begin() as connection:
    connection.execute(text('TRUNCATE ' + ', '.join('"' + name + '"' for name in Base.metadata.tables) + ' RESTART IDENTITY CASCADE'))
with TestingSession() as db:
    seed_demo_tr(db, PASSWORD)
print('Isolated PostgreSQL reset for browser tests.')
