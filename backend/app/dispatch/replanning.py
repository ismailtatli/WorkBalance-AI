"""Manager proposals leave the original booking intact; replacement commits once."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.attributes import flag_modified
from .. import models as m, visits
from ..concurrency import check_version
from ..presenters import plain
from ..services import audit
from .policy import POLICY, snapshot, scheduling_lock, order_context, working_interval_for
from .eligibility import enumerate_candidates, booking_feasibility, REASON_MESSAGES
from .optimizer import solve_cp_sat, metrics
from .booking import BookingValidator

MESSAGES = {**REASON_MESSAGES, 'APPOINTMENT_WINDOW': 'Slot planlama aralığına sığmıyor.',
    'START_IN_PAST': 'Geçmişte başlayan bir slot seçilemez.', 'SERVICE_DURATION': 'Servis süresi iş emriyle uyuşmuyor.',
    'OUTSIDE_PLANNING_HORIZON': 'Slot iki iş günlük planlama ufkunun dışında.',
    'NOT_AVAILABLE': 'Teknisyenin uygunluk kaydı bu aralığı kapsamıyor.',
    'INSUFFICIENT_TRAVEL_LEAD_TIME': 'Slot başlangıcına ulaşmak için yeterli yol süresi kalmadı.',
    'ORDER_ALREADY_BOOKED': 'İş emrinin başka bir onaylı rezervasyonu var.',
    'INVALID_REPLACEMENT': 'Rezervasyon artık değiştirilemez.', 'INVALID_CANDIDATE': 'Önerilen atama geçerli değil.',
    'WORK_ORDER_NOT_DISPATCHABLE': 'İş emri planlamaya uygun değil.', 'PRIORITY_NOT_CONFIRMED': 'Talep önceliği onaylanmamış.',
    'MISSING_APPOINTMENT_WINDOW': 'İş emrinin planlama aralığı eksik.'}


def conflict(reasons, message='Atama değiştirilemedi. '):
    raise HTTPException(409, {'reason': 'REPLANNING_CONFLICT', 'reasons': reasons,
        'message': message + ' '.join(MESSAGES.get(reason, 'Uygun alternatif bulunamadı.') for reason in reasons)})


def guard(db, actor, visit_id):
    if actor.role not in ('SERVICE_MANAGER', 'ADMINISTRATOR'):
        raise HTTPException(403, 'Atama değişikliğini yalnızca servis yöneticisi veya sistem yöneticisi yapabilir.')
    scheduling_lock(db)
    visit, booking, order = visits.get_visit(db, visit_id, actor, True)
    booking = db.scalar(select(m.Booking).where(m.Booking.id == booking.id).with_for_update().execution_options(populate_existing=True))
    order = db.scalar(select(m.WorkOrder).where(m.WorkOrder.id == order.id).with_for_update().execution_options(populate_existing=True))
    return visit, booking, order


def editable(visit, booking, order):
    if visit.status != 'SCHEDULED' or booking.status != 'CONFIRMED' or order.status != 'SCHEDULED':
        conflict(['INVALID_REPLACEMENT'], 'Yalnızca başlamamış, onaylı ziyaretler değiştirilebilir. ')


def planned(order, start, end):
    # A detached planning view never changes the persisted order during preview.
    if not start or not end or end - start < timedelta(minutes=order.duration_minutes):
        raise HTTPException(422, 'Planlama aralığı servis süresinin tamamını kapsamalıdır.')
    return SimpleNamespace(**{**plain(order), 'status': 'OPEN', 'appointment_start': start, 'appointment_end': end})


def propose(db, actor, visit_id, data, precondition):
    visit, booking, order = guard(db, actor, visit_id)
    check_version(visit, precondition)
    check_version(order, f'"{data.work_order_version}"')
    editable(visit, booking, order)
    proposed = planned(order, data.appointment_start or order.appointment_start, data.appointment_end or order.appointment_end)
    reference = m.now()
    context = {'visit_id': visit.id, 'booking_id': booking.id, 'visit_version': visit.version,
        'work_order_id': order.id, 'work_order_version': order.version,
        'appointment_start': proposed.appointment_start.isoformat(), 'appointment_end': proposed.appointment_end.isoformat()}
    evidence, input_hash = snapshot(db, reference, context)
    candidates = enumerate_candidates(db, [proposed], reference, exclude_booking_id=booking.id)
    candidates = [c for c in candidates if not (c['eligible'] and c['technician_id'] == booking.technician_id
        and c['starts_at'] == booking.starts_at and c['ends_at'] == booking.ends_at)]
    eligible = [c for c in candidates if c['eligible']]
    selected, status, stages = solve_cp_sat(db, eligible, timeout_seconds=2.0)
    fallback = status != 'OPTIMAL' or any(stage == 'UNKNOWN' for stage in stages)
    if fallback:
        # Single-order equivalent of the existing earliest-feasible fallback.
        selected = sorted(eligible, key=lambda c: (c['starts_at'], c['technician_id']))[:1]
    run = m.DispatchRun(actor_id=actor.id, method='B4_CP_SAT', policy_version=POLICY, input_snapshot=evidence,
        input_hash=input_hash, solver_status=status, stage_statuses=stages, selected_options=[],
        comparisons={'B4_CP_SAT': metrics(selected)}, fallback_used=fallback)
    db.add(run); db.flush()
    selected_keys = {(c['technician_id'], c['starts_at']) for c in selected}
    chosen = []
    for candidate in candidates:
        row = m.DispatchCandidate(run_id=run.id, input_hash=input_hash, policy_version=POLICY,
            selected=(candidate['technician_id'], candidate['starts_at']) in selected_keys,
            **{key: value for key, value in candidate.items() if key not in ('priority', 'location_code')})
        db.add(row); db.flush()
        if row.selected:
            chosen.append(row.id)
    run.selected_options = chosen
    audit(db, actor, run, 'REPLANNING_PROPOSED', context)
    db.commit()
    technicians = {t.id: db.get(m.User, t.user_id).name for t in db.scalars(select(m.TechnicianProfile))}
    return {'run_id': run.id, 'solver_status': status, 'fallback_used': fallback, 'visit_version': visit.version,
        'work_order_version': order.version, 'options': [{**plain(c), 'technician': technicians[c.technician_id]}
            for c in db.scalars(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == run.id, m.DispatchCandidate.eligible == True).order_by(m.DispatchCandidate.starts_at, m.DispatchCandidate.technician_id))]}


def old_neighbors(db, booking):
    tech = db.get(m.TechnicianProfile, booking.technician_id)
    shift = working_interval_for(tech, booking.starts_at)
    peers = [b for b in db.scalars(select(m.Booking).where(m.Booking.technician_id == tech.id,
        m.Booking.id != booking.id, m.Booking.status.in_(['CONFIRMED', 'COMPLETED'])))
        if (working_interval_for(tech, b.starts_at) == shift if shift else abs((b.starts_at-booking.starts_at).total_seconds()) < 86400)]
    return [b for b in (max((b for b in peers if b.ends_at <= booking.starts_at), key=lambda b: b.ends_at, default=None),
        min((b for b in peers if b.starts_at >= booking.ends_at), key=lambda b: b.starts_at, default=None)) if b]


def replace(db, actor, visit_id, data, precondition):
    visit, booking, order = guard(db, actor, visit_id)
    # Only an exact retry of a recorded replacement bypasses the old visit's
    # now-incremented version. It never reactivates or changes either visit.
    previous = db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == visit.id,
        m.ServiceEvent.action == 'BOOKING_REPLACED'))
    if previous:
        details = previous.details
        check_version(SimpleNamespace(version=details['visit_version']), precondition)
        if details['candidate_id'] != data.candidate_id or details['work_order_version'] != data.work_order_version or details['note'] != data.note:
            conflict(['INVALID_REPLACEMENT'])
        return visits.view(db, db.get(m.ServiceVisit, details['new_visit_id']), actor)
    check_version(visit, precondition)
    check_version(order, f'"{data.work_order_version}"')
    editable(visit, booking, order)
    candidate = db.get(m.DispatchCandidate, data.candidate_id, populate_existing=True)
    run = db.get(m.DispatchRun, candidate.run_id, populate_existing=True) if candidate else None
    context = run.input_snapshot.get('replacement', {}) if run else {}
    if (not candidate or not candidate.eligible or context.get('visit_id') != visit.id
        or context.get('booking_id') != booking.id or context.get('visit_version') != visit.version
        or context.get('work_order_version') != order.version or candidate.input_hash != run.input_hash
        or candidate.policy_version != POLICY):
        conflict(['INVALID_CANDIDATE'])
    if BookingValidator(db).freshness(run):
        raise HTTPException(409, 'Önerinin süresi dolmuş veya kaynaklar değişmiş. Alternatifleri yeniden hesaplayın.')
    proposed = planned(order, datetime.fromisoformat(context['appointment_start']), datetime.fromisoformat(context['appointment_end']))
    reasons = BookingValidator(db).validate_replacement(candidate, booking, proposed, m.now())
    if reasons:
        conflict(reasons)
    neighbors = old_neighbors(db, booking)
    before = jsonable_encoder({'booking': plain(booking), 'appointment_start': order.appointment_start, 'appointment_end': order.appointment_end})
    try:
        with db.begin_nested():
            # Release and insert are invisible outside this transaction; any
            # constraint/audit failure restores the original confirmed record.
            booking.status, visit.status = 'CANCELLED', 'CANCELLED'
            db.flush()
            site = order_context(db, order)[2]
            new_booking = m.Booking(work_order_id=order.id, technician_id=candidate.technician_id,
                starts_at=candidate.starts_at, ends_at=candidate.ends_at, location_code=site.location_code,
                status='CONFIRMED', dispatch_run_id=run.id, candidate_id=candidate.id)
            db.add(new_booking); db.flush()
            new_visit = m.ServiceVisit(booking_id=new_booking.id, status='SCHEDULED')
            db.add(new_visit); db.flush()
            # Removing a stop must not break the former technician's newly
            # adjacent service/travel duties. Qualification changes elsewhere
            # are not reclassified; only operational feasibility is checked.
            for neighbor in neighbors:
                reasons = booking_feasibility(db, neighbor)['operational_reasons']
                if reasons:
                    conflict(reasons, 'Eski teknisyenin komşu rezervasyonu uygun kalmıyor. ')
            order.appointment_start, order.appointment_end = proposed.appointment_start, proposed.appointment_end
            order.scheduling_reason = None
            flag_modified(order, 'checklist')
            candidate.booking_reason = 'BOOKED'
            details = {**context, 'candidate_id': candidate.id, 'new_booking_id': new_booking.id, 'new_visit_id': new_visit.id,
                'note': data.note, 'reason': data.note, 'from': 'SCHEDULED', 'to': 'CANCELLED',
                'before': before, 'after': jsonable_encoder(plain(new_booking)), 'dispatch_run_id': run.id, 'policy_version': POLICY}
            visits.record_event(db, actor, visit, 'BOOKING_REPLACED', details)
            visits.record_event(db, actor, new_visit, 'VISIT_SCHEDULED', {'replacement_of': visit.id, 'reason': data.note, 'dispatch_run_id': run.id})
            audit(db, actor, order, 'BOOKING_REPLANNED', details)
        db.commit()
    except IntegrityError:
        db.rollback()
        conflict(['BOOKING_CONFLICT'])
    return visits.view(db, new_visit, actor)
