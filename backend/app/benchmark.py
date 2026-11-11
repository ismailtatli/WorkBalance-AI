"""Reproducible synthetic benchmark in disposable transaction-local schemas.

Business/demo databases are never reset. All methods receive the same candidate
set, inputs, validation rules, and nominal runtime budget. Wall-clock timings
are measured observations, not deterministic fixtures or superiority claims.
"""
import argparse
import csv
import hashlib
import json
import os
import platform
import sys
import uuid
from datetime import datetime, timedelta, timezone
from importlib.metadata import version
from pathlib import Path
from time import perf_counter, monotonic
from sqlalchemy import create_engine, text, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from .db import Base
from . import models as m
from .dispatch.policy import snapshot, POLICY, TravelTimeAdapter, order_context
from .dispatch.eligibility import enumerate_candidates, slot_reasons
from .dispatch.optimizer import METHODS, baseline, solve_cp_sat, metrics, compatible, candidate_booking
from .dispatch.booking import BookingValidator

CASES=('scarce_specialist','travel_and_window','no_valid_certificates')
REFERENCE=datetime(2026,11,11,0,0,tzinfo=timezone.utc)


def fixture(db,case):
    def add(cls,**values):
        obj=cls(**values);db.add(obj);db.flush();return obj
    customer=add(m.Customer,name='Synthetic Benchmark Manufacturing',synthetic=True)
    manager=add(m.User,email='benchmark.manager@example.test',name='Synthetic benchmark manager',role='SERVICE_MANAGER',password_hash='not-a-login-account')
    site=add(m.Site,customer_id=customer.id,name='Synthetic benchmark plant',address='Synthetic facility',location_code='SITE',service_region='MARMARA',timezone='Europe/Istanbul')
    model=add(m.MachineModel,name='Synthetic MX-500 benchmark',manufacturer='Synthetic Machine Works')
    template=add(m.ServiceTemplate,model_id=model.id,name='Synthetic fixture',version=1,fields=[])
    skill=add(m.Skill,name='Synthetic general CNC competency',model_id=model.id)
    specialist=add(m.Skill,name='Synthetic specialist competency',model_id=model.id)
    start=REFERENCE+timedelta(hours=7)  # 10:00 at the site
    technicians=[]
    for index in range(3 if case=='travel_and_window' else 2):
        account=add(m.User,email=f'benchmark.tech{index}@example.test',name=f'Synthetic technician {index+1}',role='TECHNICIAN',password_hash='not-a-login-account')
        tech=add(m.TechnicianProfile,user_id=account.id,base_location=f'BASE_{index}',service_region='MARMARA',timezone='Europe/Istanbul',work_hours={str(day):['08:00','17:00'] for day in range(5)})
        add(m.TechnicianSkill,technician_id=tech.id,skill_id=skill.id,level=1 if index==2 else 4,verified_by=manager.id,verified_at=REFERENCE-timedelta(days=10),certification='SYN-BENCH',valid_until=REFERENCE-timedelta(days=1) if case=='no_valid_certificates' else REFERENCE+timedelta(days=365))
        if index==0:
            add(m.TechnicianSkill,technician_id=tech.id,skill_id=specialist.id,level=4,verified_by=manager.id,verified_at=REFERENCE-timedelta(days=10),certification='SYN-SPECIALIST',valid_until=REFERENCE+timedelta(days=365))
        add(m.Availability,technician_id=tech.id,starts_at=start-timedelta(hours=2),ends_at=start+timedelta(hours=7))
        technicians.append(tech)
    matrix={'SITE':{'SITE':0,'OTHER':10},'OTHER':{'SITE':45}}
    for index in range(len(technicians)):
        matrix[f'BASE_{index}']={'SITE':30-index*5,'OTHER':20}
        matrix['SITE'][f'BASE_{index}']=35-index*5
        matrix['OTHER'][f'BASE_{index}']=30
    add(m.TravelMatrix,version='synthetic-benchmark-directed-v1',minutes=matrix,description='Synthetic directed estimates; no real driving-time claim.',created_at=REFERENCE)
    def order(index,priority,window_hours=1):
        machine=add(m.InstalledMachine,customer_id=customer.id,site_id=site.id,model_id=model.id,asset_tag=f'BENCH-CNC-{index}',serial_number=f'SYN-BENCH-{index}')
        req=add(m.ServiceRequest,reference=f'SR-BENCH-{index}',customer_id=customer.id,machine_id=machine.id,model_id=model.id,template_id=template.id,template_snapshot={'name':template.name,'version':1,'fields':[]},answers={},summary='Synthetic reproducible dispatch task',description='Synthetic benchmark business fixture, separate from application data and test results.',customer_urgency='NORMAL',manager_priority=priority,status='ACCEPTED',created_by=manager.id,created_at=REFERENCE)
        wo=add(m.WorkOrder,reference=f'WO-BENCH-{index}',request_id=req.id,appointment_start=start,appointment_end=start+timedelta(hours=window_hours),created_at=REFERENCE)
        add(m.SkillRequirement,work_order_id=wo.id,skill_id=skill.id,min_level=3,requires_certificate=True)
        return wo
    orders=[order(1,'HIGH'),order(2,'NORMAL')]
    if case=='scarce_specialist':
        add(m.SkillRequirement,work_order_id=orders[1].id,skill_id=specialist.id,min_level=3,requires_certificate=True)
    if case=='travel_and_window':
        orders[0].appointment_end=start+timedelta(hours=2);orders[1].appointment_end=start+timedelta(hours=2)
        db.get(m.ServiceRequest,orders[0].request_id).manager_priority='CRITICAL'
        orders.append(order(3,'HIGH',2))
        occupied=order(4,'LOW',2);occupied.status='SCHEDULED'
        add(m.Booking,work_order_id=occupied.id,technician_id=technicians[0].id,starts_at=start-timedelta(minutes=30),ends_at=start+timedelta(minutes=30),location_code='OTHER',status='CONFIRMED',created_at=REFERENCE)
    db.flush()
    return orders


