from conditional import conditional
from datetime import datetime, time, timedelta
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import pytest
from sqlalchemy import select, func, text
from sqlalchemy.exc import IntegrityError, InternalError
from fastapi.testclient import TestClient
from app import models as m
from app.main import app
from app.services import review_request
from app.schemas import ReviewInput
from app.dispatch.policy import business_dates, zone, utc, snapshot
from app.dispatch.eligibility import enumerate_candidates, slot_reasons
from app.dispatch.engine import run_dispatch
from app.dispatch.booking import BookingValidator
from conftest import TestingSession

@pytest.fixture
def scenario(db):
    manager = db.scalar(select(m.User).where(m.User.role == 'SERVICE_MANAGER'))
    request = db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference == 'SR-2026-0118'))
    review_request(db, manager, request.id, ReviewInput(decision='ACCEPT', manager_priority='HIGH', note='Confirmed for dispatch integration testing.'))
    order = db.scalar(select(m.WorkOrder).where(m.WorkOrder.request_id == request.id))
    machine = db.get(m.InstalledMachine, request.machine_id)
    site = db.get(m.Site, machine.site_id)
    site.location_code, site.service_region = 'SITE', 'MARMARA'
    tech = db.scalar(select(m.TechnicianProfile))
    tech.base_location, tech.service_region, tech.timezone = 'BASE', 'MARMARA', 'Europe/Istanbul'
    tech.work_hours = {str(i): ['08:00', '17:00'] for i in range(5)}
    day = business_dates(m.now(), site.timezone)[-1]
    start = utc(datetime.combine(day, time(10), tzinfo=zone(site.timezone)))
    order.appointment_start, order.appointment_end = start, start + timedelta(hours=2)
    required = db.scalar(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == order.id))
    skill = m.TechnicianSkill(technician_id=tech.id, skill_id=required.skill_id, level=4,
        verified_by=manager.id, verified_at=m.now(), certification='SYN-VALID', valid_until=start + timedelta(days=30))
    db.add_all([skill, m.TravelMatrix(version='test-v1', description='Synthetic directed test estimates.', minutes={'BASE': {'SITE': 20}, 'SITE': {'BASE': 25, 'SITE': 0}}),
        m.Availability(technician_id=tech.id, starts_at=start - timedelta(hours=2), ends_at=start + timedelta(hours=7))])
    db.commit()
    return manager, order, tech, skill


def run(db, scenario, **kwargs):
    manager, order, _, _ = scenario
    return run_dispatch(db, manager, [order.id], **kwargs)

@pytest.mark.parametrize('fault,reason', [('missing','MISSING_SKILL'), ('expired','EXPIRED_CERTIFICATE'), ('unverified','UNVERIFIED_SKILL'), ('low','INSUFFICIENT_COMPETENCY'), ('certificate','MISSING_CERTIFICATE')])
def test_hard_qualification_exclusions(db, scenario, fault, reason):
    manager, order, tech, skill = scenario
    if fault == 'missing': db.delete(skill)
    if fault == 'expired': skill.valid_until = m.now() - timedelta(days=1)
    if fault == 'unverified': skill.verified_by = None
    if fault == 'low': skill.level = 1
    if fault == 'certificate': skill.certification = None
    db.commit()
    dispatch = run(db, scenario)
    candidates = list(db.scalars(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == dispatch.id)))
    assert reason in candidates[0].exclusion_reasons
    assert not db.scalar(select(m.Booking))
    db.refresh(order); assert order.scheduling_reason == 'NO_FEASIBLE_CANDIDATE'

@pytest.mark.parametrize('fault,reason', [('leave','ON_LEAVE'), ('booking','BOOKING_CONFLICT'), ('travel','TRAVEL_INFEASIBLE'), ('missing_travel','MISSING_TRAVEL_DATA'), ('availability','NOT_AVAILABLE')])
def test_time_and_travel_exclusions(db, scenario, fault, reason):
    _, order, tech, _ = scenario
    if fault == 'leave': db.add(m.TechnicianLeave(technician_id=tech.id, starts_at=order.appointment_start, ends_at=order.appointment_end, reason='Synthetic leave'))
    if fault == 'booking':
        other = m.WorkOrder(reference='WO-OTHER', request_id=2); db.add(other); db.flush()
        db.add(m.Booking(work_order_id=other.id, technician_id=tech.id, starts_at=order.appointment_start, ends_at=order.appointment_end, location_code='SITE'))
    if fault in ('travel','missing_travel'):
        matrix = db.scalar(select(m.TravelMatrix)); matrix.minutes = {'BASE': {'SITE': 800}, 'SITE': {'BASE': 800}} if fault == 'travel' else {}
    if fault == 'availability':
        for a in db.scalars(select(m.Availability)): db.delete(a)
    db.commit()
    dispatch = run(db, scenario)
    assert any(reason in c.exclusion_reasons for c in db.scalars(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == dispatch.id)))
    assert not db.scalar(select(m.Booking).where(m.Booking.work_order_id == order.id))


