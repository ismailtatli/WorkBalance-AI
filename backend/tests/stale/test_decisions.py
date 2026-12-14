from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from copy import deepcopy
from datetime import timedelta

import pytest
from sqlalchemy import func, select, text

from app import models as m
from app.db import SessionLocal
from app.routers import scheduling
from app.dispatch.schemas import TechnicianInput
from fastapi import HTTPException
from conditional import conditional


def header(version):
    return {'If-Match': '"' + str(version) + '"'}


def counts(db):
    return tuple(db.scalar(select(func.count()).select_from(cls)) for cls in (m.AuditEvent, m.ServiceEvent))


def submitted(case, clients):
    tech = clients['TECHNICIAN']
    path = f"/api/visits/{case['visit'].id}"
    for status in ('TRAVELING', 'ON_SITE', 'SUBMITTED'):
        visit = tech.get(path).json()
        body = {'status': status}
        if status == 'SUBMITTED':
            body.update(notes='Synthetic diagnostic evidence for stale review.', outcome='RESOLVED',
                checklist_results={key: True for key in visit['work_order']['checklist']})
        response = tech.post(path + '/transition', json=body, headers=header(visit['version']))
        assert response.status_code == 200, response.text
    return response.json()


def test_migration_preserves_existing_row_and_adds_defaults(db):
    row = db.execute(text("SELECT s.version, s.address, c.name FROM sites s JOIN customers c ON c.id=s.customer_id WHERE s.name='Migration sentinel'")).one()
    assert tuple(row) == (1, 'Synthetic test site', 'Phase 6 migration sentinel')
    assert db.scalar(text('SELECT version_num FROM alembic_version')) == 'e64a1b7c903d'
    assert db.scalar(text("SELECT count(*) FROM pg_trigger WHERE tgname='record_version' AND tgenabled='O'")) == 9


def test_promoted_technician_cannot_review_own_historical_visit(db, case, clients):
    from fastapi.testclient import TestClient
    from app.main import app
    from conftest import PASSWORD
    visit = submitted(case, clients)
    actor = case['actors']['TECHNICIAN']
    response = clients['ADMINISTRATOR'].patch(f'/api/admin/users/{actor.id}',
        headers=header(actor.version), json={'role': 'SERVICE_MANAGER'})
    assert response.status_code == 200
    assert clients['TECHNICIAN'].get('/api/auth/me').status_code == 401
    before = counts(db)
    with TestClient(app) as promoted:
        assert promoted.post('/api/auth/login', json={'email': actor.email, 'password': PASSWORD}).status_code == 200
        promoted.headers['X-CSRF-Token'] = promoted.cookies['wb_csrf']
        result = promoted.post(f"/api/visits/{visit['id']}/verify", headers=header(visit['version']),
            json={'decision': 'VERIFY', 'note': 'Own historical submission after promotion.'})
        assert result.status_code == 403 and 'Kendi servis' in result.json()['detail']
    assert counts(db) == before
    db.refresh(case['visit'])
    assert case['visit'].status == 'SUBMITTED' and case['tech'].user_id == actor.id
    independent = clients['SERVICE_MANAGER'].post(f"/api/visits/{visit['id']}/verify", headers=header(visit['version']),
        json={'decision': 'VERIFY', 'note': 'Independent review by another manager.'})
    assert independent.status_code == 200


