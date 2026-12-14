"""Pure presentation checks: no migrations, fixtures, reseeding or database access."""
import pytest
import psycopg


@pytest.fixture(scope='session', autouse=True)
def migrate():
    # Override the parent integration suite's migration fixture.
    yield


@pytest.fixture(autouse=True)
def reset(monkeypatch):
    # Override its destructive reset/seed fixture and forbid every SQL connection.
    def forbidden(*args, **kwargs):
        raise AssertionError('Localization tests must never connect to a database')
    monkeypatch.setattr(psycopg, 'connect', forbidden)
    yield