def test_automatic_booking_snapshot_and_idempotency(db, scenario):
    manager, order, _, _ = scenario
    dispatch = run(db, scenario)
    assert dispatch.solver_status == 'OPTIMAL'
    assert dispatch.comparisons['B4_CP_SAT']['global_lexicographic_optimum']
    encoded = json.dumps(dispatch.input_snapshot, sort_keys=True, separators=(',', ':'))
    assert hashlib.sha256(encoded.encode()).hexdigest() == dispatch.input_hash
    booking = db.scalar(select(m.Booking))
    assert booking and booking.status == 'CONFIRMED'
    assert db.scalar(select(m.ServiceVisit)).status == 'SCHEDULED'
    candidate = db.get(m.DispatchCandidate, booking.candidate_id)
    again = BookingValidator(db).book(dispatch, [candidate], manager)
    db.commit()
    assert again[0].id == booking.id
    assert db.scalar(select(func.count()).select_from(m.Booking)) == 1
    assert set(dispatch.comparisons) == {'B1_FIRST_FEASIBLE', 'B2_NEAREST_ELIGIBLE', 'B3_EARLIEST_FEASIBLE', 'B4_CP_SAT'}


def test_stale_snapshot_prevents_override(db, scenario, login):
    manager, order, tech, skill = scenario
    dispatch = run(db, scenario, automatic=False)
    candidate = db.scalar(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == dispatch.id, m.DispatchCandidate.eligible == True))
    skill.level = 1; db.commit()
    client = login('manager@workbalance.test')
    response = client.post(f'/api/dispatch/candidates/{candidate.id}/override', json={'note': 'Manager attempts to override stale eligibility.'})
    assert response.status_code == 409
    assert response.json()['detail']['reason'] == 'STALE_SNAPSHOT'
    assert not db.scalar(select(m.Booking))


def test_independent_validator_rechecks_ineligible_candidate(db, scenario):
    manager, order, _, skill = scenario
    skill.level = 1; db.commit()
    dispatch = run(db, scenario, automatic=False)
    candidate = db.scalar(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == dispatch.id))
    # A tampered recommendation must not authorize booking.
    candidate.starts_at, candidate.ends_at = order.appointment_start, order.appointment_start + timedelta(minutes=60)
    db.commit()
    assert BookingValidator(db).book(dispatch, [candidate], manager, 'Attempt unsafe override.') == []
    assert candidate.booking_reason == 'INSUFFICIENT_COMPETENCY'


def test_real_unknown_status_uses_deterministic_safe_fallback(db, scenario):
    first = run(db, scenario, automatic=False, timeout_seconds=0)
    second = run(db, scenario, automatic=False, timeout_seconds=0)
    assert first.solver_status == 'UNKNOWN'
    assert first.fallback_used
    assert not first.comparisons['B4_CP_SAT']['global_lexicographic_optimum']
    def selection(run):
        return [(c.technician_id, c.starts_at) for c in db.scalars(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == run.id, m.DispatchCandidate.selected == True))]
    assert selection(first) == selection(second)
    assert len(selection(first)) == 1

@pytest.mark.parametrize('status', ['FEASIBLE','INFEASIBLE','UNKNOWN'])
def test_solver_status_is_not_overstated(db, scenario, monkeypatch, status):
    monkeypatch.setattr('app.dispatch.engine.solve_cp_sat', lambda *args: ([], status, [status]))
    dispatch = run(db, scenario)
    assert dispatch.solver_status == status and dispatch.fallback_used
    assert not dispatch.comparisons['B4_CP_SAT']['global_lexicographic_optimum']
    assert db.scalar(select(m.Booking)) is not None


def test_concurrent_booking_is_idempotent_on_real_postgresql(db, scenario):
    manager, order, _, _ = scenario
    dispatch = run(db, scenario, automatic=False)
    candidate = db.scalar(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == dispatch.id, m.DispatchCandidate.selected == True))
    def book(_):
        with TestingSession() as session:
            bookings = BookingValidator(session).book(session.get(m.DispatchRun, dispatch.id), [session.get(m.DispatchCandidate, candidate.id)], session.get(m.User, manager.id))
            session.commit()
            return bookings[0].id
    with ThreadPoolExecutor(max_workers=4) as pool:
        ids = list(pool.map(book, range(4)))
    assert len(set(ids)) == 1
    assert db.scalar(select(func.count()).select_from(m.Booking)) == 1


