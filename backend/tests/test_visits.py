from conditional import conditional
from datetime import timedelta
import pytest
from sqlalchemy import select, func, text
from sqlalchemy.exc import DBAPIError
from app import models as m
from app.dispatch.engine import run_dispatch
from app.seed_phase2 import seed_phase2
from test_dispatch import scenario
from conftest import PASSWORD

@pytest.fixture
def booked(db, scenario):
    manager, order, tech, _ = scenario
    run_dispatch(db, manager, [order.id])
    return db.scalar(select(m.ServiceVisit)), order, tech


def submit(client, visit, outcome='RESOLVED', reason=None, evidence=None):
    for status in ['TRAVELING','ON_SITE']:
        response = conditional(client, 'post', f'/api/visits/{visit.id}/transition', json={'status':status})
        assert response.status_code == 200, response.text
    detail = client.get(f'/api/visits/{visit.id}').json()
    return conditional(client, 'post', f'/api/visits/{visit.id}/transition', json={'status':'SUBMITTED', 'notes':'Inspected the spindle assembly and recorded diagnostic checks.',
        'checklist_results':{key: True for key in detail['work_order']['checklist']}, 'outcome':outcome,
        'unresolved_reason':reason, 'evidence':evidence})


def test_technician_ownership_and_manager_only_verification(db, booked, login):
    visit, order, tech = booked
    customer = login()
    assert customer.get('/api/visits').status_code == 403
    other = db.scalar(select(m.User).where(m.User.email == 'customer@aegean.test'))
    # Create a second real technician account/profile for object-level checks.
    other.role, other.customer_id = 'TECHNICIAN', None
    db.add(m.TechnicianProfile(user_id=other.id)); db.commit()
    client = login('customer@aegean.test')
    assert client.get('/api/visits').json() == []
    assert client.get(f'/api/visits/{visit.id}').status_code == 404
    assert conditional(client, 'post', f'/api/visits/{visit.id}/transition', json={'status':'TRAVELING'}).status_code == 404
    client = login('technician@workbalance.test')
    assert len(client.get('/api/visits').json()) == 1
    assert conditional(client, 'post', f'/api/visits/{visit.id}/verify', json={'decision':'VERIFY','note':'Technician attempts self-verification.'}).status_code == 403
    assert conditional(client, 'patch', f'/api/work-orders/{order.id}', json={'status':'CLOSED','note':'Attempt early closure.'}).status_code in (403,422)


def test_invalid_transitions_and_premature_closure(booked, login):
    visit, order, _ = booked
    client = login('technician@workbalance.test')
    assert conditional(client, 'post', f'/api/visits/{visit.id}/transition', json={'status':'SUBMITTED'}).status_code == 409
    manager = login('manager@workbalance.test')
    assert conditional(manager, 'post', f'/api/visits/{visit.id}/verify', json={'decision':'VERIFY','note':'Attempt verification before submission.'}).status_code == 409
    assert conditional(manager, 'patch', f'/api/work-orders/{order.id}', json={'status':'CLOSED','note':'Attempt premature closure.'}).status_code == 422
    assert conditional(manager, 'patch', f'/api/work-orders/{order.id}', json={'status':'OPEN','note':'Attempt bypass lifecycle.'}).status_code == 409


def test_resolved_visit_closes_only_after_manager_verification(db, booked, login):
    visit, order, _ = booked
    client = login('technician@workbalance.test')
    assert submit(client, visit).status_code == 200
    db.refresh(order); assert order.status == 'AWAITING_REVIEW'
    manager = login('manager@workbalance.test')
    response = conditional(manager, 'post', f'/api/visits/{visit.id}/verify', json={'decision':'VERIFY','note':'Reviewed service evidence and passed closure checks.'})
    assert response.status_code == 200, response.text
    assert response.json()['work_order']['status'] == 'CLOSED'
    assert response.json()['status'] == 'VERIFIED'
    assert response.json()['booking']['status'] == 'COMPLETED'
    assert len(response.json()['events']) == 5

@pytest.mark.parametrize('reason,evidence', [(None,None), ('OTHER','Long diagnostic evidence supplied.'), ('PARTS_REQUIRED','short')])
def test_unresolved_requires_reason_and_evidence(booked, login, reason, evidence):
    visit, _, _ = booked
    assert submit(login('technician@workbalance.test'), visit, 'UNRESOLVED', reason, evidence).status_code == 422


