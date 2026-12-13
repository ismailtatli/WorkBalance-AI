from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from threading import Event
import uuid

import pytest
from sqlalchemy import select

from app import models as m, visits
from app.dispatch import eligibility
from app.dispatch.policy import scheduling_lock
from app.routers import scheduling
from test_decisions import header, counts


BASE_MATRIX = {'BASE': {'SITE': 20, 'BASE': 0}, 'SITE': {'BASE': 25, 'SITE': 0}}


def profile_body(case, hours=None):
    tech = case['tech']
    return dict(base_location='BASE', service_region='TEST', timezone='Europe/Istanbul',
        work_hours=hours or tech.work_hours, active=True)


def change(case, client, kind, broken, version=None):
    if kind == 'hours':
        body = profile_body(case, {str(i): ['12:00', '17:00'] for i in range(7)} if broken else {str(i): ['08:00', '17:00'] for i in range(7)})
        return client.put(f"/api/technicians/{case['tech'].id}", json=body,
            headers=header(case['tech'].version if version is None else version))
    if kind == 'site':
        return client.put(f"/api/sites/{case['site'].id}/location", headers=header(case['site'].version if version is None else version),
            json={'location_code': 'MOVED' if broken else 'SITE', 'timezone': 'Europe/Istanbul', 'service_region': 'TEST'})
    matrix = deepcopy(BASE_MATRIX)
    if broken:
        matrix['BASE']['SITE'] = 200
    return client.post('/api/travel-matrices', json={'version': 'resource-test-' + uuid.uuid4().hex,
        'description': 'Synthetic directed travel estimates.', 'minutes': matrix})


def own_review(client, booking_id):
    response = client.get('/api/scheduling/qualification-attention')
    assert response.status_code == 200, response.text
    return next((row for row in response.json() if row['booking_id'] == booking_id), None)


@pytest.mark.parametrize('kind,reason', [('hours', 'OUTSIDE_WORKING_HOURS'),
    ('site', 'MISSING_TRAVEL_DATA'), ('travel', 'TRAVEL_INFEASIBLE')])
def test_authoritative_change_review_departure_and_restoration(db, case, clients, kind, reason, monkeypatch):
    manager, tech = clients['SERVICE_MANAGER'], clients['TECHNICIAN']
    booking, visit = case['booking'], case['visit']
    original = (booking.starts_at, booking.ends_at, booking.location_code, booking.status)
    assert own_review(manager, booking.id) is None
    monkeypatch.setattr(eligibility, 'slot_reasons', lambda *args, **kwargs: pytest.fail('Existing booking used new-booking validation'))
    response = change(case, manager, kind, True)
    assert response.status_code == (201 if kind == 'travel' else 200), response.text
    changed = response.json()
    assert any(r['booking_id'] == booking.id and reason in r['reasons'] for r in changed['affected_bookings'])
    row = own_review(manager, booking.id)
    assert reason in row['reasons'] and row['reason_messages']
    before = counts(db)
    rejected = tech.post(f'/api/visits/{visit.id}/transition', headers=header(visit.version), json={'status': 'TRAVELING'})
    assert rejected.status_code == 409 and reason in rejected.json()['detail']['reasons']
    assert 'Ziyaret başlatılamıyor' in rejected.json()['detail']['message']
    assert counts(db) == before
    db.refresh(booking); db.refresh(visit)
    assert (booking.starts_at, booking.ends_at, booking.location_code, booking.status) == original
    assert visit.status == 'SCHEDULED'
    restored = change(case, manager, kind, False, changed['version'])
    assert restored.status_code == (201 if kind == 'travel' else 200) and booking.id in restored.json()['cleared_bookings']
    assert own_review(manager, booking.id) is None
    started = tech.post(f'/api/visits/{visit.id}/transition', headers=header(visit.version), json={'status': 'TRAVELING'})
    assert started.status_code == 200, started.text
    event = db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == visit.id, m.ServiceEvent.action == 'VISIT_TRAVELING'))
    assert event.details['operational_evidence']['location_code'] == 'SITE'
    assert event.details['operational_evidence']['working_start']
    history = list(db.scalars(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == visit.id,
        m.ServiceEvent.action == 'RESOURCE_FEASIBILITY_CHANGED').order_by(m.ServiceEvent.id)))
    assert len(history) == 2 and reason in history[0].details['reasons'] and history[1].details['reasons'] == []
    assert history[1].details['after_evidence']['reasons'] == []