def test_old_review_cannot_verify_a_resubmitted_report(db, case, clients):
    old = submitted(case, clients)
    path = f"/api/visits/{old['id']}"
    manager, tech = clients['SERVICE_MANAGER'], clients['TECHNICIAN']
    returned = manager.post(path + '/verify', headers=header(old['version']), json={'decision': 'RETURN', 'note': 'Please correct the diagnostic evidence.'})
    assert returned.status_code == 200
    corrected = tech.post(path + '/transition', headers=header(returned.json()['version']), json={
        'status': 'SUBMITTED', 'notes': 'Corrected diagnostic readings are different.', 'outcome': 'RESOLVED',
        'checklist_results': old['checklist_results']})
    assert corrected.status_code == 200
    before = counts(db)
    # Attachment visibility is actor-scoped; compare the manager's own view.
    frozen = deepcopy(manager.get(path).json())
    assert frozen['version'] == corrected.json()['version']
    assert frozen['notes'] == corrected.json()['notes']
    for decision in ('VERIFY', 'RETURN'):
        rejected = manager.post(path + '/verify', headers=header(old['version']), json={'decision': decision, 'note': 'Decision from the original review page.'})
        assert rejected.status_code == 409 and rejected.json()['detail']['reason'] == 'STALE_VERSION'
        assert 'yenileyip' in rejected.json()['detail']['message']
        assert manager.get(path).json() == frozen
        assert counts(db) == before
    accepted = manager.post(path + '/verify', headers=header(frozen['version']), json={'decision': 'VERIFY', 'note': 'Reviewed the corrected evidence carefully.'})
    assert accepted.status_code == 200
    assert accepted.json()['status'] == 'VERIFIED' and accepted.json()['work_order']['status'] == 'CLOSED'


def test_concurrent_review_has_one_winner_and_one_audit(db, case, clients):
    visit = submitted(case, clients)
    before = counts(db)
    barrier = Barrier(2)
    def decide(args):
        role, decision = args
        barrier.wait(timeout=5)
        return clients[role].post(f"/api/visits/{visit['id']}/verify", headers=header(visit['version']),
            json={'decision': decision, 'note': 'Concurrent independent review decision.'})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(decide, [('SERVICE_MANAGER', 'VERIFY'), ('ADMINISTRATOR', 'RETURN')]))
    assert sorted(r.status_code for r in responses) == [200, 409]
    after = counts(db)
    # Verification creates a visit event audit and an order audit, return does too.
    assert after == (before[0] + 2, before[1] + 1)


@pytest.mark.parametrize('kind', ['profile', 'skill', 'site', 'machine'])
def test_concurrent_operational_edits_are_serialized(db, case, clients, kind):
    tech, site, machine, claim = (case[k] for k in ('tech', 'site', 'machine', 'claim'))
    options = {
        'profile': (tech, 'put', f'/api/technicians/{tech.id}', dict(base_location='BASE-UPDATED', service_region='TEST', timezone=tech.timezone, work_hours=tech.work_hours, active=True)),
        'skill': (claim, 'put', f'/api/technicians/{tech.id}/skills', dict(skill_id=claim.skill_id, level=5, verified=True, certification='NEW', valid_until=claim.valid_until.isoformat())),
        'site': (site, 'put', f'/api/sites/{site.id}/location', dict(location_code='NEW-SITE', timezone=site.timezone, service_region='TEST')),
        'machine': (machine, 'patch', f'/api/admin/machines/{machine.id}', dict(asset_tag=machine.asset_tag, serial_number=machine.serial_number + 'X', active=True)),
    }
    entity, method, path, body = options[kind]
    before_version = entity.version
    before = counts(db)
    action = {'profile': 'TECHNICIAN_UPDATED', 'skill': 'TECHNICIAN_SKILL_UPDATED',
        'site': 'SITE_LOCATION_UPDATED', 'machine': 'CATALOG_UPDATED'}[kind]
    before_action = db.scalar(select(func.count()).select_from(m.AuditEvent).where(m.AuditEvent.action == action))
    barrier = Barrier(2)
    def edit(_):
        # Each request uses a distinct authenticated HTTP client.
        client = clients['ADMINISTRATOR'] if _ else clients['SERVICE_MANAGER']
        if kind == 'machine':
            client = clients['ADMINISTRATOR']
        barrier.wait(timeout=5)
        return getattr(client, method)(path, headers=header(before_version), json=body)
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(edit, [0, 1]))
    assert sorted(r.status_code for r in responses) == [200, 409], [r.text for r in responses]
    db.refresh(entity)
    assert entity.version == before_version + 1
    assert counts(db)[0] >= before[0] + 1
    assert db.scalar(select(func.count()).select_from(m.AuditEvent).where(m.AuditEvent.action == action)) == before_action + 1


