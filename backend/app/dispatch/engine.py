from sqlalchemy import select
from fastapi import HTTPException
from .. import models as m
from ..services import audit
from ..presenters import plain
from .policy import POLICY, snapshot, scheduling_lock
from .eligibility import enumerate_candidates
from .optimizer import METHODS, baseline, metrics, solve_cp_sat
from .booking import BookingValidator


def run_dispatch(db, actor, order_ids, method='B4_CP_SAT', automatic=True, timeout_seconds=3.0):
    if method not in METHODS:
        raise HTTPException(422, 'Unknown dispatch method.')
    if not order_ids or len(set(order_ids)) > 10:
        raise HTTPException(422, 'Select between one and ten work orders.')
    # Capture a consistent read and persist proposals before a separate locked
    # booking transaction. The optimizer proposal has no booking authority.
    scheduling_lock(db)
    orders = list(db.scalars(select(m.WorkOrder).where(m.WorkOrder.id.in_(set(order_ids))).order_by(m.WorkOrder.id)))
    if len(orders) != len(set(order_ids)):
        raise HTTPException(404, 'Work order not found.')
    reference = m.now()
    evidence, input_hash = snapshot(db, reference)
    candidates = enumerate_candidates(db, orders, reference)
    eligible = [o for o in candidates if o['eligible']]
    comparisons = {}
    alternatives = {}
    for baseline_method in METHODS[:3]:
        alternatives[baseline_method] = baseline(db, eligible, baseline_method, reference)
        comparisons[baseline_method] = metrics(alternatives[baseline_method])
    optimal, solver_status, stages = solve_cp_sat(db, eligible, timeout_seconds)
    fallback = solver_status not in ('OPTIMAL',) or any(status == 'UNKNOWN' for status in stages)
    cp_selected = alternatives['B3_EARLIEST_FEASIBLE'] if fallback else optimal
    comparisons['B4_CP_SAT'] = {**metrics(cp_selected), 'solver_status': solver_status, 'stage_statuses': stages,
        'global_lexicographic_optimum': solver_status == 'OPTIMAL' and not fallback, 'fallback_used': fallback}
    selected = cp_selected if method == 'B4_CP_SAT' else alternatives[method]
    run = m.DispatchRun(actor_id=actor.id, method=method, policy_version=POLICY,
        input_snapshot=evidence, input_hash=input_hash, solver_status=solver_status,
        stage_statuses=stages, selected_options=[], comparisons=comparisons, fallback_used=fallback if method == 'B4_CP_SAT' else False)
    db.add(run); db.flush()
    def key(o):
        return (o['work_order_id'], o['technician_id'], o['starts_at'])
    selected_keys = {key(o) for o in selected}
    selected_records = []
    for option in candidates:
        record = m.DispatchCandidate(run_id=run.id, input_hash=input_hash, policy_version=POLICY,
            **{k: v for k, v in option.items() if k not in ('priority', 'location_code')}, selected=key(option) in selected_keys)
        db.add(record); db.flush()
        if record.selected:
            selected_records.append(record)
    run.selected_options = [r.id for r in selected_records]
    audit(db, actor, run, 'DISPATCH_PROPOSED', {'method': method, 'solver_status': solver_status, 'input_hash': input_hash})
    db.commit()
    if automatic:
        validator = BookingValidator(db)
        validator.book(run, selected_records, actor)
        scheduling_lock(db)
        booked_order_ids = {r.work_order_id for r in selected_records if r.booking_reason == 'BOOKED'}
        for order in orders:
            db.refresh(order)
            if order.id not in booked_order_ids and order.status in ('OPEN', 'FOLLOW_UP_REQUIRED') and not order.scheduling_reason:
                reasons = sorted({reason for candidate in candidates if candidate['work_order_id'] == order.id for reason in candidate['exclusion_reasons']})
                order.scheduling_reason = 'NO_FEASIBLE_CANDIDATE' if not any(c['eligible'] and c['work_order_id'] == order.id for c in candidates) else 'CAPACITY_NOT_SELECTED'
                audit(db, actor, order, 'SCHEDULING_EXCEPTION', {'reason': order.scheduling_reason, 'exclusions': reasons, 'dispatch_run_id': run.id})
        db.commit()
    return run


def run_view(db, run):
    result = plain(run)
    # Full immutable input evidence is available in the detail endpoint; the
    # board summary avoids transferring it with every list refresh.
    result['candidates'] = [plain(c) for c in db.scalars(select(m.DispatchCandidate).where(m.DispatchCandidate.run_id == run.id).order_by(m.DispatchCandidate.id))]
    result['bookings'] = [plain(b) for b in db.scalars(select(m.Booking).where(m.Booking.dispatch_run_id == run.id).order_by(m.Booking.id))]
    return result
