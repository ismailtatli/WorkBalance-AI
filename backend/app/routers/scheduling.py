from fastapi import APIRouter, Depends, HTTPException, Header
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select, delete
from sqlalchemy.orm import Session
from .. import models as m, visits
from ..db import get_db
from ..security import staff, roles
from ..services import audit
from ..presenters import plain
from ..dispatch import schemas as s
from ..dispatch.policy import scheduling_lock, order_context, overlaps
from ..dispatch.eligibility import booking_duty_interval, qualification_attention
from ..dispatch.engine import run_dispatch, run_view
from ..dispatch.booking import BookingValidator
from ..dispatch.resources import save_resource
from ..dispatch import replanning
from ..concurrency import check_version
from sqlalchemy.orm.attributes import flag_modified

router = APIRouter(prefix='/api')
field_access = roles('ADMINISTRATOR', 'SERVICE_MANAGER', 'TECHNICIAN')


def exists(db, cls, id):
    obj = db.get(cls, id, populate_existing=True)
    if not obj:
        raise HTTPException(404, "Kayıt bulunamadı veya bu kayda erişiminiz yok.")
    return obj


def save(db, user, obj, values, action):
    for key, value in values.items():
        setattr(obj, key, value)
    db.add(obj)
    audit(db, user, obj, action, {'fields': list(values)})
    db.commit()
    return plain(obj)

@router.get('/technicians')
def technicians(user=Depends(field_access), db: Session = Depends(get_db)):
    query = select(m.TechnicianProfile).order_by(m.TechnicianProfile.id)
    if user.role == 'TECHNICIAN':
        query = query.where(m.TechnicianProfile.user_id == user.id)
    return [{**plain(t), 'name': db.get(m.User, t.user_id).name,
        'skills': [{**plain(a), 'name': db.get(m.Skill, a.skill_id).name} for a in db.scalars(select(m.TechnicianSkill).where(m.TechnicianSkill.technician_id == t.id))],
        'availability': [plain(a) for a in db.scalars(select(m.Availability).where(m.Availability.technician_id == t.id).order_by(m.Availability.starts_at))],
        'leave': [plain(a) for a in db.scalars(select(m.TechnicianLeave).where(m.TechnicianLeave.technician_id == t.id).order_by(m.TechnicianLeave.starts_at))]}
        for t in db.scalars(query)]

@router.get('/technician-users')
def technician_users(user=Depends(staff), db: Session = Depends(get_db)):
    return [{'id': u.id, 'name': u.name} for u in db.scalars(select(m.User).where(m.User.role == 'TECHNICIAN', m.User.active == True).order_by(m.User.id))]

@router.post('/technicians', status_code=201)
def add_technician(data: s.TechnicianCreate, user=Depends(staff), db: Session = Depends(get_db)):
    scheduling_lock(db)
    account = exists(db, m.User, data.user_id)
    if account.role != 'TECHNICIAN' or not account.active:
        raise HTTPException(422, "Etkin bir teknisyen hesabı seçin.")
    return save(db, user, m.TechnicianProfile(), data.model_dump(), 'TECHNICIAN_CREATED')

