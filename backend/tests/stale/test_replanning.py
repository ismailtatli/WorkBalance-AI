from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta
from threading import Barrier
from uuid import uuid4
import pytest
from sqlalchemy import select, func
from app import models as m
from app.dispatch import replanning
from app.dispatch.policy import working_interval, zone
from app.presenters import plain

NOTE = 'Planlama gereği uygun alternatif seçildi.'


@pytest.fixture
def alternative(db, case):
    original = case['tech']
    user = m.User(email=uuid4().hex + '@example.test', name='Alternatif teknisyen', role='TECHNICIAN', password_hash=case['actors']['TECHNICIAN'].password_hash)
    db.add(user); db.flush()
    tech = m.TechnicianProfile(user_id=user.id, base_location='ALT', service_region=original.service_region,
        timezone=original.timezone, work_hours=original.work_hours)
    db.add(tech); db.flush()
    claim = m.TechnicianSkill(technician_id=tech.id, skill_id=case['skill'].id, level=4,
        verified_by=case['actors']['SERVICE_MANAGER'].id, verified_at=m.now(), certification='SYNTHETIC', valid_until=m.now()+timedelta(days=30))
    shift = working_interval(tech, case['booking'].starts_at.astimezone(zone(tech.timezone)).date())
    availability = m.Availability(technician_id=tech.id, starts_at=shift[0], ends_at=shift[1])
    db.add_all([claim, availability])
    matrix = db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()))
    minutes = deepcopy(matrix.minutes); minutes['ALT'] = {'ALT': 0, 'SITE': 20}; minutes['SITE']['ALT'] = 25
    matrix.minutes = minutes; db.commit()
    return dict(tech=tech, user=user, claim=claim, availability=availability, matrix=matrix)


def ok(result, status=200):
    assert result.status_code == status, result.text[:2000]
    return result.json()


def header(case):
    return {'If-Match': f'"{case["visit"].version}"'}


def proposal(case, clients, **window):
    return ok(clients['SERVICE_MANAGER'].post(f'/api/visits/{case["visit"].id}/replanning-options',
        headers=header(case), json={'work_order_version': case['order'].version, **window}))


def choice(plan, tech_id, start=None):
    return next(c for c in plan['options'] if c['technician_id'] == tech_id and (start is None or datetime.fromisoformat(c['starts_at'].replace('Z', '+00:00')) == start))


def replace(case, client, plan, candidate, **changes):
    return client.post(f'/api/visits/{case["visit"].id}/replace', headers={'If-Match': f'"{plan["visit_version"]}"'},
        json={'candidate_id': candidate['id'], 'work_order_version': plan['work_order_version'], 'note': NOTE, **changes})


def state(db, case):
    for key in ('booking', 'visit', 'order'):
        db.refresh(case[key])
    return {key: deepcopy(plain(case[key])) for key in ('booking', 'visit', 'order')}


def booking_count(db, case):
    return db.scalar(select(func.count()).select_from(m.Booking).where(m.Booking.work_order_id == case['order'].id))


def test_reassignment_preserves_history_and_exact_retries(db, case, alternative, clients):
    before = state(db, case)
    plan = proposal(case, clients)
    assert state(db, case) == before and booking_count(db, case) == 1
    option = choice(plan, alternative['tech'].id, case['booking'].starts_at)
    changed = ok(replace(case, clients['SERVICE_MANAGER'], plan, option))
    after = state(db, case)
    assert after['booking']['status'] == after['visit']['status'] == 'CANCELLED'
    assert changed['status'] == 'SCHEDULED' and changed['booking']['status'] == 'CONFIRMED'
    assert changed['booking']['technician_id'] == alternative['tech'].id and changed['id'] != case['visit'].id
    assert after['booking']['starts_at'] == before['booking']['starts_at'] and after['booking']['ends_at'] == before['booking']['ends_at']
    assert after['order']['status'] == 'SCHEDULED' and after['order']['version'] == before['order']['version']+1
    assert booking_count(db, case) == 2
    frozen = state(db, case)
    assert ok(replace(case, clients['SERVICE_MANAGER'], plan, option)) == changed
    assert state(db, case) == frozen and booking_count(db, case) == 2
    assert replace(case, clients['SERVICE_MANAGER'], plan, option, note='Başka bir gerekçe geçersiz tekrar.').status_code == 409
    assert clients['TECHNICIAN'].get(f'/api/visits/{changed["id"]}').status_code == 404
    assert clients['TECHNICIAN'].get(f'/api/visits/{case["visit"].id}').status_code == 200
    event = db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == case['visit'].id, m.ServiceEvent.action == 'BOOKING_REPLACED'))
    assert event.details['new_visit_id'] == changed['id'] and event.details['before']['booking']['id'] == case['booking'].id


