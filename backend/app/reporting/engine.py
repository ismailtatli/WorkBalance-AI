"""Versioned descriptive indicators; no composite rating or causal attribution."""
import hashlib
import json
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from fastapi import HTTPException
from sqlalchemy import select, or_, func
from .. import models as m
from ..dispatch.policy import scheduling_lock, utc
from .evidence import verification_evidence

FORMULA_VERSION = 'service-evidence-v1'
FORMULAS = {FORMULA_VERSION: {
    'minimum_rate_visits': 3, 'minimum_feedback_count': 3,
    'arrival_policy': 'appointment_start <= authenticated arrival event time < appointment_end',
    'documentation_policy': 'notes >= 10 characters; complete typed checklist; documented outcome; unresolved reason and evidence >= 10 characters when unresolved',
    'safety_policy': 'explicit true required checklist items / all explicitly recorded required checklist items; not an independent safety inspection',
    'resolution_policy': 'documented RESOLVED with supported checklist and notes / verified visits with a documented outcome',
}}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def in_period(value, start, end):
    return value is not None and start <= value < end


def collect_evidence(db, technician_id, start, end):
    query = (select(m.ServiceVisit).join(m.Booking).where(m.Booking.technician_id == technician_id,
        or_((m.ServiceVisit.verified_at >= start) & (m.ServiceVisit.verified_at < end),
            (m.Booking.starts_at >= start) & (m.Booking.starts_at < end),
            (m.ServiceVisit.completed_at >= start) & (m.ServiceVisit.completed_at < end)))
        .order_by(m.ServiceVisit.id))
    qualified, excluded = [], []
    for visit in db.scalars(query):
        events = list(db.scalars(select(m.ServiceEvent).where(m.ServiceEvent.visit_id == visit.id).order_by(m.ServiceEvent.id)))
        event_ids = [e.id for e in events]
        reason = None
        if visit.status != 'VERIFIED':
            reason = 'NOT_MANAGER_VERIFIED'
        elif not visit.verified_at:
            reason = 'MISSING_VERIFICATION_TIMESTAMP'
        elif not in_period(visit.verified_at, start, end):
            reason = 'VERIFIED_OUTSIDE_REPORTING_PERIOD'
        elif not visit.verified_by:
            reason = 'MISSING_VERIFIER'
        verification = next((e for e in reversed(events) if e.action == 'VISIT_VERIFIED' and e.actor_id == visit.verified_by), None)
        verifier = db.get(m.User, visit.verified_by) if visit.verified_by else None
        verifier_role = verification.details.get('verifier_role', verifier.role if verifier else None) if verification else None
        if not reason and (not verification or abs((verification.created_at - visit.verified_at).total_seconds()) > 60):
            reason = 'MISSING_MATCHING_VERIFICATION_EVENT'
        if not reason and verifier_role not in ('SERVICE_MANAGER','ADMINISTRATOR'):
            reason = 'UNAUTHORIZED_VERIFIER'
        if reason:
            excluded.append({'visit_id': visit.id, 'service_event_ids': event_ids, 'status': visit.status, 'reason': reason})
            continue
        booking = db.get(m.Booking, visit.booking_id)
        order = db.get(m.WorkOrder, booking.work_order_id)
        submitted = next((e for e in reversed(events) if e.action == 'VISIT_SUBMITTED' and e.id < verification.id), None)
        frozen = verification.details.get('verified_evidence')
        if frozen:
            pack = dict(frozen)
            if pack.get('visit_id') != visit.id or pack.get('technician_id') != technician_id or pack.get('submitted_event_id') != (submitted.id if submitted else None):
                excluded.append({'visit_id':visit.id,'service_event_ids':event_ids,'status':visit.status,'reason':'INCONSISTENT_VERIFICATION_EVIDENCE'})
                continue
            pack['provenance'] = 'IMMUTABLE_VERIFICATION_EVIDENCE'
        else:
            pack = verification_evidence(db, visit, booking, order)
            # Legacy verification: use immutable submission data rather than
            # silently treating mutable current visit text as historical proof.
            details = submitted.details if submitted else {}
            pack.update(notes=details.get('notes'), outcome=details.get('outcome'),
                checklist_results=details.get('checklist_results', {}), unresolved_reason=details.get('reason'),
                diagnostic_evidence=details.get('evidence'))
            pack['provenance'] = 'LEGACY_SUBMISSION_WITH_CURRENT_ORDER_CONTEXT'
        pack.update(verification_event_id=verification.id, verified_at=visit.verified_at.isoformat(), verifier_id=visit.verified_by,
                    verifier_role=verifier_role, source_event_ids=sorted(set([verification.id] + ([submitted.id] if submitted else []) + ([pack['arrival_event_id']] if pack.get('arrival_event_id') else []))))
        # Only actual events on this visit can support arrival or submission.
        arrival = next((e for e in events if e.id == pack.get('arrival_event_id') and e.action == 'VISIT_ON_SITE' and e.id < (submitted.id if submitted else verification.id)), None)
        technician = db.get(m.TechnicianProfile, technician_id)
        if not arrival or arrival.actor_id != technician.user_id or not submitted or arrival.created_at > submitted.created_at:
            pack['arrival_at'], pack['arrival_event_id'] = None, None
        else:
            pack['arrival_at'] = arrival.created_at.isoformat()
        if not submitted or submitted.actor_id != technician.user_id:
            pack.update(notes=None,outcome=None,checklist_results={},submitted_event_id=None)
        qualified.append(pack)
    feedback = []
    for item in db.scalars(select(m.CustomerFeedback).where(m.CustomerFeedback.visit_id.in_([p['visit_id'] for p in qualified])).order_by(m.CustomerFeedback.id)):
        account = db.get(m.User, item.customer_user_id)
        pack = next(p for p in qualified if p['visit_id'] == item.visit_id)
        # Feedback refers to visits verified in this period. Later authenticated
        # responses create a new evidence revision instead of rewriting history.
        if item.created_at > m.now():
            continue
        valid = account is not None and account.role == 'CUSTOMER' and account.customer_id == pack['customer_id']
        feedback.append({'id':item.id,'visit_id':item.visit_id,'customer_user_id':item.customer_user_id,
            'rating':item.rating,'comment':item.comment,'created_at':item.created_at.isoformat(),
            'authenticated':valid})
    return {'qualified_visits': qualified, 'excluded_visits': excluded, 'customer_feedback': feedback}


