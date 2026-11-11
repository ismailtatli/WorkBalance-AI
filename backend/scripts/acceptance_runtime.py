"""Read-only business-data fingerprints for the Phase 4 restart audit.

Run from backend with PYTHONPATH=.; no record contents or secrets are printed.
"""
import hashlib
import json
from sqlalchemy import select, text
from app import models as m
from app.db import SessionLocal


def fingerprints(db):
    result = {}
    for name, table in sorted(m.Base.metadata.tables.items()):
        if name in ('sessions', 'login_attempts'):
            continue
        rows = [dict(row) for row in db.execute(select(table).order_by(*table.primary_key.columns)).mappings()]
        encoded = json.dumps(rows, sort_keys=True, default=str, separators=(',', ':')).encode()
        result[name] = {'count': len(rows), 'sha256': hashlib.sha256(encoded).hexdigest()}
    return result


if __name__ == '__main__':
    with SessionLocal() as db:
        print(json.dumps({'migration': db.scalar(text('SELECT version_num FROM alembic_version')),
            'tables': fingerprints(db)}, sort_keys=True, indent=2))
