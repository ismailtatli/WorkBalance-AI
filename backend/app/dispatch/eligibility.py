from datetime import timedelta, datetime, time, timezone
from sqlalchemy import select
from .. import models as m
from .policy import (TravelTimeAdapter, business_dates, working_interval, overlaps,
                     order_context, utc, zone)
from fastapi import HTTPException


def booking_duty_interval(db, booking):
    """The existing service-and-directed-travel policy for a committed booking."""
    technician = db.get(m.TechnicianProfile, booking.technician_id)
    shift = working_interval(technician, booking.starts_at.astimezone(zone(technician.timezone)).date())
    if not shift:
        raise HTTPException(409, 'Review the confirmed booking working hours before recording leave.')
    peers = list(db.scalars(select(m.Booking).where(m.Booking.technician_id == technician.id,
        m.Booking.id != booking.id, m.Booking.status.in_(['CONFIRMED', 'COMPLETED']),
        m.Booking.starts_at < shift[1], m.Booking.ends_at > shift[0])))
    previous = max((b for b in peers if b.ends_at <= booking.starts_at), key=lambda b: b.ends_at, default=None)
    following = min((b for b in peers if b.starts_at >= booking.ends_at), key=lambda b: b.starts_at, default=None)
    adapter = TravelTimeAdapter(db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1)))
    inbound = adapter.minutes(previous.location_code if previous else technician.base_location, booking.location_code)
    outbound = adapter.minutes(booking.location_code, following.location_code if following else technician.base_location)
    if inbound is None or outbound is None:
        raise HTTPException(409, 'Review the confirmed booking travel data before recording leave.')
    return booking.starts_at - timedelta(minutes=inbound), booking.ends_at + timedelta(minutes=outbound)


def qualification_reasons(db, technician, order, ends_at, reference=None):
    reference = reference or m.now()
    reasons = []
    user = db.get(m.User, technician.user_id)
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


def qualification_attention(db, technician_id=None, skill_id=None, reference=None):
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
        reasons, required_until = booking_qualification_reasons(db, booking, reference)
        if reasons:
            attention.append({'booking_id': booking.id, 'visit_id': visit.id,
                'work_order_id': booking.work_order_id, 'technician_id': booking.technician_id,
                'reasons': reasons, 'required_until': required_until.isoformat()})
    return attention


def slot_reasons(db, technician, order, start, end, reference, extra=()):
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
    try:
        if start.astimezone(zone(site.timezone)).date() not in business_dates(reference, site.timezone):
            reasons.append('OUTSIDE_PLANNING_HORIZON')
        shift = working_interval(technician, start.astimezone(zone(technician.timezone)).date())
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
            if any(overlaps(travel_start, travel_end, leave.starts_at, leave.ends_at) for leave in leaves):
                reasons.append('ON_LEAVE')
            if not any(a.starts_at <= travel_start and travel_end <= a.ends_at for a in availability):
                reasons.append('NOT_AVAILABLE_FOR_TRAVEL')
    else:
        reasons.append('TRAVEL_INFEASIBLE')
    workload = sum(int((b.ends_at - b.starts_at).total_seconds() // 60) for b in bookings if shift and overlaps(b.starts_at, b.ends_at, *shift))
    return sorted(set(reasons)), travel, workload


def enumerate_candidates(db, orders, reference):
    technicians = list(db.scalars(select(m.TechnicianProfile).order_by(m.TechnicianProfile.id)))
    candidates = []
    for order in orders:
        _, _, site = order_context(db, order)
        dates = business_dates(reference, site.timezone)
        for technician in technicians:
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
                reasons, travel, workload = slot_reasons(db, technician, order, start, end, reference)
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