def test_order_state_cycle_rejects_stale_change_but_preserves_noop_retries(db, case, clients):
    order = case['order']
    order.status = 'OPEN'; db.commit()
    old = order.version
    client = clients['SERVICE_MANAGER']
    path = f'/api/work-orders/{order.id}'
    held = client.patch(path, headers=header(old), json={'status': 'ON_HOLD', 'note': 'Waiting for production access.'})
    assert held.status_code == 200
    opened = client.patch(path, headers=header(held.json()['version']), json={'status': 'OPEN', 'note': 'Production access restored.'})
    assert opened.status_code == 200
    before = counts(db)
    stale = client.patch(path, headers=header(old), json={'status': 'ON_HOLD', 'note': 'Stale hold decision from old page.'})
    assert stale.status_code == 409 and counts(db) == before
    retry = client.patch(path, headers=header(old), json={'status': 'OPEN', 'note': 'Idempotent retry does not change anything.'})
    assert retry.status_code == 200 and retry.json()['version'] == opened.json()['version']
    assert counts(db) == before


@pytest.mark.parametrize('value', [None, '*', 'W/"1"', '1', '"999999"'])
def test_missing_malformed_and_stale_preconditions_do_not_mutate(db, case, clients, value):
    visit = case['visit']
    before = counts(db)
    response = clients['TECHNICIAN'].post(f'/api/visits/{visit.id}/transition', json={'status': 'TRAVELING'},
        headers={} if value is None else {'If-Match': value})
    assert response.status_code == 409
    db.refresh(visit)
    assert visit.version == 1 and visit.status == 'SCHEDULED' and counts(db) == before


def test_rbac_and_ownership_precede_precondition(db, case, clients):
    path = f"/api/visits/{case['visit'].id}/verify"
    body = {'decision': 'VERIFY', 'note': 'Unauthorized verification attempt.'}
    assert clients['TECHNICIAN'].post(path, json=body).status_code == 403
    assert clients['CUSTOMER'].post(path, json=body).status_code == 403
    other = clients['CUSTOMER']
    assert other.put(f"/api/technicians/{case['tech'].id}", json=dict(base_location='OTHER', service_region='TEST', timezone='Europe/Istanbul', work_hours={'0': ['08:00', '17:00']})).status_code == 403


def test_server_versions_detect_raw_updates_and_cached_orm_state(db, case, clients):
    tech = case['tech']
    original = tech.version
    # A writer outside the HTTP API must still advance the server version.
    with SessionLocal.begin() as session:
        session.execute(text('UPDATE technician_profiles SET base_location=:base WHERE id=:id'), {'base': 'RAW-UPDATE', 'id': tech.id})
    stale = clients['SERVICE_MANAGER'].put(f'/api/technicians/{tech.id}', headers=header(original), json={
        'base_location': 'LOST-UPDATE', 'service_region': 'TEST', 'timezone': tech.timezone, 'work_hours': tech.work_hours, 'active': True})
    assert stale.status_code == 409
    db.refresh(tech)
    assert tech.version == original + 1 and tech.base_location == 'RAW-UPDATE'


