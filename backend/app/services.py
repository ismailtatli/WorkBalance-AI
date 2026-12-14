"""Transactional domain rules shared by HTTP routes and tests."""
import uuid
from fastapi import HTTPException
from .turkish import text
from sqlalchemy import select, func
from . import models as m
from .concurrency import INTERNAL, check_version

def audit(db, user, entity, action, details):
    db.flush()
    db.add(m.AuditEvent(actor_id=user.id, entity_type=entity.__tablename__, entity_id=entity.id, action=action, details=details))

def owned(entity, user):
    if not entity or (user.role == 'CUSTOMER' and entity.customer_id != user.customer_id):
        raise HTTPException(404, "Kayıt bulunamadı veya bu kayda erişiminiz yok.")
    return entity

def validate_answers(template, answers, partial=False):
    fields = {f['key']: f for f in (template['fields'] if isinstance(template, dict) else template.fields)}
    if set(answers) - set(fields):
        raise HTTPException(422, 'Yanıtlar formda bulunmayan alanlar içeriyor.')
    for key, field in fields.items():
        value = answers.get(key)
        if value is None or value == '':
            if field['required'] and not partial:
                raise HTTPException(422, f"{text(field['label'])}: Bu alan zorunludur.")
            continue
        kind = field['type']
        valid = ((kind == 'text' and isinstance(value, str) and len(value.strip()) > 0 and len(value) <= 2000)
                 or (kind == 'number' and type(value) in (int, float) and abs(value) < 1e12)
                 or (kind == 'boolean' and type(value) is bool)
                 or (kind == 'select' and isinstance(value, str) and value in field['options']))
        if not valid:
            raise HTTPException(422, f"{text(field['label'])}: Geçerli bir yanıt girin.")

REQUEST_FIELDS = ('summary', 'description', 'customer_urgency', 'answers', 'service_type',
    'contact_name', 'contact_email', 'contact_phone', 'preferred_start', 'preferred_end')


def request_evidence(req):
    return {key: value.isoformat() if hasattr(value, 'isoformat') else value
        for key in REQUEST_FIELDS for value in [getattr(req, key)]}


def request_record(db, user, request_id, lock=False):
    query = select(m.ServiceRequest).where(m.ServiceRequest.id == request_id).execution_options(populate_existing=True)
    if lock:
        query = query.with_for_update()
    req = db.scalar(query)
    if not req or (user.role == 'CUSTOMER' and req.customer_id != user.customer_id) or (req.status == 'DRAFT' and user.role != 'CUSTOMER'):
        raise HTTPException(404, 'Servis talebi bulunamadı.')
    return req


def complete_request(req):
    if len(req.summary.strip()) < 5 or len(req.description.strip()) < 10:
        raise HTTPException(422, 'Göndermek için en az 5 karakterlik özet ve 10 karakterlik açıklama girin.')
    if not req.service_type or not (req.contact_name or '').strip() or not (req.contact_email or req.contact_phone):
        raise HTTPException(422, 'Servis türü, iletişim kişisi ve en az bir e-posta veya telefon zorunludur.')
    validate_answers(req.template_snapshot, req.answers)


def create_request(db, user, data, draft=False):
    from .dispatch.policy import scheduling_lock
    if user.role not in ('CUSTOMER', 'SERVICE_MANAGER', 'ADMINISTRATOR') or (draft and user.role != 'CUSTOMER'):
        raise HTTPException(403, 'Bu talep işlemi için yetkiniz bulunmuyor.')
    scheduling_lock(db)
    machine = owned(db.get(m.InstalledMachine, data.machine_id, populate_existing=True), user)
    if not machine.active:
        raise HTTPException(409, 'Bu makine etkin değil.')
    # Serialize against template version publication for this model.
    db.scalar(select(m.MachineModel).where(m.MachineModel.id == machine.model_id).with_for_update())
    template = db.get(m.ServiceTemplate, data.template_id, populate_existing=True)
    latest = db.scalar(select(func.max(m.ServiceTemplate.version)).where(m.ServiceTemplate.model_id == machine.model_id))
    if not template or template.model_id != machine.model_id or not template.active or template.version != latest:
        raise HTTPException(409, 'Form geçersiz veya güncel değil. Makine formunu yeniden yükleyin.')
    validate_answers(template, data.answers, partial=draft)
    req = m.ServiceRequest(reference=f'SR-{m.now().year}-{uuid.uuid4().hex[:12].upper()}',
        customer_id=machine.customer_id, model_id=machine.model_id, created_by=user.id,
        status='DRAFT' if draft else 'SUBMITTED',
        template_snapshot={'name': template.name, 'version': template.version, 'fields': template.fields},
        **data.model_dump())
    if not draft:
        complete_request(req)
    db.add(req)
    audit(db, user, req, 'REQUEST_DRAFT_CREATED' if draft else 'REQUEST_SUBMITTED',
        {'status': req.status, 'template_version': template.version, 'submission': request_evidence(req)})
    db.commit()
    return req

