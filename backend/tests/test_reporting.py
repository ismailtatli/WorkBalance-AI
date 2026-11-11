import json
from datetime import timedelta
import pytest
from sqlalchemy import select,func,text
from sqlalchemy.exc import DBAPIError
from app import models as m
from app.seed_phase3 import seed_phase3,PERIOD_START,PERIOD_END
from app.reporting.engine import generate,FORMULA_VERSION,FORMULAS
from conftest import PASSWORD

@pytest.fixture
def reports(db):
    return seed_phase3(db,PASSWORD,include_operations=False)

def payload(data,**extra):
    return {'technician_id':data['technician_id'],'period_start':data['period_start'],'period_end':data['period_end'],'formula_version':FORMULA_VERSION,**extra}


def test_formulas_denominators_context_and_unverified_exclusion(db,reports,login):
    response=login('manager@workbalance.test').post('/api/reports/snapshots',json=payload(reports))
    assert response.status_code==201,response.text
    data=response.json();metrics={m['key']:m for m in data['report']['metrics']}
    expected={'verified_visits':(6,1,6),'resolution_rate':(4,6,66.67),'appointment_adherence':(4,5,80),'documentation':(6,6,100),'procedure_compliance':(10,12,83.33),'customer_feedback':(13,3,4.33)}
    for key,(numerator,denominator,value) in expected.items():
        item=metrics[key]
        assert (item['numerator'],item['denominator'],item['value'])==(numerator,denominator,value)
        assert item['formula_version']==FORMULA_VERSION and item['formula'] and item['unit']
        assert item['reporting_period']['end_exclusive']==reports['period_end']
        assert item['source_visit_ids'] and item['source_service_event_ids']
    assert metrics['appointment_adherence']['status']=='PARTIAL_DATA'
    assert data['report']['no_overall_performance_score'] is True
    assert data['report']['context']['unresolved_reasons']=={'PARTS_REQUIRED':1,'ACCESS_BLOCKED':1}
    assert any(e['reason']=='NOT_MANAGER_VERIFIED' for e in data['report']['excluded_records'])
    submitted=db.scalar(select(m.ServiceVisit).where(m.ServiceVisit.status=='SUBMITTED'))
    assert submitted.id not in data['report']['qualified_visit_ids']


def test_evidence_traceability_and_authenticated_feedback(db,reports,login):
    client=login('manager@workbalance.test')
    report=client.get(f"/api/reports/snapshots/{reports['report_id']}").json()
    visit_id=report['report']['qualified_visit_ids'][0]
    response=client.get(f"/api/reports/snapshots/{report['id']}/evidence/{visit_id}")
    assert response.status_code==200
    pack=response.json()
    assert pack['provenance']=='IMMUTABLE_VERIFICATION_EVIDENCE'
    assert db.get(m.ServiceEvent,pack['verification_event_id']).action=='VISIT_VERIFIED'
    assert db.get(m.ServiceEvent,pack['submitted_event_id']).action=='VISIT_SUBMITTED'
    assert pack['customer_feedback'][0]['authenticated'] is True
    assert 'customer_user_id' in pack['customer_feedback'][0]
    other=db.scalar(select(m.ServiceVisit.id).join(m.Booking).where(m.Booking.technician_id==reports['other_technician_id']))
    assert client.get(f"/api/reports/snapshots/{report['id']}/evidence/{other}").status_code==404


def test_insufficient_and_missing_evidence_are_not_scores(db,reports,login):
    technician=db.get(m.TechnicianProfile,reports['other_technician_id'])
    client=login('coastal.technician@workbalance.test')
    result=client.post('/api/reports/snapshots',json=payload(reports,technician_id=technician.id)).json()
    rates=[x for x in result['report']['metrics'] if x['key'] not in ('verified_visits','customer_feedback')]
    assert all(x['status']=='INSUFFICIENT_EVIDENCE' and x['value'] is None for x in rates)
    feedback=next(x for x in result['report']['metrics'] if x['key']=='customer_feedback')
    assert feedback['value'] is None and feedback['status']=='MISSING_DATA'
    empty=client.post('/api/reports/snapshots',json=payload(reports,technician_id=technician.id,period_start='2026-08-01T00:00:00Z',period_end='2026-09-01T00:00:00Z')).json()
    assert all(x['status']=='NO_DATA' and x['value'] is None for x in empty['report']['metrics'])