def test_same_technician_alternative_slot_and_window_are_atomic(db, case, alternative, clients):
    start = case['booking'].starts_at + timedelta(hours=1)
    end = start + timedelta(hours=3)
    plan = proposal(case, clients, appointment_start=start.isoformat(), appointment_end=end.isoformat())
    assert case['order'].appointment_start == case['booking'].starts_at
    changed = ok(replace(case, clients['ADMINISTRATOR'], plan, choice(plan, case['tech'].id, start)))
    assert changed['booking']['technician_id'] == case['tech'].id
    assert changed['booking']['starts_at'].startswith(start.isoformat()[:19])
    db.refresh(case['order'])
    assert case['order'].appointment_start == start and case['order'].appointment_end == end
    assert case['order'].duration_minutes == 60 and case['requirement'].min_level == 3


@pytest.mark.parametrize('fault', ['level', 'unverified', 'expired', 'inactive', 'region', 'hours', 'availability', 'leave', 'travel', 'overlap'])
def test_constraints_cannot_be_bypassed(db, case, alternative, clients, fault):
    tech, claim = alternative['tech'], alternative['claim']
    if fault == 'level': claim.level = 1
    if fault == 'unverified': claim.verified_by = None
    if fault == 'expired': claim.valid_until = m.now()-timedelta(days=1)
    if fault == 'inactive': alternative['user'].active = False
    if fault == 'region': tech.service_region = 'OTHER'
    if fault == 'hours': tech.work_hours = {str(i): ['14:00', '17:00'] for i in range(7)}
    if fault == 'availability': alternative['availability'].ends_at = case['booking'].starts_at
    if fault == 'leave': db.add(m.TechnicianLeave(technician_id=tech.id, starts_at=case['booking'].starts_at-timedelta(hours=1), ends_at=case['order'].appointment_end+timedelta(hours=1), reason='Synthetic leave'))
    if fault == 'travel':
        minutes = deepcopy(alternative['matrix'].minutes); minutes['ALT'] = {'ALT': 0}; alternative['matrix'].minutes = minutes
    if fault == 'overlap':
        order = m.WorkOrder(reference='BLOCK-'+uuid4().hex, request_id=case['order'].request_id)
        # A work order has a unique request: use a separate synthetic request.
        req = m.ServiceRequest(reference='BLOCK-'+uuid4().hex, customer_id=case['machine'].customer_id, machine_id=case['machine'].id,
            model_id=case['machine'].model_id, template_id=db.get(m.ServiceRequest, case['order'].request_id).template_id,
            template_snapshot={}, answers={}, summary='Synthetic overlap', description='Synthetic blocking booking',
            customer_urgency='HIGH', manager_priority='HIGH', status='ACCEPTED', created_by=case['actors']['CUSTOMER'].id)
        db.add(req); db.flush(); order.request_id = req.id; db.add(order); db.flush()
        db.add(m.Booking(work_order_id=order.id, technician_id=tech.id, starts_at=case['order'].appointment_start, ends_at=case['order'].appointment_end, location_code='SITE', status='CONFIRMED'))
    db.commit()
    before = state(db, case)
    plan = proposal(case, clients)
    assert not any(option['technician_id'] == tech.id for option in plan['options'])
    excluded = db.scalar(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == plan['run_id'], m.DispatchCandidate.technician_id == tech.id))
    assert excluded and not excluded.eligible
    assert replace(case, clients['SERVICE_MANAGER'], plan, {'id': excluded.id}).status_code == 409
    assert state(db, case) == before and booking_count(db, case) == 1


