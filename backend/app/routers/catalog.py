from fastapi import APIRouter, Depends, HTTPException, Request, Response, Header
from sqlalchemy import select, func, text, or_
from sqlalchemy.orm import Session as DBSession
from ..db import get_db
from .. import models as m, schemas as s, services
from ..security import current_user, admin, staff, portal
from ..presenters import plain, user_view, request_view
from ..concurrency import INTERNAL, check_version
from ..dispatch.policy import scheduling_lock

router = APIRouter()

@router.get('/api/customers')
def customers(user=Depends(portal), db: DBSession = Depends(get_db)):
    query = select(m.Customer)
    if user.role == 'CUSTOMER':
        query = query.where(m.Customer.id == user.customer_id)
    return [plain(x) for x in db.scalars(query.order_by(m.Customer.name))]

@router.get('/api/sites')
def sites(user=Depends(portal), db: DBSession = Depends(get_db)):
    query = select(m.Site)
    if user.role == 'CUSTOMER':
        query = query.where(m.Site.customer_id == user.customer_id)
    return [plain(x) for x in db.scalars(query.order_by(m.Site.name))]

@router.get('/api/models')
def models(user=Depends(portal), db: DBSession = Depends(get_db)):
    query = select(m.MachineModel)
    if user.role == 'CUSTOMER':
        query = query.where(m.MachineModel.id.in_(select(m.InstalledMachine.model_id).where(m.InstalledMachine.customer_id == user.customer_id)))
    return [plain(x) for x in db.scalars(query.order_by(m.MachineModel.name))]

@router.get('/api/machines')
def machines(user=Depends(portal), db: DBSession = Depends(get_db)):
    query = select(m.InstalledMachine)
    if user.role == 'CUSTOMER':
        query = query.where(m.InstalledMachine.customer_id == user.customer_id)
    result = []
    for x in db.scalars(query.order_by(m.InstalledMachine.asset_tag)):
        result.append({**plain(x), 'model': db.get(m.MachineModel, x.model_id).name,
                       'site': db.get(m.Site, x.site_id).name, 'customer': db.get(m.Customer, x.customer_id).name})
    return result

@router.get('/api/machines/{machine_id}')
def machine(machine_id: int, user=Depends(portal), db: DBSession = Depends(get_db)):
    return plain(services.owned(db.get(m.InstalledMachine, machine_id), user))

@router.get('/api/machines/{machine_id}/template')
def machine_template(machine_id: int, user=Depends(portal), db: DBSession = Depends(get_db)):
    machine = services.owned(db.get(m.InstalledMachine, machine_id), user)
    template = db.scalar(select(m.ServiceTemplate).where(m.ServiceTemplate.model_id == machine.model_id).order_by(m.ServiceTemplate.version.desc()).limit(1))
    if not template or not template.active or not machine.active:
        raise HTTPException(404, "Bu makine için etkin bir servis formu yok.")
    return plain(template)

# Administrator catalog operations. Ownership/model linkage is immutable after creation.
def save_catalog(db, user, cls, data, entity_id=None, precondition=INTERNAL):
    if entity_id and cls in (m.Site, m.InstalledMachine):
        scheduling_lock(db)
        entity = db.scalar(select(cls).where(cls.id == entity_id).with_for_update().execution_options(populate_existing=True))
    else:
        entity = db.get(cls, entity_id) if entity_id else cls()
    if not entity:
        raise HTTPException(404, "Kayıt bulunamadı veya bu kayda erişiminiz yok.")
    if entity_id and cls in (m.Site, m.InstalledMachine):
        check_version(entity, precondition)
    before = plain(entity) if entity_id else None
    for key, value in data.model_dump().items():
        setattr(entity, key, value)
    db.add(entity)
    services.audit(db, user, entity, 'CATALOG_UPDATED' if entity_id else 'CATALOG_CREATED', {'before': before, 'after': data.model_dump()})
    db.commit()
    return plain(entity)

@router.post('/api/admin/customers', status_code=201)
def add_customer(data: s.CustomerInput, user=Depends(admin), db: DBSession = Depends(get_db)):
    return save_catalog(db, user, m.Customer, data)

@router.patch('/api/admin/customers/{entity_id}')
def edit_customer(entity_id: int, data: s.CustomerInput, user=Depends(admin), db: DBSession = Depends(get_db)):
    return save_catalog(db, user, m.Customer, data, entity_id)

@router.post('/api/admin/sites', status_code=201)
def add_site(data: s.SiteInput, user=Depends(admin), db: DBSession = Depends(get_db)):
    return save_catalog(db, user, m.Site, data)

@router.patch('/api/admin/sites/{entity_id}')
def edit_site(entity_id: int, data: s.SiteUpdate, user=Depends(admin), db: DBSession = Depends(get_db), if_match: str = Header(default=None)):
    return save_catalog(db, user, m.Site, data, entity_id, if_match)

@router.post('/api/admin/models', status_code=201)
def add_model(data: s.ModelInput, user=Depends(admin), db: DBSession = Depends(get_db)):
    return save_catalog(db, user, m.MachineModel, data)

@router.patch('/api/admin/models/{entity_id}')
def edit_model(entity_id: int, data: s.ModelInput, user=Depends(admin), db: DBSession = Depends(get_db)):
    return save_catalog(db, user, m.MachineModel, data, entity_id)

@router.post('/api/admin/machines', status_code=201)
def add_machine(data: s.MachineInput, user=Depends(admin), db: DBSession = Depends(get_db)):
    return save_catalog(db, user, m.InstalledMachine, data)

@router.patch('/api/admin/machines/{entity_id}')
def edit_machine(entity_id: int, data: s.MachineUpdate, user=Depends(admin), db: DBSession = Depends(get_db), if_match: str = Header(default=None)):
    return save_catalog(db, user, m.InstalledMachine, data, entity_id, if_match)

@router.get('/api/admin/templates')
def templates(user=Depends(admin), db: DBSession = Depends(get_db)):
    return [plain(x) for x in db.scalars(select(m.ServiceTemplate).order_by(m.ServiceTemplate.model_id, m.ServiceTemplate.version.desc()))]

@router.post('/api/admin/templates', status_code=201)
def add_template(data: s.TemplateInput, user=Depends(admin), db: DBSession = Depends(get_db)):
    model = db.scalar(select(m.MachineModel).where(m.MachineModel.id == data.model_id).with_for_update())
    if not model:
        raise HTTPException(404, "Makine modeli bulunamadı.")
    version = (db.scalar(select(func.max(m.ServiceTemplate.version)).where(m.ServiceTemplate.model_id == model.id)) or 0) + 1
    for old in db.scalars(select(m.ServiceTemplate).where(m.ServiceTemplate.model_id == model.id, m.ServiceTemplate.active == True)):
        old.active = False
    entity = m.ServiceTemplate(**data.model_dump(), version=version)
    db.add(entity)
    services.audit(db, user, entity, 'TEMPLATE_PUBLISHED', {'model_id': model.id, 'version': version})
    db.commit()
    return plain(entity)

@router.post('/api/admin/templates/{template_id}/retire')
def retire_template(template_id: int, user=Depends(admin), db: DBSession = Depends(get_db)):
    entity = db.get(m.ServiceTemplate, template_id)
    if not entity:
        raise HTTPException(404, "Şablon bulunamadı.")
    db.scalar(select(m.MachineModel).where(m.MachineModel.id == entity.model_id).with_for_update())
    db.refresh(entity)
    if entity.active:
        entity.active = False
        services.audit(db, user, entity, 'TEMPLATE_RETIRED', {'version': entity.version})
        db.commit()
    return plain(entity)
