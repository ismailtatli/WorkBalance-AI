"""Transactional domain rules shared by HTTP routes and tests."""
import uuid
from fastapi import HTTPException
from sqlalchemy import select, func
from . import models as m
from .concurrency import INTERNAL, check_version

def audit(db, user, entity, action, details):
    db.flush()
    db.add(m.AuditEvent(actor_id=user.id, entity_type=entity.__tablename__, entity_id=entity.id, action=action, details=details))

def owned(entity, user):
    if not entity or (user.role == 'CUSTOMER' and entity.customer_id != user.customer_id):
        raise HTTPException(404, 'Record not found.')
    return entity

def validate_answers(template, answers):
    fields = {f['key']: f for f in template.fields}
    if set(answers) - set(fields):
        raise HTTPException(422, 'Answers contain unknown fields.')
    for key, field in fields.items():
        value = answers.get(key)
        if value is None or value == '':
            if field['required']:
                raise HTTPException(422, f"{field['label']} is required.")
            continue
        kind = field['type']
        valid = ((kind == 'text' and isinstance(value, str) and len(value.strip()) > 0 and len(value) <= 2000)
                 or (kind == 'number' and type(value) in (int, float) and abs(value) < 1e12)
                 or (kind == 'boolean' and type(value) is bool)
                 or (kind == 'select' and isinstance(value, str) and value in field['options']))
        if not valid:
            raise HTTPException(422, f"Invalid answer for {field['label']}.")

def create_request(db, user, data):
    machine = owned(db.get(m.InstalledMachine, data.machine_id), user)
    if not machine.active:
        raise HTTPException(409, 'This machine is inactive.')
    # Serialize against template version publication for this model.
    db.scalar(select(m.MachineModel).where(m.MachineModel.id == machine.model_id).with_for_update())
    template = db.get(m.ServiceTemplate, data.template_id)
    latest = db.scalar(select(func.max(m.ServiceTemplate.version)).where(m.ServiceTemplate.model_id == machine.model_id))
    if not template or template.model_id != machine.model_id or not template.active or template.version != latest:
        raise HTTPException(409, 'The template is invalid or outdated. Reload the machine template.')
    validate_answers(template, data.answers)
    req = m.ServiceRequest(reference=f'SR-{m.now().year}-{uuid.uuid4().hex[:12].upper()}',
        customer_id=machine.customer_id, model_id=machine.model_id, created_by=user.id,
        template_snapshot={'name': template.name, 'version': template.version, 'fields': template.fields},
        **data.model_dump())
    db.add(req)
    audit(db, user, req, 'REQUEST_SUBMITTED', {'status': 'SUBMITTED', 'template_version': template.version})
    db.commit()
    return req

def review_request(db, user, request_id, data):
    req = db.scalar(select(m.ServiceRequest).where(m.ServiceRequest.id == request_id).with_for_update())
    if not req:
        raise HTTPException(404, 'Request not found.')
    if req.status == 'ACCEPTED' and data.decision == 'ACCEPT':
        return req  # retry is a no-op, including priority and audit
    if req.status != 'SUBMITTED':
        raise HTTPException(409, 'Only submitted requests can be reviewed.')
    req.status = 'ACCEPTED' if data.decision == 'ACCEPT' else 'REJECTED'
    req.manager_priority, req.review_note = data.manager_priority, data.note
    audit(db, user, req, 'REQUEST_' + req.status, {'from': 'SUBMITTED', 'to': req.status, 'manager_priority': data.manager_priority, 'note': data.note})
    if data.decision == 'ACCEPT':
        order = m.WorkOrder(reference='WO-' + req.reference[3:], request_id=req.id)
        db.add(order)
        audit(db, user, order, 'WORK_ORDER_CREATED', {'status': 'OPEN', 'request_id': req.id})
        from .dispatch.policy import ensure_requirements
        ensure_requirements(db, order)
    db.commit()
    return req

def update_order(db, user, order_id, data, precondition=INTERNAL):
    from .dispatch.policy import scheduling_lock
    scheduling_lock(db)
    order = db.scalar(select(m.WorkOrder).where(m.WorkOrder.id == order_id).with_for_update().execution_options(populate_existing=True))
    if not order:
        raise HTTPException(404, 'Work order not found.')
    if data.status == order.status:
        return order
    check_version(order, precondition)
    allowed = {'OPEN': {'ON_HOLD', 'CANCELLED'}, 'ON_HOLD': {'OPEN', 'CANCELLED'}, 'CANCELLED': set()}
    if data.status not in allowed.get(order.status, set()):
        raise HTTPException(409, 'This work order transition is not allowed.')
    previous = order.status
    order.status = data.status
    audit(db, user, order, 'WORK_ORDER_STATUS_CHANGED', {'from': previous, 'to': data.status, 'note': data.note})
    db.commit()
    return order