@pytest.mark.parametrize('kind', ['hours', 'site', 'travel'])
def test_unaffected_booking_is_not_flagged(db, case, clients, kind):
    manager = clients['SERVICE_MANAGER']
    booking = case['booking']
    if kind == 'hours':
        hours = deepcopy(case['tech'].work_hours)
        other_day = str((booking.starts_at.astimezone(eligibility.zone('Europe/Istanbul')).weekday()+1) % 7)
        hours[other_day] = ['12:00', '17:00']
        response = manager.put(f"/api/technicians/{case['tech'].id}", headers=header(case['tech'].version), json=profile_body(case, hours))
    elif kind == 'site':
        site = m.Site(customer_id=case['site'].customer_id, name='Unused site', address='Synthetic address')
        db.add(site); db.commit()
        response = manager.put(f'/api/sites/{site.id}/location', headers=header(site.version),
            json={'location_code': 'UNUSED', 'timezone': 'Europe/Istanbul', 'service_region': 'TEST'})
    else:
        matrix = deepcopy(BASE_MATRIX)
        matrix['BASE']['UNUSED'] = 1000
        response = manager.post('/api/travel-matrices', json={'version': uuid.uuid4().hex,
            'description': 'Unrelated directed edge changed.', 'minutes': matrix})
    assert response.status_code == (201 if kind == 'travel' else 200)
    assert not any(r['booking_id'] == booking.id for r in response.json()['affected_bookings'])
    assert own_review(manager, booking.id) is None
    assert db.scalar(select(m.ServiceEvent.id).where(m.ServiceEvent.visit_id == case['visit'].id,
        m.ServiceEvent.action == 'RESOURCE_FEASIBILITY_CHANGED')) is None


def test_site_move_affects_adjacent_booking_at_a_different_site(db, case, clients):
    site = m.Site(customer_id=case['site'].customer_id, name='Neighbor site', address='Synthetic neighbor',
        location_code='B', service_region='TEST')
    db.add(site); db.flush()
    machine = m.InstalledMachine(customer_id=site.customer_id, site_id=site.id,
        model_id=case['machine'].model_id, asset_tag=uuid.uuid4().hex, serial_number=uuid.uuid4().hex)
    db.add(machine); db.flush()
    old = db.get(m.ServiceRequest, case['order'].request_id)
    req = m.ServiceRequest(**{c.name: getattr(old, c.name) for c in old.__table__.columns
        if c.name not in ('id', 'reference', 'machine_id')}, reference='SR-' + uuid.uuid4().hex, machine_id=machine.id)
    db.add(req); db.flush()
    order = m.WorkOrder(request_id=req.id, reference='WO-' + uuid.uuid4().hex, status='SCHEDULED')
    db.add(order); db.flush()
    start = case['booking'].ends_at + timedelta(minutes=30)
    neighbor = m.Booking(work_order_id=order.id, technician_id=case['tech'].id,
        starts_at=start, ends_at=start+timedelta(hours=1), location_code='B', status='CONFIRMED')
    db.add(neighbor); db.flush()
    db.add_all([m.ServiceVisit(booking_id=neighbor.id, status='SCHEDULED'),
        m.SkillRequirement(work_order_id=order.id, skill_id=case['skill'].id, min_level=3, requires_certificate=True)])
    matrix = deepcopy(BASE_MATRIX)
    matrix['BASE']['B'] = 20
    matrix['SITE'].update(B=10, MOVED=100)
    matrix['B'] = {'BASE': 20, 'SITE': 10}
    matrix['MOVED'] = {'BASE': 20, 'SITE': 10}
    db.add(m.TravelMatrix(version=uuid.uuid4().hex, description='Directed neighbor test.', minutes=matrix)); db.commit()
    manager = clients['SERVICE_MANAGER']
    assert own_review(manager, case['booking'].id) is None
    moved = manager.put(f'/api/sites/{site.id}/location', headers=header(site.version),
        json={'location_code': 'MOVED', 'timezone': site.timezone, 'service_region': site.service_region})
    assert moved.status_code == 200
    row = own_review(manager, case['booking'].id)
    assert 'TRAVEL_INFEASIBLE' in row['reasons']
    assert row['operational_evidence']['destination'] == 'MOVED'
    assert row['operational_evidence']['outbound_minutes'] == 100
    db.refresh(neighbor)
    assert neighbor.location_code == 'B' and case['booking'].location_code == 'SITE'