def validate_selection(db,selected,reference):
    violations=[]
    validator=BookingValidator(db)
    adapter=TravelTimeAdapter(db.scalar(select(m.TravelMatrix).order_by(m.TravelMatrix.id.desc()).limit(1)))
    for i,option in enumerate(selected):
        proposal=candidate_booking(option)
        reasons=validator.validate(proposal,reference=reference)
        reasons+=slot_reasons(db,db.get(m.TechnicianProfile,option['technician_id']),db.get(m.WorkOrder,option['work_order_id']),option['starts_at'],option['ends_at'],reference,[candidate_booking(o) for o in selected[:i]])[0]
        if reasons:violations.append({'work_order_id':option['work_order_id'],'reasons':sorted(set(reasons))})
        for earlier in selected[:i]:
            if not compatible(db,option,earlier,adapter):violations.append({'work_order_id':option['work_order_id'],'reasons':['PAIRWISE_CONFLICT']})
    return violations


def run_case(db,case,budget_seconds):
    orders=fixture(db,case)
    inputs,input_hash=snapshot(db,REFERENCE)
    started=perf_counter();options=[c for c in enumerate_candidates(db,orders,REFERENCE) if c['eligible']]
    eligibility_seconds=perf_counter()-started
    rows=[]
    for method in METHODS:
        started=perf_counter()
        if method=='B4_CP_SAT':
            selected,status,stages=solve_cp_sat(db,options,budget_seconds)
            fallback=status!='OPTIMAL' or 'UNKNOWN' in stages
            if fallback:selected=baseline(db,options,'B3_EARLIEST_FEASIBLE',REFERENCE)
        else:
            selected=baseline(db,options,method,REFERENCE,deadline=monotonic()+budget_seconds);status='BASELINE';stages=[];fallback=False
        elapsed=perf_counter()-started
        violations=validate_selection(db,selected,REFERENCE)
        windows=sum(o['starts_at']>=db.get(m.WorkOrder,o['work_order_id']).appointment_start and o['ends_at']<=db.get(m.WorkOrder,o['work_order_id']).appointment_end for o in selected)
        allocation=[{key:(value.isoformat() if isinstance(value,datetime) else value) for key,value in option.items() if key in ('work_order_id','technician_id','starts_at','ends_at')} for option in sorted(selected,key=lambda o:o['work_order_id'])]
        rows.append({'scenario':case,'method':method,'fixture_hash':input_hash,'policy_version':POLICY,
            'nominal_runtime_budget_seconds':budget_seconds,'compute_seconds':elapsed,'eligibility_seconds_shared':eligibility_seconds,
            'measured_over_nominal_budget':elapsed>budget_seconds,
            **metrics(selected),'estimated_travel_proxy_minutes':sum(o['estimated_travel_minutes'] for o in selected),
            'window_feasible_count':windows,'window_feasibility_denominator':len(selected),
            'hard_constraint_violations':len(violations),'violation_details':violations,
            'solver_status':status,'stage_statuses':stages,'fallback_used':fallback,
            'selection':allocation,'selection_hash':hashlib.sha256(json.dumps(allocation,sort_keys=True).encode()).hexdigest()})
    return rows


