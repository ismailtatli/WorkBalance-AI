"""Explicit, repeatable synthetic development data; never executed at app startup."""
import os
from sqlalchemy import select, text
from .db import SessionLocal
from . import models as m
from .security import hasher


def seed(db, password):
    db.execute(text('SELECT pg_advisory_xact_lock(9426501)'))
    def get_or_add(cls, lookup, **values):
        entity = db.scalar(select(cls).filter_by(**lookup))
        if entity is None:
            entity = cls(**lookup, **values)
            db.add(entity)
            db.flush()
        return entity
    # Resolve already-seeded ownership by stable account keys after a demo refresh.
    # Never recreate legacy company/site names after their authorized rename.
    customers = []
    for email, name in [('customer@marmara.test', 'Marmara Manufacturing Ltd.'), ('customer@aegean.test', 'Aegean Packaging Ltd.')]:
        account = db.scalar(select(m.User).where(m.User.email == email))
        customers.append(db.get(m.Customer, account.customer_id) if account and account.role == 'CUSTOMER'
            else get_or_add(m.Customer, {'name': name}, synthetic=True))
    users = {}
    for email, name, role, customer in [
        ('admin@workbalance.test', 'Alex Morgan', 'ADMINISTRATOR', None),
        ('manager@workbalance.test', 'Sam Taylor', 'SERVICE_MANAGER', None),
        ('customer@marmara.test', 'Deniz Kaya', 'CUSTOMER', customers[0].id),
        ('customer@aegean.test', 'Robin Ellis', 'CUSTOMER', customers[1].id),
        ('technician@workbalance.test', 'Jamie Chen', 'TECHNICIAN', None),
    ]:
        users[role if role != 'CUSTOMER' else email] = get_or_add(m.User, {'email': email}, name=name, role=role, customer_id=customer, password_hash=hasher.hash(password))
    model = get_or_add(m.MachineModel, {'name': 'MX-500 CNC'}, manufacturer='Meridian Machine Works (synthetic)')
    model2 = get_or_add(m.MachineModel, {'name': 'HP-200 Hydraulic Press'}, manufacturer='Atlas Industrial (synthetic)')
    known = db.scalar(select(m.InstalledMachine).where(m.InstalledMachine.asset_tag == 'CNC-014'))
    known2 = db.scalar(select(m.InstalledMachine).where(m.InstalledMachine.asset_tag == 'CNC-028'))
    site = db.get(m.Site, known.site_id) if known else get_or_add(m.Site, {'customer_id': customers[0].id, 'name': 'Gebze Production Facility'}, address='Gebze Industrial Zone, Kocaeli, Türkiye (synthetic)')
    site2 = db.get(m.Site, known2.site_id) if known2 else get_or_add(m.Site, {'customer_id': customers[1].id, 'name': 'Izmir Packaging Plant'}, address='Kemalpasa Industrial Zone, Izmir, Türkiye (synthetic)')
    machine = get_or_add(m.InstalledMachine, {'asset_tag': 'CNC-014'}, customer_id=customers[0].id, site_id=site.id, model_id=model.id, serial_number='SYN-MX500-0014')
    get_or_add(m.InstalledMachine, {'asset_tag': 'PRESS-002'}, customer_id=customers[0].id, site_id=site.id, model_id=model2.id, serial_number='SYN-HP200-0002')
    other = get_or_add(m.InstalledMachine, {'asset_tag': 'CNC-028'}, customer_id=customers[1].id, site_id=site2.id, model_id=model.id, serial_number='SYN-MX500-0028')
    fields = [
        {'key': 'fault_code', 'label': 'Fault code', 'type': 'text', 'required': True, 'options': []},
        {'key': 'machine_stopped', 'label': 'Machine is stopped', 'type': 'boolean', 'required': True, 'options': []},
        {'key': 'operating_hours', 'label': 'Operating hours', 'type': 'number', 'required': False, 'options': []},
    ]
    template = get_or_add(m.ServiceTemplate, {'model_id': model.id, 'version': 1}, name='MX-500 fault assessment', fields=fields)
    get_or_add(m.ServiceTemplate, {'model_id': model2.id, 'version': 1}, name='Hydraulic press assessment', fields=[{'key': 'pressure_loss', 'label': 'Pressure loss observed', 'type': 'boolean', 'required': True, 'options': []}])
    for ref, asset, customer, summary, urgency, answers, creator in [
        ('SR-2026-0118', machine, customers[0], 'Spindle vibration / E204', 'HIGH', {'fault_code': 'E204', 'machine_stopped': True, 'operating_hours': 3240}, users['customer@marmara.test']),
        ('SR-2026-0119', other, customers[1], 'Intermittent coolant alarm / E108', 'NORMAL', {'fault_code': 'E108', 'machine_stopped': False}, users['customer@aegean.test'])
    ]:
        if not db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference == ref)):
            req = m.ServiceRequest(reference=ref, customer_id=customer.id, machine_id=asset.id, model_id=model.id, template_id=template.id,
                template_snapshot={'name': template.name, 'version': 1, 'fields': fields}, answers=answers, summary=summary,
                description='Synthetic service scenario for development and verified academic reporting.', customer_urgency=urgency, created_by=creator.id)
            db.add(req)
            db.flush()
            db.add(m.AuditEvent(actor_id=creator.id, entity_type='service_requests', entity_id=req.id, action='REQUEST_SUBMITTED', details={'status': 'SUBMITTED', 'synthetic': True, 'template_version': 1}))
    profile = get_or_add(m.TechnicianProfile, {'user_id': users['TECHNICIAN'].id}, home_location='Gebze (synthetic)')
    get_or_add(m.Skill, {'name': 'MX-500 spindle diagnostics'}, model_id=model.id)
    # No verified skill claims, bookings, or service visits are seeded.
    db.commit()

if __name__ == '__main__':
    password = os.getenv('DEMO_PASSWORD')
    if not password or len(password) < 12:
        raise SystemExit('Set DEMO_PASSWORD (at least 12 characters) to explicitly create synthetic accounts.')
    with SessionLocal() as db:
        seed(db, password)
    print('Synthetic seed completed. Existing records and passwords were preserved.')
