"""Safety guards run without any database connection."""
import pytest
from scripts import verify_migration_rehearsal as rehearsal

@pytest.mark.parametrize('url,mode,system',[
    ('postgresql+psycopg://workbalance@127.0.0.1:5433/workbalance','baseline','123'),
    ('postgresql+psycopg://workbalance@127.0.0.1:5432/workbalance','baseline','123'),
    ('postgresql+psycopg://workbalance@db:5432/workbalance_rehearsal','baseline','123'),
    ('postgresql+psycopg://workbalance@127.0.0.1:5432/workbalance_rehearsal?host=db','baseline','123'),
    ('postgresql+psycopg://other@127.0.0.1:5432/workbalance_rehearsal','baseline','123'),
    ('sqlite:///workbalance_rehearsal','baseline','123'),
    ('postgresql+psycopg://workbalance@127.0.0.1:5432/workbalance_rehearsal','baseline',rehearsal.SOURCE_SYSTEM),
    ('postgresql+psycopg://workbalance@127.0.0.1:5432/workbalance_rollback','rollback',rehearsal.SOURCE_SYSTEM),
])
def test_unsafe_target_rejected_before_engine_creation(monkeypatch,url,mode,system):
    def forbidden(*args,**kwargs):pytest.fail('No engine or connection may be created for a forbidden target')
    monkeypatch.setattr(rehearsal,'create_engine',forbidden)
    with pytest.raises(ValueError,match='Refusing'):rehearsal.verify(url,mode,system)