def test_requirement_only_planning_increments_version_and_rejects_stale_plan(db, case, clients, monkeypatch):
    order = case['order']
    order.status = 'OPEN'; db.commit()
    version = order.version
    calls = []
    monkeypatch.setattr(scheduling, 'run_dispatch', lambda *args, **kwargs: calls.append(args))
    monkeypatch.setattr(scheduling, 'run_view', lambda *args: {'planned': True})
    body = dict(appointment_start=order.appointment_start.isoformat(), appointment_end=order.appointment_end.isoformat(),
        duration_minutes=order.duration_minutes, checklist=order.checklist,
        requirements=[dict(skill_id=case['skill'].id, min_level=4, requires_certificate=True)])
    client = clients['SERVICE_MANAGER']
    path = f'/api/work-orders/{order.id}/planning'
    result = client.put(path, headers=header(version), json=body)
    assert result.status_code == 200, result.text
    db.refresh(order)
    assert order.version == version + 1 and len(calls) == 1
    before = counts(db)
    stale = client.put(path, headers=header(version), json=body)
    assert stale.status_code == 409 and counts(db) == before and len(calls) == 1
    db.refresh(case['requirement'])
    assert case['requirement'].min_level == 4


def test_site_catalog_edit_invalidates_location_form(db, case, clients):
    site = case['site']
    version = site.version
    result = clients['ADMINISTRATOR'].patch(f'/api/admin/sites/{site.id}', headers=header(version),
        json={'name': 'Updated site name', 'address': site.address})
    assert result.status_code == 200
    result = clients['SERVICE_MANAGER'].put(f'/api/sites/{site.id}/location', headers=header(version),
        json={'location_code': 'STALE', 'timezone': site.timezone, 'service_region': site.service_region})
    assert result.status_code == 409
    db.refresh(site)
    assert site.location_code == 'SITE'


def test_absent_skill_precondition_and_stale_cancellations(db, case, clients):
    skill = m.Skill(name='Additional ' + case['skill'].name, model_id=case['skill'].model_id)
    db.add(skill); db.commit()
    client = clients['SERVICE_MANAGER']
    path = f"/api/technicians/{case['tech'].id}/skills"
    body = dict(skill_id=skill.id, level=3, verified=False, certification=None, valid_until=None)
    created = client.put(path, headers=header(0), json=body)
    assert created.status_code == 200 and created.json()['version'] == 1
    assert client.put(path, headers=header(0), json=body).status_code == 409
    visit = case['visit']
    before = counts(db)
    stale = client.post(f'/api/visits/{visit.id}/cancel', headers=header(0), json={'note': 'Cancellation from a stale page.'})
    assert stale.status_code == 409 and counts(db) == before
    result = client.post(f'/api/visits/{visit.id}/cancel', headers=header(visit.version), json={'note': 'Reviewed cancellation decision.'})
    assert result.status_code == 200 and result.json()['status'] == 'CANCELLED'
    order = case['order']; db.refresh(order)
    old = order.version
    cancelled = client.post(f'/api/work-orders/{order.id}/cancel', headers=header(old), json={'note': 'Customer cancelled the entire order.'})
    assert cancelled.status_code == 200
    before = counts(db)
    retry = client.post(f'/api/work-orders/{order.id}/cancel', headers=header(old), json={'note': 'Idempotent cancellation retry.'})
    assert retry.status_code == 200 and counts(db) == before


def test_lock_reload_rejects_a_cached_profile_and_workflow_helper_sends_current_version(db, case, clients):
    tech = case['tech']
    original = tech.version
    with SessionLocal.begin() as session:
        session.execute(text('UPDATE technician_profiles SET base_location=:base WHERE id=:id'), {'base': 'NEW-BASE', 'id': tech.id})
    body = dict(base_location='REVIEWED-BASE', service_region='TEST', timezone=tech.timezone,
        work_hours=tech.work_hours, active=True)
    with pytest.raises(HTTPException) as failure:
        scheduling.update_technician(tech.id, TechnicianInput(**body), case['actors']['SERVICE_MANAGER'], db,
            if_match=header(original)['If-Match'])
    assert failure.value.status_code == 409
    db.rollback()
    response = conditional(clients['SERVICE_MANAGER'], 'put', f'/api/technicians/{tech.id}', json=body)
    assert response.status_code == 200
    assert response.json()['base_location'] == 'REVIEWED-BASE' and response.json()['version'] == original + 2
