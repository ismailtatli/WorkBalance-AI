"""Additive synthetic business history. Never resets existing operations.

Historical records below are explicit synthetic fixtures, not test results or
claims about services that occurred in the real world. Reports use these actual
PostgreSQL rows and the same production reporting engine.
"""
import os
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from . import models as m
from .db import SessionLocal
from .seed import seed
from .seed_phase2 import seed_phase2
from .security import hasher
from .dispatch.policy import scheduling_lock, ensure_requirements
from .reporting.evidence import verification_evidence
from .reporting.engine import generate, FORMULA_VERSION
from .services import audit

PERIOD_START=datetime(2026,10,1,tzinfo=timezone.utc)
PERIOD_END=datetime(2026,11,1,tzinfo=timezone.utc)


def seed_phase3(db,password,include_operations=True):
    if include_operations: seed_phase2(db,password)
    else: seed(db,password)
    scheduling_lock(db)
    def add(cls,lookup,**values):
        item=db.scalar(select(cls).filter_by(**lookup))
        if not item:
            item=cls(**lookup,**values);db.add(item);db.flush()
        return item
    manager=db.scalar(select(m.User).where(m.User.email=='manager@workbalance.test'))
    admin=db.scalar(select(m.User).where(m.User.email=='admin@workbalance.test'))
    customer=db.scalar(select(m.User).where(m.User.email=='customer@marmara.test'))
    machine=db.scalar(select(m.InstalledMachine).where(m.InstalledMachine.asset_tag=='CNC-014'))
    original=db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference=='SR-2026-0118'))
    team=add(m.ServiceTeam,{'name':'Marmara Service Operations'})
    other_team=add(m.ServiceTeam,{'name':'Coastal Specialist Operations'})
    assignment=add(m.ManagerTeam,{'manager_id':manager.id,'team_id':team.id},can_view_evidence=True,can_export=True)
    add(m.UserPermission,{'user_id':admin.id,'permission':'MANAGE_REPORT_ACCESS'})
    # This permission manages access; it does not grant the administrator access
    # to any private report. Explicit subject grants remain empty by default.
    actors=[]
    for email,name,subject_team in [('report.technician@workbalance.test','Avery Stone',team),('coastal.technician@workbalance.test','Jordan Vale',other_team)]:
        account=add(m.User,{'email':email},name=name,role='TECHNICIAN',password_hash=hasher.hash(password))
        profile=add(m.TechnicianProfile,{'user_id':account.id},home_location='Synthetic historical field service base',
            base_location='BASE_REPORT',service_region='MARMARA',work_hours={str(i):['08:00','17:00'] for i in range(5)})
        add(m.TechnicianTeam,{'technician_id':profile.id,'team_id':subject_team.id})
        actors.append((account,profile))
    for profile in db.scalars(select(m.TechnicianProfile).where(m.TechnicianProfile.id.notin_([p.id for _,p in actors]))):
        add(m.TechnicianTeam,{'technician_id':profile.id,'team_id':team.id})
    technician,profile=actors[0]
    scenarios=[
        ('01',5,'Spindle alignment verified','RESOLVED',None,'STANDARD',5,True,5),
        ('02',6,'Replacement spindle bearing required','UNRESOLVED','PARTS_REQUIRED','HIGH',8,True,4),
        ('03',7,'Coolant sensor calibration completed','RESOLVED',None,'STANDARD',75,True,4),
        ('04',8,'Production access unavailable','UNRESOLVED','ACCESS_BLOCKED','HIGH',10,True,None),
        ('05',9,'Preventive spindle inspection','RESOLVED',None,'LOW',None,True,None),
        ('06',12,'Guard interlock adjustment verified','RESOLVED',None,'STANDARD',5,True,None),
        ('07',13,'Submitted report awaiting independent review','RESOLVED',None,'STANDARD',4,False,None),
    ]
    for suffix,day,summary,outcome,reason,complexity,arrival_minutes,verified,rating in scenarios:
        _history(db,add,manager,customer,technician,profile,machine,original,'P3-'+suffix,day,summary,outcome,reason,complexity,arrival_minutes,verified,rating)
    other_account,other_profile=actors[1]
    _history(db,add,manager,customer,other_account,other_profile,machine,original,'P3-COASTAL-01',14,
        'Specialist evidence sample with limited support','RESOLVED',None,'HIGH',6,True,None)
    # A first-party requester must never see a private technician report through
    # feedback. These are separate customer-owned and technician-private entities.
    db.commit()
    item,reused=generate(db,manager,profile.id,PERIOD_START,PERIOD_END,FORMULA_VERSION)
    if not reused:
        audit(db,manager,item,'SYNTHETIC_REPORT_PREPARED',{'synthetic':True,'period':'2026-10','evidence_hash':item.evidence_hash})
    db.commit()
    return {'technician_id':profile.id,'other_technician_id':other_profile.id,'report_id':item.id,'period_start':PERIOD_START.isoformat(),'period_end':PERIOD_END.isoformat()}


