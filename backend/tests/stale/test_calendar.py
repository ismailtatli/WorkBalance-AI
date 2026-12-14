from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
import os
import pytest
from alembic import command
from alembic.config import Config
from pydantic import ValidationError
from sqlalchemy import MetaData, Table, select, text
from app import models as m
from app.db import engine, SessionLocal
from app.dispatch.policy import working_interval, working_interval_for, business_dates, utc, zone, holiday_work_reasons, candidate_dates, within_horizon
from app.dispatch.schemas import TechnicianInput, Interval
from app.dispatch.eligibility import slot_reasons, booking_feasibility, enumerate_candidates
from app.dispatch.optimizer import compatible
from app.dispatch.policy import TravelTimeAdapter
from app.dispatch import replanning


@pytest.fixture(scope='session', autouse=True)
def migrate():
    assert engine.url.database in ('workbalance_calendar_test', 'workbalance_test')
    with engine.connect() as c:
        assert c.scalar(text('SELECT current_database()')) == engine.url.database
        if os.getenv('TEST_POSTGRES_SYSTEM_IDENTIFIER'):
            assert str(c.scalar(text('SELECT system_identifier FROM pg_control_system()'))) == os.environ['TEST_POSTGRES_SYSTEM_IDENTIFIER']
        empty = not c.scalar(text("SELECT to_regclass('public.alembic_version')"))
    config = Config(str(Path(__file__).parents[2] / 'alembic.ini'))
    config.set_main_option('script_location', str(Path(__file__).parents[2] / 'alembic'))
    if empty:
        command.upgrade(config, 'c4a28f9d6e12')
    with SessionLocal() as db:
        legacy = db.scalar(select(m.User).where(m.User.email == 'calendar-migration@example.test'))
        if not legacy:
            customer = m.Customer(name='Calendar migration sentinel', synthetic=True)
            model = m.MachineModel(name='Calendar migration model', manufacturer='Synthetic')
            db.add_all([customer, model]); db.flush()
            legacy = m.User(name='Legacy calendar identity', email='calendar-migration@example.test', password_hash='unchanged', role='TECHNICIAN', active=False)
            creator = m.User(name='Legacy customer', email='calendar-customer@example.test', password_hash='unchanged', role='CUSTOMER', customer_id=customer.id, active=False)
            db.add_all([legacy, creator]); db.flush()
            old_profiles = Table('technician_profiles', MetaData(), autoload_with=db.connection())
            tech_id = db.scalar(old_profiles.insert().values(user_id=legacy.id, base_location='LEGACY', service_region='LEGACY', timezone='Europe/Istanbul', work_hours={'0': ['08:00', '17:00']}, active=True).returning(old_profiles.c.id))
            site = m.Site(customer_id=customer.id, name='Legacy calendar site', address='Synthetic', location_code='LEGACY', service_region='LEGACY')
            template = m.ServiceTemplate(model_id=model.id, name='Legacy calendar form', version=1, fields=[])
            db.add_all([site, template]); db.flush()
            machine = m.InstalledMachine(customer_id=customer.id, site_id=site.id, model_id=model.id, asset_tag='CAL-MIGRATION', serial_number='CAL-MIGRATION')
            db.add(machine); db.flush()
            request = m.ServiceRequest(reference='SR-CAL-MIGRATION', customer_id=customer.id, machine_id=machine.id, model_id=model.id, template_id=template.id,
                template_snapshot={'name': template.name, 'version': 1, 'fields': []}, answers={}, summary='Legacy calendar request', description='Legacy synthetic request',
                customer_urgency='HIGH', manager_priority='HIGH', status='ACCEPTED', created_by=creator.id)
            db.add(request); db.flush()
            order = m.WorkOrder(reference='WO-CAL-MIGRATION', request_id=request.id, status='SCHEDULED'); db.add(order); db.flush()
            start = m.now()+timedelta(days=1)
            booking = m.Booking(work_order_id=order.id, technician_id=tech_id, starts_at=start, ends_at=start+timedelta(hours=1), location_code='LEGACY', status='CONFIRMED')
            db.add(booking); db.flush()
            visit = m.ServiceVisit(booking_id=booking.id, status='SCHEDULED'); db.add(visit); db.flush()
            db.add(m.ServiceEvent(visit_id=visit.id, actor_id=legacy.id, action='VISIT_SCHEDULED', details={'legacy': 'unchanged'})); db.commit()
        tech_table = Table('technician_profiles', MetaData(), autoload_with=db.connection())
        tech = dict(db.execute(select(tech_table).where(tech_table.c.user_id == legacy.id)).mappings().one())
        booking = db.scalar(select(m.Booking).where(m.Booking.technician_id == tech['id']))
        visit = db.scalar(select(m.ServiceVisit).where(m.ServiceVisit.booking_id == booking.id))
        event = db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == visit.id).order_by(m.ServiceEvent.id))
        baseline = dict(tech=tech, booking={c.name: getattr(booking, c.name) for c in booking.__table__.columns},
            event={c.name: getattr(event, c.name) for c in event.__table__.columns})
    command.upgrade(config, 'head')
    yield baseline
    engine.dispose()


