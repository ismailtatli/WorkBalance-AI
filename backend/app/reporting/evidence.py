from sqlalchemy import select
from .. import models as m
from ..dispatch.policy import order_context


def verification_evidence(db, visit, booking, order):
    from ..attachments import manifest
    req, machine, site = order_context(db, order)
    events = list(db.scalars(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == visit.id).order_by(m.ServiceEvent.id)))
    submitted = next((e for e in reversed(events) if e.action == 'VISIT_SUBMITTED'), None)
    # An arrival must be recorded by the assigned technician before submission.
    tech = db.get(m.TechnicianProfile, booking.technician_id)
    arrival = next((e for e in reversed(events) if e.action == 'VISIT_ON_SITE' and e.actor_id == tech.user_id and (not submitted or e.id < submitted.id)), None)
    return {
        'schema_version': 'verification-evidence-v1', 'visit_id': visit.id,
        'booking_id': booking.id, 'work_order_id': order.id, 'work_order_reference': order.reference,
        'technician_id': booking.technician_id, 'customer_id': req.customer_id,
        'machine': machine.asset_tag, 'site': site.name, 'site_timezone': site.timezone,
        'appointment_start': booking.starts_at.isoformat(), 'appointment_end': booking.ends_at.isoformat(),
        'required_checklist': order.checklist, 'complexity': order.service_complexity,
        'submitted_event_id': submitted.id if submitted else None,
        'arrival_event_id': arrival.id if arrival else None,
        'arrival_at': arrival.created_at.isoformat() if arrival else None,
        'outcome': visit.outcome, 'notes': visit.notes, 'checklist_results': visit.checklist_results,
        'unresolved_reason': visit.unresolved_reason, 'diagnostic_evidence': visit.evidence,
        'completed_at': visit.completed_at.isoformat() if visit.completed_at else None,
        'attachments': manifest(db, visit.id),
    }
