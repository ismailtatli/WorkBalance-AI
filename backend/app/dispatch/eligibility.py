from datetime import timedelta, datetime, time, timezone
from sqlalchemy import select
from .. import models as m
from .policy import (TravelTimeAdapter, working_interval_for, overlaps,
                     order_context, utc, zone, holiday_dates, holiday_work_reasons, planning_dates, within_horizon, candidate_dates)
from fastapi import HTTPException


def booking_duty_interval(db, booking):
    """The existing service-and-directed-travel policy for a committed booking."""
    technician = db.get(m.TechnicianProfile, booking.technician_id)
    shift = working_interval_for(technician, booking.starts_at)
    if not shift:
        raise HTTPException(409, "İzin kaydetmeden önce onaylı rezervasyonun çalışma saatlerini inceleyin.")
    peers = list(db.scalars(select(m.Booking).where(m.Booking.technician_id == technician.id,
        m.Booking.id != booking.id, m.Booking.status.in_(['CONFIRMED', 'COMPLETED']),
        m.Booking.starts_at < shift[1], m.Booking.ends_at > shift[0])))
    previous = max((b for b in peers if b.ends_at <= booking.starts_at), key=lambda b: b.ends_at, default=None)
    following = min((b for b in peers if b.starts_at >= booking.ends_at), key=lambda b: b.starts_at, default=None)
    adapter = TravelTimeAdapter(db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1)))
    location = effective_booking_location(db, booking)
    inbound = adapter.minutes(effective_booking_location(db, previous) if previous else technician.base_location, location)
    outbound = adapter.minutes(location, effective_booking_location(db, following) if following else technician.base_location)
    if inbound is None or outbound is None:
        raise HTTPException(409, "İzin kaydetmeden önce onaylı rezervasyonun yol süresi verilerini inceleyin.")
    return booking.starts_at - timedelta(minutes=inbound), booking.ends_at + timedelta(minutes=outbound)


def qualification_reasons(db, technician, order, ends_at, reference=None):
    reference = reference or m.now()
    reasons = []
    user = db.get(m.User, technician.user_id, populate_existing=True)
    if not technician.active or not user.active or user.role != 'TECHNICIAN':
        reasons.append('TECHNICIAN_INACTIVE')
    _, machine, site = order_context(db, order)
    if not machine.active:
        reasons.append('MACHINE_INACTIVE')
    if not site.service_region or technician.service_region != site.service_region:
        reasons.append('SERVICE_REGION_MISMATCH')
    requirements = list(db.scalars(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id == order.id)))
    if not requirements:
        reasons.append('MISSING_REQUIREMENTS')
    for required in requirements:
        skill = db.get(m.TechnicianSkill, (technician.id, required.skill_id), populate_existing=True)
        if not skill:
            reasons.append('MISSING_SKILL'); continue
        if skill.level < required.min_level:
            reasons.append('INSUFFICIENT_COMPETENCY')
        if not skill.verified_at or not skill.verified_by or skill.verified_at > reference:
            reasons.append('UNVERIFIED_SKILL')
        if required.requires_certificate and (not skill.certification or not skill.valid_until):
            reasons.append('MISSING_CERTIFICATE')
        if skill.valid_until and skill.valid_until < ends_at:
            reasons.append('EXPIRED_CERTIFICATE')
    return sorted(set(reasons))


def booking_qualification_reasons(db, booking, reference=None):
    """Existing bookings need qualifications, not new-booking slot validation.

    A delayed departure must still allow the full booked service duration.
    Equality at the required end is valid, as in dispatch eligibility.
    """
    reference = reference or m.now()
    required_until = max(booking.ends_at, reference + (booking.ends_at - booking.starts_at))
    reasons = qualification_reasons(db, db.get(m.TechnicianProfile, booking.technician_id),
        db.get(m.WorkOrder, booking.work_order_id), required_until, reference)
    return reasons, required_until