@pytest.fixture
def calendar(db):
    row = db.get(m.SchedulingCalendar, 1)
    if not row:
        row = m.SchedulingCalendar(id=1, holidays=[]); db.add(row); db.commit()
    before = deepcopy(row.holidays)
    yield row
    db.rollback(); db.refresh(row); row.holidays = before; db.commit()


@pytest.fixture
def night(db, case, calendar):
    day = case['booking'].starts_at.astimezone(zone('Europe/Istanbul')).date()
    start = utc(datetime.combine(day, time(23, 30), tzinfo=zone('Europe/Istanbul')))
    case['tech'].work_hours = {str(i): ['22:00', '06:00'] for i in range(7)}
    case['order'].appointment_start = start-timedelta(hours=1, minutes=30)
    case['order'].appointment_end = start+timedelta(hours=6, minutes=30)
    case['booking'].starts_at, case['booking'].ends_at = start, start+timedelta(hours=1)
    availability = db.scalar(select(m.Availability).where(m.Availability.technician_id == case['tech'].id))
    availability.starts_at, availability.ends_at = case['order'].appointment_start, case['order'].appointment_end
    db.commit()
    return dict(day=day, next_day=day+timedelta(days=1), start=start, availability=availability)


def header(version): return {'If-Match': f'"{version}"'}
def ok(result):
    assert result.status_code == 200, result.text[:1500]
    return result.json()


def profile_body(case, **changes):
    tech = case['tech']
    return dict(base_location=tech.base_location, service_region=tech.service_region, timezone=tech.timezone, work_hours=tech.work_hours, active=tech.active, **changes)


def open_order(case):
    return SimpleNamespace(**{**{c.name: getattr(case['order'], c.name) for c in case['order'].__table__.columns}, 'status': 'OPEN'})


def test_migration_preserves_daytime_booking_profile_and_history(db, migrate):
    profile = db.get(m.TechnicianProfile, migrate['tech']['id'])
    assert all(getattr(profile, key) == value for key, value in migrate['tech'].items())
    assert profile.holiday_work_dates == []
    for cls, key in ((m.Booking, 'booking'), (m.ServiceEvent, 'event')):
        row = db.get(cls, migrate[key]['id'])
        assert all(getattr(row, name) == value for name, value in migrate[key].items())
    assert db.scalar(text('SELECT version_num FROM alembic_version')) == 'e64a1b7c903d'


@pytest.mark.parametrize('day,hours,elapsed', [(date(2026, 3, 7), ['22:00', '06:00'], 7), (date(2026, 10, 31), ['22:00', '06:00'], 9)])
def test_night_shift_spans_dst_with_real_elapsed_time(day, hours, elapsed):
    tech = SimpleNamespace(timezone='America/New_York', work_hours={'5': hours})
    shift = working_interval(tech, day)
    assert shift and (shift[1]-shift[0]).total_seconds() == elapsed*3600
    assert shift[1].astimezone(zone(tech.timezone)).date() == day+timedelta(days=1)
    assert working_interval_for(tech, shift[0]+timedelta(hours=4)) == shift


@pytest.mark.parametrize('day,hours', [(date(2026, 3, 8), ['02:30','04:00']), (date(2026, 11, 1), ['01:30','04:00'])])
def test_nonexistent_and_ambiguous_shift_boundaries_are_rejected(day, hours):
    assert working_interval(SimpleNamespace(timezone='America/New_York', work_hours={'6': hours}), day) is None


@pytest.mark.parametrize('hours', [{'0': ['22:00','06:00'], '1': ['05:00','12:00']}, {'6': ['22:00','06:00'], '0': ['05:00','12:00']}, {'0': ['00:00','00:00']}])
def test_overlapping_or_zero_length_weekly_shifts_are_invalid(hours):
    with pytest.raises(ValidationError):
        TechnicianInput(base_location='BASE', service_region='TEST', timezone='Europe/Istanbul', work_hours=hours)


