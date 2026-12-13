from conditional import conditional
"""Regression checks for existing policies; no authorization/state rules changed."""
from sqlalchemy import select
from datetime import timedelta
from app.dispatch.eligibility import slot_reasons
from app import models as m


def test_manager_can_create_request_on_behalf_of_machine_customer(login,db,payload):
    client=login('manager@workbalance.test')
    result=client.post('/api/requests',json=payload)
    assert result.status_code==201,result.text
    req=result.json();machine=db.get(m.InstalledMachine,payload['machine_id'])
    assert req['customer_id']==machine.customer_id
    assert db.get(m.User,req['created_by']).role=='SERVICE_MANAGER'
    assert req['status']=='SUBMITTED' and req['work_order'] is None


def test_technician_cannot_use_manager_create_request_action(login,payload):
    assert login('technician@workbalance.test').post('/api/requests',json=payload).status_code==403


def test_existing_manual_hold_must_be_resumed_before_dispatch(login,db):
    client=login('manager@workbalance.test')
    request_id=db.scalar(select(m.ServiceRequest.id).where(m.ServiceRequest.reference=='SR-2026-0118'))
    accepted=conditional(client, 'post', f'/api/requests/{request_id}/review',json={'decision':'ACCEPT','manager_priority':'NORMAL','note':'Existing state policy evidence check.'}).json()
    order_id=accepted['work_order']['id']
    timeline=client.get(f'/api/work-order-timeline/{order_id}')
    assert timeline.status_code==200,timeline.text
    assert timeline.json()['work_order']['id']==order_id
    assert timeline.json()['appointments']==[]
    assert conditional(client, 'patch', f'/api/work-orders/{order_id}',json={'status':'ON_HOLD','note':'Awaiting customer production clearance.'}).status_code==200
    result=client.post('/api/dispatch/runs',json={'work_order_ids':[order_id],'automatic_booking':True})
    assert result.status_code==201,result.text
    assert result.json()['bookings']==[]
    technician=db.scalar(select(m.TechnicianProfile))
    order=db.get(m.WorkOrder,order_id,populate_existing=True)
    start=m.now()+timedelta(hours=1)
    reasons,_,_=slot_reasons(db,technician,order,start,start+timedelta(hours=1),m.now())
    assert 'WORK_ORDER_NOT_DISPATCHABLE' in reasons
    assert db.get(m.WorkOrder,order_id,populate_existing=True).status=='ON_HOLD'
    resumed=conditional(client, 'patch', f'/api/work-orders/{order_id}',json={'status':'OPEN','note':'Customer cleared the existing hold.'})
    assert resumed.status_code==200 and resumed.json()['status']=='OPEN'
