from conditional import conditional
"""Phase 4 acceptance against the guarded, disposable PostgreSQL database."""
from datetime import timedelta
import pytest
from sqlalchemy import select
from app import models as m
from app.seed_phase3 import seed_phase3
from app.dispatch.eligibility import slot_reasons
from app.dispatch.policy import working_interval
from conftest import PASSWORD
from test_dispatch import scenario
from test_visits import booked


def ok(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def test_customer_lifecycle_through_follow_up_and_private_evidence(db, login, payload):
    seed_phase3(db, PASSWORD)
    customer = login()
    request = ok(customer.post('/api/requests', json=payload), 201)
    manager = login('manager@workbalance.test')
    reviewed = ok(conditional(manager, 'post', f"/api/requests/{request['id']}/review", json={
        'decision': 'ACCEPT', 'manager_priority': 'HIGH', 'note': 'Phase 4 complete service acceptance.'}))
    order_id = reviewed['work_order']['id']
    original = next(o for o in ok(manager.get('/api/scheduling/orders')) if o['reference'] == 'WO-2026-0118')
    start = db.get(m.WorkOrder, original['id']).appointment_start + timedelta(hours=1)
    planned = next(o for o in ok(manager.get('/api/scheduling/orders')) if o['id'] == order_id)
    plan = {'appointment_start': start.isoformat(), 'appointment_end': (start+timedelta(hours=6)).isoformat(),
        'duration_minutes': 60, 'checklist': planned['checklist'],
        'requirements': [{key: r[key] for key in ('skill_id', 'min_level', 'requires_certificate')} for r in planned['requirements']]}
    ok(conditional(manager, 'patch', f'/api/work-orders/{order_id}', json={'status': 'ON_HOLD', 'note': 'Waiting for customer access.'}))
    assert conditional(manager, 'put', f'/api/work-orders/{order_id}/planning', json=plan).status_code == 409
    ok(conditional(manager, 'patch', f'/api/work-orders/{order_id}', json={'status': 'OPEN', 'note': 'Customer access is confirmed.'}))
    run = ok(conditional(manager, 'put', f'/api/work-orders/{order_id}/planning', json=plan))
    assert len(run['bookings']) == 1
    first_booking = run['bookings'][0]
    first = next(v for v in ok(manager.get('/api/visits')) if v['booking_id'] == first_booking['id'])

    def execute(visit, outcome):
        technician = login('technician@workbalance.test')
        for state in ('TRAVELING', 'ON_SITE'):
            ok(conditional(technician, 'post', f"/api/visits/{visit['id']}/transition", json={'status': state}))
        return ok(conditional(technician, 'post', f"/api/visits/{visit['id']}/transition", json={
            'status': 'SUBMITTED', 'notes': 'Phase 4: spindle inspection and diagnostic observations recorded.',
            'checklist_results': {key: True for key in plan['checklist']}, 'outcome': outcome,
            'unresolved_reason': 'PARTS_REQUIRED' if outcome == 'UNRESOLVED' else None,
            'evidence': 'Replacement bearing required.' if outcome == 'UNRESOLVED' else 'Replacement bearing passes spindle checks.'}))

    execute(first, 'UNRESOLVED')
    manager = login('manager@workbalance.test')
    returned = ok(conditional(manager, 'post', f"/api/visits/{first['id']}/verify", json={'decision': 'RETURN', 'note': 'Clarify the required replacement component.'}))
    assert returned['status'] == 'RETURNED'
    technician = login('technician@workbalance.test')
    corrected = ok(conditional(technician, 'post', f"/api/visits/{first['id']}/transition", json={
        'status': 'SUBMITTED', 'notes': 'Corrected: the spindle bearing requires replacement.', 'outcome': 'UNRESOLVED',
        'unresolved_reason': 'PARTS_REQUIRED', 'evidence': 'Measured bearing wear exceeds the service limit.',
        'checklist_results': {key: True for key in plan['checklist']}}))
    manager = login('manager@workbalance.test')
    verified = ok(conditional(manager, 'post', f"/api/visits/{first['id']}/verify", json={'decision': 'VERIFY', 'note': 'Corrected evidence accepted; follow-up required.'}))
    assert verified['work_order']['status'] == 'FOLLOW_UP_REQUIRED'
    follow_up = ok(conditional(manager, 'put', f'/api/work-orders/{order_id}/planning', json=plan))
    assert len(follow_up['bookings']) == 1
    second_booking = follow_up['bookings'][0]
    assert second_booking['starts_at'] >= first_booking['ends_at']
    second = next(v for v in ok(manager.get('/api/visits')) if v['booking_id'] == second_booking['id'])
    execute(second, 'RESOLVED')
    manager = login('manager@workbalance.test')
    closed = ok(conditional(manager, 'post', f"/api/visits/{second['id']}/verify", json={'decision': 'VERIFY', 'note': 'Replacement and closure checks independently verified.'}))
    assert closed['work_order']['status'] == 'CLOSED' and closed['booking']['status'] == 'COMPLETED'
    assert conditional(manager, 'post', f'/api/work-orders/{order_id}/cancel', json={'note': 'Attempt to cancel closed evidence.'}).status_code == 409
    timeline = ok(manager.get(f'/api/work-order-timeline/{order_id}'))
    assert [a['visit_id'] for a in timeline['appointments']] == [first['id'], second['id']]
    assert [a['outcome'] for a in timeline['appointments']] == ['UNRESOLVED', 'RESOLVED']
    customer = login()
    ok(customer.post(f"/api/customer/visits/{second['id']}/feedback", json={'rating': 5}), 201)
    manager = login('manager@workbalance.test')
    report = ok(manager.post('/api/reports/snapshots', json={
        'technician_id': first_booking['technician_id'], 'period_start': (m.now()-timedelta(hours=1)).isoformat(),
        'period_end': (m.now()+timedelta(hours=1)).isoformat(), 'formula_version': 'service-evidence-v1'}), 201)
    metrics = {v['key']: v for v in report['report']['metrics']}
    assert metrics['verified_visits']['value'] == 2
    assert metrics['resolution_rate']['numerator'] == 1 and metrics['resolution_rate']['denominator'] == 2
    assert metrics['resolution_rate']['status'] == 'INSUFFICIENT_EVIDENCE'
    assert metrics['customer_feedback']['numerator'] == 5 and metrics['customer_feedback']['denominator'] == 1
    assert set(report['report']['qualified_visit_ids']) == {first['id'], second['id']}
    evidence = ok(manager.get(f"/api/reports/snapshots/{report['id']}/evidence/{second['id']}"))
    assert evidence['work_order_id'] == order_id and evidence['booking_id'] == second_booking['id']
    assert evidence['submitted_event_id'] in metrics['resolution_rate']['source_service_event_ids']
    assert login().get(f"/api/reports/snapshots/{report['id']}").status_code == 403
    assert login('customer@aegean.test').get(f'/api/work-order-timeline/{order_id}').status_code == 404


@pytest.mark.parametrize('direction', ['inbound', 'outbound'])
def test_leave_cannot_invalidate_confirmed_travel(db, booked, login, direction):
    visit, _, tech = booked
    booking = db.get(m.Booking, visit.booking_id)
    start = booking.starts_at - timedelta(minutes=10) if direction == 'inbound' else booking.ends_at
    result = login('manager@workbalance.test').post(f'/api/technicians/{tech.id}/leave', json={
        'starts_at': start.isoformat(), 'ends_at': (start+timedelta(minutes=5)).isoformat(),
        'reason': 'Phase 4 travel-duty conflict check.'})
    assert result.status_code == 409, result.text
    assert db.scalar(select(m.TechnicianLeave.id).where(m.TechnicianLeave.technician_id == tech.id)) is None


@pytest.mark.parametrize('boundary', ['before_inbound', 'after_outbound'])
def test_leave_adjacent_to_travel_duty_remains_permitted(db, booked, login, boundary):
    visit, _, tech = booked
    booking = db.get(m.Booking, visit.booking_id)
    start = booking.starts_at-timedelta(minutes=25) if boundary == 'before_inbound' else booking.ends_at+timedelta(minutes=25)
    ok(login('manager@workbalance.test').post(f'/api/technicians/{tech.id}/leave', json={
        'starts_at': start.isoformat(), 'ends_at': (start+timedelta(minutes=5)).isoformat(),
        'reason': 'Leave adjacent to the protected travel duty.'}), 201)


@pytest.mark.parametrize('fault,reason', [('inactive', 'TECHNICIAN_INACTIVE'), ('region', 'SERVICE_REGION_MISMATCH'),
    ('machine', 'MACHINE_INACTIVE'), ('hours', 'OUTSIDE_WORKING_HOURS')])
def test_additional_current_state_constraints(db, scenario, fault, reason):
    _, order, tech, _ = scenario
    if fault == 'inactive': tech.active = False
    if fault == 'region': tech.service_region = 'OTHER'
    if fault == 'machine':
        request = db.get(m.ServiceRequest, order.request_id)
        db.get(m.InstalledMachine, request.machine_id).active = False
    if fault == 'hours': tech.work_hours = {str(i): ['14:00', '17:00'] for i in range(5)}
    db.commit()
    reasons, _, _ = slot_reasons(db, tech, order, order.appointment_start, order.appointment_start+timedelta(hours=1), m.now())
    assert reason in reasons


@pytest.mark.parametrize('email,staff,catalog', [('admin@workbalance.test', True, True),
    ('manager@workbalance.test', True, False), ('customer@marmara.test', False, False),
    ('technician@workbalance.test', False, False)])
def test_four_role_api_boundaries(db, login, email, staff, catalog):
    seed_phase3(db, PASSWORD, include_operations=False)
    client = login(email)
    for path in ('/api/dispatch/runs', '/api/scheduling/orders', '/api/travel-matrices', '/api/technician-users'):
        assert client.get(path).status_code == (200 if staff else 403), path
    assert client.get('/api/admin/templates').status_code == (200 if catalog else 403)
    assert client.get('/api/report-access').status_code == (200 if catalog else 403)


def test_work_hours_reject_ambiguous_and_nonexistent_dst_times(db, scenario):
    from datetime import date
    _, _, tech, _ = scenario
    tech.timezone = 'America/New_York'
    tech.work_hours = {'6': ['02:30', '04:00']}
    assert working_interval(tech, date(2026, 3, 8)) is None
    tech.work_hours = {'6': ['01:30', '04:00']}
    assert working_interval(tech, date(2026, 11, 1)) is None


def test_complete_seed_reruns_preserve_every_business_record(db):
    from scripts.acceptance_runtime import fingerprints
    seed_phase3(db, PASSWORD)
    before = fingerprints(db)
    seed_phase3(db, PASSWORD)
    seed_phase3(db, PASSWORD)
    assert fingerprints(db) == before


def test_authoritative_revocation_requires_review_and_blocks_departure(db, booked, login):
    visit, _, tech = booked
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    manager = login('manager@workbalance.test')
    changed = ok(conditional(manager, 'put', f'/api/technicians/{tech.id}/skills', json={
        'skill_id': skill.skill_id, 'level': 1, 'verified': False,
        'certification': skill.certification, 'valid_until': skill.valid_until.isoformat()}))
    assert changed['verified_by'] is None and changed['level'] == 1
    attention = ok(manager.get('/api/scheduling/qualification-attention'))
    assert attention[0]['booking_id'] == visit.booking_id
    assert attention[0]['reasons'] == ['INSUFFICIENT_COMPETENCY', 'UNVERIFIED_SKILL']
    technician = login('technician@workbalance.test')
    rejected = conditional(technician, 'post', f'/api/visits/{visit.id}/transition', json={'status': 'TRAVELING'})
    assert rejected.status_code == 409
    assert rejected.json()['detail']['reason'] == 'QUALIFICATIONS_CHANGED'
    result = ok(technician.get(f'/api/visits/{visit.id}'))
    assert result['booking']['status'] == 'CONFIRMED'
    assert result['status'] == 'SCHEDULED'