def test_database_exclusion_prevents_two_overlapping_orders(db, scenario):
    _, order, tech, _ = scenario
    other = m.WorkOrder(reference='WO-COLLISION', request_id=2); db.add(other); db.commit()
    def insert(order_id):
        with TestingSession() as session:
            try:
                session.add(m.Booking(work_order_id=order_id, technician_id=tech.id, starts_at=order.appointment_start, ends_at=order.appointment_end, location_code='SITE'))
                session.commit(); return 'BOOKED'
            except IntegrityError:
                session.rollback(); return 'CONFLICT'
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(insert, [order.id, other.id]))
    assert sorted(results) == ['BOOKED','CONFLICT']


def test_directed_travel_and_adjacent_next_booking(db, scenario):
    _, order, tech, _ = scenario
    other = m.WorkOrder(reference='WO-NEXT', request_id=2); db.add(other); db.flush()
    matrix = db.scalar(select(m.TravelMatrix)); matrix.minutes = {'BASE': {'SITE': 20}, 'SITE': {'BASE': 25, 'NEXT': 40}, 'NEXT': {'SITE': 5}}
    db.add(m.Booking(work_order_id=other.id, technician_id=tech.id, starts_at=order.appointment_start + timedelta(hours=1, minutes=10), ends_at=order.appointment_start + timedelta(hours=2), location_code='NEXT'))
    db.commit()
    reasons, _, _ = slot_reasons(db, tech, order, order.appointment_start, order.appointment_start + timedelta(hours=1), m.now())
    assert 'TRAVEL_INFEASIBLE' in reasons  # only ten minutes for a forty-minute directed trip


def test_half_open_intervals_and_timezone_input(db, scenario, login):
    _, order, tech, _ = scenario
    other = m.WorkOrder(reference='WO-ADJACENT', request_id=2); db.add(other); db.flush()
    db.add_all([m.Booking(work_order_id=order.id, technician_id=tech.id, starts_at=order.appointment_start, ends_at=order.appointment_start + timedelta(hours=1)), m.Booking(work_order_id=other.id, technician_id=tech.id, starts_at=order.appointment_start + timedelta(hours=1), ends_at=order.appointment_start + timedelta(hours=2))])
    db.commit()  # [start, end) permits an exactly adjacent service interval
    client = login('manager@workbalance.test')
    assert client.post(f'/api/technicians/{tech.id}/availability', json={'starts_at':'2026-11-12T08:00:00','ends_at':'2026-11-12T17:00:00'}).status_code == 422


def test_planning_endpoint_books_without_second_manager_action(db, scenario, login):
    _, order, _, _ = scenario
    client = login('manager@workbalance.test')
    requirements = [dict(skill_id=r.skill_id, min_level=r.min_level, requires_certificate=r.requires_certificate) for r in db.scalars(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == order.id))]
    response = conditional(client, 'put', f'/api/work-orders/{order.id}/planning', json={'appointment_start':order.appointment_start.isoformat(),'appointment_end':order.appointment_end.isoformat(),'duration_minutes':60,'requirements':requirements,'checklist':order.checklist})
    assert response.status_code == 200, response.text
    assert len(response.json()['bookings']) == 1
    db.refresh(order); assert order.status == 'SCHEDULED'


def test_two_concurrent_proposals_cannot_double_book_same_technician(db, scenario):
    from app.dispatch.policy import ensure_requirements
    manager, first_order, tech, _ = scenario
    second_req = db.get(m.ServiceRequest, 2)
    second_req.status, second_req.manager_priority = 'ACCEPTED', 'NORMAL'
    second_machine = db.get(m.InstalledMachine, second_req.machine_id)
    second_site = db.get(m.Site, second_machine.site_id)
    second_site.location_code, second_site.service_region = 'SITE', 'MARMARA'
    second_order = m.WorkOrder(reference='WO-CONCURRENT-SECOND', request_id=second_req.id,
        appointment_start=first_order.appointment_start, appointment_end=first_order.appointment_end)
    db.add(second_order); db.flush(); ensure_requirements(db, second_order); db.commit()
    first_run = run(db, scenario, automatic=False)
    second_run = run_dispatch(db, manager, [second_order.id], automatic=False)
    assert first_run.input_hash != '' and first_run.input_snapshot['tables'] == second_run.input_snapshot['tables']
    candidates = [db.scalar(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == dispatch.id, m.DispatchCandidate.selected == True)) for dispatch in [first_run, second_run]]
    def commit_proposal(pair):
        run_id, candidate_id = pair
        with TestingSession() as session:
            result = BookingValidator(session).book(session.get(m.DispatchRun, run_id), [session.get(m.DispatchCandidate, candidate_id)], session.get(m.User, manager.id))
            session.commit()
            return bool(result)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(commit_proposal, [(first_run.id,candidates[0].id),(second_run.id,candidates[1].id)]))
    assert sorted(results) == [False, True]
    assert db.scalar(select(func.count()).select_from(m.Booking)) == 1


