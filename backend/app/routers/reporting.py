import csv
import io
import json
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from .. import models as m
from ..db import get_db
from ..security import current_user
from ..services import audit, owned
from ..presenters import plain
from ..dispatch.policy import scheduling_lock
from ..reporting import engine, schemas as s, access
from ..turkish import report_presentation, text as tr_text, label as tr_label, number as tr_number, export_date

router = APIRouter(prefix='/api')


def snapshot_view(item):
    return {k:v for k,v in plain(item).items() if k != 'evidence'}


def snapshot_for(db, user, id, operation):
    item = db.get(m.ReportSnapshot, id)
    if not item:
        access.audit_access(db,user,0,operation,False,id); db.commit()
        raise HTTPException(404,"Rapor anlık görüntüsü bulunamadı.")
    access.require_access(db,user,item.technician_id,operation,id)
    return item

@router.get('/reports/capabilities')
def capabilities(user=Depends(current_user), db: Session = Depends(get_db)):
    return {'can_manage_access':access.can_manage(db,user),'can_request_reports':user.role in ('TECHNICIAN','SERVICE_MANAGER','ADMINISTRATOR'),
        'formula_versions':list(engine.FORMULAS),'default_formula_version':engine.FORMULA_VERSION}

@router.get('/reports/subjects')
def subjects(user=Depends(current_user), db: Session = Depends(get_db)):
    if user.role == 'CUSTOMER':
        access.audit_access(db,user,0,'read',False);db.commit()
        raise HTTPException(403,"Müşteriler özel teknisyen raporlarına erişemez.")
    result=[]
    for technician in db.scalars(select(m.TechnicianProfile).order_by(m.TechnicianProfile.id)):
        permission=access.permissions(db,user,technician.id)
        if permission['read']:
            result.append({'id':technician.id,'name':db.get(m.User,technician.user_id).name,'timezone':technician.timezone,'permissions':permission})
    access.audit_access(db,user,0,'REPORT_SUBJECTS_LIST',True);db.commit()
    return result

@router.post('/reports/snapshots',status_code=201)
def create_snapshot(data:s.GenerateReport,user=Depends(current_user),db:Session=Depends(get_db)):
    scheduling_lock(db)
    access.require_access(db,user,data.technician_id,'generate')
    item,reused=engine.generate(db,user,data.technician_id,data.period_start,data.period_end,data.formula_version)
    access.audit_access(db,user,data.technician_id,'generate',True,item.id);db.commit()
    return {**snapshot_view(item),'reused':reused,'permissions':access.permissions(db,user,item.technician_id)}