def test_delayed_departure_checks_full_service_and_both_travel_directions(case, clients, monkeypatch):
    booking = case['booking']
    reference = booking.starts_at.replace(hour=13)  # 16:00 Istanbul; inbound+service crosses 17:00.
    monkeypatch.setattr(m, 'now', lambda: reference)
    client = clients['TECHNICIAN']
    response = client.post(f"/api/visits/{case['visit'].id}/transition", headers=header(case['visit'].version), json={'status': 'TRAVELING'})
    assert response.status_code == 409 and 'OUTSIDE_WORKING_HOURS' in response.json()['detail']['reasons']
    assert response.json()['detail']['required_until'] == (reference+timedelta(minutes=80)).isoformat()


def test_failed_resource_event_rolls_back_update_and_version(db, case, clients, monkeypatch):
    original = case['tech'].version
    def fail(*args, **kwargs):
        raise RuntimeError('Simulated resource evidence failure')
    monkeypatch.setattr(visits, 'record_event', fail)
    before = counts(db)
    with pytest.raises(RuntimeError, match='Simulated resource evidence failure'):
        change(case, clients['SERVICE_MANAGER'], 'hours', True)
    db.refresh(case['tech'])
    assert case['tech'].version == original and case['tech'].work_hours['0'] == ['08:00', '17:00']
    assert counts(db) == before


@pytest.mark.parametrize('update_first', [True, False])
def test_resource_update_and_departure_share_the_transaction_lock(db, case, clients, monkeypatch, update_first):
    acquired, attempted, release, done = (Event() for _ in range(4))
    def first_lock(session):
        scheduling_lock(session)
        acquired.set()
        assert release.wait(10)
    def second_lock(session):
        attempted.set()
        scheduling_lock(session)
    monkeypatch.setattr(scheduling, 'scheduling_lock', first_lock if update_first else second_lock)
    monkeypatch.setattr(visits, 'scheduling_lock', second_lock if update_first else first_lock)
    def update():
        return change(case, clients['SERVICE_MANAGER'], 'hours', True)
    def depart():
        return clients['TECHNICIAN'].post(f"/api/visits/{case['visit'].id}/transition",
            headers=header(case['visit'].version), json={'status': 'TRAVELING'})
    def second():
        try:
            return depart() if update_first else update()
        finally:
            done.set()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(update if update_first else depart)
        try:
            assert acquired.wait(10)
            following = pool.submit(second)
            assert attempted.wait(10) and not done.wait(0.1)
        finally:
            release.set()
        a, b = first.result(timeout=15), following.result(timeout=15)
    updated, departed = (a, b) if update_first else (b, a)
    assert updated.status_code == 200
    assert departed.status_code == (409 if update_first else 200), departed.text
    db.refresh(case['visit']); db.refresh(case['booking'])
    assert case['booking'].status == 'CONFIRMED'
    assert case['visit'].status == ('SCHEDULED' if update_first else 'TRAVELING')
    assert own_review(clients['SERVICE_MANAGER'], case['booking'].id)