@pytest.mark.parametrize('status', ['TRAVELING', 'ON_SITE', 'SUBMITTED', 'RETURNED', 'VERIFIED', 'CANCELLED'])
def test_started_and_historical_visits_cannot_change(db, case, alternative, clients, status):
    plan = proposal(case, clients); selected = plan['options'][0]
    case['visit'].status = status; db.commit()
    before = state(db, case)
    assert clients['SERVICE_MANAGER'].post(f'/api/visits/{case["visit"].id}/replanning-options', headers=header(case), json={'work_order_version': case['order'].version}).status_code == 409
    plan['visit_version'] = case['visit'].version
    assert replace(case, clients['SERVICE_MANAGER'], plan, selected).status_code == 409
    assert state(db, case) == before and booking_count(db, case) == 1


@pytest.mark.parametrize('role', ['CUSTOMER', 'TECHNICIAN'])
def test_rbac(db, case, alternative, clients, role):
    before = state(db, case)
    for path, body in [('replanning-options', {'work_order_version': case['order'].version}), ('replace', {'candidate_id': 1, 'work_order_version': case['order'].version, 'note': NOTE})]:
        assert clients[role].post(f'/api/visits/{case["visit"].id}/{path}', headers=header(case), json=body).status_code == 403
    assert state(db, case) == before


def test_stale_versions_snapshot_and_generic_override_are_rejected(db, case, alternative, clients):
    plan = proposal(case, clients); option = choice(plan, alternative['tech'].id)
    before = state(db, case)
    assert replace(case, clients['SERVICE_MANAGER'], plan, option, work_order_version=999).status_code == 409
    assert clients['SERVICE_MANAGER'].post(f'/api/visits/{case["visit"].id}/replace', json={'candidate_id': option['id'], 'work_order_version': plan['work_order_version'], 'note': NOTE}).status_code == 409
    assert clients['SERVICE_MANAGER'].post(f'/api/dispatch/candidates/{option["id"]}/override', json={'note': NOTE}).status_code == 409
    alternative['claim'].level = 1; db.commit()
    assert replace(case, clients['SERVICE_MANAGER'], plan, option).status_code == 409
    assert state(db, case) == before and booking_count(db, case) == 1


def test_expired_proposal_preserves_original(db, case, alternative, clients, monkeypatch):
    plan = proposal(case, clients); before = state(db, case)
    now = m.now(); monkeypatch.setattr(m, 'now', lambda: now+timedelta(minutes=6))
    assert replace(case, clients['SERVICE_MANAGER'], plan, plan['options'][0]).status_code == 409
    assert state(db, case) == before


def test_audit_failure_rolls_back_complete_replacement(db, case, alternative, clients, monkeypatch):
    plan = proposal(case, clients); option = choice(plan, alternative['tech'].id); before = state(db, case)
    original = replanning.audit
    def fail(db, user, entity, action, details):
        if action == 'BOOKING_REPLANNED': raise RuntimeError('Synthetic audit failure')
        original(db, user, entity, action, details)
    monkeypatch.setattr(replanning, 'audit', fail)
    with pytest.raises(RuntimeError, match='Synthetic audit failure'):
        replace(case, clients['SERVICE_MANAGER'], plan, option)
    assert state(db, case) == before and booking_count(db, case) == 1
    assert not db.scalar(select(m.ServiceEvent.id).where(m.ServiceEvent.visit_id == case['visit'].id))


