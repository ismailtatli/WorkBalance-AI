from fastapi import APIRouter, Depends, HTTPException, Request, Response, Header
from sqlalchemy import select, func, text, or_
from sqlalchemy.orm import Session as DBSession
from ..db import get_db
from .. import models as m, schemas as s, services
from ..security import current_user, admin, staff, portal, roles
from ..presenters import plain, user_view, request_view

router = APIRouter()

@router.get('/api/requests')
def requests(user=Depends(portal), db: DBSession = Depends(get_db)):
    query = select(m.ServiceRequest)
    if user.role == 'CUSTOMER':
        query = query.where(m.ServiceRequest.customer_id == user.customer_id)
    else:
        query = query.where(m.ServiceRequest.status != 'DRAFT')
    return [request_view(db, x) for x in db.scalars(query.order_by(m.ServiceRequest.created_at.desc()))]

@router.get('/api/requests/{request_id}')
def request_detail(request_id: int, user=Depends(portal), db: DBSession = Depends(get_db)):
    req = services.request_record(db, user, request_id)
    result = request_view(db, req)
    order = result['work_order']
    condition = (m.AuditEvent.entity_type == 'service_requests') & (m.AuditEvent.entity_id == req.id)
    if order:
        condition = or_(condition, (m.AuditEvent.entity_type == 'work_orders') & (m.AuditEvent.entity_id == order['id']))
    result['audit'] = [{**plain(x), 'actor': db.get(m.User, x.actor_id).name} for x in db.scalars(select(m.AuditEvent).where(condition).order_by(m.AuditEvent.id))]
    return result

@router.post('/api/requests', status_code=201)
def new_request(data: s.RequestInput, user=Depends(portal), db: DBSession = Depends(get_db)):
    return request_view(db, services.create_request(db, user, data))

@router.post('/api/requests/{request_id}/review')
def review(request_id: int, data: s.ReviewInput, user=Depends(staff), db: DBSession = Depends(get_db), if_match: str = Header(default=None)):
    return request_view(db, services.review_request(db, user, request_id, data, if_match))


customer_access = roles('CUSTOMER')


@router.post('/api/requests/drafts', status_code=201)
def new_draft(data: s.RequestDraftInput, user=Depends(customer_access), db: DBSession = Depends(get_db)):
    return request_view(db, services.create_request(db, user, data, draft=True))


@router.put('/api/requests/{request_id}')
def edit_request(request_id: int, data: s.RequestContent, user=Depends(customer_access), db: DBSession = Depends(get_db), if_match: str = Header(default=None)):
    return request_view(db, services.edit_request(db, user, request_id, data, if_match))


@router.post('/api/requests/{request_id}/submit')
def submit_request(request_id: int, user=Depends(customer_access), db: DBSession = Depends(get_db), if_match: str = Header(default=None)):
    return request_view(db, services.submit_request(db, user, request_id, if_match))

@router.get('/api/work-orders')
def orders(user=Depends(portal), db: DBSession = Depends(get_db)):
    query = select(m.WorkOrder).join(m.ServiceRequest)
    if user.role == 'CUSTOMER':
        query = query.where(m.ServiceRequest.customer_id == user.customer_id)
    return [{**plain(x), 'request': request_view(db, db.get(m.ServiceRequest, x.request_id))} for x in db.scalars(query.order_by(m.WorkOrder.id.desc()))]

@router.patch('/api/work-orders/{order_id}')
def update_order(order_id: int, data: s.WorkOrderUpdate, user=Depends(staff), db: DBSession = Depends(get_db), if_match: str = Header(default=None)):
    return plain(services.update_order(db, user, order_id, data, if_match))

@router.get('/api/dashboard')
def dashboard(user=Depends(portal), db: DBSession = Depends(get_db)):
    rq, mq = select(m.ServiceRequest), select(m.InstalledMachine)
    if user.role == 'CUSTOMER':
        rq = rq.where(m.ServiceRequest.customer_id == user.customer_id)
        mq = mq.where(m.InstalledMachine.customer_id == user.customer_id)
    else:
        rq = rq.where(m.ServiceRequest.status != 'DRAFT')
    sub = rq.subquery()
    counts = {status: count for status, count in db.execute(select(sub.c.status, func.count()).group_by(sub.c.status))}
    wq = select(func.count()).select_from(m.WorkOrder).join(m.ServiceRequest).where(m.WorkOrder.status.notin_(['CANCELLED', 'CLOSED']))
    if user.role == 'CUSTOMER':
        wq = wq.where(m.ServiceRequest.customer_id == user.customer_id)
    order_status_query=select(m.WorkOrder.status,func.count()).join(m.ServiceRequest)
    visit_status_query=select(m.ServiceVisit.status,func.count()).join(m.Booking).join(m.WorkOrder).join(m.ServiceRequest)
    exception_query=select(func.count()).select_from(m.WorkOrder).join(m.ServiceRequest).where(m.WorkOrder.scheduling_reason.is_not(None))
    if user.role=='CUSTOMER':
        order_status_query=order_status_query.where(m.ServiceRequest.customer_id==user.customer_id)
        visit_status_query=visit_status_query.where(m.ServiceRequest.customer_id==user.customer_id)
        exception_query=exception_query.where(m.ServiceRequest.customer_id==user.customer_id)
    order_states={status:count for status,count in db.execute(order_status_query.group_by(m.WorkOrder.status))}
    visit_states={status:count for status,count in db.execute(visit_status_query.group_by(m.ServiceVisit.status))}
    return {'work_order_status_counts':order_states,'visit_status_counts':visit_states,'scheduling_exceptions':db.scalar(exception_query),'submitted': counts.get('SUBMITTED', 0), 'accepted': counts.get('ACCEPTED', 0),
            'rejected': counts.get('REJECTED', 0), 'machines': db.scalar(select(func.count()).select_from(mq.subquery())),
            'open_work_orders': db.scalar(wq), 'synthetic_customers': db.scalar(select(func.count()).select_from(m.Customer).where(m.Customer.synthetic == True, *([m.Customer.id == user.customer_id] if user.role == 'CUSTOMER' else [])))}


@router.get('/api/work-order-timeline/{order_id}')
def order_timeline(order_id: int, user=Depends(portal), db: DBSession = Depends(get_db)):
    order=db.get(m.WorkOrder,order_id)
    if not order:raise HTTPException(404,'Work order not found.')
    request=services.owned(db.get(m.ServiceRequest,order.request_id),user)
    rows=[]
    for booking in db.scalars(select(m.Booking).where(m.Booking.work_order_id==order.id).order_by(m.Booking.starts_at)):
        visit=db.scalar(select(m.ServiceVisit).where(m.ServiceVisit.booking_id==booking.id))
        technician=db.get(m.TechnicianProfile,booking.technician_id)
        rows.append({'booking_id':booking.id,'booking_status':booking.status,'starts_at':booking.starts_at,'ends_at':booking.ends_at,
            'technician':db.get(m.User,technician.user_id).name,'visit_id':visit.id if visit else None,'visit_status':visit.status if visit else None,
            'verified_at':visit.verified_at if visit else None,'outcome':visit.outcome if visit and visit.status=='VERIFIED' else None})
    return {'work_order':plain(order),'request_reference':request.reference,'appointments':rows}