def test_touching_shifts_and_overlap_guard_for_legacy_raw_hours():
    body = TechnicianInput(base_location='BASE', service_region='TEST', timezone='Europe/Istanbul', work_hours={'0':['22:00','06:00'], '1':['06:00','14:00']})
    assert body.work_hours['1'][0] == '06:00'
    tech = SimpleNamespace(timezone='Europe/Istanbul', work_hours={'0':['22:00','06:00'], '1':['05:00','12:00']})
    assert working_interval_for(tech, utc(datetime(2026, 12, 15, 5, 30, tzinfo=zone(tech.timezone)))) is None


def test_midnight_service_and_replanning_use_the_same_shift(db, case, night, clients):
    order = open_order(case)
    start, end = case['booking'].starts_at, case['booking'].ends_at
    reasons = slot_reasons(db, case['tech'], order, start, end, m.now(), exclude_booking_id=case['booking'].id)[0]
    assert not reasons
    evidence = booking_feasibility(db, case['booking'])
    assert evidence['reasons'] == [] and datetime.fromisoformat(evidence['working_end']).date() >= end.date()
    plan = ok(clients['SERVICE_MANAGER'].post(f'/api/visits/{case["visit"].id}/replanning-options', headers=header(case['visit'].version), json={'work_order_version': case['order'].version}))
    assert plan['options']
    candidate = next(c for c in plan['options'] if datetime.fromisoformat(c['starts_at']).astimezone(zone('Europe/Istanbul')).date() == night['next_day'])
    changed = ok(clients['SERVICE_MANAGER'].post(f'/api/visits/{case["visit"].id}/replace', headers=header(plan['visit_version']),
        json={'work_order_version': plan['work_order_version'], 'candidate_id': candidate['id'], 'note': 'Gece vardiyasında yeni uygun saat seçildi.'}))
    assert changed['booking']['status'] == 'CONFIRMED' and changed['status'] == 'SCHEDULED'


def test_leave_and_missing_availability_block_after_midnight(db, case, night):
    order = open_order(case); start = case['booking'].starts_at+timedelta(hours=1)
    leave = m.TechnicianLeave(technician_id=case['tech'].id, starts_at=start, ends_at=start+timedelta(minutes=15), reason='Synthetic night leave')
    db.add(leave); db.commit()
    reasons = slot_reasons(db, case['tech'], order, start, start+timedelta(hours=1), m.now(), exclude_booking_id=case['booking'].id)[0]
    assert 'ON_LEAVE' in reasons
    night['availability'].ends_at = start; db.commit()
    reasons = slot_reasons(db, case['tech'], order, start, start+timedelta(hours=1), m.now(), exclude_booking_id=case['booking'].id)[0]
    assert 'NOT_AVAILABLE_FOR_TRAVEL' in reasons


def test_certification_boundary_and_delayed_night_departure(db, case, night):
    end = case['booking'].ends_at
    case['claim'].valid_until = end; db.commit()
    assert 'EXPIRED_CERTIFICATE' not in booking_feasibility(db, case['booking'])['reasons']
    reference = end-timedelta(minutes=5)
    assert 'EXPIRED_CERTIFICATE' in booking_feasibility(db, case['booking'], reference)['reasons']


def test_optimizer_checks_travel_between_slots_on_different_dates(db, case, night):
    left = dict(work_order_id=1, technician_id=case['tech'].id, starts_at=night['start']-timedelta(minutes=30), ends_at=night['start']+timedelta(minutes=15), location_code='LEFT')
    right = dict(work_order_id=2, technician_id=case['tech'].id, starts_at=night['start']+timedelta(minutes=30), ends_at=night['start']+timedelta(hours=1), location_code='RIGHT')
    adapter = TravelTimeAdapter(SimpleNamespace(version='test', minutes={'LEFT': {'RIGHT': 30}}))
    assert not compatible(db, left, right, adapter)


