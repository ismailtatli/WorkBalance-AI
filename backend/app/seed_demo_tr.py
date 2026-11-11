"""Explicit Turkish business demo; stable keys, additive history, no user-data reset.

Real company names identify fictional demo accounts only. Sites, addresses,
people, qualifications, travel estimates and service records are invented.
"""
import os
from datetime import datetime, time, timedelta
from sqlalchemy import select
from . import models as m
from .db import SessionLocal
from .security import hasher
from .seed_phase3 import seed_phase3, _history, PERIOD_START, PERIOD_END
from .dispatch.policy import scheduling_lock, business_dates, utc, zone
from .reporting.engine import generate, FORMULA_VERSION
from .services import audit

CUSTOMERS = [
    ('TÜPRAŞ', 'tupras', 'KORFEZ', 'Körfez Demo Proses Atölyesi', 'Örnek Sanayi Mah., Deneme Sok. No: 12, Körfez / Kocaeli', 'Hakan Özkan'),
    ('Ford Otomotiv', 'ford', 'GOLCUK', 'Gölcük Demo Montaj Tesisi', 'Örnek Üretim Mah., Demo Cad. No: 24, Gölcük / Kocaeli', 'Aslı Yalçın'),
    ('Star Rafineri', 'star', 'YALOVA', 'Yalova Demo Pompa İstasyonu', 'Örnek Sanayi Mah., Bakım Sok. No: 8, Altınova / Yalova', 'Cem Öztürk'),
    ('Oyak-Renault', 'renault', 'BURSA', 'Nilüfer Demo İşleme Merkezi', 'Örnek Teknoloji Mah., Deneme Cad. No: 16, Nilüfer / Bursa', 'İrem Güneş'),
    ('Toyota Otomotiv', 'toyota', 'SAKARYA', 'Arifiye Demo Üretim Atölyesi', 'Örnek Sanayi Mah., Montaj Sok. No: 32, Arifiye / Sakarya', 'Onur Kılıç'),
    ('Arçelik', 'arcelik', 'TUZLA', 'Tuzla Demo Kalıp Atölyesi', 'Örnek Üretim Mah., Kalıp Sok. No: 6, Tuzla / İstanbul', 'Seda Acar'),
    ('TUSAŞ', 'tusas', 'TEKIRDAG', 'Çorlu Demo Hassas İşleme Tesisi', 'Örnek Teknoloji Mah., Deneme Cad. No: 18, Çorlu / Tekirdağ', 'Tolga Eren'),
    ('TPAO', 'tpao', 'SILIVRI', 'Silivri Demo Bakım Merkezi', 'Örnek Enerji Mah., Bakım Cad. No: 10, Silivri / İstanbul', 'Dilan Yılmaz'),
    ('ASELSAN', 'aselsan', 'PENDIK', 'Pendik Demo Elektronik Atölyesi', 'Örnek Teknoloji Mah., Kontrol Sok. No: 22, Pendik / İstanbul', 'Kerem Akın'),
    ('Mercedes-Benz Türk', 'mercedes', 'HADIMKOY', 'Hadımköy Demo Montaj Merkezi', 'Örnek Sanayi Mah., Deneme Cad. No: 40, Arnavutköy / İstanbul', 'Nazlı Demir'),
]

