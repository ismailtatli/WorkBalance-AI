from conditional import conditional
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError
from app import models as m
from app.main import app
from app.seed import seed
from conftest import PASSWORD, TestingSession

REVIEW = {'decision': 'ACCEPT', 'manager_priority': 'LOW', 'note': 'Reviewed production impact and assessed the issue.'}

def test_customer_isolation_and_direct_object_access(login, db):
    client = login()
    machines = client.get('/api/machines').json()
    assert {x['asset_tag'] for x in machines} == {'CNC-014', 'PRESS-002'}
    other = db.scalar(select(m.InstalledMachine).where(m.InstalledMachine.asset_tag == 'CNC-028'))
    assert client.get(f'/api/machines/{other.id}').status_code == 404
    assert client.get(f'/api/machines/{other.id}/template').status_code == 404
    other_request = db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference == 'SR-2026-0119'))
    assert client.get(f'/api/requests/{other_request.id}').status_code == 404
    assert [x['reference'] for x in client.get('/api/requests').json()] == ['SR-2026-0118']
    assert len(client.get('/api/customers').json()) == 1
    assert len(client.get('/api/sites').json()) == 1
    assert client.get('/api/dashboard').json()['submitted'] == 1

def test_cannot_submit_another_customers_machine(login, db, payload):
    client = login()
    payload['machine_id'] = db.scalar(select(m.InstalledMachine.id).where(m.InstalledMachine.asset_tag == 'CNC-028'))
    assert client.post('/api/requests', json=payload).status_code == 404
    assert db.scalar(select(func.count()).select_from(m.ServiceRequest)) == 2

@pytest.mark.parametrize('case', ['missing', 'wrong_model', 'retired', 'old_version'])
def test_invalid_templates_rejected(login, db, payload, case):
    client = login()
    if case == 'missing':
        payload['template_id'] = 99999
    elif case == 'wrong_model':
        payload['template_id'] = db.scalar(select(m.ServiceTemplate.id).where(m.ServiceTemplate.id != payload['template_id']))
    else:
        template = db.get(m.ServiceTemplate, payload['template_id'])
        template.active = False
        if case == 'old_version':
            db.add(m.ServiceTemplate(model_id=template.model_id, name=template.name, version=2, fields=template.fields))
        db.commit()
    assert client.post('/api/requests', json=payload).status_code == 409

@pytest.mark.parametrize('path,method,body', [
    ('/api/requests/1/review', 'post', REVIEW),
    ('/api/admin/customers', 'post', {'name': 'Forbidden account'}),
    ('/api/admin/templates', 'post', {'model_id': 1, 'name': 'Template', 'fields': [{'key': 'code', 'label': 'Code', 'type': 'text'}]}),
    ('/api/work-orders/1', 'patch', {'status': 'ON_HOLD', 'note': 'Not authorized'}),
])
def test_customer_cannot_perform_staff_actions(login, path, method, body):
    client = login()
    assert getattr(client, method)(path, json=body).status_code == 403

def test_request_acceptance_is_idempotent_and_urgency_separate(login, db, payload):
    client = login()
    created = client.post('/api/requests', json=payload)
    assert created.status_code == 201, created.text
    req = created.json()
    client = login('manager@workbalance.test')
    accepted = conditional(client, 'post', f"/api/requests/{req['id']}/review", json=REVIEW)
    assert accepted.status_code == 200, accepted.text
    first = accepted.json()
    second = conditional(client, 'post', f"/api/requests/{req['id']}/review", json={**REVIEW, 'manager_priority': 'HIGH'}).json()
    assert first['work_order']['id'] == second['work_order']['id']
    assert second['customer_urgency'] == 'CRITICAL'
    assert second['manager_priority'] == 'LOW'
    assert db.scalar(select(func.count()).select_from(m.WorkOrder).where(m.WorkOrder.request_id == req['id'])) == 1
    audit = client.get(f"/api/requests/{req['id']}").json()['audit']
    assert [a['action'] for a in audit] == ['REQUEST_SUBMITTED', 'REQUEST_ACCEPTED', 'WORK_ORDER_CREATED']
    assert conditional(client, 'post', f"/api/requests/{req['id']}/review", json={**REVIEW, 'decision': 'REJECT'}).status_code == 409