def test_holiday_update_attention_explicit_approvals_and_legacy_profile_client(db, case, night, calendar, clients):
    dates = [night['day'].isoformat(), night['next_day'].isoformat()]
    response = ok(clients['SERVICE_MANAGER'].put('/api/scheduling/calendar', headers=header(calendar.version), json={'holidays': dates}))
    assert any(row['booking_id'] == case['booking'].id for row in response['affected_bookings'])
    assert db.get(m.Booking, case['booking'].id).status == 'CONFIRMED'
    assert 'HOLIDAY_WORK_NOT_AUTHORIZED' in booking_feasibility(db, case['booking'])['reasons']
    db.refresh(case['tech'])
    body = profile_body(case, holiday_work_dates=dates[:1])
    ok(clients['SERVICE_MANAGER'].put(f'/api/technicians/{case["tech"].id}', headers=header(case['tech'].version), json=body))
    assert 'HOLIDAY_WORK_NOT_AUTHORIZED' in booking_feasibility(db, case['booking'])['reasons']
    db.refresh(case['tech'])
    body['holiday_work_dates'] = dates
    restored = ok(clients['SERVICE_MANAGER'].put(f'/api/technicians/{case["tech"].id}', headers=header(case['tech'].version), json=body))
    assert case['booking'].id in restored['cleared_bookings']
    db.refresh(case['tech'])
    ok(clients['SERVICE_MANAGER'].put(f'/api/technicians/{case["tech"].id}', headers=header(case['tech'].version), json=profile_body(case)))
    db.refresh(case['tech']); assert case['tech'].holiday_work_dates == dates
    assert booking_feasibility(db, case['booking'])['reasons'] == []
    db.refresh(calendar)
    assert clients['SERVICE_MANAGER'].put('/api/scheduling/calendar', headers=header(response['version']-1), json={'holidays': []}).status_code == 409


def test_holiday_approval_alone_is_not_availability_or_working_hours(db, case, night, calendar):
    calendar.holidays = [night['day'].isoformat(), night['next_day'].isoformat()]
    case['tech'].holiday_work_dates = calendar.holidays
    case['tech'].work_hours = {'2':['22:00','06:00']}
    db.commit()
    assert 'OUTSIDE_WORKING_HOURS' in booking_feasibility(db, case['booking'])['reasons']


def test_holiday_midnight_travel_and_half_open_boundary(db, case, night, calendar):
    calendar.holidays = [night['day'].isoformat()]; db.commit()
    midnight = utc(datetime.combine(night['next_day'], time.min, tzinfo=zone('Europe/Istanbul')))
    assert holiday_work_reasons(db, case['tech'], case['site'].timezone, midnight-timedelta(minutes=1), midnight)
    assert holiday_work_reasons(db, case['tech'], case['site'].timezone, midnight, midnight+timedelta(minutes=1)) == []
    # Travel on the previous holiday still needs permission even if service is later.
    assert holiday_work_reasons(db, case['tech'], case['site'].timezone, midnight-timedelta(minutes=20), midnight+timedelta(hours=1))


def test_horizon_excludes_holidays_and_keeps_only_night_tail(db, case, calendar):
    reference = datetime(2026, 12, 14, 9, tzinfo=zone('Europe/Istanbul'))
    holidays = {'2026-12-14'}
    assert business_dates(reference, 'Europe/Istanbul', holidays) == [date(2026,12,15), date(2026,12,16)]
    case['tech'].work_hours = {str(i): ['22:00','06:00'] for i in range(7)}
    case['claim'].verified_at = reference-timedelta(days=1)
    case['claim'].valid_until = reference+timedelta(days=30)
    start = utc(datetime(2026, 12, 15, 22, tzinfo=zone('Europe/Istanbul')))
    case['order'].appointment_start, case['order'].appointment_end = start, start+timedelta(days=2)
    available = db.scalar(select(m.Availability).where(m.Availability.technician_id == case['tech'].id))
    available.starts_at, available.ends_at = start-timedelta(hours=1), start+timedelta(days=2)
    calendar.holidays = ['2026-12-14']; db.commit()
    candidates = enumerate_candidates(db, [open_order(case)], reference, exclude_booking_id=case['booking'].id)
    eligible = [row for row in candidates if row['eligible']]
    assert eligible and any(row['starts_at'].astimezone(zone('Europe/Istanbul')).date() == date(2026,12,17) for row in eligible)
    assert not any(row['starts_at'].astimezone(zone('Europe/Istanbul')).date() > date(2026,12,17) for row in eligible)


@pytest.mark.parametrize('role', ['CUSTOMER','TECHNICIAN'])
def test_calendar_rbac(clients, role):
    assert clients[role].get('/api/scheduling/calendar').status_code == 403
    assert clients[role].put('/api/scheduling/calendar', headers=header(1), json={'holidays': []}).status_code == 403