def test_resource_rbac_and_stale_precondition_leave_records_unchanged(db, case, clients):
    original = case['tech'].version
    for role in ('TECHNICIAN', 'CUSTOMER'):
        assert change(case, clients[role], 'hours', True).status_code == 403
        assert change(case, clients[role], 'travel', True).status_code == 403
        assert clients[role].get('/api/scheduling/qualification-attention').status_code == 403
    assert change(case, clients['SERVICE_MANAGER'], 'hours', False).status_code == 200
    # The unchanged payload is a no-op at the row level; force an actual safe edit first.
    tech = case['tech']; db.refresh(tech)
    body = profile_body(case, {str(i): ['09:00', '17:00'] for i in range(7)})
    safe = clients['SERVICE_MANAGER'].put(f'/api/technicians/{tech.id}', headers=header(tech.version), json=body)
    assert safe.status_code == 200
    before = counts(db)
    assert change(case, clients['SERVICE_MANAGER'], 'hours', True, original).status_code == 409
    assert counts(db) == before


@pytest.mark.parametrize('problem,reason', [('availability', 'NOT_AVAILABLE_FOR_TRAVEL'), ('leave', 'ON_LEAVE')])
def test_new_outbound_travel_respects_availability_and_leave(db, case, clients, problem, reason):
    booking = case['booking']
    if problem == 'availability':
        availability = db.scalar(select(m.Availability).where(m.Availability.technician_id == case['tech'].id))
        availability.ends_at = booking.ends_at + timedelta(minutes=25)
        db.commit()
    else:
        start = booking.ends_at + timedelta(minutes=25)
        leave = clients['SERVICE_MANAGER'].post(f"/api/technicians/{case['tech'].id}/leave",
            json={'starts_at': start.isoformat(), 'ends_at': (start+timedelta(minutes=10)).isoformat(),
                'reason': 'Synthetic leave adjacent to original travel.'})
        assert leave.status_code == 201, leave.text
    assert own_review(clients['SERVICE_MANAGER'], booking.id) is None
    matrix = deepcopy(BASE_MATRIX)
    matrix['SITE']['BASE'] = 60
    response = clients['SERVICE_MANAGER'].post('/api/travel-matrices', json={'version': uuid.uuid4().hex,
        'description': 'Outbound estimate increased.', 'minutes': matrix})
    assert response.status_code == 201
    assert reason in own_review(clients['SERVICE_MANAGER'], booking.id)['reasons']


def test_feasible_site_move_and_completed_history_use_frozen_location(db, case, clients):
    manager, tech = clients['SERVICE_MANAGER'], clients['TECHNICIAN']
    matrix = deepcopy(BASE_MATRIX)
    matrix['BASE']['NEAR'] = 20
    matrix['NEAR'] = {'BASE': 25}
    db.add(m.TravelMatrix(version=uuid.uuid4().hex, description='Feasible relocated site.', minutes=matrix)); db.commit()
    site = case['site']
    moved = manager.put(f'/api/sites/{site.id}/location', headers=header(site.version),
        json={'location_code': 'NEAR', 'timezone': site.timezone, 'service_region': site.service_region})
    assert moved.status_code == 200 and not any(r['booking_id'] == case['booking'].id for r in moved.json()['affected_bookings'])
    path = f"/api/visits/{case['visit'].id}"
    for status in ('TRAVELING', 'ON_SITE', 'SUBMITTED'):
        displayed = tech.get(path).json()
        body = {'status': status}
        if status == 'SUBMITTED':
            body.update(notes='Synthetic service completed at the relocated site.', outcome='RESOLVED',
                checklist_results={key: True for key in displayed['work_order']['checklist']})
        result = tech.post(path + '/transition', headers=header(displayed['version']), json=body)
        assert result.status_code == 200, result.text
    verified = manager.post(path + '/verify', headers=header(result.json()['version']),
        json={'decision': 'VERIFY', 'note': 'Relocated-site service evidence verified.'})
    assert verified.status_code == 200
    history = [(e.id, deepcopy(e.details)) for e in db.scalars(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == case['visit'].id).order_by(m.ServiceEvent.id))]
    moved_again = manager.put(f'/api/sites/{site.id}/location', headers=header(moved.json()['version']),
        json={'location_code': 'FAR', 'timezone': site.timezone, 'service_region': site.service_region})
    assert moved_again.status_code == 200 and own_review(manager, case['booking'].id) is None
    db.refresh(case['booking'])
    assert case['booking'].location_code == 'SITE'
    assert eligibility.effective_booking_location(db, case['booking']) == 'NEAR'
    assert [(e.id, e.details) for e in db.scalars(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == case['visit'].id).order_by(m.ServiceEvent.id))] == history


