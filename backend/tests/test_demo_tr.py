"""Safe, idempotent localized demo coverage on real isolated PostgreSQL."""
import copy
import pytest
from sqlalchemy import select
from app import models as m
from app.seed_demo_tr import seed_demo_tr, CUSTOMERS, TECHNICIANS, directed_matrix
from app.seed_phase3 import seed_phase3
from app.dispatch.eligibility import booking_duty_interval
from app.dispatch.policy import TravelTimeAdapter
from conftest import PASSWORD
from scripts.acceptance_runtime import fingerprints


def test_localized_demo_ownership_matrix_and_verified_qualifications(db):
    result = seed_demo_tr(db, PASSWORD)
    assert len(result['customers']) == 10 and len(result['technicians']) == 10
    assert {c.name for c in db.scalars(select(m.Customer))} == {c[0] for c in CUSTOMERS}
    profiles = list(db.scalars(select(m.TechnicianProfile)))
    assert len(profiles) == 10
    assert len({p.base_location for p in profiles}) == 10
    assert len({str(p.work_hours) for p in profiles}) == 10
    assert {db.get(m.User, p.user_id).name for p in profiles} == {t[2] for t in TECHNICIANS}
    matrix = db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()))
    assert matrix.version == result['matrix_version'] and matrix.minutes == directed_matrix()
    adapter = TravelTimeAdapter(matrix)
    for index, spec in enumerate(CUSTOMERS):
        asset = db.scalar(select(m.InstalledMachine).where(m.InstalledMachine.asset_tag == f'TR-CNC-{index+1:03d}'))
        assert db.get(m.Customer, asset.customer_id).name == spec[0]
        site = db.get(m.Site, asset.site_id)
        assert site.customer_id == asset.customer_id and site.location_code == spec[2]
        assert 'Sentetik' in site.name and 'Sentetik adres' in site.address
        for profile in profiles:
            assert adapter.minutes(profile.base_location, site.location_code) is not None
            assert adapter.minutes(site.location_code, profile.base_location) is not None
    for profile in profiles:
        claims = list(db.scalars(select(m.TechnicianSkill).join(m.Skill).where(
            m.TechnicianSkill.technician_id == profile.id, m.Skill.name.endswith('Demo TR'))))
        assert len(claims) == 1
        assert claims[0].verified_by and claims[0].verified_at and claims[0].valid_until > m.now()
    for booking in db.scalars(select(m.Booking).where(m.Booking.status == 'CONFIRMED')):
        start, end = booking_duty_interval(db, booking)
        assert start <= booking.starts_at < booking.ends_at <= end


def test_demo_refresh_preserves_users_immutable_evidence_and_reruns(db):
    seed_phase3(db, PASSWORD)
    old = {cls: [copy.deepcopy({c.name: getattr(row, c.name) for c in cls.__table__.columns})
        for row in db.scalars(select(cls).order_by(cls.id))] for cls in (m.ReportSnapshot, m.ServiceEvent, m.CustomerFeedback)}
    passwords = dict(db.execute(select(m.User.email, m.User.password_hash)).all())
    customer = m.Customer(name='Müşterinin Kendi Kaydı', synthetic=False)
    db.add(customer); db.flush()
    user = m.User(email='real.customer@example.test', name='Korunan Kullanıcı', role='CUSTOMER', customer_id=customer.id, password_hash='preserve-exactly')
    db.add(user); db.commit()
    seed_demo_tr(db, PASSWORD)
    for cls, rows in old.items():
        for expected in rows:
            actual = db.get(cls, expected['id'], populate_existing=True)
            assert {c.name: getattr(actual, c.name) for c in cls.__table__.columns} == expected
    assert db.get(m.Customer, customer.id).name == 'Müşterinin Kendi Kaydı'
    assert db.get(m.User, user.id).password_hash == 'preserve-exactly'
    for email, password_hash in passwords.items():
        assert db.scalar(select(m.User.password_hash).where(m.User.email == email)) == password_hash
    before = fingerprints(db)
    seed_demo_tr(db, PASSWORD)
    seed_demo_tr(db, PASSWORD)
    assert fingerprints(db) == before


def test_localized_report_formulas_and_customer_isolation(db, login):
    result = seed_demo_tr(db, PASSWORD)
    report = db.get(m.ReportSnapshot, result['report_id'])
    metrics = {v['key']: v for v in report.report['metrics']}
    assert metrics['verified_visits']['value'] == 6
    assert metrics['resolution_rate']['value'] == 66.67
    assert metrics['appointment_adherence']['value'] == 80
    assert metrics['documentation']['value'] == 100
    assert metrics['procedure_compliance']['value'] == 83.33
    assert metrics['customer_feedback']['value'] == 4.33
    assert all('Ölçüm' in p['notes'] for p in report.evidence['qualified_visits'])
    assert all('Sentetik müşteri yorumu' in f['comment'] for f in report.evidence['customer_feedback'])
    customer = login('customer@marmara.test')
    assets = customer.get('/api/machines').json()
    assert 'TR-CNC-001' in {a['asset_tag'] for a in assets}
    other = db.scalar(select(m.InstalledMachine).where(m.InstalledMachine.asset_tag == 'TR-CNC-002'))
    assert customer.get(f'/api/machines/{other.id}').status_code == 404
    assert customer.get(f'/api/reports/snapshots/{report.id}').status_code == 403


def test_company_name_collision_does_not_rename_a_non_demo_customer(db):
    db.add(m.Customer(name='Toyota Otomotiv', synthetic=False)); db.commit()
    with pytest.raises(RuntimeError, match='non-demo'):
        seed_demo_tr(db, PASSWORD)
    db.rollback()
    assert db.scalar(select(m.Customer).where(m.Customer.name == 'Toyota Otomotiv')).synthetic is False