def test_calendar_concurrent_updates_and_invalid_dates(db, calendar, clients):
    barrier = Barrier(2); version = calendar.version
    def change(index):
        barrier.wait(timeout=10)
        return clients['SERVICE_MANAGER' if index == 0 else 'ADMINISTRATOR'].put('/api/scheduling/calendar', headers=header(version), json={'holidays': [f'2027-01-{index+1:02d}']})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(change, [0,1]))
    assert sorted(result.status_code for result in results) == [200,409]
    db.refresh(calendar)
    for holidays in (['2027-02-30'], ['2027-01-01','2027-01-01']):
        result = clients['SERVICE_MANAGER'].put('/api/scheduling/calendar', headers=header(calendar.version), json={'holidays': holidays})
        assert result.status_code == 422 and isinstance(result.json()['detail'], str)


def test_holiday_departure_block_restoration_and_frozen_evidence(db, case, night, calendar, clients):
    dates = [night['day'].isoformat(), night['next_day'].isoformat()]
    ok(clients['SERVICE_MANAGER'].put('/api/scheduling/calendar', headers=header(calendar.version), json={'holidays': dates}))
    path = f'/api/visits/{case["visit"].id}/transition'
    blocked = clients['TECHNICIAN'].post(path, headers=header(case['visit'].version), json={'status': 'TRAVELING'})
    assert blocked.status_code == 409 and 'HOLIDAY_WORK_NOT_AUTHORIZED' in blocked.json()['detail']['reasons']
    db.refresh(case['visit']); assert case['visit'].status == 'SCHEDULED'
    ok(clients['SERVICE_MANAGER'].put(f'/api/technicians/{case["tech"].id}', headers=header(case['tech'].version), json=profile_body(case, holiday_work_dates=dates)))
    started = ok(clients['TECHNICIAN'].post(path, headers=header(case['visit'].version), json={'status': 'TRAVELING'}))
    evidence = next(event['details']['operational_evidence'] for event in started['events'] if event['action'] == 'VISIT_TRAVELING')
    assert evidence['holiday_dates'] == evidence['holiday_work_dates'] == dates and evidence['calendar_version'] >= 2
    db.refresh(calendar)
    ok(clients['SERVICE_MANAGER'].put('/api/scheduling/calendar', headers=header(calendar.version), json={'holidays': []}))
    stored = ok(clients['SERVICE_MANAGER'].get(f'/api/visits/{case["visit"].id}'))
    assert next(event['details']['operational_evidence'] for event in stored['events'] if event['action'] == 'VISIT_TRAVELING') == evidence


def test_holiday_dispatch_requires_approval_and_books_midnight_slot(db, case, night, calendar, clients):
    dates = [night['day'].isoformat(), night['next_day'].isoformat()]
    calendar.holidays = dates
    case['order'].appointment_start, case['order'].appointment_end = case['booking'].starts_at, case['booking'].ends_at
    db.commit()
    ok(clients['SERVICE_MANAGER'].post(f'/api/visits/{case["visit"].id}/cancel', headers=header(case['visit'].version), json={'note': 'Sentetik gece planı değişikliği.'}))
    body = {'work_order_ids': [case['order'].id], 'automatic_booking': True}
    denied = clients['SERVICE_MANAGER'].post('/api/dispatch/runs', json=body)
    assert denied.status_code == 201
    assert denied.json()['bookings'] == []
    assert any('HOLIDAY_WORK_NOT_AUTHORIZED' in candidate['exclusion_reasons'] for candidate in denied.json()['candidates'] if candidate['technician_id'] == case['tech'].id)
    db.refresh(case['tech'])
    ok(clients['SERVICE_MANAGER'].put(f'/api/technicians/{case["tech"].id}', headers=header(case['tech'].version), json=profile_body(case, holiday_work_dates=dates)))
    accepted = clients['SERVICE_MANAGER'].post('/api/dispatch/runs', json=body)
    assert accepted.status_code == 201
    booking = accepted.json()['bookings'][0]
    assert datetime.fromisoformat(booking['starts_at']).astimezone(zone('Europe/Istanbul')).date() == night['day']
    assert datetime.fromisoformat(booking['ends_at']).astimezone(zone('Europe/Istanbul')).date() == night['next_day']
    assert accepted.json()['input_snapshot']['tables']['scheduling_calendar'][0]['holidays'] == dates


