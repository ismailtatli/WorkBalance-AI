"""Opt-in synthetic dispatch scenario, layered on the unchanged Phase 1 seed."""
import os
from datetime import datetime, time, timedelta
from sqlalchemy import select
from . import models as m
from .db import SessionLocal
from .seed import seed
from .security import hasher
from .schemas import ReviewInput
from .services import review_request
from .dispatch.policy import business_dates, zone, utc, ensure_requirements, scheduling_lock
from .dispatch.engine import run_dispatch
from .dispatch.booking import BookingValidator


def seed_phase2(db, password):
    seed(db, password)
    scheduling_lock(db)
    manager = db.scalar(select(m.User).where(m.User.role == 'SERVICE_MANAGER'))
    def get_or_add(cls, lookup, **values):
        obj = db.scalar(select(cls).filter_by(**lookup))
        if obj is None:
            obj = cls(**lookup, **values); db.add(obj); db.flush()
        return obj
    machine = db.scalar(select(m.InstalledMachine).where(m.InstalledMachine.asset_tag == 'CNC-014'))
    site = db.get(m.Site, machine.site_id)
    if not site.location_code:
        site.location_code, site.service_region = 'GEBZE', 'MARMARA'
    matrix = get_or_add(m.TravelMatrix, {'version': 'synthetic-directed-v1'},
        description='SYNTHETIC DATA: documented directed estimated minutes, not GPS or measured driving times.',
        minutes={
            'BASE_A': {'GEBZE': 30, 'BASE_A': 0}, 'BASE_B': {'GEBZE': 5, 'BASE_B': 0},
            'BASE_C': {'GEBZE': 20, 'BASE_C': 0},
            'GEBZE': {'GEBZE': 0, 'BASE_A': 35, 'BASE_B': 8, 'BASE_C': 25},
        })
    req = db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference == 'SR-2026-0118'))
    db.commit()
    if req.status == 'SUBMITTED':
        review_request(db, manager, req.id, ReviewInput(decision='ACCEPT', manager_priority='HIGH', note='Synthetic Phase 2: CNC competency and appointment planning confirmed.'))
    if req.status != 'ACCEPTED':
        raise RuntimeError('Main synthetic request was rejected. Seed preserves reviews; create a new request instead.')
    order = db.scalar(select(m.WorkOrder).where(m.WorkOrder.request_id == req.id))
    ensure_requirements(db, order)
    requirements = list(db.scalars(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == order.id)))
    profiles = []
    for letter, email, name, level in [
        ('A', 'technician@workbalance.test', 'Jamie Chen · Technician A', 4),
        ('B', 'technician.b@workbalance.test', 'Morgan Reed · Technician B', 1),
        ('C', 'technician.c@workbalance.test', 'Taylor Quinn · Technician C', 4),
    ]:
        user = get_or_add(m.User, {'email': email}, name=name, role='TECHNICIAN', password_hash=hasher.hash(password))
        profile = get_or_add(m.TechnicianProfile, {'user_id': user.id})
        if not profile.base_location:
            profile.base_location, profile.service_region = 'BASE_' + letter, 'MARMARA'
            profile.timezone = 'Europe/Istanbul'
            profile.work_hours = {str(i): ['08:00', '17:00'] for i in range(5)}
        profiles.append(profile)
        for required in requirements:
            get_or_add(m.TechnicianSkill, {'technician_id': profile.id, 'skill_id': required.skill_id},
                level=level, verified_by=manager.id, verified_at=m.now(), certification='SYN-CNC-' + letter,
                valid_until=m.now() + timedelta(days=365))
    dates = business_dates(m.now(), site.timezone)
    day = dates[1] if dates[0] == m.now().astimezone(zone(site.timezone)).date() else dates[0]
    def at(hour, minute=0):
        return utc(datetime.combine(day, time(hour, minute), tzinfo=zone(site.timezone)))
    for profile in profiles:
        for available_day in dates:
            get_or_add(m.Availability, {'technician_id': profile.id,
                'starts_at': utc(datetime.combine(available_day, time(8), tzinfo=zone(site.timezone))),
                'ends_at': utc(datetime.combine(available_day, time(17), tzinfo=zone(site.timezone)))})
    block_machine = get_or_add(m.InstalledMachine, {'asset_tag': 'CNC-015'},
        customer_id=machine.customer_id, site_id=site.id, model_id=machine.model_id, serial_number='SYN-MX500-0015')
    block_req = get_or_add(m.ServiceRequest, {'reference': 'SR-SYNTHETIC-C-CONFLICT'},
        customer_id=machine.customer_id, machine_id=block_machine.id, model_id=machine.model_id,
        template_id=req.template_id, template_snapshot=req.template_snapshot, answers=req.answers,
        summary='Synthetic preventive maintenance for conflict scenario', description='SYNTHETIC DATA: independent equipment service occupying Technician C.',
        customer_urgency='NORMAL', manager_priority='NORMAL', status='ACCEPTED', created_by=manager.id)
    block_order = get_or_add(m.WorkOrder, {'request_id': block_req.id}, reference='WO-SYNTHETIC-C-CONFLICT')
    ensure_requirements(db, block_order)
    if block_order.status == 'OPEN' and not block_order.appointment_start:
        block_order.appointment_start, block_order.appointment_end, block_order.duration_minutes = at(8, 30), at(16), 450
    if order.status == 'OPEN' and not order.appointment_start:
        order.appointment_start, order.appointment_end, order.duration_minutes = at(9), at(11), 60
    db.commit()
    if block_order.status == 'OPEN':
        run = run_dispatch(db, manager, [block_order.id], automatic=False)
        candidate = db.scalar(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == run.id,
            m.DispatchCandidate.technician_id == profiles[2].id, m.DispatchCandidate.eligible == True).order_by(m.DispatchCandidate.starts_at))
        if not candidate or not BookingValidator(db).book(run, [candidate], manager, 'Synthetic seed: establish a validated Technician C booking conflict.'):
            raise RuntimeError('Synthetic conflict booking failed independent validation.')
        db.commit()
    if order.status == 'OPEN':
        run_dispatch(db, manager, [order.id], automatic=True)
    print('Phase 2 synthetic scenario ready. Technician A is qualified, B has insufficient competency, C has a validated booking conflict.')

if __name__ == '__main__':
    password = os.getenv('DEMO_PASSWORD')
    if not password or len(password) < 12:
        raise SystemExit('Set DEMO_PASSWORD (at least 12 characters).')
    with SessionLocal() as db:
        seed_phase2(db, password)