@router.get('/reports/technicians/{technician_id}/snapshots')
def history(technician_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    access.require_access(db,user,technician_id)
    result=[{k:v for k,v in snapshot_view(x).items() if k!='report'} for x in db.scalars(select(m.ReportSnapshot).where(m.ReportSnapshot.technician_id==technician_id).order_by(m.ReportSnapshot.id.desc()))]
    access.audit_access(db,user,technician_id,'REPORT_HISTORY_READ',True);db.commit()
    return result

@router.get('/reports/snapshots/{id}')
def read_snapshot(id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    item=snapshot_for(db,user,id,'read')
    result={**snapshot_view(item),'permissions':access.permissions(db,user,item.technician_id)}
    access.audit_access(db,user,item.technician_id,'read',True,id);db.commit()
    return result

@router.get('/reports/snapshots/{id}/evidence/{visit_id}')
def evidence(id:int,visit_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    item=snapshot_for(db,user,id,'evidence')
    result=next((pack for pack in item.evidence['qualified_visits'] if pack['visit_id']==visit_id),None)
    if result is None:
        access.audit_access(db,user,item.technician_id,'evidence',False,id);db.commit()
        raise HTTPException(404,"Bu ziyaret dondurulmuş rapor kanıtının parçası değil.")
    result={**result,'customer_feedback':[f for f in item.evidence['customer_feedback'] if f['visit_id']==visit_id], 'snapshot_id':id,'evidence_hash':item.evidence_hash}
    access.audit_access(db,user,item.technician_id,'evidence',True,id);db.commit()
    return result

@router.get('/reports/snapshots/{id}/export')
def export(id:int,format:str='json',user=Depends(current_user),db:Session=Depends(get_db)):
    if format not in ('json','csv'):raise HTTPException(422,"JSON veya CSV biçimini seçin.")
    item=snapshot_for(db,user,id,'export')
    result=snapshot_view(item)
    result={**result, 'report':report_presentation(result['report'])}
    if format=='json':
        from fastapi.encoders import jsonable_encoder
        content=json.dumps(jsonable_encoder(result),sort_keys=True,indent=2,ensure_ascii=False)
        media='application/json'
    else:
        stream=io.StringIO(newline='')
        writer=csv.writer(stream)
        writer.writerow(['Anlık görüntü kimliği','Teknisyen kimliği','Revizyon','Dönem başlangıcı (UTC)','Dönem bitişi, dahil değil (UTC)','Formül sürümü','Kanıt özeti','Gösterge','Değer','Durum','Pay','Payda','Birim','Formül','Kaynak ziyaret kimlikleri','Kaynak olay kimlikleri','Kaynak geri bildirim kimlikleri','Kapsam dışı kayıtlar'])
        for metric in item.report['metrics']:
            writer.writerow([id,item.technician_id,item.revision,export_date(item.period_start),export_date(item.period_end),item.formula_version,item.evidence_hash,tr_text(metric['title']),tr_number(metric['value']),tr_label(metric['status']),tr_number(metric['numerator']),tr_number(metric['denominator']),tr_label(metric['unit']),tr_text(metric['formula']),json.dumps(metric['source_visit_ids']),json.dumps(metric['source_service_event_ids']),json.dumps(metric['source_feedback_ids']),json.dumps(metric['excluded_records'])])
        content,media=stream.getvalue(),'text/csv'
    access.audit_access(db,user,item.technician_id,'export',True,id);db.commit()
    return Response(content=content,media_type=media,headers={'Content-Disposition':f'attachment; filename="teknisyen-raporu-{id}.{format}"','Cache-Control':'no-store'})

@router.get('/customer/service-history')
def customer_history(user=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!='CUSTOMER':raise HTTPException(403,"Müşteri erişimi gereklidir.")
    rows=[]
    query=(select(m.ServiceVisit).join(m.Booking).join(m.WorkOrder).join(m.ServiceRequest)
        .where(m.ServiceRequest.customer_id==user.customer_id,m.ServiceVisit.status=='VERIFIED').order_by(m.ServiceVisit.verified_at.desc()))
    for visit in db.scalars(query):
        booking=db.get(m.Booking,visit.booking_id);order=db.get(m.WorkOrder,booking.work_order_id);req=db.get(m.ServiceRequest,order.request_id)
        feedback=db.scalar(select(m.CustomerFeedback).where(m.CustomerFeedback.visit_id==visit.id))
        rows.append({'visit_id':visit.id,'work_order_reference':order.reference,'machine':db.get(m.InstalledMachine,req.machine_id).asset_tag,
            'summary':req.summary,'outcome':visit.outcome,'verified_at':visit.verified_at,
            'feedback':{'rating':feedback.rating,'comment':feedback.comment} if feedback else None})
    return rows

@router.post('/customer/visits/{id}/feedback',status_code=201)
def feedback(id:int,data:s.FeedbackInput,user=Depends(current_user),db:Session=Depends(get_db)):
    if user.role!='CUSTOMER':raise HTTPException(403,"İsteğe bağlı geri bildirimi yalnızca kimliği doğrulanmış müşteriler gönderebilir.")
    scheduling_lock(db)
    visit=db.get(m.ServiceVisit,id)
    if not visit:raise HTTPException(404,"Ziyaret bulunamadı.")
    order=db.get(m.WorkOrder,db.get(m.Booking,visit.booking_id).work_order_id)
    owned(db.get(m.ServiceRequest,order.request_id),user)
    if visit.status!='VERIFIED':raise HTTPException(409,"Geri bildirim yalnızca yönetici doğrulamasından sonra verilebilir.")
    existing=db.scalar(select(m.CustomerFeedback).where(m.CustomerFeedback.visit_id==id))
    if existing:
        if existing.customer_user_id==user.id and existing.rating==data.rating and existing.comment==data.comment:
            return {'id':existing.id,'visit_id':id,'rating':existing.rating,'comment':existing.comment}
        raise HTTPException(409,"Bu ziyaret için geri bildirim zaten gönderildi; üzerine yazılamaz.")
    item=m.CustomerFeedback(visit_id=id,customer_user_id=user.id,**data.model_dump());db.add(item)
    audit(db,user,item,'AUTHENTICATED_CUSTOMER_FEEDBACK',{'visit_id':id,'rating':data.rating});db.commit()
    return {'id':item.id,'visit_id':id,'rating':item.rating,'comment':item.comment}

@router.get('/report-access')
def access_settings(user=Depends(current_user),db:Session=Depends(get_db)):
    access.require_management(db,user)
    result={'teams':[plain(x) for x in db.scalars(select(m.ServiceTeam).order_by(m.ServiceTeam.id))],
        'members':[plain(x) for x in db.scalars(select(m.TechnicianTeam))],
        'managers':[plain(x) for x in db.scalars(select(m.ManagerTeam))],
        'administrator_grants':[plain(x) for x in db.scalars(select(m.ReportAccessGrant))],
        'accounts':[{'id':x.id,'name':x.name,'role':x.role} for x in db.scalars(select(m.User).where(m.User.role.in_(['SERVICE_MANAGER','ADMINISTRATOR'])).order_by(m.User.id))],
        'technicians':[{'id':t.id,'name':db.get(m.User,t.user_id).name} for t in db.scalars(select(m.TechnicianProfile).order_by(m.TechnicianProfile.id))]}
    access.audit_access(db,user,0,'REPORT_ACCESS_CONFIGURATION_READ',True);db.commit()
    return result

@router.post('/report-access/teams',status_code=201)
def add_team(data:s.TeamInput,user=Depends(current_user),db:Session=Depends(get_db)):
    access.require_management(db,user);scheduling_lock(db)
    team=m.ServiceTeam(name=data.name);db.add(team);audit(db,user,team,'REPORT_TEAM_CREATED',{'name':data.name});db.commit();return plain(team)

@router.put('/report-access/members')
def add_member(data:s.TeamMemberInput,user=Depends(current_user),db:Session=Depends(get_db)):
    access.require_management(db,user);scheduling_lock(db)
    if not db.get(m.ServiceTeam,data.team_id) or not db.get(m.TechnicianProfile,data.technician_id):raise HTTPException(404,"Ekip veya teknisyen bulunamadı.")
    member=db.get(m.TechnicianTeam,(data.technician_id,data.team_id)) or m.TechnicianTeam(**data.model_dump())
    db.add(member);audit(db,user,db.get(m.ServiceTeam,data.team_id),'REPORT_TEAM_MEMBER_ASSIGNED',data.model_dump());db.commit();return plain(member)

@router.put('/report-access/managers')
def set_manager(data:s.ManagerTeamInput,user=Depends(current_user),db:Session=Depends(get_db)):
    access.require_management(db,user);scheduling_lock(db)
    account=db.get(m.User,data.manager_id)
    if not account or account.role!='SERVICE_MANAGER' or not db.get(m.ServiceTeam,data.team_id):raise HTTPException(422,"Bir servis yöneticisi ve geçerli ekip seçin.")
    assignment=db.get(m.ManagerTeam,(data.manager_id,data.team_id)) or m.ManagerTeam(manager_id=data.manager_id,team_id=data.team_id)
    assignment.can_export,assignment.can_view_evidence=data.can_export,data.can_view_evidence
    db.add(assignment);audit(db,user,db.get(m.ServiceTeam,data.team_id),'REPORT_MANAGER_TEAM_UPDATED',data.model_dump());db.commit();return plain(assignment)

@router.delete('/report-access/managers/{manager_id}/teams/{team_id}',status_code=204)
def revoke_team(manager_id:int,team_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    access.require_management(db,user);scheduling_lock(db)
    assignment=db.get(m.ManagerTeam,(manager_id,team_id))
    if assignment:
        audit(db,user,db.get(m.ServiceTeam,team_id),'REPORT_MANAGER_TEAM_REVOKED',{'manager_id':manager_id});db.delete(assignment);db.commit()

@router.delete('/report-access/members/{technician_id}/teams/{team_id}',status_code=204)
def revoke_member(technician_id:int,team_id:int,user=Depends(current_user),db:Session=Depends(get_db)):
    access.require_management(db,user);scheduling_lock(db)
    assignment=db.get(m.TechnicianTeam,(technician_id,team_id))
    if assignment:
        audit(db,user,db.get(m.ServiceTeam,team_id),'REPORT_TEAM_MEMBER_REVOKED',{'technician_id':technician_id});db.delete(assignment);db.commit()

@router.put('/report-access/administrator-grants')
def grant(data:s.GrantInput,user=Depends(current_user),db:Session=Depends(get_db)):
    access.require_management(db,user);scheduling_lock(db)
    account=db.get(m.User,data.user_id)
    if not account or account.role!='ADMINISTRATOR' or not db.get(m.TechnicianProfile,data.technician_id):raise HTTPException(422,"Bir sistem yöneticisi ve geçerli teknisyen seçin.")
    item=db.get(m.ReportAccessGrant,(data.user_id,data.technician_id)) or m.ReportAccessGrant(user_id=data.user_id,technician_id=data.technician_id)
    item.can_read,item.can_export,item.can_view_evidence,item.granted_by=data.can_read,data.can_export,data.can_view_evidence,user.id
    db.add(item);audit(db,user,db.get(m.TechnicianProfile,data.technician_id),'EXPLICIT_ADMINISTRATOR_REPORT_GRANT',data.model_dump());db.commit();return plain(item)