def test_concurrent_matrix_publications_preserve_order_and_audit_chain(db, case, clients):
    from threading import Barrier
    baseline = db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1)).id
    barrier = Barrier(2)
    def publish(args):
        role, minutes = args
        matrix = deepcopy(BASE_MATRIX)
        matrix['SITE']['BASE'] = minutes
        barrier.wait(timeout=5)
        return clients[role].post('/api/travel-matrices', json={'version': uuid.uuid4().hex,
            'description': 'Concurrent immutable publication.', 'minutes': matrix})
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(publish, [('SERVICE_MANAGER', 30), ('ADMINISTRATOR', 35)]))
    assert all(r.status_code == 201 for r in responses)
    first, last = sorted((r.json() for r in responses), key=lambda r: r['id'])
    audits = {e.entity_id: e.details for e in db.scalars(select(m.AuditEvent).where(
        m.AuditEvent.action == 'TRAVEL_MATRIX_PUBLISHED', m.AuditEvent.entity_id.in_([first['id'], last['id']])))}
    assert audits[first['id']]['before']['id'] == baseline
    assert audits[last['id']]['before']['id'] == first['id']
    assert db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1)).id == last['id']
    assert own_review(clients['SERVICE_MANAGER'], case['booking'].id) is None


@pytest.mark.parametrize('delay,offset,allowed', [(0, -1, False), (0, 0, True), (0, 1, True),
    (90, -1, False), (90, 0, True), (90, 1, True)])
def test_certificate_boundary_includes_current_inbound_travel(db, case, clients, monkeypatch, delay, offset, allowed):
    booking = case['booking']
    reference = booking.starts_at - timedelta(minutes=20) + timedelta(minutes=delay)
    end = booking.ends_at + timedelta(minutes=delay)
    monkeypatch.setattr(m, 'now', lambda: reference)
    manager = clients['SERVICE_MANAGER']
    claim = case['claim']
    updated = manager.put(f"/api/technicians/{case['tech'].id}/skills", headers=header(claim.version), json={
        'skill_id': claim.skill_id, 'level': claim.level, 'verified': True, 'certification': claim.certification,
        'valid_until': (end+timedelta(microseconds=offset)).isoformat()})
    assert updated.status_code == 200
    assert any(row['booking_id'] == booking.id for row in updated.json()['affected_bookings']) is not allowed
    row = own_review(manager, booking.id)
    assert bool(row) is not allowed
    response = clients['TECHNICIAN'].post(f"/api/visits/{case['visit'].id}/transition",
        headers=header(case['visit'].version), json={'status': 'TRAVELING'})
    assert response.status_code == (200 if allowed else 409), response.text
    if row:
        assert row['reasons'] == ['EXPIRED_CERTIFICATE'] and row['required_until'] == end.isoformat()
    db.refresh(booking)
    assert booking.ends_at == case['order'].appointment_start + timedelta(hours=1)