def documentation(pack):
    expected, results = pack.get('required_checklist') or [], pack.get('checklist_results') or {}
    if not isinstance(expected,list) or not isinstance(results,dict) or any(not isinstance(key,str) for key in expected):
        return False
    notes = pack.get('notes') or ''
    outcome = pack.get('outcome')
    complete = (len(notes.strip()) >= 10 and bool(expected) and set(expected) == set(results)
                and all(type(v) is bool for v in results.values()) and outcome in ('RESOLVED','UNRESOLVED'))
    if outcome == 'UNRESOLVED':
        from ..visits import UNRESOLVED_REASONS
        complete = complete and pack.get('unresolved_reason') in UNRESOLVED_REASONS and len((pack.get('diagnostic_evidence') or '').strip()) >= 10
    return bool(complete)


def calculate(technician_id, start, end, version, evidence):
    if version not in FORMULAS:
        raise HTTPException(422, 'Unsupported formula version. Historical formula definitions cannot be silently replaced.')
    definition = FORMULAS[version]
    visits, feedback = evidence['qualified_visits'], evidence['customer_feedback']
    period = {'start':start.isoformat(),'end_exclusive':end.isoformat(),'basis':'manager verification timestamp in UTC'}
    global_exclusions = evidence['excluded_visits']
    metrics = []
    contexts = {'unresolved_reasons':{}, 'complexity':{}, 'interpretation':'Descriptive service outcomes reflect parts availability, customer access, and case mix; unresolved work is not automatically technician fault. No overall score or pay/disciplinary decision is generated.'}
    for pack in visits:
        if pack.get('unresolved_reason'):
            reason = pack['unresolved_reason']; contexts['unresolved_reasons'][reason] = contexts['unresolved_reasons'].get(reason,0)+1
        complexity = pack.get('complexity') or 'UNKNOWN'
        contexts['complexity'][complexity] = contexts['complexity'].get(complexity,0)+1

    def metric(key, title, numerator, denominator, unit, formula, sources, minimum, excluded=None, contributions=None, support_count=None):
        excluded = excluded or []
        support = len(sources) if support_count is None else support_count
        if not visits:
            status = 'NO_DATA'
        elif support == 0:
            status = 'MISSING_DATA'
        elif support < minimum:
            status = 'INSUFFICIENT_EVIDENCE'
        elif excluded:
            status = 'PARTIAL_DATA'
        else:
            status = 'AVAILABLE'
        value = None
        if status in ('AVAILABLE','PARTIAL_DATA') and denominator:
            factor = 100 if unit == 'percent' else 1
            value = float((Decimal(numerator)*factor/Decimal(denominator)).quantize(Decimal('0.01'),rounding=ROUND_HALF_UP))
        metrics.append({'key':key,'title':title,'value':value,'status':status,'missing_data_status':status,
            'numerator':numerator,'denominator':denominator,'unit':unit,'formula':formula,'formula_version':version,
            'reporting_period':period,'minimum_evidence':minimum,'supporting_visit_count':support,
            'source_visit_ids':[p['visit_id'] for p in sources],
            'source_service_event_ids':sorted({id for p in sources for id in p['source_event_ids']}),
            'source_feedback_ids':[f['id'] for f in feedback if key == 'customer_feedback' and f['authenticated']],
            'excluded_records':global_exclusions+excluded,'context':contexts,
            'contributions':contributions or []})

    metric('verified_visits','Verified service visits',len(visits),1,'visits','COUNT(manager-verified visits with matching authorized verification events)',visits,1)
    valid = [p for p in visits if p.get('outcome') in ('RESOLVED','UNRESOLVED')]
    excluded = [{'visit_id':p['visit_id'],'reason':'MISSING_DOCUMENTED_OUTCOME'} for p in visits if p not in valid]
    contributions = [{'visit_id':p['visit_id'],'numerator':int(p['outcome']=='RESOLVED' and documentation(p) and all(p['checklist_results'].values())),'denominator':1} for p in valid]
    metric('resolution_rate','Supported resolution rate',sum(c['numerator'] for c in contributions),len(valid),'percent',
           '100 × supported RESOLVED visits / verified visits with a documented RESOLVED or UNRESOLVED outcome',valid,definition['minimum_rate_visits'],excluded,contributions)
    valid, excluded, contributions = [], [], []
    for p in visits:
        try:
            if not p.get('arrival_at'): raise ValueError()
            arrival, a, b = [utc(datetime.fromisoformat(p[key])) for key in ('arrival_at','appointment_start','appointment_end')]
            if b <= a: raise ValueError()
            valid.append(p); contributions.append({'visit_id':p['visit_id'],'numerator':int(a <= arrival < b),'denominator':1,'arrival_event_id':p['arrival_event_id'],'arrival_at':p['arrival_at'],'appointment_start':p['appointment_start'],'appointment_end':p['appointment_end']})
        except (ValueError,TypeError,KeyError,HTTPException):
            excluded.append({'visit_id':p['visit_id'],'reason':'MISSING_OR_INVALID_AUTHENTICATED_ARRIVAL'})
    metric('appointment_adherence','Appointment adherence',sum(c['numerator'] for c in contributions),len(valid),'percent',
           '100 × authenticated arrivals within [appointment start, appointment end) / verified visits with valid arrival evidence',valid,definition['minimum_rate_visits'],excluded,contributions)
    contributions = [{'visit_id':p['visit_id'],'numerator':int(documentation(p)),'denominator':1} for p in visits]
    metric('documentation','Documentation completeness',sum(c['numerator'] for c in contributions),len(visits),'percent',
           '100 × verified submissions meeting the published documentation requirements / verified visits',visits,definition['minimum_rate_visits'],[],contributions)
    valid, excluded, contributions = [], [], []
    for p in visits:
        required, results = p.get('required_checklist') or [], p.get('checklist_results') or {}
        if not isinstance(required,list) or not isinstance(results,dict) or not required or any(not isinstance(key,str) for key in required) or set(required) != set(results) or any(type(v) is not bool for v in results.values()):
            excluded.append({'visit_id':p['visit_id'],'reason':'MISSING_OR_UNTYPED_REQUIRED_CHECKLIST'}); continue
        valid.append(p); contributions.append({'visit_id':p['visit_id'],'numerator':sum(results[key] is True for key in required),'denominator':len(required)})
    metric('procedure_compliance','Safety / procedure checklist',sum(c['numerator'] for c in contributions),sum(c['denominator'] for c in contributions),'percent',
           '100 × explicitly passed required checklist items / explicitly recorded required checklist items; this is recorded procedure evidence, not an independent safety audit',valid,definition['minimum_rate_visits'],excluded,contributions)
    valid_feedback = [f for f in feedback if f['authenticated']]
    feedback_ids = {f['visit_id'] for f in valid_feedback}
    sources = [p for p in visits if p['visit_id'] in feedback_ids]
    excluded = [{'visit_id':p['visit_id'],'reason':'OPTIONAL_AUTHENTICATED_FEEDBACK_NOT_PROVIDED'} for p in visits if p['visit_id'] not in feedback_ids]
    contributions = [{'visit_id':f['visit_id'],'feedback_id':f['id'],'numerator':f['rating'],'denominator':1} for f in valid_feedback]
    metric('customer_feedback','Authenticated customer feedback',sum(f['rating'] for f in valid_feedback),len(valid_feedback),'rating / 5',
           'SUM(authenticated customer ratings) / COUNT(authenticated ratings for manager-verified visits); optional, received by snapshot generation for visits in this verification period, and never imputed',sources,definition['minimum_feedback_count'],excluded,contributions,len(valid_feedback))
    return {'technician_id':technician_id,'reporting_period':period,'formula_version':version,
        'formula_definition':definition,'metrics':metrics,'context':contexts,
        'excluded_records':global_exclusions,'qualified_visit_ids':[p['visit_id'] for p in visits],
        'no_overall_performance_score':True}