REASON_MESSAGES = {
    'HOLIDAY_WORK_NOT_AUTHORIZED': 'Servis veya yol aralığındaki tatil tarihi için açık çalışma onayı yok.',
    'OUTSIDE_WORKING_HOURS': 'Servis veya yol süresi çalışma saatlerinin dışında.',
    'INVALID_TIMEZONE': 'Çalışma saatlerinin saat dilimi geçersiz.',
    'MISSING_TRAVEL_DATA': 'Gerekli yönde yol süresi tanımlı değil.',
    'TRAVEL_INFEASIBLE': 'Servis ve yol süreleri komşu rezervasyonlara veya mesaiye sığmıyor.',
    'BOOKING_CONFLICT': 'Geciken servis başka bir rezervasyonla çakışıyor.',
    'NOT_AVAILABLE_FOR_TRAVEL': 'Servis ve yol aralığı için uygunluk kaydı bulunmuyor.',
    'ON_LEAVE': 'Servis veya yol aralığı izinle çakışıyor.',
    'TECHNICIAN_INACTIVE': 'Teknisyen hesabı veya profili etkin değil.',
    'MACHINE_INACTIVE': 'Makine etkin değil.',
    'SERVICE_REGION_MISMATCH': 'Teknisyen ve tesis hizmet bölgeleri uyuşmuyor.',
    'MISSING_REQUIREMENTS': 'Zorunlu yeterlilik gereksinimleri bulunmuyor.',
    'MISSING_SKILL': 'Zorunlu beceri bulunmuyor.',
    'INSUFFICIENT_COMPETENCY': 'Beceri seviyesi yeterli değil.',
    'UNVERIFIED_SKILL': 'Zorunlu beceri doğrulanmamış.',
    'MISSING_CERTIFICATE': 'Zorunlu sertifika veya geçerlilik tarihi eksik.',
    'EXPIRED_CERTIFICATE': 'Sertifika servis bitişine kadar geçerli değil.',
}


def effective_booking_location(db, booking):
    visit = db.scalar(select(m.ServiceVisit).where(m.ServiceVisit.booking_id == booking.id))
    if booking.status == 'CONFIRMED' and visit and visit.status in ('SCHEDULED', 'TRAVELING', 'ON_SITE'):
        return order_context(db, db.get(m.WorkOrder, booking.work_order_id))[2].location_code
    # Executed neighbors retain their departure evidence, never today's site location.
    event = db.scalar(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == visit.id,
        m.ServiceEvent.action == 'VISIT_TRAVELING').order_by(m.ServiceEvent.id.desc()).limit(1)) if visit else None
    return event.details.get('operational_evidence', {}).get('location_code', booking.location_code) if event else booking.location_code


