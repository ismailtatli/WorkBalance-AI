"""Focused PostgreSQL deparser equivalence tests; no database or app imports."""
import pytest
from scripts.verify_evidence_pair import constraint_definition, same_constraints

OLD = "CHECK (((status)::text = ANY ((ARRAY['CONFIRMED'::character varying, 'COMPLETED'::character varying])::text[])))"
NEW = "CHECK (((status)::text = ANY (ARRAY[('CONFIRMED'::character varying)::text, ('COMPLETED'::character varying)::text])))"

@pytest.mark.parametrize('prefix', ['', 'EXCLUDE USING gist (technician_id WITH =) WHERE '])
def test_only_literal_array_casts_are_equivalent(prefix):
    assert constraint_definition(prefix + OLD) == constraint_definition(prefix + NEW)

@pytest.mark.parametrize('changed', [NEW.replace('COMPLETED', 'CANCELLED'), NEW.replace('status', 'other_column'), NEW + ' NOT VALID', NEW.replace('= ANY', '<> ALL')])
def test_semantic_constraint_changes_are_detected(changed):
    assert constraint_definition(OLD) != constraint_definition(changed)


def test_constraint_identity_and_validation_are_not_discarded():
    old = {'relation': 'bookings', 'name': 'booking_status', 'type': 'c', 'validated': True, 'definition': OLD}
    new = {**old, 'definition': NEW}
    assert same_constraints([old], [new])
    for change in [{'name': 'other'}, {'validated': False}, {'type': 'x'}, {'relation': 'other'}]:
        assert not same_constraints([old], [{**new, **change}])


def test_unrelated_definitions_remain_exact():
    value = 'FOREIGN KEY (visit_id) REFERENCES service_visits(id) DEFERRABLE INITIALLY DEFERRED'
    assert constraint_definition(value) == value


def test_cast_text_inside_a_string_literal_is_preserved():
    old = "CHECK (value = ANY ((ARRAY['x::character varying'::character varying, 'a,b''c'::character varying])::text[]))"
    new = "CHECK (value = ANY (ARRAY[('x::character varying'::character varying)::text, ('a,b''c'::character varying)::text]))"
    assert constraint_definition(old) == constraint_definition(new)
    assert "x::character varying" in constraint_definition(old)
    assert constraint_definition(old) != constraint_definition(new.replace("a,b''c", "different"))


@pytest.mark.parametrize('url', [
    'postgresql+psycopg://paired_recovery@127.0.0.1:5432/workbalance',
    'postgresql+psycopg://paired_recovery@127.0.0.1:5433/workbalance_pair_restore_test',
    'postgresql+psycopg://paired_recovery@127.0.0.1:5432/workbalance_pair_restore_test?host=another-server',
    'postgresql+psycopg://workbalance@127.0.0.1:5432/workbalance_pair_restore_test',
    'sqlite:///workbalance_pair_restore_test',
])
def test_other_endpoints_are_rejected_before_engine_creation(monkeypatch, tmp_path, url):
    from scripts import verify_evidence_pair as pair
    def forbidden(*args, **kwargs):
        pytest.fail('Endpoint rejection must precede every connection/engine')
    monkeypatch.setattr(pair, 'create_engine', forbidden)
    with pytest.raises(ValueError, match='Refusing endpoint'):
        pair.inspect_pair(url, 'workbalance_pair_restore_test', '0', tmp_path)