# Existing stable accounts retain passwords, ids, visits and authorization links.
TECHNICIANS = [
    ('technician@workbalance.test', 'Jamie Chen', 'Emre Yılmaz', 'BASE_A', 'Tuzla / İstanbul', 'CNC spindle diagnostics', '08:00', '17:00'),
    ('technician.b@workbalance.test', 'Morgan Reed · Technician B', 'Büşra Kaya', 'BASE_B', 'Darıca / Kocaeli', 'Hydraulic pressure systems', '07:30', '16:30'),
    ('technician.c@workbalance.test', 'Taylor Quinn · Technician C', 'Mert Aydın', 'BASE_C', 'Dilovası / Kocaeli', 'PLC and motion control', '08:00', '18:00'),
    ('report.technician@workbalance.test', 'Avery Stone', 'Zeynep Şahin', 'BASE_REPORT', 'Bursa / Bursa', 'Precision alignment', '07:00', '17:30'),
    ('coastal.technician@workbalance.test', 'Jordan Vale', 'Can Özdemir', 'BASE_COASTAL', 'Altınova / Yalova', 'Pump and valve maintenance', '07:00', '16:00'),
    ('elif.demir@workbalance.test', None, 'Elif Demir', 'BASE_ELIF', 'İzmit / Kocaeli', 'CNC condition monitoring', '08:30', '17:30'),
    ('ahmet.celik@workbalance.test', None, 'Ahmet Çelik', 'BASE_AHMET', 'Arifiye / Sakarya', 'Industrial electrical safety', '07:45', '16:45'),
    ('ece.koc@workbalance.test', None, 'Ece Koç', 'BASE_ECE', 'Çorlu / Tekirdağ', 'Hydraulic servo calibration', '08:15', '17:15'),
    ('burak.yildiz@workbalance.test', None, 'Burak Yıldız', 'BASE_BURAK', 'Pendik / İstanbul', 'Machine guarding inspection', '09:15', '18:15'),
    ('selin.aksoy@workbalance.test', None, 'Selin Aksoy', 'BASE_SELIN', 'Hadımköy / İstanbul', 'Automation fault diagnosis', '07:15', '16:15'),
]

# Fictional directed road-time estimates. Not GPS, routing or real company data.
POINTS = {'GEBZE': (4, 0), 'BASE_A': (3, 0), 'BASE_B': (4, 0), 'BASE_C': (5, 0),
    'BASE_REPORT': (3, -2), 'BASE_COASTAL': (4, -1), 'BASE_ELIF': (6, 0),
    'BASE_AHMET': (8, 0), 'BASE_ECE': (-2, 1), 'BASE_BURAK': (2, 0), 'BASE_SELIN': (0, 1),
    'KORFEZ': (5, 0), 'GOLCUK': (6, -1), 'YALOVA': (4, -1), 'BURSA': (3, -2),
    'SAKARYA': (8, 0), 'TUZLA': (3, 0), 'TEKIRDAG': (-2, 1), 'SILIVRI': (-1, 1),
    'PENDIK': (2, 0), 'HADIMKOY': (0, 1), 'IZMIR': (0, -8)}


def directed_matrix():
    matrix = {}
    for i, (origin, (x, y)) in enumerate(POINTS.items()):
        matrix[origin] = {}
        for j, (destination, (a, b)) in enumerate(POINTS.items()):
            matrix[origin][destination] = 0 if origin == destination else 10 + 22*abs(x-a) + 34*abs(y-b) + (7 if i > j else 3)
    # These unchanged physical legacy routes still support committed bookings.
    for origin, destinations in {
        'BASE_A': {'GEBZE': 30}, 'GEBZE': {'BASE_A': 35, 'BASE_B': 8, 'BASE_C': 25},
        'BASE_B': {'GEBZE': 5}, 'BASE_C': {'GEBZE': 20},
    }.items():
        matrix[origin].update(destinations)
    return matrix