def booking_feasibility(db, booking, reference=None):
    """Current feasibility of a committed booking, excluding itself from peers.

    No new-booking order state, horizon, snapshot or past-start restrictions apply.
    Immutable booking times/location remain unchanged; delayed departure projects
    inbound travel plus the full booked service duration for safety checks only.
    """
    reference = reference or m.now()
    tech = db.get(m.TechnicianProfile, booking.technician_id, populate_existing=True)
    order = db.get(m.WorkOrder, booking.work_order_id, populate_existing=True)
    visit = db.scalar(select(m.ServiceVisit).where(m.ServiceVisit.booking_id == booking.id))
    site = order_context(db, order)[2]
    calendar = db.get(m.SchedulingCalendar, 1, populate_existing=True)
    holidays = set(calendar.holidays) if calendar else set()
    reasons = []
    try:
        shift = working_interval_for(tech, booking.starts_at)
    except HTTPException:
        shift = None
        reasons.append('INVALID_TIMEZONE')
    peers = list(db.scalars(select(m.Booking).where(m.Booking.technician_id == tech.id,
        m.Booking.id != booking.id, m.Booking.status.in_(['CONFIRMED', 'COMPLETED']))))
    same_shift = [b for b in peers if shift and overlaps(b.starts_at, b.ends_at, *shift)]
    previous = max((b for b in same_shift if b.ends_at <= booking.starts_at), key=lambda b: b.ends_at, default=None)
    following = min((b for b in same_shift if b.starts_at >= booking.ends_at), key=lambda b: b.starts_at, default=None)
    origin = effective_booking_location(db, previous) if previous else tech.base_location
    destination = effective_booking_location(db, following) if following else tech.base_location
    matrix = db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1))
    adapter = TravelTimeAdapter(matrix)
    inbound = adapter.minutes(origin, site.location_code)
    outbound = adapter.minutes(site.location_code, destination)
    start = booking.starts_at
    if visit and visit.status == 'SCHEDULED':
        start = max(start, reference + timedelta(minutes=inbound or 0))
    end = start + (booking.ends_at - booking.starts_at)
    if not shift or start < shift[0] or end > shift[1]:
        reasons.append('OUTSIDE_WORKING_HOURS')
    if any(overlaps(start, end, b.starts_at, b.ends_at) for b in peers):
        reasons.append('BOOKING_CONFLICT')
    if inbound is None or outbound is None:
        reasons.append('MISSING_TRAVEL_DATA')
    else:
        travel_start, travel_end = start - timedelta(minutes=inbound), end + timedelta(minutes=outbound)
        reasons.extend(holiday_work_reasons(db, tech, site.timezone, travel_start, travel_end, holidays))
        if shift:
            arrival_from = previous.ends_at if previous else shift[0]
            depart_by = following.starts_at if following else shift[1]
            if arrival_from > travel_start or travel_end > depart_by:
                reasons.append('TRAVEL_INFEASIBLE')
            if travel_start < shift[0] or travel_end > shift[1]:
                reasons.append('OUTSIDE_WORKING_HOURS')
        availability = list(db.scalars(select(m.Availability).where(m.Availability.technician_id == tech.id)))
        if not any(a.starts_at <= travel_start and travel_end <= a.ends_at for a in availability):
            reasons.append('NOT_AVAILABLE_FOR_TRAVEL')
        leaves = list(db.scalars(select(m.TechnicianLeave).where(m.TechnicianLeave.technician_id == tech.id)))
        if any(overlaps(travel_start, travel_end, leave.starts_at, leave.ends_at) for leave in leaves):
            reasons.append('ON_LEAVE')
    qualifications = qualification_reasons(db, tech, order, max(end, reference), reference)
    return {'reasons': sorted(set(reasons + qualifications)), 'operational_reasons': sorted(set(reasons)),
        'required_until': max(end, reference).isoformat(), 'service_start': start.isoformat(),
        'location_code': site.location_code, 'origin': origin, 'destination': destination,
        'inbound_minutes': inbound, 'outbound_minutes': outbound,
        'matrix_version': matrix.version if matrix else None,
        'matrix_id': matrix.id if matrix else None,
        'working_start': shift[0].isoformat() if shift else None,
        'working_end': shift[1].isoformat() if shift else None,
        'service_end': end.isoformat(), 'booked_location_code': booking.location_code,
        'technician_version': tech.version, 'site_version': site.version,
        'calendar_version': calendar.version if calendar else 0, 'holiday_dates': sorted(holidays),
        'holiday_work_dates': list(tech.holiday_work_dates or [])}


def qualification_attention(db, technician_id=None, skill_id=None, reference=None, include_operational=False):
    """Computed current attention, including overdue unstarted visits.

    Callers hold scheduling_lock so reads and qualification writes are serialized.
    Submitted/returned/verified evidence is historical and is never reclassified.
    """
    reference = reference or m.now()
    query = select(m.Booking, m.ServiceVisit).join(m.ServiceVisit).where(
        m.Booking.status == 'CONFIRMED',
        m.ServiceVisit.status.in_(['SCHEDULED', 'TRAVELING', 'ON_SITE']))
    if technician_id is not None:
        query = query.where(m.Booking.technician_id == technician_id)
    if skill_id is not None:
        query = query.join(m.SkillRequirement, m.SkillRequirement.work_order_id == m.Booking.work_order_id).where(
            m.SkillRequirement.skill_id == skill_id)
    attention = []
    for booking, visit in db.execute(query.order_by(m.Booking.starts_at, m.Booking.id)):
        evidence = booking_feasibility(db, booking, reference) if include_operational else None
        if evidence:
            reasons, required_until = evidence['reasons'], evidence['required_until']
        else:
            reasons, required_until = booking_qualification_reasons(db, booking, reference)
            required_until = required_until.isoformat()
        if reasons:
            attention.append({'booking_id': booking.id, 'visit_id': visit.id,
                'work_order_id': booking.work_order_id, 'technician_id': booking.technician_id,
                'reasons': reasons, 'required_until': required_until,
                **({'reason_messages': [REASON_MESSAGES[r] for r in reasons], 'operational_evidence': evidence} if evidence else {})})
    return attention