def edit_request(db, user, request_id, data, precondition):
    from .dispatch.policy import scheduling_lock
    if user.role != 'CUSTOMER':
        raise HTTPException(403, 'Talep içeriğini yalnızca müşteri düzenleyebilir.')
    scheduling_lock(db)
    req = request_record(db, user, request_id, True)
    check_version(req, precondition)
    if req.status not in ('DRAFT', 'NEEDS_INFORMATION'):
        raise HTTPException(409, 'Yalnızca taslak veya ek bilgi beklenen talepler düzenlenebilir.')
    validate_answers(req.template_snapshot, data.answers, partial=True)
    before = request_evidence(req)
    for key, value in data.model_dump().items():
        setattr(req, key, value)
    if request_evidence(req) == before:
        return req
    db.flush()
    audit(db, user, req, 'REQUEST_UPDATED', {'from': req.status, 'to': req.status,
        'before': before, 'after': request_evidence(req), 'version': req.version})
    db.commit()
    return req


def submit_request(db, user, request_id, precondition):
    from .dispatch.policy import scheduling_lock
    if user.role != 'CUSTOMER':
        raise HTTPException(403, 'Taslağı veya ek bilgileri yalnızca müşteri gönderebilir.')
    scheduling_lock(db)
    req = request_record(db, user, request_id, True)
    check_version(req, precondition)
    if req.status == 'SUBMITTED':
        return req
    if req.status not in ('DRAFT', 'NEEDS_INFORMATION'):
        raise HTTPException(409, 'Bu talep yeniden gönderilemez.')
    if not db.get(m.InstalledMachine, req.machine_id, populate_existing=True).active:
        raise HTTPException(409, 'Bu makine etkin değil; talep gönderilemez.')
    # Existing requests retain their pinned form after a new publication.
    if not db.get(m.ServiceTemplate, req.template_id, populate_existing=True).active:
        raise HTTPException(409, 'Talebin formu kullanımdan kaldırılmış. Güncel formla yeni talep oluşturun.')
    complete_request(req)
    previous = req.status
    req.status = 'SUBMITTED'
    db.flush()
    audit(db, user, req, 'REQUEST_RESUBMITTED' if previous == 'NEEDS_INFORMATION' else 'REQUEST_SUBMITTED',
        {'from': previous, 'to': req.status, 'version': req.version, 'submission': request_evidence(req),
         'template_snapshot': req.template_snapshot})
    db.commit()
    return req


def review_request(db, user, request_id, data, precondition=INTERNAL):
    from .dispatch.policy import scheduling_lock
    if user.role not in ('SERVICE_MANAGER', 'ADMINISTRATOR'):
        raise HTTPException(403, 'Talebi yalnızca servis yöneticisi veya sistem yöneticisi inceleyebilir.')
    scheduling_lock(db)
    req = request_record(db, user, request_id, True)
    check_version(req, precondition)
    if req.status == 'ACCEPTED' and data.decision == 'ACCEPT':
        return req  # retry is a no-op, including priority and audit
    if req.status != 'SUBMITTED':
        raise HTTPException(409, 'Yalnızca gönderilmiş talepler incelenebilir.')
    req.status = {'ACCEPT': 'ACCEPTED', 'REJECT': 'REJECTED', 'REQUEST_INFORMATION': 'NEEDS_INFORMATION'}[data.decision]
    if data.decision != 'REQUEST_INFORMATION':
        req.manager_priority = data.manager_priority
    req.review_note = data.note
    db.flush()
    audit(db, user, req, 'REQUEST_' + req.status, {'from': 'SUBMITTED', 'to': req.status,
        'manager_priority': req.manager_priority, 'note': data.note, 'version': req.version})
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
        raise HTTPException(404, "İş emri bulunamadı.")
    if data.status == order.status:
        return order
    check_version(order, precondition)
    allowed = {'OPEN': {'ON_HOLD', 'CANCELLED'}, 'ON_HOLD': {'OPEN', 'CANCELLED'}, 'CANCELLED': set()}
    if data.status not in allowed.get(order.status, set()):
        raise HTTPException(409, "Bu iş emri durum geçişine izin verilmiyor.")
    previous = order.status
    order.status = data.status
    audit(db, user, order, 'WORK_ORDER_STATUS_CHANGED', {'from': previous, 'to': data.status, 'note': data.note})
    db.commit()
    return order