def test_two_night_booking_proposals_cannot_claim_same_technician(db, case, night, calendar, clients):
    manager = clients['SERVICE_MANAGER']
    case['order'].appointment_start, case['order'].appointment_end = case['booking'].starts_at, case['booking'].ends_at
    db.commit()
    ok(manager.post(f'/api/visits/{case["visit"].id}/cancel', headers=header(case['visit'].version), json={'note': 'Sentetik gece eşzamanlılık kontrolü.'}))
    original = db.get(m.ServiceRequest, case['order'].request_id)
    request = m.ServiceRequest(reference='CAL-CONCURRENT-'+str(case['order'].id), customer_id=original.customer_id, machine_id=original.machine_id,
        model_id=original.model_id, template_id=original.template_id, template_snapshot=original.template_snapshot, answers=original.answers,
        summary='Concurrent night request', description='Synthetic concurrent night request', customer_urgency='HIGH', manager_priority='HIGH', status='ACCEPTED', created_by=original.created_by)
    db.add(request); db.flush()
    order = m.WorkOrder(reference='CAL-CONCURRENT-'+str(case['order'].id), request_id=request.id, appointment_start=case['order'].appointment_start, appointment_end=case['order'].appointment_end)
    db.add(order); db.flush()
    db.add(m.SkillRequirement(work_order_id=order.id, skill_id=case['skill'].id, min_level=3, requires_certificate=True)); db.commit()
    candidates = []
    for target in (case['order'], order):
        response = manager.post('/api/dispatch/runs', json={'work_order_ids': [target.id], 'automatic_booking': False})
        assert response.status_code == 201
        candidates.append(next(candidate for candidate in response.json()['candidates'] if candidate['eligible']))
    barrier = Barrier(2)
    def book(index):
        barrier.wait(timeout=10)
        return clients['SERVICE_MANAGER' if index == 0 else 'ADMINISTRATOR'].post(f'/api/dispatch/candidates/{candidates[index]["id"]}/override', json={'note': 'Eşzamanlı gece rezervasyonu doğrulanıyor.'})
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(book, [0,1]))
    assert sorted(result.status_code for result in results) == [200,409]


def test_leave_checks_post_midnight_outbound_travel(db, case, night, calendar, clients):
    case['booking'].starts_at += timedelta(hours=1)
    case['booking'].ends_at += timedelta(hours=1)
    db.commit()
    end = case['booking'].ends_at
    response = clients['SERVICE_MANAGER'].post(f'/api/technicians/{case["tech"].id}/leave', json={
        'starts_at': (end+timedelta(minutes=5)).isoformat(), 'ends_at': (end+timedelta(hours=1)).isoformat(), 'reason': 'Sentetik gece vardiyası izni.'})
    assert response.status_code == 409 and case['booking'].status == 'CONFIRMED'


def test_holiday_dates_use_site_and_technician_local_boundaries(db, calendar):
    calendar.holidays = ['2026-12-15']; db.commit()
    technician = SimpleNamespace(timezone='America/New_York', holiday_work_dates=[])
    start = datetime(2026, 12, 14, 21, 30, tzinfo=timezone.utc)
    assert holiday_work_reasons(db, technician, 'Europe/Istanbul', start, start+timedelta(hours=1))
    technician.holiday_work_dates = ['2026-12-15']
    assert holiday_work_reasons(db, technician, 'Europe/Istanbul', start, start+timedelta(hours=1)) == []


@pytest.mark.parametrize('start,end', [('2026-12-14T22:00:00','2026-12-15T06:00:00+03:00'),
    ('2026-12-14T22:00:00+03:00','2026-12-14T06:00:00+03:00'), ('2026-12-14T22:00:00+03:00','2026-12-14T22:00:00+03:00')])
def test_invalid_absolute_night_intervals_have_turkish_errors(start, end):
    with pytest.raises(ValidationError) as error:
        Interval(starts_at=start, ends_at=end)
    assert any('saat dilimi' in item['msg'] or 'ertesi gün' in item['msg'] for item in error.value.errors())


def test_dst_tail_is_projected_into_correct_site_dates():
    technician = SimpleNamespace(timezone='America/New_York', work_hours={'5':['05:30','05:29']})
    reference = datetime(2026,10,29,9,tzinfo=zone('Pacific/Honolulu'))
    anchors = set(business_dates(reference, 'Pacific/Honolulu'))
    dates = candidate_dates(technician, anchors, 'Pacific/Honolulu')
    assert date(2026,11,1) in dates
    start = datetime(2026,11,1,0,tzinfo=zone('Pacific/Honolulu'))
    shift = working_interval_for(technician, start)
    assert shift and within_horizon(start, shift, reference, 'Pacific/Honolulu', set())
    assert not within_horizon(start+timedelta(hours=1), working_interval_for(technician, start+timedelta(hours=1)), reference, 'Pacific/Honolulu', set())
