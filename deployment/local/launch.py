"""Gated local startup: read-only preflight, then Uvicorn. Never runs Alembic."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys

HEAD = 'e64a1b7c903d'


def private_file(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600:
        raise ValueError('Protected staging file must be a regular 0600 file.')
    if info.st_size > 16384:
        raise ValueError('Protected staging file is unexpectedly large.')
    return path.read_text(encoding='utf-8')


def release_record(path, env):
    release = json.loads(private_file(path))
    for flag in ('migration_authorized', 'startup_authorized', 'evidence_inventory_approved'):
        if release.get(flag) is not True:
            raise ValueError('Explicit migration/startup/storage approval is missing.')
    expected = {'code_revision': env['WORKBALANCE_CODE_REVISION'], 'backend_image': env['WORKBALANCE_BACKEND_IMAGE'],
        'frontend_image': env['WORKBALANCE_FRONTEND_IMAGE'], 'database': 'workbalance', 'username': 'workbalance',
        'database_host': 'workbalance-ai-db-1', 'database_port': 5432, 'alembic_revision': HEAD}
    if not re.fullmatch(r'[a-f0-9]{40}', expected['code_revision']) or any(not re.fullmatch(r'sha256:[a-f0-9]{64}', expected[k]) for k in ('backend_image', 'frontend_image')):
        raise ValueError('Staged artifacts must use immutable image IDs and a full source revision.')
    if any(release.get(k) != value for k, value in expected.items()):
        raise ValueError('Approval does not match the staged artifacts/database.')
    if not re.fullmatch(r'[0-9]+', release.get('postgres_system_id', '')):
        raise ValueError('Verified database system identifier is missing.')
    if not re.fullmatch(r'[a-f0-9]{64}', release.get('verified_backup_sha256', '')):
        raise ValueError('Verified recovery checkpoint is missing.')
    return release


def database_url(path, release):
    from sqlalchemy.engine import make_url
    raw = private_file(path).strip()
    parsed = make_url(raw)
    if (parsed.drivername != 'postgresql+psycopg' or parsed.host != release['database_host']
            or parsed.port != release['database_port'] or parsed.database != release['database']
            or parsed.username != release['username'] or not parsed.password or parsed.query):
        raise ValueError('Protected database configuration does not match the approved target.')
    return raw


def private_objects(root, items):
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError('Private object directory must already exist, owned by the runtime UID, with mode 0700.')
    expected = set()
    for key, size, checksum in items:
        if not re.fullmatch(r'[a-f0-9]{32}\.(jpg|png|pdf)', key):
            raise ValueError('Unsafe evidence metadata key.')
        expected.add(key)
        fd = os.open(root / key, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            file_info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(file_info.st_mode) or file_info.st_uid != os.geteuid()
                    or stat.S_IMODE(file_info.st_mode) != 0o600 or file_info.st_size != size or not 0 < size <= 8388608):
                raise ValueError('Private evidence file ownership/mode/size mismatch.')
            if hashlib.sha256(stream.read(8388609)).hexdigest() != checksum:
                raise ValueError('Private evidence checksum mismatch.')
    if {p.name for p in root.iterdir()} != expected:
        raise ValueError('Private storage inventory mismatch; reconcile without deleting history.')


def database_preflight(raw, release, root):
    from sqlalchemy import create_engine, text
    engine = create_engine(raw, connect_args={'connect_timeout': 5, 'options': '-c default_transaction_read_only=on -c statement_timeout=15000'})
    try:
        with engine.connect() as c:
            c.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'))
            identity = tuple(c.execute(text('SELECT current_database(),current_user,system_identifier::text FROM pg_control_system()')).one())
            if identity != (release['database'], release['username'], release['postgres_system_id']):
                raise ValueError('Database identity does not match approval.')
            if c.scalar(text('SELECT version_num FROM alembic_version')) != HEAD:
                raise ValueError('Application migrations are not at the approved revision.')
            if c.scalar(text('SHOW transaction_read_only')) != 'on' or not c.scalar(text('SHOW server_version_num')).startswith('16'):
                raise ValueError('Require PostgreSQL 16 and a read-only preflight.')
            items = list(c.execute(text('SELECT storage_key,size_bytes,sha256 FROM visit_attachments ORDER BY id')))
            private_objects(root, items)
    finally:
        engine.dispose()


def main():
    try:
        release = release_record(Path(os.environ['WORKBALANCE_RELEASE_FILE']), os.environ)
        raw = database_url(Path(os.environ['WORKBALANCE_DATABASE_SECRET']), release)
        root = Path(os.environ['EVIDENCE_STORAGE_DIR'])
        if not root.is_absolute() or root.is_relative_to('/app'):
            raise ValueError('Private evidence root must be outside application/static source.')
        database_preflight(raw, release, root)
    except Exception:
        # Never expose credentials, URLs, tokens, approval contents or SQL parameters.
        print('Başlatma engellendi: onay, DB revizyonu/kimliği ve özel depo doğrulanmalıdır.', file=sys.stderr)
        return 78
    os.environ['DATABASE_URL'] = raw
    os.execv(sys.executable, [sys.executable, '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