def slot_reasons(db, technician, order, start, end, reference, extra=(), exclude_booking_id=None):
    """Current-state feasibility predicate; shared by baselines and validator."""
    reasons = qualification_reasons(db, technician, order, end)
    req, _, site = order_context(db, order)
    if order.status not in ('OPEN', 'FOLLOW_UP_REQUIRED'):
        reasons.append('WORK_ORDER_NOT_DISPATCHABLE')
    if req.status != 'ACCEPTED' or not req.manager_priority:
        reasons.append('PRIORITY_NOT_CONFIRMED')
    if not order.appointment_start or not order.appointment_end:
        reasons.append('MISSING_APPOINTMENT_WINDOW')
    elif start < order.appointment_start or end > order.appointment_end:
        reasons.append('APPOINTMENT_WINDOW')
    if end - start != timedelta(minutes=order.duration_minutes):
        reasons.append('SERVICE_DURATION')
    if start < utc(reference):
        reasons.append('START_IN_PAST')
    holidays = holiday_dates(db)
    try:
        shift = working_interval_for(technician, start)
        if not within_horizon(start, shift, reference, site.timezone, holidays):
            reasons.append('OUTSIDE_PLANNING_HORIZON')
    except Exception:
        shift = None
        reasons.append('INVALID_TIMEZONE')
    if not shift or start < shift[0] or end > shift[1]:
        reasons.append('OUTSIDE_WORKING_HOURS')
    availability = list(db.scalars(select(m.Availability).where(m.Availability.technician_id == technician.id)))
    if not any(a.starts_at <= start and end <= a.ends_at for a in availability):
        reasons.append('NOT_AVAILABLE')
    leaves = list(db.scalars(select(m.TechnicianLeave).where(m.TechnicianLeave.technician_id == technician.id)))
    if any(overlaps(start, end, leave.starts_at, leave.ends_at) for leave in leaves):
        reasons.append('ON_LEAVE')
    bookings = list(db.scalars(select(m.Booking).where(m.Booking.technician_id == technician.id, m.Booking.status.in_(['CONFIRMED', 'COMPLETED']))))
    bookings = [b for b in bookings if b.id != exclude_booking_id]
    bookings += [b for b in extra if b.technician_id == technician.id]
    if any(overlaps(start, end, b.starts_at, b.ends_at) for b in bookings):
        reasons.append('BOOKING_CONFLICT')
    matrix = db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1))
    adapter = TravelTimeAdapter(matrix)
    travel = None
    if shift:
        same_shift = [b for b in bookings if b.starts_at < shift[1] and b.ends_at > shift[0]]
        previous = max((b for b in same_shift if b.ends_at <= start), key=lambda b: b.ends_at, default=None)
        following = min((b for b in same_shift if b.starts_at >= end), key=lambda b: b.starts_at, default=None)
        origin = previous.location_code if previous else technician.base_location
        destination = following.location_code if following else technician.base_location
        if exclude_booking_id is not None:
            origin = effective_booking_location(db, previous) if previous else technician.base_location
            destination = effective_booking_location(db, following) if following else technician.base_location
        inbound = adapter.minutes(origin, site.location_code)
        outbound = adapter.minutes(site.location_code, destination)
        if inbound is None or outbound is None:
            reasons.append('MISSING_TRAVEL_DATA')
        else:
            travel = inbound + outbound
            arrival_from = previous.ends_at if previous else shift[0]
            depart_by = following.starts_at if following else shift[1]
            if arrival_from + timedelta(minutes=inbound) > start or end + timedelta(minutes=outbound) > depart_by:
                reasons.append('TRAVEL_INFEASIBLE')
            # Travel itself cannot overlap leave or unavailable time.
            travel_start, travel_end = start - timedelta(minutes=inbound), end + timedelta(minutes=outbound)
            reasons.extend(holiday_work_reasons(db, technician, site.timezone, travel_start, travel_end, holidays))
            if exclude_booking_id is not None and travel_start < utc(reference):
                reasons.append('INSUFFICIENT_TRAVEL_LEAD_TIME')
            if any(overlaps(travel_start, travel_end, leave.starts_at, leave.ends_at) for leave in leaves):
                reasons.append('ON_LEAVE')
            if not any(a.starts_at <= travel_start and travel_end <= a.ends_at for a in availability):
                reasons.append('NOT_AVAILABLE_FOR_TRAVEL')
    else:
        reasons.append('TRAVEL_INFEASIBLE')
    workload = sum(int((b.ends_at - b.starts_at).total_seconds() // 60) for b in bookings if shift and overlaps(b.starts_at, b.ends_at, *shift))
    return sorted(set(reasons)), travel, workload


def enumerate_candidates(db, orders, reference, exclude_booking_id=None):
    technicians = list(db.scalars(select(m.TechnicianProfile).order_by(m.TechnicianProfile.id)))
    holidays = holiday_dates(db)
    candidates = []
    for order in orders:
        _, _, site = order_context(db, order)
        for technician in technicians:
            anchors = planning_dates(reference, site.timezone, holidays)
            dates = candidate_dates(technician, anchors, site.timezone)
            found = False
            failures = set()
            slots = []
            for day in dates:
                start = utc(datetime.combine(day, time.min, tzinfo=zone(site.timezone)))
                end_day = utc(datetime.combine(day + timedelta(days=1), time.min, tzinfo=zone(site.timezone)))
                # Slots are an explicit 15-minute policy, not continuous-time optimality.
                while start < end_day:
                    if start >= reference and (not order.appointment_start or start >= order.appointment_start):
                        end = start + timedelta(minutes=order.duration_minutes)
                        if not order.appointment_end or end <= order.appointment_end:
                            if day.isoformat() in holidays and day.isoformat() not in (technician.holiday_work_dates or []):
                                failures.add('HOLIDAY_WORK_NOT_AUTHORIZED')
                            else:
                                slots.append((start, end))
                    start += timedelta(minutes=15)
            if not slots:
                failures.add('NO_SLOT_IN_PLANNING_HORIZON')
            # Qualification is invariant across most slots; short-circuit exclusions.
            qualifications = qualification_reasons(db, technician, order, max((e for _, e in slots), default=reference))
            # Expiry must be tested per slot; a certificate may expire tomorrow.
            invariant = set(qualifications) - {'EXPIRED_CERTIFICATE'}
            if invariant:
                failures.update(invariant)
                slots = []
            for start, end in slots:
                reasons, travel, workload = slot_reasons(db, technician, order, start, end, reference, exclude_booking_id=exclude_booking_id)
                if reasons:
                    failures.update(reasons)
                else:
                    found = True
                    candidates.append({'work_order_id': order.id, 'technician_id': technician.id,
                        'starts_at': start, 'ends_at': end, 'eligible': True, 'exclusion_reasons': [],
                        'estimated_travel_minutes': travel, 'workload_minutes': workload,
                        'location_code': site.location_code, 'priority': req_priority(db, order)})
            if not found:
                candidates.append({'work_order_id': order.id, 'technician_id': technician.id,
                    'starts_at': None, 'ends_at': None, 'eligible': False,
                    'exclusion_reasons': sorted(failures or {'NO_FEASIBLE_SLOT'}),
                    'estimated_travel_minutes': None, 'workload_minutes': None})
    return candidates


def req_priority(db, order):
    return db.get(m.ServiceRequest, order.request_id).manager_priority