def test_returned_visit_requires_corrected_resubmission(db, booked, login):
    visit, _, _ = booked
    assert submit(login('technician@workbalance.test'), visit).status_code == 200
    manager = login('manager@workbalance.test')
    response = conditional(manager, 'post', f'/api/visits/{visit.id}/verify', json={'decision':'RETURN','note':'Please clarify spindle measurement evidence.'})
    assert response.json()['status'] == 'RETURNED'
    client = login('technician@workbalance.test')
    response = conditional(client, 'post', f'/api/visits/{visit.id}/transition', json={'status':'SUBMITTED','notes':'Corrected spindle measurement with additional diagnostic observations.', 'outcome':'RESOLVED', 'checklist_results':{'Safety isolation confirmed':True,'Service checks completed':True}})
    assert response.status_code == 200
    assert conditional(login('manager@workbalance.test'), 'post', f'/api/visits/{visit.id}/verify', json={'decision':'VERIFY','note':'Corrected evidence reviewed and accepted.'}).status_code == 200


def test_follow_up_reuses_original_order_and_keeps_history(db, booked, login):
    visit, order, _ = booked
    assert submit(login('technician@workbalance.test'), visit, 'UNRESOLVED', 'PARTS_REQUIRED', 'Replacement spindle bearing is required; vibration persists.').status_code == 200
    client = login('manager@workbalance.test')
    result = conditional(client, 'post', f'/api/visits/{visit.id}/verify', json={'decision':'VERIFY','note':'Evidence accepted. Replacement part and a follow-up visit are required.'})
    assert result.json()['work_order']['status'] == 'FOLLOW_UP_REQUIRED'
    db.refresh(order)
    requirements = [dict(skill_id=r.skill_id,min_level=r.min_level,requires_certificate=r.requires_certificate) for r in db.scalars(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == order.id))]
    # The original window has another free slot; completed bookings still block overlap.
    result = conditional(client, 'put', f'/api/work-orders/{order.id}/planning', json={'appointment_start':order.appointment_start.isoformat(),'appointment_end':(order.appointment_end+timedelta(hours=1)).isoformat(), 'duration_minutes':60,'requirements':requirements,'checklist':order.checklist})
    assert result.status_code == 200, result.text
    assert len(result.json()['bookings']) == 1
    assert db.scalar(select(func.count()).select_from(m.WorkOrder)) == 1
    assert db.scalar(select(func.count()).select_from(m.Booking).where(m.Booking.work_order_id == order.id)) == 2
    assert db.scalar(select(func.count()).select_from(m.ServiceVisit)) == 2
    db.refresh(visit)
    assert visit.status == 'VERIFIED'


def test_cancellation_is_audited_and_releases_booking(booked, login):
    visit, _, _ = booked
    response = conditional(login('manager@workbalance.test'), 'post', f'/api/visits/{visit.id}/cancel', json={'note':'Customer requested a new appointment window.'})
    assert response.status_code == 200
    assert response.json()['booking']['status'] == 'CANCELLED'
    assert response.json()['work_order']['status'] == 'FOLLOW_UP_REQUIRED'


def test_history_is_append_only_in_postgresql(db, booked):
    event = db.scalar(select(m.ServiceEvent))
    with pytest.raises(DBAPIError):
        db.execute(text('UPDATE service_events SET action = :action WHERE id = :id'), {'action':'TAMPERED','id':event.id}); db.commit()
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text('DELETE FROM audit_events')); db.commit()
    db.rollback()


def test_phase2_seed_is_repeatable_and_exclusions_are_real(db):
    seed_phase2(db, PASSWORD)
    counts = {cls:db.scalar(select(func.count()).select_from(cls)) for cls in [m.Booking,m.ServiceVisit,m.DispatchRun,m.TechnicianSkill]}
    seed_phase2(db, PASSWORD)
    assert counts == {cls:db.scalar(select(func.count()).select_from(cls)) for cls in counts}
    run = db.scalar(select(m.DispatchRun).order_by(m.DispatchRun.id.desc()))
    records = list(db.scalars(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == run.id)))
    assert any(c.booking_reason == 'BOOKED' for c in records)
    assert any('INSUFFICIENT_COMPETENCY' in c.exclusion_reasons for c in records)
    assert any('BOOKING_CONFLICT' in c.exclusion_reasons for c in records)


def test_manager_cancels_order_and_confirmed_visit_atomically(db, booked, login):
    visit, order, _ = booked
    response = conditional(login('manager@workbalance.test'), 'post', f'/api/work-orders/{order.id}/cancel', json={'note':'Customer withdrew authorization for the scheduled service.'})
    assert response.status_code == 200, response.text
    assert response.json()['status'] == 'CANCELLED'
    db.refresh(visit); assert visit.status == 'CANCELLED'
    assert db.get(m.Booking, visit.booking_id, populate_existing=True).status == 'CANCELLED'
    assert login('technician@workbalance.test').post(f'/api/visits/{visit.id}/transition', json={'status':'TRAVELING'}).status_code == 409
