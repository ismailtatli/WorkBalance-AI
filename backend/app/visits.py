"""Guarded service execution, independent manager verification, and follow-up."""
from sqlalchemy import select
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from . import models as m
from .services import audit
from .dispatch.policy import scheduling_lock, order_context
from .dispatch.eligibility import booking_feasibility, REASON_MESSAGES
from .presenters import plain
from .reporting.evidence import verification_evidence
from .concurrency import INTERNAL, check_version

UNRESOLVED_REASONS = {'PARTS_REQUIRED', 'SPECIALIST_REQUIRED', 'ACCESS_BLOCKED', 'FAULT_NOT_REPRODUCED', 'SAFETY_CONCERN'}


def get_visit(db, visit_id, user, lock=False):
    query = select(m.ServiceVisit).where(m.ServiceVisit.id == visit_id)
    visit = db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
    if not visit:
        raise HTTPException(404, 'Visit not found.')
    booking = db.get(m.Booking, visit.booking_id, populate_existing=lock)
    technician = db.get(m.TechnicianProfile, booking.technician_id)
    if user.role == 'TECHNICIAN' and technician.user_id != user.id:
        raise HTTPException(404, 'Visit not found.')
    if user.role not in ('TECHNICIAN', 'SERVICE_MANAGER', 'ADMINISTRATOR'):
        raise HTTPException(403, 'This action is not permitted for your role.')
    return visit, booking, db.get(m.WorkOrder, booking.work_order_id, populate_existing=lock)


def view(db, visit, user):
    booking = db.get(m.Booking, visit.booking_id)
    order = db.get(m.WorkOrder, booking.work_order_id)
    technician = db.get(m.TechnicianProfile, booking.technician_id)
    req, machine, site = order_context(db, order)
    from .attachments import can_read, manifest
    readable = can_read(db, user, booking)
    events = []
    for event in db.scalars(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == visit.id).order_by(m.ServiceEvent.id)):
        item = plain(event)
        if not readable:
            details = dict(item['details'])
            if event.action == 'EVIDENCE_ATTACHMENT_ADDED':
                details = {'restricted': True}
            details.pop('attachments', None)
            if isinstance(details.get('verified_evidence'), dict):
                details['verified_evidence'] = {k: v for k, v in details['verified_evidence'].items() if k != 'attachments'}
            item = {**item, 'details': details}
        events.append(item)
    return {**plain(visit), 'booking': plain(booking), 'work_order': plain(order), 'technician': db.get(m.User, technician.user_id).name,
            'machine': machine.asset_tag, 'summary': req.summary, 'site': site.name, 'site_timezone': site.timezone,
            'attachments': manifest(db, visit.id) if readable else [], 'can_view_attachments': readable,
            'can_upload_attachments': readable and user.role == 'TECHNICIAN' and visit.status in ('ON_SITE', 'RETURNED') and booking.status == 'CONFIRMED' and order.status == 'IN_SERVICE',
            'events': events}


def record_event(db, user, visit, action, details):
    db.add(m.ServiceEvent(visit_id=visit.id, actor_id=user.id, action=action, details=details))
    audit(db, user, visit, action, details)