def test_snapshot_reproducibility_revision_and_immutability(db,reports,login):
    client=login('manager@workbalance.test')
    first=client.post('/api/reports/snapshots',json=payload(reports)).json()
    again=client.post('/api/reports/snapshots',json=payload(reports)).json()
    assert first['id']==again['id'] and again['reused'] and first['report']==again['report']
    assert first['evidence_hash']==again['evidence_hash']
    visit_id=first['report']['qualified_visit_ids'][-1]
    customer=login()
    response=customer.post(f'/api/customer/visits/{visit_id}/feedback',json={'rating':3,'comment':'Authenticated optional customer feedback.'})
    assert response.status_code==201,response.text
    second=login('manager@workbalance.test').post('/api/reports/snapshots',json=payload(reports)).json()
    assert second['revision']==first['revision']+1 and second['evidence_hash']!=first['evidence_hash']
    old=client.get(f"/api/reports/snapshots/{first['id']}").json()
    assert old['report']==first['report']
    with pytest.raises(DBAPIError):
        db.execute(text('UPDATE report_snapshots SET revision=99 WHERE id=:id'),{'id':first['id']});db.commit()
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text('DELETE FROM customer_feedback'));db.commit()
    db.rollback()


def test_formula_version_behavior_preserves_historical_snapshot(db,reports,login,monkeypatch):
    client=login('manager@workbalance.test')
    assert client.post('/api/reports/snapshots',json=payload(reports,formula_version='unregistered-formula')).status_code==422
    old=db.get(m.ReportSnapshot,reports['report_id']);old_report=json.dumps(old.report,sort_keys=True)
    # Explicitly registered test formula demonstrates version isolation; it is
    # not a production calibration or a second performance scoring policy.
    monkeypatch.setitem(FORMULAS,'test-formula-v2',{**FORMULAS[FORMULA_VERSION],'minimum_rate_visits':10})
    result=client.post('/api/reports/snapshots',json=payload(reports,formula_version='test-formula-v2')).json()
    assert result['formula_version']=='test-formula-v2'
    assert result['revision']==1 and result['id']!=old.id
    assert next(x for x in result['report']['metrics'] if x['key']=='resolution_rate')['value'] is None
    db.refresh(old);assert json.dumps(old.report,sort_keys=True)==old_report

@pytest.mark.parametrize('email', ['customer@marmara.test','customer@aegean.test','coastal.technician@workbalance.test','admin@workbalance.test'])
def test_private_report_read_evidence_export_and_generation_are_guarded(db,reports,login,email):
    client=login(email)
    paths=[f"/api/reports/snapshots/{reports['report_id']}",f"/api/reports/technicians/{reports['technician_id']}/snapshots",f"/api/reports/snapshots/{reports['report_id']}/evidence/1",f"/api/reports/snapshots/{reports['report_id']}/export?format=json",f"/api/reports/snapshots/{reports['report_id']}/export?format=csv"]
    assert all(client.get(path).status_code in (403,404) for path in paths)
    assert client.post('/api/reports/snapshots',json=payload(reports)).status_code in (403,404)
    assert db.scalar(select(func.count()).select_from(m.AuditEvent).where(m.AuditEvent.entity_type=='report_access'))>=6


def test_technician_owns_report_and_manager_is_team_scoped(db,reports,login):
    client=login('report.technician@workbalance.test')
    assert [s['id'] for s in client.get('/api/reports/subjects').json()]==[reports['technician_id']]
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}").status_code==200
    manager=login('manager@workbalance.test')
    assert manager.post('/api/reports/snapshots',json=payload(reports,technician_id=reports['other_technician_id'])).status_code==404
    subjects={s['id'] for s in manager.get('/api/reports/subjects').json()}
    assert reports['technician_id'] in subjects and reports['other_technician_id'] not in subjects


