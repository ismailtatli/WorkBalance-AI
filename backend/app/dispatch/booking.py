"""Booking safety is independent of the optimizer's selected flag."""
from datetime import timedelta, datetime
from fastapi import HTTPException
from sqlalchemy import select
from .. import models as m
from ..services import audit
from .policy import POLICY, SNAPSHOT_TTL_SECONDS, scheduling_lock, snapshot, order_context
from .eligibility import slot_reasons

class BookingValidator:
    def __init__(self, db):
        self.db = db

    def freshness(self, run):
        current, input_hash = snapshot(self.db, datetime.fromisoformat(run.input_snapshot['planning_reference_utc']), run.input_snapshot.get('replacement'))
        if run.policy_version != POLICY or run.input_hash != input_hash or (m.now() - run.created_at).total_seconds() > SNAPSHOT_TTL_SECONDS:
            return ['STALE_SNAPSHOT']
        return []

    def validate(self, option, reference=None):
        db = self.db
        order = db.get(m.WorkOrder, option.work_order_id, populate_existing=True)
        technician = db.get(m.TechnicianProfile, option.technician_id, populate_existing=True)
        if not technician or not option.starts_at or not option.ends_at:
            return ['INVALID_CANDIDATE']
        if db.scalar(select(m.Booking.id).where(m.Booking.work_order_id == order.id, m.Booking.status == 'CONFIRMED')):
            return ['ORDER_ALREADY_BOOKED']
        reasons, _, _ = slot_reasons(db, technician, order, option.starts_at, option.ends_at, reference or m.now())
        return reasons

    def validate_replacement(self, option, booking, planned_order, reference):
        db = self.db
        order = db.get(m.WorkOrder, booking.work_order_id, populate_existing=True)
        visit = db.scalar(select(m.ServiceVisit).where(m.ServiceVisit.booking_id == booking.id))
        if (booking.status != 'CONFIRMED' or order.status != 'SCHEDULED' or not visit or visit.status != 'SCHEDULED'
                or option.work_order_id != order.id or planned_order.id != order.id):
            return ['INVALID_REPLACEMENT']
        if db.scalar(select(m.Booking.id).where(m.Booking.work_order_id == order.id,
                m.Booking.id != booking.id, m.Booking.status == 'CONFIRMED')):
            return ['ORDER_ALREADY_BOOKED']
        technician = db.get(m.TechnicianProfile, option.technician_id, populate_existing=True)
        if not technician or not option.starts_at or not option.ends_at:
            return ['INVALID_CANDIDATE']
        return slot_reasons(db, technician, planned_order, option.starts_at, option.ends_at,
            reference, exclude_booking_id=booking.id)[0]

    def book(self, run, candidates, actor, override_note=None):
        db = self.db
        scheduling_lock(db)
        if run.input_snapshot.get('replacement'):
            raise HTTPException(409, 'Bu öneri yalnızca güvenli atama değiştirme işlemiyle uygulanabilir.')
        # Reload all evidence under the lock. Duplicate retries return the same
        # booking even though the original input snapshot is now stale.
        results, pending = [], []
        for candidate in candidates:
            existing = db.scalar(select(m.Booking).where(m.Booking.candidate_id == candidate.id))
            if existing:
                results.append(existing)
            else:
                pending.append(candidate)
        if not pending:
            return results
        stale = self.freshness(run)
        for candidate in pending:
            order = db.scalar(select(m.WorkOrder).where(m.WorkOrder.id == candidate.work_order_id).with_for_update())
            reasons = stale or self.validate(candidate)
            if reasons:
                candidate.booking_reason = reasons[0]
                # Never downgrade a currently scheduled/terminal order for a stale proposal.
                if order.status in ('OPEN', 'FOLLOW_UP_REQUIRED'):
                    order.scheduling_reason = reasons[0]
                    audit(db, actor, order, 'SCHEDULING_EXCEPTION', {'reasons': reasons, 'dispatch_run_id': run.id})
                continue
            _, _, site = order_context(db, order)
            booking = m.Booking(work_order_id=order.id, technician_id=candidate.technician_id,
                starts_at=candidate.starts_at, ends_at=candidate.ends_at, location_code=site.location_code,
                status='CONFIRMED', dispatch_run_id=run.id, candidate_id=candidate.id)
            db.add(booking); db.flush()
            visit = m.ServiceVisit(booking_id=booking.id, status='SCHEDULED')
            db.add(visit); db.flush()
            before = order.status
            order.status, order.scheduling_reason = 'SCHEDULED', None
            candidate.booking_reason = 'BOOKED'
            event = {'from': before, 'to': 'SCHEDULED', 'booking_id': booking.id, 'dispatch_run_id': run.id,
                     'policy_version': POLICY, 'override_reason': override_note}
            audit(db, actor, order, 'BOOKING_CONFIRMED', event)
            db.add(m.ServiceEvent(visit_id=visit.id, actor_id=actor.id, action='VISIT_SCHEDULED', details=event))
            results.append(booking)
        db.flush()
        return results
