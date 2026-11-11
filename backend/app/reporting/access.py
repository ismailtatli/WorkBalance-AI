from fastapi import HTTPException
from sqlalchemy import select
from .. import models as m

OPERATIONS = {'read': 'REPORT_READ', 'evidence': 'REPORT_EVIDENCE_READ', 'export': 'REPORT_EXPORT', 'generate': 'REPORT_GENERATE'}


def audit_access(db, user, technician_id, operation, allowed, snapshot_id=None):
    db.add(m.AuditEvent(actor_id=user.id, entity_type='report_access', entity_id=technician_id or 0,
        action=OPERATIONS.get(operation, operation), details={'allowed': allowed, 'snapshot_id': snapshot_id, 'technician_id': technician_id}))


def permissions(db, user, technician_id):
    technician = db.get(m.TechnicianProfile, technician_id)
    result = {'read': False, 'evidence': False, 'export': False}
    if not technician or not user.active:
        return result
    if user.role == 'TECHNICIAN' and technician.user_id == user.id:
        return {'read': True, 'evidence': True, 'export': True}
    if user.role == 'SERVICE_MANAGER':
        teams = list(db.scalars(select(m.TechnicianTeam.team_id).where(m.TechnicianTeam.technician_id == technician_id)))
        assignments = list(db.scalars(select(m.ManagerTeam).where(m.ManagerTeam.manager_id == user.id, m.ManagerTeam.team_id.in_(teams))))
        return {'read': bool(assignments), 'evidence': any(a.can_view_evidence for a in assignments), 'export': any(a.can_export for a in assignments)}
    if user.role == 'ADMINISTRATOR':
        grant = db.get(m.ReportAccessGrant, (user.id, technician_id))
        if grant:
            return {'read': grant.can_read, 'evidence': grant.can_read and grant.can_view_evidence, 'export': grant.can_read and grant.can_export}
    return result


def require_access(db, user, technician_id, operation='read', snapshot_id=None):
    allowed = permissions(db, user, technician_id)
    required = 'read' if operation == 'generate' else operation
    if not allowed[required]:
        audit_access(db, user, technician_id, operation, False, snapshot_id)
        db.commit()
        if user.role in ('TECHNICIAN', 'SERVICE_MANAGER'):
            raise HTTPException(404, 'Report is not available in your authorized scope.')
        raise HTTPException(403, 'Explicit reporting permission is required. Customers cannot access private technician reports.')
    return allowed


def can_manage(db, user):
    return user.role == 'ADMINISTRATOR' and db.get(m.UserPermission, (user.id, 'MANAGE_REPORT_ACCESS')) is not None


def require_management(db, user):
    if not can_manage(db, user):
        audit_access(db, user, 0, 'REPORT_ACCESS_MANAGEMENT_DENIED', False)
        db.commit()
        raise HTTPException(403, 'The explicit MANAGE_REPORT_ACCESS permission is required.')