def transition(db, user, visit_id, data, precondition=INTERNAL):
    scheduling_lock(db)
    visit, booking, order = get_visit(db, visit_id, user, True)
    if user.role != 'TECHNICIAN':
        raise HTTPException(403, 'Only the assigned technician can execute a visit.')
    check_version(visit, precondition)
    if booking.status != 'CONFIRMED' or order.status == 'CANCELLED':
        raise HTTPException(409, 'This booking is not active.')
    allowed = {'SCHEDULED': {'TRAVELING'}, 'TRAVELING': {'ON_SITE'}, 'ON_SITE': {'SUBMITTED'}, 'RETURNED': {'SUBMITTED'}}
    if data.status not in allowed.get(visit.status, set()):
        raise HTTPException(409, 'This visit transition is not allowed.')
    qualification_evidence = None
    operational_evidence = None
    if visit.status == 'SCHEDULED' and data.status == 'TRAVELING':
        reference = m.now()
        operational_evidence = booking_feasibility(db, booking, reference)
        reasons, required_until = operational_evidence['reasons'], operational_evidence['required_until']
        if reasons:
            raise HTTPException(409, {'reason': 'RESOURCE_FEASIBILITY_CHANGED' if operational_evidence['operational_reasons'] else 'QUALIFICATIONS_CHANGED',
                'reasons': reasons, 'message': 'Ziyaret başlatılamıyor: ' + ' '.join(REASON_MESSAGES[r] for r in reasons) + ' Servis yöneticisine başvurun.',
                'booking_id': booking.id, 'required_until': required_until})
        requirements = list(db.scalars(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == order.id)))
        qualification_evidence = jsonable_encoder({'checked_at': reference, 'required_until': required_until,
            'requirements': [plain(r) for r in requirements],
            'skills': [plain(db.get(m.TechnicianSkill, (booking.technician_id, r.skill_id))) for r in requirements]})
    if data.status == 'SUBMITTED':
        if not data.notes or len(data.notes.strip()) < 10:
            raise HTTPException(422, 'Service notes must contain at least ten characters.')
        if not data.outcome:
            raise HTTPException(422, 'A service outcome is required.')
        required = order.checklist
        if set(data.checklist_results) != set(required) or any(type(v) is not bool for v in data.checklist_results.values()):
            raise HTTPException(422, 'Complete every required checklist item with a boolean result.')
        if data.outcome == 'RESOLVED' and not all(data.checklist_results.values()):
            raise HTTPException(422, 'Resolved visits require every checklist check to pass.')
        if data.outcome == 'UNRESOLVED' and (data.unresolved_reason not in UNRESOLVED_REASONS or not data.evidence or len(data.evidence.strip()) < 10):
            raise HTTPException(422, 'Unresolved visits require a supported reason and evidence of at least ten characters.')
        visit.notes, visit.checklist_results, visit.outcome = data.notes, data.checklist_results, data.outcome
        visit.unresolved_reason = data.unresolved_reason if data.outcome == 'UNRESOLVED' else None
        visit.evidence = data.evidence
        visit.completed_at = m.now()
        order.status = 'AWAITING_REVIEW'
    elif data.status in ('TRAVELING', 'ON_SITE'):
        order.status = 'IN_SERVICE'
    previous = visit.status
    visit.status = data.status
    details = {'from': previous, 'to': data.status, 'outcome': visit.outcome, 'notes': data.notes, 'checklist_results': data.checklist_results, 'reason': visit.unresolved_reason, 'evidence': data.evidence}
    if data.status == 'SUBMITTED':
        from .attachments import manifest
        details['attachments'] = manifest(db, visit.id)
    if qualification_evidence is not None:
        details['qualification_evidence'] = qualification_evidence
        details['operational_evidence'] = operational_evidence
    record_event(db, user, visit, 'VISIT_' + data.status, details)
    db.commit()
    return visit


