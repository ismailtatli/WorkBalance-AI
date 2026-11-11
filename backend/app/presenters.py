from sqlalchemy import select
from . import models as m

def plain(entity):
    return {c.name: getattr(entity, c.name) for c in entity.__table__.columns}

def user_view(user):
    return {k: getattr(user, k) for k in ('id', 'email', 'name', 'role', 'customer_id')}

def request_view(db, req):
    result = plain(req)
    machine = db.get(m.InstalledMachine, req.machine_id)
    result.update(machine=machine.asset_tag, model=db.get(m.MachineModel, req.model_id).name,
                  customer=db.get(m.Customer, req.customer_id).name,
                  site=db.get(m.Site, machine.site_id).name, site_timezone=db.get(m.Site, machine.site_id).timezone)
    order = db.scalar(select(m.WorkOrder).where(m.WorkOrder.request_id == req.id))
    result['work_order'] = plain(order) if order else None
    return result

