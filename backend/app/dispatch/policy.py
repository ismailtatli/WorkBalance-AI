import hashlib
import json
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import select, text
from fastapi import HTTPException
from .. import models as m

POLICY = 'dispatch-v2.2-overnight-holidays-15min-2businessdays'
LOCK_KEY = 9426502
WEIGHTS = {'LOW': 1, 'NORMAL': 3, 'HIGH': 7, 'CRITICAL': 15}
SNAPSHOT_TTL_SECONDS = 300

def scheduling_lock(db):
    # One transaction-scoped lock also serializes skill/leave/matrix writes.
    # Conservative MVP policy; PostgreSQL exclusion provides an additional guard.
    db.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': LOCK_KEY})
    from ..security import revalidate_authorization
    revalidate_authorization(db)

def utc(value):
    if value is None or value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(422, "Saat dilimi bilgisi içeren bir zaman girin.")
    return value.astimezone(timezone.utc)

def zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise HTTPException(422, "Geçerli bir IANA saat dilimi girin.")

def business_dates(reference, timezone_name, holidays=()):
    day = utc(reference).astimezone(zone(timezone_name)).date()
    result = []
    while len(result) < 2:
        if day.weekday() < 5 and day.isoformat() not in holidays:
            result.append(day)
        day += timedelta(days=1)
    return result

def working_interval(technician, day):
    hours = technician.work_hours.get(str(day.weekday()))
    if not hours or len(hours) != 2:
        return None
    try:
        tz = zone(technician.timezone)
        opening, closing = (time.fromisoformat(value) for value in hours)
        if opening.tzinfo or closing.tzinfo or closing == opening:
            return None
        start = datetime.combine(day, opening, tzinfo=tz)
        end_day = day + timedelta(days=1) if closing < opening else day
        end = datetime.combine(end_day, closing, tzinfo=tz)
        # Reject nonexistent/ambiguous wall times instead of guessing a DST fold.
        for value in (start, end):
            if value.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None) != value.replace(tzinfo=None):
                return None
            if value.replace(fold=0).utcoffset() != value.replace(fold=1).utcoffset():
                return None
        return (utc(start), utc(end)) if end > start else None
    except (ValueError, HTTPException):
        return None


def working_interval_for(technician, instant):
    day = utc(instant).astimezone(zone(technician.timezone)).date()
    matches = [interval for anchor in (day-timedelta(days=1), day)
        for interval in [working_interval(technician, anchor)] if interval and interval[0] <= instant < interval[1]]
    return matches[0] if len(matches) == 1 else None


def holiday_dates(db):
    calendar = db.get(m.SchedulingCalendar, 1, populate_existing=True)
    return set(calendar.holidays) if calendar else set()


def planning_dates(reference, timezone_name, holidays):
    regular = business_dates(reference, timezone_name, holidays)
    first = utc(reference).astimezone(zone(timezone_name)).date()
    from datetime import date
    return set(regular) | {date.fromisoformat(day) for day in holidays
        if first.isoformat() <= day <= regular[-1].isoformat()}


def within_horizon(start, shift, reference, site_timezone, holidays):
    # Calendar bounds do not grant permission: holiday duties are checked below.
    allowed = planning_dates(reference, site_timezone, holidays)
    if start.astimezone(zone(site_timezone)).date() in allowed:
        return True
    # The tail belongs to its original eligible shift, not a third business day.
    return bool(shift and shift[0].astimezone(zone(site_timezone)).date() in allowed)


def candidate_dates(technician, anchors, site_timezone):
    """Project actual UTC shifts, including DST tails across site date lines."""
    result = set(anchors)
    site_zone, technician_zone = zone(site_timezone), zone(technician.timezone)
    for anchor in anchors:
        local_day = datetime.combine(anchor, time.min, tzinfo=site_zone).astimezone(technician_zone).date()
        for offset in (-1, 0, 1):
            shift = working_interval(technician, local_day+timedelta(days=offset))
            if not shift or shift[0].astimezone(site_zone).date() not in anchors:
                continue
            day = shift[0].astimezone(site_zone).date()
            last = (shift[1]-timedelta(microseconds=1)).astimezone(site_zone).date()
            while day <= last:
                result.add(day)
                day += timedelta(days=1)
    return sorted(result)