def verify_visit(db, user, visit_id, data, precondition=INTERNAL):
    scheduling_lock(db)
    visit, booking, order = get_visit(db, visit_id, user, True)
    if user.role not in ('SERVICE_MANAGER', 'ADMINISTRATOR'):
        raise HTTPException(403, 'Only managers can verify visits.')
    if db.get(m.TechnicianProfile, booking.technician_id).user_id == user.id:
        raise HTTPException(403, 'Kendi servis kaydınızı inceleyemez veya doğrulayamazsınız.')
    check_version(visit, precondition)
    if visit.status != 'SUBMITTED' or order.status != 'AWAITING_REVIEW':
        raise HTTPException(409, 'Only submitted visits awaiting review can be verified.')
    from .attachments import can_read
    if db.scalar(select(m.VisitAttachment.id).where(m.VisitAttachment.visit_id == visit.id).limit(1)) and not can_read(db, user, booking):
        raise HTTPException(403, 'Ekli kanıtları incelemek için ilgili ekip kanıt erişim izni gereklidir.')
    if data.decision == 'RETURN':
        visit.status = 'RETURNED'
        order.status = 'IN_SERVICE'
        record_event(db, user, visit, 'VISIT_RETURNED', {'reason': data.note})
    else:
        if not visit.outcome or not visit.notes or set(visit.checklist_results) != set(order.checklist):
            raise HTTPException(409, 'The submitted visit is incomplete.')
        visit.status, visit.verified_by, visit.verified_at = 'VERIFIED', user.id, m.now()
        booking.status = 'COMPLETED'
        if visit.outcome == 'RESOLVED':
            if not all(visit.checklist_results.values()):
                raise HTTPException(409, 'Required closure checks have not passed.')
            order.status = 'CLOSED'
        else:
            if visit.unresolved_reason not in UNRESOLVED_REASONS or not visit.evidence:
                raise HTTPException(409, 'Unresolved evidence is missing.')
            order.status = 'FOLLOW_UP_REQUIRED'
            order.scheduling_reason = 'FOLLOW_UP_WINDOW_REQUIRED'
        record_event(db, user, visit, 'VISIT_VERIFIED', {'reason': data.note, 'outcome': visit.outcome, 'verifier_role': user.role, 'verified_evidence': verification_evidence(db, visit, booking, order)})
    audit(db, user, order, 'WORK_ORDER_' + order.status, {'visit_id': visit.id, 'reason': data.note})
    db.commit()
    return visit


def cancel_visit(db, user, visit_id, note, precondition=INTERNAL):
    scheduling_lock(db)
    visit, booking, order = get_visit(db, visit_id, user, True)
    if user.role not in ('SERVICE_MANAGER', 'ADMINISTRATOR'):
        raise HTTPException(403, 'Only managers can cancel bookings.')
    check_version(visit, precondition)
    if visit.status not in ('SCHEDULED', 'TRAVELING', 'ON_SITE', 'RETURNED'):
        raise HTTPException(409, 'This visit cannot be cancelled.')
    before = visit.status
    visit.status, booking.status = 'CANCELLED', 'CANCELLED'
    order.status, order.scheduling_reason = 'FOLLOW_UP_REQUIRED', 'BOOKING_CANCELLED'
    record_event(db, user, visit, 'VISIT_CANCELLED', {'from': before, 'reason': note})
    audit(db, user, order, 'FOLLOW_UP_REQUIRED', {'visit_id': visit.id, 'reason': note})
    db.commit()
    return visit


def cancel_order(db, user, order_id, note, precondition=INTERNAL):
    scheduling_lock(db)
    order = db.scalar(select(m.WorkOrder).where(m.WorkOrder.id == order_id).with_for_update().execution_options(populate_existing=True))
    if not order:
        raise HTTPException(404, 'Work order not found.')
    if user.role not in ('SERVICE_MANAGER', 'ADMINISTRATOR'):
        raise HTTPException(403, 'Only managers can cancel work orders.')
    # Terminal retries preserve the existing no-op cancellation contract.
    if order.status == 'CANCELLED':
        return order
    check_version(order, precondition)
    if order.status in ('CLOSED', 'AWAITING_REVIEW'):
        raise HTTPException(409, 'Closed orders cannot be cancelled; submitted evidence must be reviewed first.')
    for booking in db.scalars(select(m.Booking).where(m.Booking.work_order_id == order.id, m.Booking.status == 'CONFIRMED')):
        visit = db.scalar(select(m.ServiceVisit).where(m.ServiceVisit.booking_id == booking.id))
        if visit:
            if visit.status == 'SUBMITTED':
                raise HTTPException(409, 'Review the submitted service evidence before cancelling this order.')
            before = visit.status
            visit.status = 'CANCELLED'
            record_event(db, user, visit, 'VISIT_CANCELLED', {'from': before, 'reason': note})
        booking.status = 'CANCELLED'
    before = order.status
    order.status, order.scheduling_reason = 'CANCELLED', None
    audit(db, user, order, 'WORK_ORDER_CANCELLED', {'from': before, 'to': 'CANCELLED', 'reason': note})
    db.commit()
    return order