@router.put('/technicians/{id}')
def update_technician(id: int, data: s.TechnicianInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    scheduling_lock(db)
    technician = exists(db, m.TechnicianProfile, id)
    check_version(technician, if_match)
    values = data.model_dump()
    if 'holiday_work_dates' not in data.model_fields_set:
        values.pop('holiday_work_dates')  # Older clients must not revoke explicit approvals.
    return save_resource(db, user, technician, values, 'TECHNICIAN_UPDATED', technician_id=id)


@router.get('/scheduling/calendar')
def calendar(user=Depends(staff), db: Session = Depends(get_db)):
    record = db.get(m.SchedulingCalendar, 1)
    return plain(record) if record else {'id': 1, 'holidays': [], 'version': 0}


@router.put('/scheduling/calendar')
def update_calendar(data: s.CalendarInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    scheduling_lock(db)
    record = db.scalar(select(m.SchedulingCalendar).where(m.SchedulingCalendar.id == 1).with_for_update().execution_options(populate_existing=True))
    check_version(record, if_match)
    if record and record.holidays == data.holidays:
        return plain(record)
    values = data.model_dump()
    if not record:
        record = m.SchedulingCalendar()
        values['id'] = 1
    return save_resource(db, user, record, values, 'HOLIDAY_CALENDAR_UPDATED')

@router.get('/skills')
def skills(user=Depends(field_access), db: Session = Depends(get_db)):
    return [plain(x) for x in db.scalars(select(m.Skill).order_by(m.Skill.name))]

@router.post('/skills', status_code=201)
def add_skill(data: s.SkillInput, user=Depends(staff), db: Session = Depends(get_db)):
    scheduling_lock(db)
    exists(db, m.MachineModel, data.model_id)
    return save(db, user, m.Skill(), data.model_dump(), 'SKILL_CREATED')

@router.put('/technicians/{id}/skills')
def set_skill(id: int, data: s.SkillAssignment, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    scheduling_lock(db)
    technician = exists(db, m.TechnicianProfile, id)
    exists(db, m.Skill, data.skill_id)
    existing = db.get(m.TechnicianSkill, (id, data.skill_id), populate_existing=True)
    check_version(existing, if_match)
    reference = m.now()
    previous_attention = qualification_attention(db, id, data.skill_id, reference, include_operational=True)
    before = jsonable_encoder(plain(existing)) if existing else None
    skill = existing or m.TechnicianSkill(technician_id=id, skill_id=data.skill_id)
    values = data.model_dump(exclude={'verified'})
    values.update(verified_by=user.id if data.verified else None, verified_at=reference if data.verified else None)
    for key, value in values.items():
        setattr(skill, key, value)
    db.add(skill); db.flush()
    attention = qualification_attention(db, id, data.skill_id, reference, include_operational=True)
    # Composite-key entities are audited against their owning technician.
    audit(db, user, technician, 'TECHNICIAN_SKILL_UPDATED', {
        'skill_id': data.skill_id, 'level': data.level, 'verified': data.verified,
        'before': before, 'after': jsonable_encoder(plain(skill)),
        'previous_attention': previous_attention, 'affected_bookings': attention})
    previous = {row['booking_id']: row for row in previous_attention}
    current = {row['booking_id']: row for row in attention}
    for booking_id in sorted(previous.keys() | current.keys()):
        row = current.get(booking_id) or previous[booking_id]
        visits.record_event(db, user, db.get(m.ServiceVisit, row['visit_id']), 'QUALIFICATIONS_CHANGED', {
            'skill_id': data.skill_id, 'booking_id': booking_id,
            'before_reasons': previous.get(booking_id, {}).get('reasons', []),
            'reasons': current.get(booking_id, {}).get('reasons', []),
            'checked_at': reference.isoformat(), 'required_until': row['required_until']})
    db.commit()
    return {**plain(skill), 'affected_bookings': attention}

@router.post('/technicians/{id}/availability', status_code=201)
def add_availability(id: int, data: s.Interval, user=Depends(staff), db: Session = Depends(get_db)):
    scheduling_lock(db); exists(db, m.TechnicianProfile, id)
    return save(db, user, m.Availability(technician_id=id), data.model_dump(), 'AVAILABILITY_ADDED')

@router.post('/technicians/{id}/leave', status_code=201)
def add_leave(id: int, data: s.LeaveInput, user=Depends(staff), db: Session = Depends(get_db)):
    scheduling_lock(db); exists(db, m.TechnicianProfile, id)
    # Planned leave cannot silently invalidate confirmed service/travel duties.
    for booking in db.scalars(select(m.Booking).where(m.Booking.technician_id == id, m.Booking.status == 'CONFIRMED')):
        duty_start, duty_end = booking_duty_interval(db, booking)
        if overlaps(duty_start, duty_end, data.starts_at, data.ends_at):
            raise HTTPException(409, "Servis veya yol süresiyle çakışan izni kaydetmeden önce onaylı rezervasyonu iptal edin veya güvenli biçimde yeniden atayın.")
    return save(db, user, m.TechnicianLeave(technician_id=id), data.model_dump(), 'LEAVE_ADDED')

@router.delete('/availability/{id}', status_code=204)
def delete_availability(id: int, user=Depends(staff), db: Session = Depends(get_db)):
    scheduling_lock(db); record = exists(db, m.Availability, id)
    if db.scalar(select(m.Booking.id).where(m.Booking.technician_id == record.technician_id, m.Booking.status == 'CONFIRMED', m.Booking.starts_at < record.ends_at, m.Booking.ends_at > record.starts_at)):
        raise HTTPException(409, "Bu aralık onaylı bir rezervasyonda kullanılıyor. Önce rezervasyonu iptal edin veya yeniden atayın.")
    audit(db, user, record, 'AVAILABILITY_REMOVED', {}); db.delete(record); db.commit()

@router.delete('/leave/{id}', status_code=204)
def delete_leave(id: int, user=Depends(staff), db: Session = Depends(get_db)):
    scheduling_lock(db); record = exists(db, m.TechnicianLeave, id)
    audit(db, user, record, 'LEAVE_REMOVED', {}); db.delete(record); db.commit()

@router.put('/sites/{id}/location')
def set_location(id: int, data: s.SiteLocationInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    scheduling_lock(db)
    site = exists(db, m.Site, id)
    check_version(site, if_match)
    return save_resource(db, user, site, data.model_dump(), 'SITE_LOCATION_UPDATED')

@router.get('/travel-matrices')
def matrices(user=Depends(staff), db: Session = Depends(get_db)):
    return [plain(x) for x in db.scalars(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()))]

@router.post('/travel-matrices', status_code=201)
def publish_matrix(data: s.MatrixInput, user=Depends(staff), db: Session = Depends(get_db)):
    scheduling_lock(db)
    return save_resource(db, user, m.TravelMatrix(), data.model_dump(), 'TRAVEL_MATRIX_PUBLISHED')

@router.get('/scheduling/orders')
def scheduling_orders(user=Depends(staff), db: Session = Depends(get_db)):
    results = []
    for order in db.scalars(select(m.WorkOrder).order_by(m.WorkOrder.id.desc())):
        req, machine, site = order_context(db, order)
        requirements = [plain(r) for r in db.scalars(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == order.id))]
        results.append({**plain(order), 'summary': req.summary, 'manager_priority': req.manager_priority,
            'machine': machine.asset_tag, 'site': plain(site), 'requirements': requirements})
    return results


@router.get('/scheduling/qualification-attention')
def qualification_review(user=Depends(staff), db: Session = Depends(get_db)):
    scheduling_lock(db)
    return [{**row, 'visit': visits.view(db, db.get(m.ServiceVisit, row['visit_id']), user)}
        for row in qualification_attention(db, include_operational=True)]

@router.put('/work-orders/{id}/planning')
def plan(id: int, data: s.PlanningInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    scheduling_lock(db)
    order = exists(db, m.WorkOrder, id)
    check_version(order, if_match)
    if order.status not in ('OPEN', 'FOLLOW_UP_REQUIRED'):
        raise HTTPException(409, "Yalnızca açık veya takip gereken iş emirleri planlanabilir.")
    req, _, _ = order_context(db, order)
    for required in data.requirements:
        skill = exists(db, m.Skill, required.skill_id)
        if skill.model_id != req.model_id:
            raise HTTPException(422, "Zorunlu beceriler makine modeliyle eşleşmelidir.")
    if db.scalar(select(m.Booking.id).where(m.Booking.work_order_id == id)) and data.checklist != order.checklist:
        raise HTTPException(422, "Takipte özgün iş emri kontrol listesi korunmalıdır.")
    mandatory = list(db.scalars(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == id)))
    proposed = {r.skill_id: r for r in data.requirements}
    if any(r.skill_id not in proposed or proposed[r.skill_id].min_level < r.min_level or (r.requires_certificate and not proposed[r.skill_id].requires_certificate) for r in mandatory):
        raise HTTPException(422, "Planlama, zorunlu iş emri gereksinimlerini azaltamaz veya kaldıramaz.")
    db.execute(delete(m.SkillRequirement).where(m.SkillRequirement.work_order_id == id))
    for required in data.requirements:
        db.add(m.SkillRequirement(work_order_id=id, **required.model_dump()))
    for key, value in data.model_dump(exclude={'requirements'}).items():
        setattr(order, key, value)
    order.scheduling_reason = None
    # Requirement-only edits also invalidate a previously viewed planning form.
    flag_modified(order, 'checklist')
    audit(db, user, order, 'PLANNING_CONFIRMED', {'window_start': data.appointment_start.isoformat(), 'window_end': data.appointment_end.isoformat(), 'duration_minutes': data.duration_minutes, 'requirements': [r.model_dump() for r in data.requirements]})
    db.commit()
    # No second manager click is required: planning immediately dispatches and books.
    run = run_dispatch(db, user, [id], automatic=True)
    return run_view(db, run)

@router.post('/dispatch/runs', status_code=201)
def dispatch(data: s.DispatchInput, user=Depends(staff), db: Session = Depends(get_db)):
    return run_view(db, run_dispatch(db, user, data.work_order_ids, data.method, data.automatic_booking, data.timeout_seconds))

@router.get('/dispatch/runs')
def runs(user=Depends(staff), db: Session = Depends(get_db)):
    return [{k: v for k, v in plain(r).items() if k != 'input_snapshot'} for r in db.scalars(select(m.DispatchRun).order_by(m.DispatchRun.id.desc()).limit(100))]

@router.get('/dispatch/runs/{id}')
def run_detail(id: int, user=Depends(staff), db: Session = Depends(get_db)):
    return run_view(db, exists(db, m.DispatchRun, id))

@router.post('/dispatch/candidates/{id}/override')
def override(id: int, data: s.ReasonInput, user=Depends(staff), db: Session = Depends(get_db)):
    candidate = exists(db, m.DispatchCandidate, id)
    run = exists(db, m.DispatchRun, candidate.run_id)
    audit(db, user, run, 'MANAGER_OVERRIDE_REQUESTED', {'candidate_id': candidate.id, 'reason': data.note})
    bookings = BookingValidator(db).book(run, [candidate], user, data.note)
    db.commit()
    if not bookings:
        raise HTTPException(409, {'reason': candidate.booking_reason, 'message': 'Yönetici seçimi bağımsız rezervasyon doğrulamasından geçemedi.'})
    return plain(bookings[0])

@router.get('/visits')
def visit_list(user=Depends(field_access), db: Session = Depends(get_db)):
    query = select(m.ServiceVisit).join(m.Booking).join(m.TechnicianProfile)
    if user.role == 'TECHNICIAN':
        query = query.where(m.TechnicianProfile.user_id == user.id)
    return [visits.view(db, visit, user) for visit in db.scalars(query.order_by(m.Booking.starts_at.desc()).limit(500))]

@router.get('/visits/{id}')
def visit_detail(id: int, user=Depends(field_access), db: Session = Depends(get_db)):
    visit, _, _ = visits.get_visit(db, id, user)
    return visits.view(db, visit, user)

@router.post('/visits/{id}/transition')
def change_visit(id: int, data: s.VisitUpdate, user=Depends(field_access), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    return visits.view(db, visits.transition(db, user, id, data, if_match), user)

@router.post('/visits/{id}/verify')
def verify_visit(id: int, data: s.VerificationInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    return visits.view(db, visits.verify_visit(db, user, id, data, if_match), user)

@router.post('/visits/{id}/cancel')
def cancel(id: int, data: s.ReasonInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    return visits.view(db, visits.cancel_visit(db, user, id, data.note, if_match), user)


@router.post('/visits/{id}/replanning-options')
def replanning_options(id: int, data: s.ReplanningInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    return replanning.propose(db, user, id, data, if_match)


@router.post('/visits/{id}/replace')
def replace_booking(id: int, data: s.ReplacementInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    return replanning.replace(db, user, id, data, if_match)

@router.post('/work-orders/{id}/cancel')
def cancel_order(id: int, data: s.ReasonInput, user=Depends(staff), db: Session = Depends(get_db), if_match: str = Header(default=None)):
    return plain(visits.cancel_order(db, user, id, data.note, if_match))