@pytest.mark.parametrize('same', [True, False])
def test_concurrent_replacements_are_idempotent_or_conflict(db, case, alternative, clients, same):
    plan = proposal(case, clients); choices = [c for c in plan['options'] if c['technician_id'] == alternative['tech'].id]
    barrier = Barrier(2)
    def act(index):
        barrier.wait(timeout=10)
        return replace(case, clients['SERVICE_MANAGER'] if index == 0 else clients['ADMINISTRATOR'], plan, choices[0 if same else index])
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(act, [0, 1]))
    assert sorted(r.status_code for r in results) == ([200, 200] if same else [200, 409])
    assert booking_count(db, case) == 2
    assert db.scalar(select(func.count()).select_from(m.Booking).where(m.Booking.work_order_id == case['order'].id, m.Booking.status == 'CONFIRMED')) == 1


def test_departure_and_replacement_share_lock(db, case, alternative, clients):
    plan = proposal(case, clients); option = choice(plan, alternative['tech'].id); barrier = Barrier(2)
    def act(index):
        barrier.wait(timeout=10)
        if index == 0: return replace(case, clients['SERVICE_MANAGER'], plan, option)
        return clients['TECHNICIAN'].post(f'/api/visits/{case["visit"].id}/transition', headers=header(case), json={'status': 'TRAVELING'})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(act, [0, 1]))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert db.scalar(select(func.count()).select_from(m.Booking).where(m.Booking.work_order_id == case['order'].id, m.Booking.status == 'CONFIRMED')) == 1


def test_releasing_original_stop_cannot_break_neighbor_travel(db, case, alternative, clients):
    original = db.get(m.ServiceRequest, case['order'].request_id)
    for code, offset in [('LEFT', -1.5), ('RIGHT', 1.5)]:
        site = m.Site(customer_id=original.customer_id, name=code+uuid4().hex, address='Synthetic', location_code=code, service_region='TEST')
        db.add(site); db.flush()
        machine = m.InstalledMachine(customer_id=original.customer_id, site_id=site.id, model_id=original.model_id, asset_tag=uuid4().hex, serial_number=uuid4().hex)
        db.add(machine); db.flush()
        req = m.ServiceRequest(reference=uuid4().hex, customer_id=original.customer_id, machine_id=machine.id, model_id=original.model_id,
            template_id=original.template_id, template_snapshot={}, answers={}, summary='Synthetic neighbor', description='Synthetic neighbor duty',
            customer_urgency='HIGH', manager_priority='HIGH', status='ACCEPTED', created_by=original.created_by)
        db.add(req); db.flush()
        order = m.WorkOrder(request_id=req.id, reference=uuid4().hex, status='SCHEDULED'); db.add(order); db.flush()
        start = case['booking'].starts_at+timedelta(hours=offset)
        db.add(m.Booking(work_order_id=order.id, technician_id=case['tech'].id, starts_at=start, ends_at=start+timedelta(hours=1), location_code=code, status='CONFIRMED'))
    minutes = deepcopy(alternative['matrix'].minutes)
    minutes['BASE']['LEFT'] = 10; minutes['LEFT'] = {'SITE': 20, 'RIGHT': 180}
    minutes['SITE']['RIGHT'] = 20; minutes['RIGHT'] = {'BASE': 10}
    alternative['matrix'].minutes = minutes; db.commit()
    plan = proposal(case, clients); before = state(db, case)
    result = replace(case, clients['SERVICE_MANAGER'], plan, choice(plan, alternative['tech'].id))
    assert result.status_code == 409 and 'komşu' in result.text
    assert state(db, case) == before and booking_count(db, case) == 1


@pytest.mark.parametrize('issue', ['qualification', 'hours', 'inactive'])
def test_infeasible_original_can_be_safely_reassigned(db, case, alternative, clients, issue):
    if issue == 'qualification': case['claim'].verified_by = None
    if issue == 'hours': case['tech'].work_hours = {}
    if issue == 'inactive': case['actors']['TECHNICIAN'].active = False
    db.commit()
    plan = proposal(case, clients)
    changed = ok(replace(case, clients['SERVICE_MANAGER'], plan, choice(plan, alternative['tech'].id)))
    assert changed['booking']['technician_id'] == alternative['tech'].id
    assert booking_count(db, case) == 2


