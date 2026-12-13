from conditional import conditional
"""Qualification changes and existing bookings on the isolated PostgreSQL DB."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import timedelta
from threading import Event

import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app import models as m, visits
from app.dispatch.booking import BookingValidator
from app.dispatch.eligibility import enumerate_candidates
from app.dispatch.engine import run_dispatch
from app.dispatch.policy import scheduling_lock
from app.dispatch.schemas import SkillAssignment, VisitUpdate
from app.routers import scheduling
from conftest import TestingSession
from test_dispatch import scenario
from test_visits import booked, submit


def assignment(skill, **changes):
    return {'skill_id': skill.skill_id, 'level': skill.level, 'verified': True,
        'certification': skill.certification, 'valid_until': skill.valid_until.isoformat(), **changes}


@pytest.mark.parametrize('change,reason', [
    ({'level': 1}, 'INSUFFICIENT_COMPETENCY'),
    ({'verified': False}, 'UNVERIFIED_SKILL'),
    ({'certification': None}, 'MISSING_CERTIFICATE'),
    ({'valid_until': None}, 'MISSING_CERTIFICATE'),
    ({'certification': ''}, 'MISSING_CERTIFICATE'),
])
def test_change_is_authoritative_audited_and_blocks_start(db, booked, login, change, reason):
    visit, order, tech = booked
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    run = db.scalar(select(m.DispatchRun))
    snapshot = deepcopy(run.input_snapshot)
    scheduled_event = deepcopy(db.scalar(select(m.ServiceEvent)).details)
    before_expiry = skill.valid_until.isoformat()
    manager = login('manager@workbalance.test')
    response = conditional(manager, 'put', f'/api/technicians/{tech.id}/skills', json=assignment(skill, **change))
    assert response.status_code == 200, response.text
    assert response.json()['affected_bookings'][0]['reasons'] == [reason]
    db.refresh(skill)
    for key, value in change.items():
        if key == 'verified':
            assert skill.verified_by is None
        else:
            assert getattr(skill, key) == value
    audit = db.scalar(select(m.AuditEvent).where(m.AuditEvent.action == 'TECHNICIAN_SKILL_UPDATED'))
    assert audit.details['before']['valid_until'] == before_expiry
    assert audit.details['after']['level'] == skill.level
    assert audit.details['affected_bookings'][0]['booking_id'] == visit.booking_id
    review = manager.get('/api/scheduling/qualification-attention').json()
    assert [(row['visit_id'], row['reasons']) for row in review] == [(visit.id, [reason])]
    assert review[0]['visit']['booking']['status'] == 'CONFIRMED'
    # The new qualification state also applies immediately to dispatch eligibility.
    candidates = enumerate_candidates(db, [order], m.now())
    assert all(not row['eligible'] for row in candidates)
    assert reason in candidates[0]['exclusion_reasons']
    technician = login('technician@workbalance.test')
    blocked = conditional(technician, 'post', f'/api/visits/{visit.id}/transition', json={'status': 'TRAVELING'})
    assert blocked.status_code == 409 and reason in blocked.json()['detail']['reasons']
    db.refresh(visit); db.refresh(order); db.refresh(run)
    assert visit.status == 'SCHEDULED' and order.status == 'SCHEDULED'
    assert run.input_snapshot == snapshot
    assert db.scalar(select(m.ServiceEvent).order_by(m.ServiceEvent.id)).details == scheduled_event
    assert db.scalar(select(func.count()).select_from(m.ServiceEvent).where(m.ServiceEvent.action == 'VISIT_TRAVELING')) == 0


@pytest.mark.parametrize('delay_minutes,expiry_offset_us,allowed', [
    (0, -1, False), (0, 0, True), (0, 1, True),
    (90, -1, False), (90, 0, True), (90, 1, True),
])
def test_expiry_boundary_is_shared_by_review_and_delayed_start(
        db, booked, login, monkeypatch, delay_minutes, expiry_offset_us, allowed):
    visit, _, tech = booked
    booking = db.get(m.Booking, visit.booking_id)
    # Departure includes the scenario's 20-minute inbound journey.
    reference = booking.starts_at - timedelta(minutes=20) + timedelta(minutes=delay_minutes)
    required_until = booking.ends_at + timedelta(minutes=delay_minutes)
    # Verification predates our frozen reference, including the equality case.
    monkeypatch.setattr(m, 'now', lambda: reference)
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    manager = login('manager@workbalance.test')
    changed = conditional(manager, 'put', f'/api/technicians/{tech.id}/skills',
        json=assignment(skill, valid_until=(required_until + timedelta(microseconds=expiry_offset_us)).isoformat()))
    assert changed.status_code == 200
    review = login('manager@workbalance.test').get('/api/scheduling/qualification-attention').json()
    assert bool(review) is not allowed
    if review:
        assert review[0]['reasons'] == ['EXPIRED_CERTIFICATE']
        assert review[0]['required_until'] == required_until.isoformat()
    technician = login('technician@workbalance.test')
    response = conditional(technician, 'post', f'/api/visits/{visit.id}/transition', json={'status': 'TRAVELING'})
    assert response.status_code == (200 if allowed else 409), response.text
    db.refresh(booking)
    assert booking.ends_at == booked[1].appointment_start + timedelta(hours=1)
    if allowed:
        event = db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.action == 'VISIT_TRAVELING'))
        assert event.details['qualification_evidence']['required_until'] == required_until.isoformat()


def test_passage_of_time_flags_overdue_visit_without_a_write(db, booked, login, monkeypatch):
    visit, _, tech = booked
    booking = db.get(m.Booking, visit.booking_id)
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    manager = login('manager@workbalance.test')
    assert conditional(manager, 'put', f'/api/technicians/{tech.id}/skills', json=assignment(skill, valid_until=booking.ends_at.isoformat())).status_code == 200
    assert manager.get('/api/scheduling/qualification-attention').json() == []
    monkeypatch.setattr(m, 'now', lambda: booking.ends_at + timedelta(minutes=1))
    review = manager.get('/api/scheduling/qualification-attention').json()
    assert review[0]['reasons'] == ['EXPIRED_CERTIFICATE']
    assert login('technician@workbalance.test').post(f'/api/visits/{visit.id}/transition', json={'status': 'TRAVELING'}).status_code == 409


def test_safe_renewal_clears_review_and_preserves_change_history(db, booked, login):
    visit, _, tech = booked
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    original = assignment(skill)
    manager = login('manager@workbalance.test')
    assert conditional(manager, 'put', f'/api/technicians/{tech.id}/skills', json={**original, 'verified': False}).status_code == 200
    renewed = conditional(manager, 'put', f'/api/technicians/{tech.id}/skills', json={**original, 'certification': 'RENEWED-CERTIFICATE'})
    assert renewed.status_code == 200 and renewed.json()['affected_bookings'] == []
    assert manager.get('/api/scheduling/qualification-attention').json() == []
    events = list(db.scalars(select(m.ServiceEvent).where(m.ServiceEvent.action == 'QUALIFICATIONS_CHANGED').order_by(m.ServiceEvent.id)))
    assert events[0].details['reasons'] == ['UNVERIFIED_SKILL']
    assert events[1].details['before_reasons'] == ['UNVERIFIED_SKILL'] and events[1].details['reasons'] == []
    assert conditional(login('technician@workbalance.test'), 'post', f'/api/visits/{visit.id}/transition', json={'status': 'TRAVELING'}).status_code == 200


def test_safe_renewal_does_not_flag_valid_booking(db, booked, login):
    visit, _, tech = booked
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    manager = login('manager@workbalance.test')
    renewed = conditional(manager, 'put', f'/api/technicians/{tech.id}/skills', json=assignment(skill,
        level=5, certification='SAFE-RENEWAL', valid_until=(skill.valid_until + timedelta(days=30)).isoformat()))
    assert renewed.status_code == 200 and renewed.json()['affected_bookings'] == []
    assert manager.get('/api/scheduling/qualification-attention').json() == []
    db.refresh(visit)
    assert visit.status == 'SCHEDULED'
    assert db.scalar(select(m.ServiceEvent.id).where(m.ServiceEvent.action == 'QUALIFICATIONS_CHANGED')) is None


def test_revocation_after_departure_preserves_evidence_and_completion_lifecycle(db, booked, login):
    visit, order, tech = booked
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    technician = login('technician@workbalance.test')
    assert conditional(technician, 'post', f'/api/visits/{visit.id}/transition', json={'status': 'TRAVELING'}).status_code == 200
    evidence = deepcopy(db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.action == 'VISIT_TRAVELING')).details)
    manager = login('manager@workbalance.test')
    revoked = conditional(manager, 'put', f'/api/technicians/{tech.id}/skills', json=assignment(skill, verified=False))
    assert revoked.status_code == 200 and revoked.json()['affected_bookings'][0]['visit_id'] == visit.id
    technician = login('technician@workbalance.test')
    assert conditional(technician, 'post', f'/api/visits/{visit.id}/transition', json={'status': 'ON_SITE'}).status_code == 200
    submitted = conditional(technician, 'post', f'/api/visits/{visit.id}/transition', json={'status': 'SUBMITTED',
        'notes': 'Diagnostic service notes preserved for review.', 'outcome': 'RESOLVED',
        'checklist_results': {key: True for key in order.checklist}})
    assert submitted.status_code == 200
    manager = login('manager@workbalance.test')
    assert manager.get('/api/scheduling/qualification-attention').json() == []
    verified = conditional(manager, 'post', f'/api/visits/{visit.id}/verify', json={'decision': 'VERIFY', 'note': 'Independent service evidence reviewed.'})
    assert verified.status_code == 200 and verified.json()['booking']['status'] == 'COMPLETED'
    assert db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.action == 'VISIT_TRAVELING')).details == evidence


@pytest.mark.parametrize('kind', ['unrelated_skill', 'other_technician', 'cancelled', 'completed'])
def test_unaffected_and_historical_bookings(db, booked, login, kind):
    visit, _, tech = booked
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    manager = login('manager@workbalance.test')
    if kind == 'unrelated_skill':
        extra = m.Skill(name='Unrelated qualification', model_id=db.get(m.Skill, skill.skill_id).model_id)
        db.add(extra); db.commit()
        body = {**assignment(skill), 'skill_id': extra.id, 'verified': False}
    elif kind == 'other_technician':
        account = db.scalar(select(m.User).where(m.User.email == 'customer@aegean.test'))
        account.role, account.customer_id = 'TECHNICIAN', None
        other = m.TechnicianProfile(user_id=account.id)
        db.add(other); db.commit()
        tech = other
        body = assignment(skill, verified=False)
    else:
        if kind == 'cancelled':
            assert conditional(manager, 'post', f'/api/visits/{visit.id}/cancel', json={'note': 'Customer requested cancellation.'}).status_code == 200
        else:
            assert submit(login('technician@workbalance.test'), visit).status_code == 200
            manager = login('manager@workbalance.test')
            assert conditional(manager, 'post', f'/api/visits/{visit.id}/verify', json={'decision': 'VERIFY', 'note': 'Independent service evidence reviewed.'}).status_code == 200
        body = assignment(skill, verified=False)
    history = [(e.id, deepcopy(e.details)) for e in db.scalars(select(m.ServiceEvent).order_by(m.ServiceEvent.id))]
    manager = login('manager@workbalance.test')
    result = conditional(manager, 'put', f'/api/technicians/{tech.id}/skills', json=body)
    assert result.status_code == 200 and result.json()['affected_bookings'] == []
    assert manager.get('/api/scheduling/qualification-attention').json() == []
    assert [(e.id, e.details) for e in db.scalars(select(m.ServiceEvent).order_by(m.ServiceEvent.id))] == history


@pytest.mark.parametrize('email,expected', [('manager@workbalance.test', 200), ('admin@workbalance.test', 200),
    ('customer@marmara.test', 403), ('technician@workbalance.test', 403)])
def test_qualification_change_and_attention_rbac(db, booked, login, email, expected):
    _, _, tech = booked
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    client = login(email)
    assert client.get('/api/scheduling/qualification-attention').status_code == expected
    assert conditional(client, 'put', f'/api/technicians/{tech.id}/skills', json=assignment(skill, verified=False)).status_code == expected
    db.refresh(skill)
    assert (skill.verified_by is None) == (expected == 200)


def test_failed_audit_rolls_back_qualification_and_attention(db, booked, login, monkeypatch):
    _, _, tech = booked
    skill = db.scalar(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == tech.id))
    def fail(*args, **kwargs):
        raise RuntimeError('Simulated event write failure')
    monkeypatch.setattr(visits, 'record_event', fail)
    with pytest.raises(RuntimeError, match='Simulated event write failure'):
        conditional(login('manager@workbalance.test'), 'put', f'/api/technicians/{tech.id}/skills', json=assignment(skill, verified=False))
    db.refresh(skill)
    assert skill.verified_by is not None
    assert login('manager@workbalance.test').get('/api/scheduling/qualification-attention').json() == []
    assert db.scalar(select(m.AuditEvent.id).where(m.AuditEvent.action == 'TECHNICIAN_SKILL_UPDATED')) is None


@pytest.mark.parametrize('operation', ['booking', 'departure'])
@pytest.mark.parametrize('revoke_first', [True, False])
def test_concurrent_revocation_serializes_with_booking_and_departure(db, scenario, monkeypatch, operation, revoke_first):
    manager, order, tech, skill = scenario
    run = run_dispatch(db, manager, [order.id], automatic=(operation == 'departure'))
    candidate = db.scalar(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == run.id, m.DispatchCandidate.selected == True))
    visit_id = db.scalar(select(m.ServiceVisit.id))
    technician_user_id = tech.user_id
    body = SkillAssignment(**assignment(skill, verified=False))
    first_acquired, second_attempted, release_first, second_done = (Event() for _ in range(4))

    def controlled_lock(session):
        if not session.info.get('first'):
            second_attempted.set()
        scheduling_lock(session)
        if session.info.get('first'):
            first_acquired.set()
            assert release_first.wait(10), 'Timed out releasing first transaction'

    monkeypatch.setattr(scheduling, 'scheduling_lock', controlled_lock)
    monkeypatch.setattr(visits, 'scheduling_lock', controlled_lock)
    monkeypatch.setattr('app.dispatch.booking.scheduling_lock', controlled_lock)

    def execute(revoke, first):
        with TestingSession() as session:
            session.info['first'] = first
            # Exercise a stale ORM identity loaded before waiting for the lock.
            cached_skill = session.get(m.TechnicianSkill, (tech.id, skill.skill_id))
            try:
                if revoke:
                    return scheduling.set_skill(tech.id, body, session.get(m.User, manager.id), session, if_match=f'"{cached_skill.version}"')
                if operation == 'booking':
                    bookings = BookingValidator(session).book(session.get(m.DispatchRun, run.id),
                        [session.get(m.DispatchCandidate, candidate.id)], session.get(m.User, manager.id))
                    session.commit()
                    return [b.id for b in bookings]
                return visits.transition(session, session.get(m.User, technician_user_id), visit_id, VisitUpdate(status='TRAVELING')).status
            except HTTPException as exc:
                session.rollback()
                return exc.status_code
            finally:
                if not first:
                    second_done.set()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(execute, revoke_first, True)
        try:
            assert first_acquired.wait(10)
            second = pool.submit(execute, not revoke_first, False)
            assert second_attempted.wait(10)
            assert not second_done.wait(0.1), 'Second operation bypassed the scheduling lock'
        finally:
            release_first.set()
        first_result, second_result = first.result(timeout=15), second.result(timeout=15)
    change = first_result if revoke_first else second_result
    result = second_result if revoke_first else first_result
    db.expire_all()
    assert db.get(m.TechnicianSkill, (tech.id, skill.skill_id)).verified_by is None
    if operation == 'booking':
        assert bool(result) is not revoke_first
        assert bool(change['affected_bookings']) is not revoke_first
    elif revoke_first:
        assert result == 409 and db.get(m.ServiceVisit, visit_id).status == 'SCHEDULED'
    else:
        assert result == 'TRAVELING' and change['affected_bookings'][0]['reasons'] == ['UNVERIFIED_SKILL']
        evidence = db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.action == 'VISIT_TRAVELING')).details['qualification_evidence']
        assert evidence['skills'][0]['verified_by'] == manager.id