def test_concurrent_acceptance_creates_one_order(login, db):
    client = login('manager@workbalance.test')
    req_id = db.scalar(select(m.ServiceRequest.id).where(m.ServiceRequest.reference == 'SR-2026-0118'))
    cookies = dict(client.cookies)
    version = client.get(f'/api/requests/{req_id}').json()['version']
    def accept(_):
        with TestClient(app) as c:
            c.cookies.update(cookies)
            return c.post(f'/api/requests/{req_id}/review', json=REVIEW, headers={'X-CSRF-Token': cookies['wb_csrf'], 'If-Match': f'"{version}"'}).status_code
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sorted(pool.map(accept, range(4))) == [200, 409, 409, 409]
    assert db.scalar(select(func.count()).select_from(m.WorkOrder)) == 1
    assert db.scalar(select(func.count()).select_from(m.AuditEvent).where(m.AuditEvent.action == 'REQUEST_ACCEPTED')) == 1

def test_order_transitions_and_audit(login, db):
    client = login('manager@workbalance.test')
    req_id = db.scalar(select(m.ServiceRequest.id).where(m.ServiceRequest.reference == 'SR-2026-0118'))
    order = conditional(client, 'post', f'/api/requests/{req_id}/review', json=REVIEW).json()['work_order']
    for state in ['ON_HOLD', 'OPEN', 'CANCELLED']:
        result = conditional(client, 'patch', f"/api/work-orders/{order['id']}", json={'status': state, 'note': f'Operational reason for {state}.'})
        assert result.status_code == 200
        assert result.json()['status'] == state
    assert conditional(client, 'patch', f"/api/work-orders/{order['id']}", json={'status': 'OPEN', 'note': 'Attempt to reopen.'}).status_code == 409
    events = client.get(f'/api/requests/{req_id}').json()['audit']
    transitions = [e['details'] for e in events if e['action'] == 'WORK_ORDER_STATUS_CHANGED']
    assert [(e['from'], e['to']) for e in transitions] == [('OPEN', 'ON_HOLD'), ('ON_HOLD', 'OPEN'), ('OPEN', 'CANCELLED')]

def test_rejection_is_terminal_and_creates_no_order(login, db):
    client = login('manager@workbalance.test')
    req_id = db.scalar(select(m.ServiceRequest.id).where(m.ServiceRequest.reference == 'SR-2026-0118'))
    assert conditional(client, 'post', f'/api/requests/{req_id}/review', json={**REVIEW, 'decision': 'REJECT'}).status_code == 200
    assert conditional(client, 'post', f'/api/requests/{req_id}/review', json=REVIEW).status_code == 409
    assert db.scalar(select(func.count()).select_from(m.WorkOrder)) == 0

@pytest.mark.parametrize('answers', [{}, {'fault_code': 'E204', 'machine_stopped': 'false'}, {'fault_code': 'E204', 'machine_stopped': True, 'unknown': 'x'}])
def test_dynamic_form_validation(login, payload, answers):
    client = login()
    assert client.post('/api/requests', json={**payload, 'answers': answers}).status_code == 422