def _history(db,add,manager,customer,technician,profile,machine,original,suffix,day,summary,outcome,reason,complexity,arrival_minutes,verified,rating, business=None):
    business = business or {}
    reference='SR-SYN-'+suffix
    existing=db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.reference==reference))
    if existing:
        return
    start=datetime(2026,10,day,6,0,tzinfo=timezone.utc)
    end=start+timedelta(hours=1)
    req=m.ServiceRequest(reference=reference,customer_id=machine.customer_id,machine_id=machine.id,model_id=machine.model_id,
        template_id=original.template_id,template_snapshot=original.template_snapshot,
        answers={'fault_code':'E204','machine_stopped':reason!='ACCESS_BLOCKED'},summary=summary,
        description=business.get('description', 'SYNTHETIC DATA: historical industrial service fixture, not an observed real-world service or a software test result.'),
        customer_urgency='NORMAL',manager_priority='NORMAL',status='ACCEPTED',created_by=customer.id,created_at=start-timedelta(days=2))
    db.add(req);db.flush()
    order=m.WorkOrder(reference='WO-SYN-'+suffix,request_id=req.id,status=('CLOSED' if outcome=='RESOLVED' else 'FOLLOW_UP_REQUIRED') if verified else 'AWAITING_REVIEW',
        appointment_start=start,appointment_end=end,service_complexity=complexity,created_at=start-timedelta(days=1))
    db.add(order);db.flush();ensure_requirements(db,order)
    for required in db.scalars(select(m.SkillRequirement).where(m.SkillRequirement.work_order_id==order.id)):
        add(m.TechnicianSkill,{'technician_id':profile.id,'skill_id':required.skill_id},level=4,verified_by=manager.id,
            verified_at=datetime(2026,9,1,tzinfo=timezone.utc),certification='SYN-HISTORY-CNC',valid_until=datetime(2027,1,1,tzinfo=timezone.utc))
    booking=m.Booking(work_order_id=order.id,technician_id=profile.id,starts_at=start,ends_at=end,location_code=business.get('location_code', 'GEBZE'),status='COMPLETED' if verified else 'CONFIRMED',created_at=start-timedelta(days=1))
    db.add(booking);db.flush()
    notes=business.get('notes', 'Synthetic service record: '+summary+'. Diagnostic findings and machine-specific checklist results are recorded.')
    diagnostic=('Spare-parts shortage: replacement bearing required; the machine remains isolated.' if reason=='PARTS_REQUIRED' else
        'Customer production access was unavailable; service work was deferred safely.' if reason=='ACCESS_BLOCKED' else
        'Synthetic diagnostic readings and procedure results support the recorded resolution.')
    diagnostic = business.get('evidence', diagnostic)
    checks={key:(False if reason and index==1 else True) for index,key in enumerate(order.checklist)}
    completion=start+timedelta(minutes=max(50,(arrival_minutes or 0)+30))
    visit=m.ServiceVisit(booking_id=booking.id,status='VERIFIED' if verified else 'SUBMITTED',notes=notes,
        checklist_results=checks,outcome=outcome,unresolved_reason=reason,evidence=diagnostic,completed_at=completion,
        verified_by=manager.id if verified else None,verified_at=completion+timedelta(hours=1) if verified else None)
    db.add(visit);db.flush()
    for action,timestamp in [('VISIT_SCHEDULED',start-timedelta(days=1)),('VISIT_TRAVELING',start-timedelta(minutes=30))]:
        db.add(m.ServiceEvent(visit_id=visit.id,actor_id=manager.id if action=='VISIT_SCHEDULED' else technician.id,action=action,created_at=timestamp,details={'synthetic':True,'fixture':'phase3-historical-v1'}))
    if arrival_minutes is not None:
        db.add(m.ServiceEvent(visit_id=visit.id,actor_id=technician.id,action='VISIT_ON_SITE',created_at=start+timedelta(minutes=arrival_minutes),details={'synthetic':True}))
    db.add(m.ServiceEvent(visit_id=visit.id,actor_id=technician.id,action='VISIT_SUBMITTED',created_at=completion,details={
        'synthetic':True,'outcome':outcome,'notes':notes,'checklist_results':checks,'reason':reason,'evidence':diagnostic}))
    db.flush()
    if verified:
        db.add(m.ServiceEvent(visit_id=visit.id,actor_id=manager.id,action='VISIT_VERIFIED',created_at=visit.verified_at,details={
            'synthetic':True,'verifier_role':manager.role,'reason':business.get('review_note', 'Synthetic manager verification of the historical evidence fixture.'),
            'outcome':outcome,'verified_evidence':verification_evidence(db,visit,booking,order)}))
    if rating:
        db.add(m.CustomerFeedback(visit_id=visit.id,customer_user_id=customer.id,rating=rating,
            comment=business.get('comment', 'Synthetic authenticated customer feedback for the historical service fixture.'),created_at=completion+timedelta(hours=2)))
    db.add(m.AuditEvent(actor_id=manager.id,entity_type='service_visits',entity_id=visit.id,action='SYNTHETIC_HISTORY_IMPORTED',details={'synthetic':True,'fixture':'phase3-historical-v1','verified':verified},created_at=completion+timedelta(hours=1)))
    db.flush()

if __name__=='__main__':
    password=os.getenv('DEMO_PASSWORD')
    if not password or len(password)<12:raise SystemExit('Set DEMO_PASSWORD (at least 12 characters).')
    with SessionLocal() as db:
        result=seed_phase3(db,password)
    print('Phase 3 additive synthetic business evidence prepared:',result)
