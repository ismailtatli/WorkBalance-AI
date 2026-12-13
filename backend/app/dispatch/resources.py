"""Authoritative resource updates and feasibility evidence in one locked transaction."""
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select
from .. import models as m
from ..presenters import plain
from ..services import audit
from .eligibility import qualification_attention, booking_feasibility, REASON_MESSAGES


def save_resource(db, user, obj, values, action, technician_id=None):
    # The caller owns scheduling_lock and has checked RBAC and If-Match.
    reference = m.now()
    previous = {r['booking_id']: r for r in qualification_attention(db,
        technician_id=technician_id, reference=reference, include_operational=True)}
    before = jsonable_encoder(plain(obj)) if obj.id else None
    if isinstance(obj, m.TravelMatrix):
        latest = db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1))
        before = jsonable_encoder(plain(latest)) if latest else None
    for key, value in values.items():
        setattr(obj, key, value)
    db.add(obj); db.flush()
    current = {r['booking_id']: r for r in qualification_attention(db,
        technician_id=technician_id, reference=reference, include_operational=True)}
    changed = [key for key in sorted(previous.keys() | current.keys())
        if previous.get(key, {}).get('reasons', []) != current.get(key, {}).get('reasons', [])]
    affected = [current[key] for key in changed if key in current]
    cleared = [key for key in changed if key not in current]
    audit(db, user, obj, action, {'before': before, 'after': jsonable_encoder(plain(obj)),
        'previous_attention': [previous[key] for key in changed if key in previous],
        'affected_bookings': affected, 'cleared_bookings': cleared})
    from ..visits import record_event
    for key in changed:
        row = current.get(key) or previous[key]
        record_event(db, user, db.get(m.ServiceVisit, row['visit_id']), 'RESOURCE_FEASIBILITY_CHANGED', {
            'resource_type': obj.__tablename__, 'resource_id': obj.id, 'booking_id': key,
            'before_reasons': previous.get(key, {}).get('reasons', []),
            'reasons': current.get(key, {}).get('reasons', []),
            'reason': ('Kaynak değişikliği sonrası inceleme gerekli: ' + ' '.join(REASON_MESSAGES[r] for r in current[key]['reasons']))
                if key in current else 'Kaynak değişikliği sonrası rezervasyon yeniden uygun.',
            'before_evidence': previous.get(key, {}).get('operational_evidence'),
            'after_evidence': current[key]['operational_evidence'] if key in current else
                booking_feasibility(db, db.get(m.Booking, key), reference),
            'checked_at': reference.isoformat()})
    db.commit()
    return {**plain(obj), 'affected_bookings': affected, 'cleared_bookings': cleared}