def test_template_version_snapshot_and_admin_catalog(login, db, payload):
    client = login('admin@workbalance.test')
    result = client.post('/api/admin/templates', json={'model_id': 1, 'name': 'New MX-500 assessment', 'fields': [{'key': 'new_code', 'label': 'Diagnostic code', 'type': 'text', 'required': True}]})
    assert result.status_code == 201, result.text
    assert result.json()['version'] == 2
    assert client.post('/api/requests', json=payload).status_code == 409
    req = client.get('/api/requests/1').json()
    assert req['template_snapshot']['version'] == 1
    assert req['template_snapshot']['fields'][0]['key'] == 'fault_code'
    assert client.get('/api/machines/1/template').json()['version'] == 2
    assert client.post('/api/admin/templates/' + str(result.json()['id']) + '/retire').status_code == 200
    assert client.get('/api/machines/1/template').status_code == 404
    created = client.post('/api/admin/customers', json={'name': 'Synthetic Test Account'}).json()
    assert client.patch(f"/api/admin/customers/{created['id']}", json={'name': 'Renamed Test Account'}).status_code == 200
    assert db.scalar(select(func.count()).select_from(m.AuditEvent).where(m.AuditEvent.action == 'CATALOG_UPDATED')) == 1

def test_database_constraints_block_cross_customer_site_and_duplicate_order(db):
    with pytest.raises(IntegrityError):
        db.add(m.InstalledMachine(customer_id=1, site_id=2, model_id=1, asset_tag='ILLEGAL', serial_number='ILLEGAL'))
        db.commit()
    db.rollback()
    db.add(m.WorkOrder(reference='WO-ONE', request_id=1)); db.commit()
    with pytest.raises(IntegrityError):
        db.add(m.WorkOrder(reference='WO-TWO', request_id=1)); db.commit()
    db.rollback()

def test_sessions_csrf_logout_and_expiration(login, db):
    client = login()
    assert client.get('/api/auth/me').status_code == 200
    session_cookie = client.cookies.get('wb_session')
    assert db.get(m.Session, session_cookie) is None  # plaintext is not stored
    assert client.post('/api/auth/logout', headers={'X-CSRF-Token': ''}).status_code == 403
    assert client.post('/api/auth/logout', headers={'Origin': 'https://untrusted.example'}).status_code == 403
    assert client.post('/api/auth/logout').status_code == 204
    assert client.get('/api/auth/me').status_code == 401
    client = login()
    session = db.scalar(select(m.Session))
    session.expires_at = m.now() - timedelta(seconds=1); db.commit()
    assert client.get('/api/auth/me').status_code == 401

def test_login_throttle_and_password_hash(client, db):
    assert db.scalar(select(m.User.password_hash)).startswith('$argon2id$')
    for _ in range(10):
        assert client.post('/api/auth/login', json={'email': 'bad@example.test', 'password': 'wrong'}).status_code == 401
    assert client.post('/api/auth/login', json={'email': 'bad@example.test', 'password': 'wrong'}).status_code == 429

def test_technician_has_no_implicit_machine_skill_or_staff_access(login, db):
    client = login('technician@workbalance.test')
    assert client.get('/api/auth/me').status_code == 200
    assert client.get('/api/requests').status_code == 403
    assert conditional(client, 'post', '/api/requests/1/review', json=REVIEW).status_code == 403
    assert db.scalar(select(func.count()).select_from(m.TechnicianSkill)) == 0

def test_seed_repeatability_and_no_future_entities(db):
    before = {table: db.scalar(select(func.count()).select_from(cls)) for table, cls in [('users', m.User), ('requests', m.ServiceRequest), ('audit', m.AuditEvent)]}
    seed(db, PASSWORD)
    after = {table: db.scalar(select(func.count()).select_from(cls)) for table, cls in [('users', m.User), ('requests', m.ServiceRequest), ('audit', m.AuditEvent)]}
    assert before == after
    assert db.scalar(select(func.count()).select_from(m.Booking)) == 0
    assert db.scalar(select(func.count()).select_from(m.ServiceVisit)) == 0

def test_dashboard_is_computed_from_persisted_data(login, payload):
    client = login()
    assert client.get('/api/dashboard').json()['submitted'] == 1
    assert client.post('/api/requests', json=payload).status_code == 201
    assert client.get('/api/dashboard').json()['submitted'] == 2
