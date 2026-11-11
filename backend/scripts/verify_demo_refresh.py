"""Read-only protection proof around the explicitly authorized demo seed."""
import hashlib
import json
import sys
from pathlib import Path
from sqlalchemy import select, func
from app import models as m
from app.db import SessionLocal


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, default=str, separators=(',', ':')).encode()).hexdigest()


def evidence(db, boundaries=None):
    result = {}
    for cls in (m.AuditEvent, m.ServiceEvent, m.ReportSnapshot, m.CustomerFeedback):
        boundary = boundaries[cls.__tablename__]['max_id'] if boundaries else db.scalar(select(func.max(cls.id))) or 0
        rows = [dict(row) for row in db.execute(select(cls.__table__).where(cls.id <= boundary).order_by(cls.id)).mappings()]
        result[cls.__tablename__] = {'max_id': boundary, 'count': len(rows), 'sha256': digest(rows)}
    ids = boundaries['users']['ids'] if boundaries else list(db.scalars(select(m.User.id).order_by(m.User.id)))
    rows = [dict(row) for row in db.execute(select(m.User.id, m.User.password_hash, m.User.role, m.User.customer_id, m.User.active).where(m.User.id.in_(ids)).order_by(m.User.id)).mappings()]
    result['users'] = {'ids': ids, 'sha256': digest(rows)}
    return result


if __name__ == '__main__':
    mode, filename = sys.argv[1:]
    path = Path(filename)
    with SessionLocal() as db:
        if mode == 'before':
            path.write_text(json.dumps(evidence(db), indent=2)+'\n')
            print('Original users and immutable evidence fingerprints recorded; no contents exported.')
        elif mode == 'after':
            original = json.loads(path.read_text())
            assert evidence(db, original) == original, 'Original users or immutable evidence changed.'
            print('Protected data preserved: existing password/role/customer links and all original audit/service/report/feedback rows.')
        else:
            raise SystemExit('Use before or after and a fingerprint JSON path.')