def test_replanning_requires_enough_remaining_inbound_travel_time(db, case, alternative, clients, monkeypatch):
    monkeypatch.setattr(m, 'now', lambda: case['booking'].starts_at-timedelta(minutes=10))
    plan = proposal(case, clients)
    alternative_slots = [c for c in plan['options'] if c['technician_id'] == alternative['tech'].id]
    assert alternative_slots
    assert all(datetime.fromisoformat(c['starts_at'].replace('Z', '+00:00')) >= m.now()+timedelta(minutes=20) for c in alternative_slots)


def test_no_alternative_keeps_original_and_invalid_inputs_are_turkish(db, case, alternative, clients):
    alternative['claim'].level = 1; db.commit()
    start, end = case['booking'].starts_at, case['booking'].ends_at
    before = state(db, case)
    plan = proposal(case, clients, appointment_start=start.isoformat(), appointment_end=end.isoformat())
    assert plan['options'] == [] and state(db, case) == before
    for values in ({'work_order_version': True}, {'work_order_version': 1, 'appointment_start': start.isoformat()},
                   {'work_order_version': 1, 'appointment_start': start.replace(tzinfo=None).isoformat(), 'appointment_end': end.isoformat()}):
        result = clients['SERVICE_MANAGER'].post(f'/api/visits/{case["visit"].id}/replanning-options', headers=header(case), json=values)
        assert result.status_code == 422 and isinstance(result.json()['detail'], str)
    assert state(db, case) == before


def test_regular_dispatch_and_override_keep_existing_contract(db, case, alternative, clients):
    client = clients['SERVICE_MANAGER']
    ok(client.post(f'/api/visits/{case["visit"].id}/cancel', headers=header(case), json={'note': NOTE}))
    run = ok(client.post('/api/dispatch/runs', json={'work_order_ids': [case['order'].id], 'automatic_booking': True, 'timeout_seconds': 0}), 201)
    assert 'replacement' not in run['input_snapshot'] and len(run['bookings']) == 1
    booking = run['bookings'][0]
    assert run['fallback_used']
    repeated = ok(client.post(f'/api/dispatch/candidates/{booking["candidate_id"]}/override', json={'note': NOTE}))
    assert repeated['id'] == booking['id'] and booking_count(db, case) == 2


def test_fallback_replacement_and_late_exact_retry_do_not_reactivate_history(db, case, alternative, clients, monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    monkeypatch.setattr(replanning, 'solve_cp_sat', lambda *args, **kwargs: ([], 'UNKNOWN', ['UNKNOWN']))
    plan = proposal(case, clients)
    assert plan['fallback_used'] and plan['solver_status'] == 'UNKNOWN'
    option = next(c for c in plan['options'] if c['selected'])
    changed = ok(replace(case, clients['SERVICE_MANAGER'], plan, option))
    account = db.get(m.User, db.get(m.TechnicianProfile, changed['booking']['technician_id']).user_id)
    with TestClient(app) as technician:
        ok(technician.post('/api/auth/login', json={'email': account.email, 'password': 'Synthetic-Testing-2026!'}))
        technician.headers['X-CSRF-Token'] = technician.cookies['wb_csrf']
        started = ok(technician.post(f'/api/visits/{changed["id"]}/transition', headers={'If-Match': f'"{changed["version"]}"'}, json={'status': 'TRAVELING'}))
    replay = ok(replace(case, clients['SERVICE_MANAGER'], plan, option))
    assert replay['id'] == changed['id'] and replay['status'] == 'TRAVELING'
    result = clients['SERVICE_MANAGER'].post(f'/api/visits/{started["id"]}/replanning-options',
        headers={'If-Match': f'"{started["version"]}"'}, json={'work_order_version': started['work_order']['version']})
    assert result.status_code == 409 and booking_count(db, case) == 2