def test_cp_sat_globally_improves_priority_weighted_coverage_over_first_feasible(db, scenario):
    from app.dispatch.policy import ensure_requirements
    manager, high_order, technician_a, _ = scenario
    high_order.appointment_end = high_order.appointment_start + timedelta(hours=1)
    second_req = db.get(m.ServiceRequest, 2)
    second_req.status, second_req.manager_priority = 'ACCEPTED', 'NORMAL'
    second_site = db.get(m.Site, db.get(m.InstalledMachine, second_req.machine_id).site_id)
    second_site.location_code, second_site.service_region = 'SITE', 'MARMARA'
    low_order = m.WorkOrder(reference='WO-SPECIALIST', request_id=second_req.id,
        appointment_start=high_order.appointment_start, appointment_end=high_order.appointment_end)
    db.add(low_order); db.flush(); ensure_requirements(db, low_order)
    specialist = m.Skill(name='Synthetic specialist competency', model_id=second_req.model_id)
    db.add(specialist); db.flush()
    db.add(m.SkillRequirement(work_order_id=low_order.id, skill_id=specialist.id, min_level=3, requires_certificate=True))
    db.add(m.TechnicianSkill(technician_id=technician_a.id, skill_id=specialist.id, level=4, verified_by=manager.id, verified_at=m.now(), certification='SYN-SPECIALIST', valid_until=high_order.appointment_end+timedelta(days=30)))
    account = m.User(email='second.technician@test.example',name='Synthetic second technician',role='TECHNICIAN',password_hash=manager.password_hash)
    db.add(account); db.flush()
    technician_b = m.TechnicianProfile(user_id=account.id,base_location='BASE',service_region='MARMARA',work_hours=technician_a.work_hours)
    db.add(technician_b); db.flush()
    general_requirement = db.scalar(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == high_order.id))
    db.add(m.TechnicianSkill(technician_id=technician_b.id,skill_id=general_requirement.skill_id,level=4,verified_by=manager.id,verified_at=m.now(),certification='SYN-GENERAL',valid_until=high_order.appointment_end+timedelta(days=30)))
    db.add(m.Availability(technician_id=technician_b.id,starts_at=high_order.appointment_start-timedelta(hours=2),ends_at=high_order.appointment_end+timedelta(hours=6)))
    db.commit()
    dispatch = run_dispatch(db,manager,[high_order.id,low_order.id])
    assert dispatch.solver_status == 'OPTIMAL'
    assert dispatch.comparisons['B1_FIRST_FEASIBLE']['priority_weighted_coverage'] == 7
    assert dispatch.comparisons['B4_CP_SAT']['priority_weighted_coverage'] == 10
    assert db.scalar(select(func.count()).select_from(m.Booking)) == 2
    bookings={b.work_order_id:b.technician_id for b in db.scalars(select(m.Booking))}
    assert bookings == {high_order.id:technician_b.id,low_order.id:technician_a.id}


def test_manager_override_uses_validator_and_records_reason(db, scenario, login):
    dispatch = run(db, scenario, automatic=False)
    candidate = db.scalar(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == dispatch.id,m.DispatchCandidate.eligible == True,m.DispatchCandidate.selected == False).order_by(m.DispatchCandidate.starts_at))
    client = login('manager@workbalance.test')
    response = client.post(f'/api/dispatch/candidates/{candidate.id}/override',json={'note':'Customer confirmed this later appointment within the permitted window.'})
    assert response.status_code == 200, response.text
    assert response.json()['candidate_id'] == candidate.id
    event=db.scalar(select(m.AuditEvent).where(m.AuditEvent.action=='MANAGER_OVERRIDE_REQUESTED'))
    assert 'Customer confirmed' in event.details['reason']