def seed_demo_tr(db, password):
    seed_phase3(db, password)
    scheduling_lock(db)
    def add(cls, lookup, **values):
        item = db.scalar(select(cls).filter_by(**lookup))
        if item is None:
            item = cls(**lookup, **values); db.add(item); db.flush()
        return item
    def rename(item, old, new):
        if item.name == old:
            item.name = new

    manager = db.scalar(select(m.User).where(m.User.email == 'manager@workbalance.test'))
    admin = db.scalar(select(m.User).where(m.User.email == 'admin@workbalance.test'))
    rename(manager, 'Sam Taylor', 'Derya Erdem'); rename(admin, 'Alex Morgan', 'Oğuz Karaca')
    model = db.scalar(select(m.MachineModel).where(m.MachineModel.name == 'MX-500 CNC'))
    hydraulic = db.scalar(select(m.MachineModel).where(m.MachineModel.name == 'HP-200 Hydraulic Press'))
    if model.manufacturer == 'Meridian Machine Works (synthetic)': model.manufacturer = 'Örnek Makine Sanayi (Sentetik)'
    if hydraulic.manufacturer == 'Atlas Industrial (synthetic)': hydraulic.manufacturer = 'Örnek Hidrolik Sistemler (Sentetik)'
    original = db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference == 'SR-2026-0118'))
    template = db.get(m.ServiceTemplate, original.template_id)
    accounts, machines = [], []
    for i, (name, slug, code, site_name, address, contact) in enumerate(CUSTOMERS):
        email = ['customer@marmara.test', 'customer@aegean.test'][i] if i < 2 else f'customer.{slug}@workbalance.test'
        account = db.scalar(select(m.User).where(m.User.email == email))
        customer = db.get(m.Customer, account.customer_id) if account and account.role == 'CUSTOMER' else db.scalar(select(m.Customer).where(m.Customer.name == name))
        if customer and not customer.synthetic:
            raise RuntimeError(f'Refusing to update a non-demo customer: {name}')
        customer = customer or add(m.Customer, {'name': name}, synthetic=True)
        if i < 2:
            rename(customer, ['Marmara Manufacturing Ltd.', 'Aegean Packaging Ltd.'][i], name)
        if customer.name != name:
            raise RuntimeError('A legacy demo customer was customized; explicit reconciliation is required.')
        account = account or add(m.User, {'email': email}, name=contact, role='CUSTOMER', customer_id=customer.id, password_hash=hasher.hash(password))
        if account.role != 'CUSTOMER' or account.customer_id != customer.id:
            raise RuntimeError('Demo account key collides with a different account.')
        if i < 2:
            rename(account, ['Deniz Kaya', 'Robin Ellis'][i], contact)
        site = add(m.Site, {'customer_id': customer.id, 'name': site_name+' (Sentetik)'},
            address=address+' — Sentetik adres; gerçek şirket tesisi değildir.', location_code=code,
            timezone='Europe/Istanbul', service_region='MARMARA')
        machine = add(m.InstalledMachine, {'asset_tag': f'TR-CNC-{i+1:03d}'}, customer_id=customer.id,
            site_id=site.id, model_id=model.id, serial_number=f'SYN-TR-CNC-{i+1:03d}')
        if machine.customer_id != customer.id or machine.site_id != site.id or machine.model_id != model.id:
            raise RuntimeError('Demo machine key collides with existing ownership.')
        req = add(m.ServiceRequest, {'reference': f'SR-DEMO-TR-{i+1:03d}'}, customer_id=customer.id,
            machine_id=machine.id, model_id=model.id, template_id=template.id,
            template_snapshot={'name': template.name, 'version': template.version, 'fields': template.fields},
            summary=['İş mili titreşimi ve yatak sıcaklığı artışı', 'Takım değiştiricide konumlama hatası', 'Soğutma pompasında basınç kaybı',
                'Eksen sürücüsünde aralıklı takip hatası', 'Üretim hattında sensör kalibrasyonu', 'Kalıp bağlama ünitesinde hidrolik kaçak',
                'Hassas işleme sırasında yüzey dalgalanması', 'Valf grubunda basınç dengesizliği', 'Kontrol panosunda haberleşme kesintisi',
                'Montaj fikstüründe emniyet kilidi hatası'][i],
            description='Sentetik demo: vardiya kontrolünde sapma gözlendi. Ekipman güvenli konuma alındı; bakım incelemesi talep ediliyor.',
            answers={'fault_code': f'E{204+i}', 'machine_stopped': i % 2 == 0, 'operating_hours': 3200+i*147},
            customer_urgency=['HIGH', 'NORMAL', 'HIGH', 'NORMAL', 'CRITICAL'][i % 5], created_by=account.id)
        accounts.append(account); machines.append(machine)

    # Translate only exact known baseline values. User-created/edited text survives.
    for tag, old_name, new_name, old_address, new_address, code in [
        ('CNC-014', 'Gebze Production Facility', 'Gebze Demo Servis Yerleşkesi (Sentetik)',
            'Gebze Industrial Zone, Kocaeli, Türkiye (synthetic)', 'Örnek Sanayi Mah., Demo Sok. No: 14, Gebze / Kocaeli — Sentetik adres.', 'GEBZE'),
        ('CNC-028', 'Izmir Packaging Plant', 'İzmir Arşiv Demo Tesisi (Sentetik)',
            'Kemalpasa Industrial Zone, Izmir, Türkiye (synthetic)', 'Örnek Sanayi Mah., Demo Sok. No: 28, Kemalpaşa / İzmir — Sentetik arşiv adresi.', 'IZMIR'),
    ]:
        asset = db.scalar(select(m.InstalledMachine).where(m.InstalledMachine.asset_tag == tag))
        site = db.get(m.Site, asset.site_id)
        rename(site, old_name, new_name)
        if site.address == old_address: site.address = new_address
        if not site.location_code: site.location_code = code
        if not site.service_region: site.service_region = 'MARMARA' if code == 'GEBZE' else 'AEGEAN'
    for reference, old, new in [('SR-2026-0118', 'Spindle vibration / E204', 'İş mili titreşimi / E204'),
        ('SR-2026-0119', 'Intermittent coolant alarm / E108', 'Aralıklı soğutma alarmı / E108'),
        ('SR-SYNTHETIC-C-CONFLICT', 'Synthetic preventive maintenance for conflict scenario', 'Planlı koruyucu bakım — sentetik çakışma örneği')]:
        req = db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference == reference))
        if req and req.summary == old:
            req.summary = new
            req.description = 'Sentetik demo bakım kaydı; gerçek şirket operasyonunu temsil etmez.'
    for suffix, old, new in [
        ('01', 'Spindle alignment verified', 'İş mili hizalaması doğrulandı'),
        ('02', 'Replacement spindle bearing required', 'İş mili yatağı değişimi gerekiyor'),
        ('03', 'Coolant sensor calibration completed', 'Soğutma sensörü kalibrasyonu tamamlandı'),
        ('04', 'Production access unavailable', 'Üretim alanına erişim sağlanamadı'),
        ('05', 'Preventive spindle inspection', 'Koruyucu iş mili incelemesi'),
        ('06', 'Guard interlock adjustment verified', 'Emniyet kilidi ayarı doğrulandı'),
        ('07', 'Submitted report awaiting independent review', 'Servis raporu bağımsız inceleme bekliyor'),
        ('COASTAL-01', 'Specialist evidence sample with limited support', 'Sınırlı kanıt içeren uzman servis örneği'),
    ]:
        req = db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference == 'SR-SYN-P3-'+suffix))
        if req and req.summary == old:
            req.summary = new
            req.description = 'Sentetik geçmiş demo kaydı; orijinal doğrulanmış kanıtlar değişmeden korunur.'

    team = db.scalar(select(m.ServiceTeam).where(m.ServiceTeam.name == 'Marmara Service Operations'))
    profiles = []
    day = business_dates(m.now(), 'Europe/Istanbul')[-1]
    for i, (email, old_name, name, base, city, specialty, opening, closing) in enumerate(TECHNICIANS):
        user = add(m.User, {'email': email}, name=name, role='TECHNICIAN', password_hash=hasher.hash(password))
        if user.role != 'TECHNICIAN': raise RuntimeError('Demo technician key collides with a different role.')
        if user.name not in (old_name, name): raise RuntimeError('A demo technician was customized; explicit reconciliation is required.')
        if old_name: rename(user, old_name, name)
        profile = add(m.TechnicianProfile, {'user_id': user.id}, base_location=base, home_location=city+' (Sentetik başlangıç noktası)',
            service_region='MARMARA', timezone='Europe/Istanbul', work_hours={str(d): [opening, closing] for d in range(5)})
        # Existing calendars and active booking locations are retained; new profiles get distinct schedules.
        if profile.home_location in (None, 'Gebze (synthetic)', 'Synthetic historical field service base'):
            profile.home_location = city+' (Sentetik başlangıç noktası)'
        if not profile.base_location or profile.base_location == 'BASE_REPORT' and i == 4:
            profile.base_location = base
        baseline_hours = {str(d): ['08:00', '17:00'] for d in range(5)}
        if profile.work_hours == baseline_hours:
            proposed = {str(d): [opening, closing] for d in range(5)}
            future_bookings = list(db.scalars(select(m.Booking).where(m.Booking.technician_id == profile.id,
                m.Booking.status == 'CONFIRMED', m.Booking.ends_at >= m.now())))
            if all(opening <= b.starts_at.astimezone(zone(profile.timezone)).strftime('%H:%M') and
                b.ends_at.astimezone(zone(profile.timezone)).strftime('%H:%M') <= closing for b in future_bookings):
                profile.work_hours = proposed
        add(m.TechnicianTeam, {'technician_id': profile.id, 'team_id': team.id}) if i >= 5 else None
        skill = add(m.Skill, {'name': specialty+' · Demo TR'}, model_id=model.id if i % 2 == 0 else hydraulic.id)
        add(m.TechnicianSkill, {'technician_id': profile.id, 'skill_id': skill.id}, level=3+i % 3,
            verified_by=manager.id, verified_at=datetime(2026, 9, 1, tzinfo=zone('Europe/Istanbul')),
            certification=f'SYN-TR-{i+1:02d}-2026', valid_until=datetime(2027, (i % 10)+1, 20, tzinfo=zone('Europe/Istanbul')))
        # Explicit future availability avoids changing eligibility of committed legacy demonstrations.
        if i >= 3:
            future = day+timedelta(days=7+i)
            while future.weekday() >= 5: future += timedelta(days=1)
            add(m.Availability, {'technician_id': profile.id,
                'starts_at': utc(datetime.combine(future, time.fromisoformat(opening), tzinfo=zone('Europe/Istanbul'))),
                'ends_at': utc(datetime.combine(future, time.fromisoformat(closing), tzinfo=zone('Europe/Istanbul')))})
        profiles.append((user, profile))
    matrix = add(m.TravelMatrix, {'version': 'synthetic-marmara-tr-v1'},
        description='SYNTHETIC directed estimates for fictional Marmara demo sites and bases; not measured driving times.', minutes=directed_matrix())
    if matrix.minutes != directed_matrix(): raise RuntimeError('The demo matrix version was customized; publish a new version explicitly.')
    # Append Turkish source evidence; never rewrite existing events, feedback or snapshots.
    subject, profile = profiles[5]
    for index, (day_number, summary, outcome, reason, arrival, rating) in enumerate([
        (5, 'İş mili hizalaması doğrulandı', 'RESOLVED', None, 5, 5),
        (6, 'Yatak değişimi için yedek parça bekleniyor', 'UNRESOLVED', 'PARTS_REQUIRED', 8, 4),
        (7, 'Soğutma sensörü kalibrasyonu tamamlandı', 'RESOLVED', None, 75, 4),
        (8, 'Üretim alanına erişim sağlanamadı', 'UNRESOLVED', 'ACCESS_BLOCKED', 10, None),
        (9, 'Koruyucu iş mili bakımı tamamlandı', 'RESOLVED', None, None, None),
        (12, 'Emniyet kilidi ayarı doğrulandı', 'RESOLVED', None, 5, None),
    ]):
        _history(db, add, manager, accounts[0], subject, profile, machines[0], original,
            f'TR-{index+1:02d}', day_number, summary, outcome, reason, 'HIGH' if reason else 'STANDARD', arrival, True, rating,
            business={'description': 'Sentetik geçmiş servis kaydı; gerçek şirket veya çalışan verisi değildir.',
                'notes': summary+'. Ölçüm sonuçları ve kontrol listesi bakım formuna işlendi.',
                'evidence': 'Yedek parça tedariki bekleniyor; makine emniyete alındı.' if reason == 'PARTS_REQUIRED' else
                    'Müşteri üretim alanına erişim veremedi; işlem güvenli biçimde ertelendi.' if reason else 'Titreşim ve sıcaklık ölçümleri servis sınırları içinde doğrulandı.',
                'comment': 'Sentetik müşteri yorumu: servis açıklaması anlaşılır, bakım kaydı eksiksizdi.',
                'review_note': 'Sentetik servis bulguları ve kontrol sonuçları yönetici tarafından incelendi.',
                'location_code': 'KORFEZ'})
    db.flush()
    item, reused = generate(db, manager, profile.id, PERIOD_START, PERIOD_END, FORMULA_VERSION)
    if not reused:
        audit(db, manager, item, 'SYNTHETIC_REPORT_PREPARED', {'synthetic': True, 'fixture': 'demo-tr-v1'})
    db.commit()
    return {'customers': [c[0] for c in CUSTOMERS], 'technicians': [t[2] for t in TECHNICIANS],
        'report_subject_id': profile.id, 'report_id': item.id, 'matrix_version': matrix.version}


if __name__ == '__main__':
    password = os.getenv('DEMO_PASSWORD')
    if not password or len(password) < 12: raise SystemExit('Set DEMO_PASSWORD (at least 12 characters).')
    with SessionLocal() as db:
        print('Turkish synthetic demo prepared:', seed_demo_tr(db, password))
