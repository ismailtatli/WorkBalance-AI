"""Discrete two-day lexicographic CP-SAT, with honest stage guarantees."""
from types import SimpleNamespace
from time import monotonic
from sqlalchemy import select
from ortools.sat.python import cp_model
from .. import models as m
from .policy import WEIGHTS, TravelTimeAdapter, overlaps, zone
from .eligibility import slot_reasons

METHODS = ['B1_FIRST_FEASIBLE', 'B2_NEAREST_ELIGIBLE', 'B3_EARLIEST_FEASIBLE', 'B4_CP_SAT']


def candidate_booking(option):
    return SimpleNamespace(**{k: option[k] for k in ('technician_id', 'work_order_id', 'starts_at', 'ends_at', 'location_code')})


def compatible(db, left, right, adapter):
    if left['work_order_id'] == right['work_order_id']:
        return False
    if left['technician_id'] != right['technician_id']:
        return True
    if overlaps(left['starts_at'], left['ends_at'], right['starts_at'], right['ends_at']):
        return False
    a, b = sorted([left, right], key=lambda o: o['starts_at'])
    tech = db.get(m.TechnicianProfile, a['technician_id'])
    if a['starts_at'].astimezone(zone(tech.timezone)).date() != b['starts_at'].astimezone(zone(tech.timezone)).date():
        return True
    minutes = adapter.minutes(a['location_code'], b['location_code'])
    return minutes is not None and (b['starts_at'] - a['ends_at']).total_seconds() >= minutes * 60


def baseline(db, options, method, reference, deadline=None):
    # B1 technician/id order, B2 minimum estimated travel, B3 earliest appointment.
    keys = {
        'B1_FIRST_FEASIBLE': lambda o: (o['technician_id'], o['starts_at']),
        'B2_NEAREST_ELIGIBLE': lambda o: (o['estimated_travel_minutes'], o['starts_at'], o['technician_id']),
        'B3_EARLIEST_FEASIBLE': lambda o: (o['starts_at'], o['technician_id']),
    }
    selected = []
    order_ids = sorted(set(o['work_order_id'] for o in options), key=lambda oid: (-max(WEIGHTS[o['priority']] for o in options if o['work_order_id'] == oid), oid))
    adapter = TravelTimeAdapter(db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1)))
    for order_id in order_ids:
        if deadline is not None and monotonic() >= deadline:
            break
        for option in sorted((o for o in options if o['work_order_id'] == order_id), key=keys[method]):
            if deadline is not None and monotonic() >= deadline:
                return selected
            if not all(compatible(db, option, other, adapter) for other in selected):
                continue
            reasons, _, _ = slot_reasons(db, db.get(m.TechnicianProfile, option['technician_id']), db.get(m.WorkOrder, order_id), option['starts_at'], option['ends_at'], reference, [candidate_booking(o) for o in selected])
            if not reasons:
                selected.append(option); break
    return selected


def metrics(options):
    return {'assigned_count': len(options), 'priority_weighted_coverage': sum(WEIGHTS[o['priority']] for o in options),
            'estimated_travel_workload_cost': sum(o['estimated_travel_minutes'] + o['workload_minutes'] for o in options)}


def solve_cp_sat(db, options, timeout_seconds=3.0):
    options = sorted(options, key=lambda o: (o['work_order_id'], o['technician_id'], o['starts_at']))
    model = cp_model.CpModel()
    variables = [model.NewBoolVar(f'option_{i}') for i in range(len(options))]
    for order_id in sorted(set(o['work_order_id'] for o in options)):
        model.Add(sum(variables[i] for i, o in enumerate(options) if o['work_order_id'] == order_id) <= 1)
    adapter = TravelTimeAdapter(db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1)))
    for i, option in enumerate(options):
        for j in range(i):
            if option['technician_id'] == options[j]['technician_id'] and not compatible(db, option, options[j], adapter):
                model.Add(variables[i] + variables[j] <= 1)
    coverage = sum(WEIGHTS[o['priority']] * variables[i] for i, o in enumerate(options))
    cost = sum((o['estimated_travel_minutes'] + o['workload_minutes']) * variables[i] for i, o in enumerate(options))
    solver = cp_model.CpSolver()
    deadline = monotonic() + timeout_seconds
    solver.parameters.num_search_workers = 1
    solver.parameters.random_seed = 0
    def solve_stage():
        solver.parameters.max_time_in_seconds = max(0.0, deadline - monotonic())
        return solver.Solve(model)
    statuses, selected = [], []
    model.Maximize(coverage)
    status = solve_stage()
    statuses.append(solver.StatusName(status))
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return [], solver.StatusName(status), statuses
    selected = [o for i, o in enumerate(options) if solver.Value(variables[i])]
    if status != cp_model.OPTIMAL:
        return selected, 'FEASIBLE', statuses
    optimal_coverage = solver.Value(coverage) if variables else 0
    model.Add(coverage == optimal_coverage)
    model.Minimize(cost)
    status = solve_stage()
    statuses.append(solver.StatusName(status))
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        # Preserve the proven-coverage incumbent, but cost/ties are not proven.
        return selected, 'FEASIBLE', statuses
    selected = [o for i, o in enumerate(options) if solver.Value(variables[i])]
    if status != cp_model.OPTIMAL:
        return selected, 'FEASIBLE', statuses
    model.Add(cost == (solver.Value(cost) if variables else 0))
    # Exact deterministic tie-break: fix each option in canonical order. A rank
    # sum alone permits tied subsets, so it is not used as a uniqueness claim.
    for i, variable in enumerate(variables):
        model.Maximize(variable)
        status = solve_stage()
        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            statuses.append(solver.StatusName(status))
            return selected, 'FEASIBLE', statuses
        selected = [o for j, o in enumerate(options) if solver.Value(variables[j])]
        if status != cp_model.OPTIMAL:
            statuses.append('FEASIBLE')
            return selected, 'FEASIBLE', statuses
        model.Add(variable == solver.Value(variable))
    statuses.append('OPTIMAL')
    return selected, 'OPTIMAL', statuses