def holiday_work_reasons(db, technician, site_timezone, start, end, holidays=None):
    holidays = holiday_dates(db) if holidays is None else holidays
    approved = set(technician.holiday_work_dates or [])
    if not holidays:
        return []
    for name in set((technician.timezone, site_timezone)):
        tz = zone(name)
        day = start.astimezone(tz).date()
        last = (end-timedelta(microseconds=1)).astimezone(tz).date()
        while day <= last:
            if day.isoformat() in holidays and day.isoformat() not in approved:
                left = utc(datetime.combine(day, time.min, tzinfo=tz))
                right = utc(datetime.combine(day+timedelta(days=1), time.min, tzinfo=tz))
                if overlaps(start, end, left, right):
                    return ['HOLIDAY_WORK_NOT_AUTHORIZED']
            day += timedelta(days=1)
    return []

def overlaps(a, b, c, d):
    return a < d and c < b

class TravelTimeAdapter:
    """Versioned directed synthetic estimates. No GPS or driving-time claims."""
    def __init__(self, matrix):
        self.matrix = matrix
        self.version = matrix.version if matrix else None

    def minutes(self, origin, destination):
        if not self.matrix or not origin or not destination:
            return None
        value = self.matrix.minutes.get(origin, {}).get(destination)
        if type(value) is not int or not 0 <= value <= 1440:
            return None
        return value

SNAPSHOT_MODELS = [m.User, m.Site, m.InstalledMachine, m.ServiceRequest, m.WorkOrder,
                   m.SkillRequirement, m.TechnicianProfile, m.TechnicianSkill,
                   m.Availability, m.TechnicianLeave, m.Booking, m.ServiceVisit,
                   m.TravelMatrix, m.SchedulingCalendar]

def snapshot(db, planning_reference=None, replacement=None):
    result = {'policy_version': POLICY, 'tables': {}}
    if replacement is not None:
        result['replacement'] = replacement
    if planning_reference is not None:
        result['planning_reference_utc'] = utc(planning_reference).isoformat()
    for cls in SNAPSHOT_MODELS:
        records = []
        for entity in db.scalars(select(cls).order_by(*cls.__table__.primary_key.columns).execution_options(populate_existing=True)):
            # Authentication secrets never enter optimization evidence.
            columns = [c for c in cls.__table__.columns if c.name not in ('password_hash', 'email')]
            records.append({c.name: getattr(entity, c.name) for c in columns})
        result['tables'][cls.__tablename__] = records
    encoded = json.dumps(result, sort_keys=True, default=lambda v: utc(v).isoformat() if isinstance(v, datetime) else str(v), separators=(',', ':'))
    return json.loads(encoded), hashlib.sha256(encoded.encode()).hexdigest()


def order_context(db, order):
    req = db.get(m.ServiceRequest, order.request_id)
    machine = db.get(m.InstalledMachine, req.machine_id)
    return req, machine, db.get(m.Site, machine.site_id)


def ensure_requirements(db, order):
    """Conservative model defaults copied once; never infer technician competence."""
    req = db.get(m.ServiceRequest, order.request_id)
    model = db.get(m.MachineModel, req.model_id)
    db.scalar(select(m.MachineModel).where(m.MachineModel.id == model.id).with_for_update())
    requirements = list(db.scalars(select(m.ModelSkillRequirement).where(m.ModelSkillRequirement.model_id == model.id)))
    if not requirements:
        name = f'{model.name[:85]} service competency #{model.id}'
        skill = db.scalar(select(m.Skill).where(m.Skill.name == name))
        if not skill:
            skill = m.Skill(name=name, model_id=model.id)
            db.add(skill); db.flush()
        requirement = m.ModelSkillRequirement(model_id=model.id, skill_id=skill.id, min_level=3, requires_certificate=True)
        db.add(requirement); db.flush()
        requirements = [requirement]
    for required in requirements:
        if not db.get(m.SkillRequirement, (order.id, required.skill_id)):
            db.add(m.SkillRequirement(work_order_id=order.id, skill_id=required.skill_id,
                                      min_level=required.min_level, requires_certificate=required.requires_certificate))
    db.flush()
