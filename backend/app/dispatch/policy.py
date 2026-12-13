import hashlib
import json
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from sqlalchemy import select, text
from fastapi import HTTPException
from .. import models as m

POLICY = 'dispatch-v2.1-15min-2businessdays'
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
        raise HTTPException(422, 'A timezone-aware timestamp is required.')
    return value.astimezone(timezone.utc)

def zone(name):
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, TypeError, ValueError):
        raise HTTPException(422, 'Invalid IANA timezone.')

def business_dates(reference, timezone_name):
    day = utc(reference).astimezone(zone(timezone_name)).date()
    result = []
    while len(result) < 2:
        if day.weekday() < 5:
            result.append(day)
        day += timedelta(days=1)
    return result

def working_interval(technician, day):
    hours = technician.work_hours.get(str(day.weekday()))
    if not hours or len(hours) != 2:
        return None
    try:
        tz = zone(technician.timezone)
        start = datetime.combine(day, time.fromisoformat(hours[0]), tzinfo=tz)
        end = datetime.combine(day, time.fromisoformat(hours[1]), tzinfo=tz)
        # Reject nonexistent/ambiguous wall times instead of guessing a DST fold.
        for value in (start, end):
            if value.astimezone(timezone.utc).astimezone(tz).replace(tzinfo=None) != value.replace(tzinfo=None):
                return None
            if value.replace(fold=0).utcoffset() != value.replace(fold=1).utcoffset():
                return None
        return (utc(start), utc(end)) if end > start else None
    except (ValueError, HTTPException):
        return None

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
                   m.TravelMatrix]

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