def test_explicit_admin_grants_export_flags_and_revocation(db,reports,login):
    client=login('admin@workbalance.test');admin=db.scalar(select(m.User).where(m.User.role=='ADMINISTRATOR'))
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}").status_code==403
    grant={'user_id':admin.id,'technician_id':reports['technician_id'],'can_read':True,'can_export':False,'can_view_evidence':False,'reason':'Explicit narrowly scoped administrative reporting permission.'}
    assert client.put('/api/report-access/administrator-grants',json=grant).status_code==200
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}").status_code==200
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}/export").status_code==403
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}/evidence/1").status_code==403
    assert client.put('/api/report-access/administrator-grants',json={**grant,'can_read':False}).status_code==200
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}").status_code==403
    permission=db.get(m.UserPermission,(admin.id,'MANAGE_REPORT_ACCESS'));db.delete(permission);db.commit()
    assert client.get('/api/report-access').status_code==403


def test_manager_permission_flags_and_team_revocation(db,reports,login):
    manager=db.scalar(select(m.User).where(m.User.role=='SERVICE_MANAGER'))
    assignment=db.scalar(select(m.ManagerTeam).where(m.ManagerTeam.manager_id==manager.id))
    assignment.can_export=False;assignment.can_view_evidence=False;db.commit()
    client=login('manager@workbalance.test')
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}").status_code==200
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}/export").status_code==404
    assert client.get(f"/api/reports/snapshots/{reports['report_id']}/evidence/1").status_code==404
    team_id=assignment.team_id
    admin=login('admin@workbalance.test')
    assert admin.delete(f'/api/report-access/managers/{manager.id}/teams/{team_id}').status_code==204
    assert login('manager@workbalance.test').get(f"/api/reports/snapshots/{reports['report_id']}").status_code==404


def test_feedback_customer_isolation_idempotency_and_verification(db,reports,login):
    unverified=db.scalar(select(m.ServiceVisit).where(m.ServiceVisit.status=='SUBMITTED'))
    customer=login()
    assert customer.post(f'/api/customer/visits/{unverified.id}/feedback',json={'rating':5}).status_code==409
    verified=db.get(m.ReportSnapshot,reports['report_id']).report['qualified_visit_ids'][-1]
    assert login('customer@aegean.test').post(f'/api/customer/visits/{verified}/feedback',json={'rating':5}).status_code==404
    customer=login()
    first=customer.post(f'/api/customer/visits/{verified}/feedback',json={'rating':5}).json()
    second=customer.post(f'/api/customer/visits/{verified}/feedback',json={'rating':5}).json()
    assert first['id']==second['id']
    assert customer.post(f'/api/customer/visits/{verified}/feedback',json={'rating':1}).status_code==409
    assert login('report.technician@workbalance.test').post(f'/api/customer/visits/{verified}/feedback',json={'rating':5}).status_code==403
    assert login('customer@aegean.test').get('/api/customer/service-history').json()==[]


def test_period_boundaries_and_seed_repeatability(db,reports,login):
    before={cls:db.scalar(select(func.count()).select_from(cls)) for cls in [m.ServiceVisit,m.ReportSnapshot,m.CustomerFeedback]}
    seed_phase3(db,PASSWORD,include_operations=False)
    assert before=={cls:db.scalar(select(func.count()).select_from(cls)) for cls in before}
    client=login('manager@workbalance.test')
    assert client.post('/api/reports/snapshots',json=payload(reports,period_start='2026-11-01T00:00:00',period_end='2026-12-01T00:00:00')).status_code==422
    assert client.post('/api/reports/snapshots',json=payload(reports,period_start=reports['period_end'],period_end=reports['period_start'])).status_code==422