def generate(db, actor, technician_id, start, end, version):
    if version not in FORMULAS:
        raise HTTPException(422, 'Unsupported formula version.')
    scheduling_lock(db)
    evidence = collect_evidence(db, technician_id, start, end)
    report = calculate(technician_id,start,end,version,evidence)
    identity = {'technician_id':technician_id,'period_start':start.isoformat(),'period_end':end.isoformat(),
        'formula_version':version,'formula_definition':FORMULAS[version],'evidence':evidence}
    evidence_hash = hashlib.sha256(canonical(identity).encode()).hexdigest()
    conditions = (m.ReportSnapshot.technician_id == technician_id,m.ReportSnapshot.period_start == start,
        m.ReportSnapshot.period_end == end,m.ReportSnapshot.formula_version == version)
    existing = db.scalar(select(m.ReportSnapshot).where(*conditions,m.ReportSnapshot.evidence_hash == evidence_hash))
    if existing:
        return existing, True
    revision = (db.scalar(select(func.max(m.ReportSnapshot.revision)).where(*conditions)) or 0)+1
    snapshot = m.ReportSnapshot(technician_id=technician_id,period_start=start,period_end=end,formula_version=version,
        evidence_hash=evidence_hash,revision=revision,report=report,evidence=evidence,created_by=actor.id)
    db.add(snapshot); db.flush()
    return snapshot, False