def run_benchmark(url,output,repeats=3,budget_seconds=2.0,cases=CASES):
    parsed=make_url(url)
    if parsed.get_backend_name()!='postgresql' or not parsed.database.endswith('_benchmark'):
        raise RuntimeError('Refusing benchmark: use an isolated PostgreSQL database ending in _benchmark.')
    if not 1<=repeats<=20 or not 0<=budget_seconds<=10:raise ValueError('Choose 1–20 repeats and a budget of 0–10 seconds.')
    engine=create_engine(url,pool_pre_ping=True)
    with engine.begin() as connection:
        connection.execute(text('CREATE EXTENSION IF NOT EXISTS btree_gist'))
    rows=[]
    try:
        for case in cases:
            if case not in CASES:raise ValueError('Unknown fixture.')
            for repeat in range(1,repeats+1):
                with engine.connect() as connection:
                    transaction=connection.begin()
                    schema='benchmark_'+uuid.uuid4().hex
                    try:
                        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
                        connection.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
                        scoped=connection.execution_options(schema_translate_map={None:schema})
                        Base.metadata.create_all(scoped)
                        with Session(bind=scoped,expire_on_commit=False) as db:
                            current=run_case(db,case,budget_seconds)
                            rows.extend([{**row,'repeat':repeat} for row in current])
                    finally:
                        transaction.rollback()  # includes schema, tables, and all fixture records
    finally:
        engine.dispose()
    repeatability={f'{case}/{method}':len({r['selection_hash'] for r in rows if r['scenario']==case and r['method']==method})==1 and len({r['fixture_hash'] for r in rows if r['scenario']==case and r['method']==method})==1 for case in cases for method in METHODS}
    artifact={'schema_version':'benchmark-v1','synthetic_fixtures':True,'recorded_at_utc':m.now().isoformat(),
        'reference_utc':REFERENCE.isoformat(),'python_version':platform.python_version(),'ortools_version':version('ortools'),
        'repeats':repeats,'nominal_budget_seconds_per_method':budget_seconds,'repeatability':repeatability,
        'timing_scope':'Measured selection/model-build/fallback time. Shared eligibility is reported separately. CP-SAT budget applies to solver stages; baseline loops check the same budget between options. Safe CP-SAT fallback time is measured as part of the method. Over-budget observations are explicit, not hidden.',
        'interpretation':'Descriptive results on named synthetic fixtures only. No statistical significance or general superiority is claimed. Timings are measured and are not expected to be identical across repetitions.',
        'rows':rows}
    output=Path(output);output.mkdir(parents=True,exist_ok=True)
    (output/'benchmark-results.json').write_text(json.dumps(artifact,indent=2,sort_keys=True)+'\n')
    columns=['scenario','repeat','method','fixture_hash','selection_hash','priority_weighted_coverage','assigned_count','hard_constraint_violations','estimated_travel_proxy_minutes','estimated_travel_workload_cost','window_feasible_count','window_feasibility_denominator','nominal_runtime_budget_seconds','compute_seconds','eligibility_seconds_shared','measured_over_nominal_budget','solver_status','fallback_used']
    with (output/'benchmark-results.csv').open('w',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=columns,extrasaction='ignore');writer.writeheader();writer.writerows(rows)
    return artifact

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',default='../docs/benchmarks')
    parser.add_argument('--repeats',type=int,default=3)
    parser.add_argument('--budget-seconds',type=float,default=2.0)
    args=parser.parse_args()
    result=run_benchmark(os.getenv('BENCHMARK_DATABASE_URL','postgresql+psycopg://workbalance:benchmark-only@localhost:5435/workbalance_benchmark'),args.output,args.repeats,args.budget_seconds)
    print(json.dumps({'rows':len(result['rows']),'repeatable':all(result['repeatability'].values()),'hard_constraint_violations':sum(r['hard_constraint_violations'] for r in result['rows']),'output':str(Path(args.output).resolve())}))
