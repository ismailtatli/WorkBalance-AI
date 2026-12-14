"""Read-only paired-recovery drill verifier; refuses application endpoints.

Capture a manifest after ALL writers exit. Verify a restore before login/download
checks append sessions/audits. Never deletes, repairs or creates evidence objects.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat

from sqlalchemy import MetaData, Table, create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError

HEAD = 'e64a1b7c903d'
DATABASES = ('workbalance_pair_source_test', 'workbalance_pair_restore_test')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str,
        separators=(',', ':'), ensure_ascii=True).encode()).hexdigest()


def constraint_definition(value):
    # pg_dump reparses a varchar[] -> text[] constant into per-element casts.
    # Normalize only these literal casts; retain values, names and all operators.
    literal = r"'(?:[^']|'')*'"
    array = r"\(ARRAY\[(" + literal + r"::character varying(?:, " + literal + r"::character varying)*)\]\)::text\[\]"
    value = re.sub(array, lambda match: 'ARRAY[' + re.sub('(' + literal + ')::character varying', r'\1::text', match[1]) + ']', value)
    return re.sub(r"\((" + literal + r")::character varying\)::text", r"\1::text", value)


def same_constraints(actual, expected):
    return [dict(row, definition=constraint_definition(row['definition'])) for row in actual] == [
        dict(row, definition=constraint_definition(row['definition'])) for row in expected]


def inspect_pair(url, database, system_id, objects):
    parsed = make_url(url)
    if (database not in DATABASES or parsed.get_backend_name() != 'postgresql'
            or parsed.database != database or parsed.username != 'paired_recovery'
            or parsed.host != '127.0.0.1' or parsed.port != 5432 or parsed.query):
        raise ValueError('Refusing endpoint: use the independently verified networkless drill database.')
    from app import models as m
    from app.reporting.engine import FORMULAS, calculate, canonical
    engine = create_engine(url, connect_args={'options': '-c default_transaction_read_only=on'})
    failures = []
    try:
        with engine.connect() as c:
            c.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'))
            identity = dict(c.execute(text('SELECT current_database() AS database, current_user AS username, '
                'system_identifier::text AS system_id FROM pg_control_system()')).mappings().one())
            if identity != dict(database=database, username='paired_recovery', system_id=str(system_id)):
                raise ValueError('PostgreSQL identity mismatch; refusing verification.')
            if c.scalar(text('SHOW transaction_read_only')) != 'on' or not c.scalar(text('SHOW server_version_num')).startswith('16'):
                raise ValueError('Require PostgreSQL 16 and a read-only transaction.')
            revision = c.scalar(text('SELECT version_num FROM alembic_version'))
            if revision != HEAD:
                failures.append('MIGRATION_MISMATCH')
            inspector = inspect(c)
            names = sorted(inspector.get_table_names(schema='public'))
            if set(names) != set(m.Base.metadata.tables) | {'alembic_version'}:
                raise ValueError('Restored schema table inventory mismatch.')
            tables, columns = {}, {}
            for name in names:
                table = Table(name, MetaData(), autoload_with=c)
                rows = [dict(row) for row in c.execute(select(table).order_by(*table.primary_key.columns)).mappings()]
                tables[name] = {'count': len(rows), 'sha256': digest(rows)}
                columns[name] = [{k: str(col[k]) if k == 'type' else col[k] for k in ('name', 'type', 'nullable', 'default')}
                    for col in inspector.get_columns(name)]
            quote = engine.dialect.identifier_preparer.quote
            sequences = {name: dict(c.execute(text('SELECT last_value,is_called FROM public.' + quote(name))).mappings().one())
                for name in c.scalars(text("SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename"))}
            constraints = [dict(row) for row in c.execute(text("SELECT conrelid::regclass::text AS relation, conname AS name, "
                "contype::text AS type, pg_get_constraintdef(oid) AS definition, convalidated AS validated FROM pg_constraint "
                "WHERE connamespace='public'::regnamespace ORDER BY relation,name")).mappings()]
            if any(not row['validated'] for row in constraints):
                failures.append('UNVALIDATED_CONSTRAINT')
            triggers = [dict(row) for row in c.execute(text("SELECT cl.relname AS relation,t.tgname AS name,t.tgenabled::text AS enabled, "
                "pg_get_triggerdef(t.oid) AS definition FROM pg_trigger t JOIN pg_class cl ON cl.oid=t.tgrelid "
                "WHERE NOT t.tgisinternal AND cl.relnamespace='public'::regnamespace ORDER BY relation,name")).mappings()]
            immutable = {row['relation'] for row in triggers if row['name'] == 'immutable_history' and row['enabled'] == 'O'}
            if not {'audit_events', 'service_events', 'report_snapshots', 'customer_feedback', 'visit_attachments'} <= immutable:
                failures.append('IMMUTABLE_TRIGGER_MISSING')
            checks = {
                'foreign_keys': sum(row['type'] == 'f' for row in constraints),
                'unvalidated_constraints': sum(not row['validated'] for row in constraints),
                'overlapping_bookings': c.scalar(text("SELECT count(*) FROM bookings a JOIN bookings b ON a.id<b.id "
                    "AND a.technician_id=b.technician_id AND a.status IN ('CONFIRMED','COMPLETED') AND b.status IN ('CONFIRMED','COMPLETED') "
                    "AND tstzrange(a.starts_at,a.ends_at,'[)') && tstzrange(b.starts_at,b.ends_at,'[)')")),
                'duplicate_confirmed_orders': c.scalar(text("SELECT count(*) FROM (SELECT work_order_id FROM bookings "
                    "WHERE status='CONFIRMED' GROUP BY work_order_id HAVING count(*)>1) x")),
            }
            if checks['overlapping_bookings'] or checks['duplicate_confirmed_orders']:
                failures.append('BOOKING_INTEGRITY')
            reports = list(c.execute(select(m.ReportSnapshot.__table__).order_by(m.ReportSnapshot.id)).mappings())
            for report in reports:
                identity_hash = {key: report[key] for key in ('technician_id', 'formula_version', 'evidence')}
                identity_hash.update(period_start=report['period_start'].isoformat(), period_end=report['period_end'].isoformat(),
                    formula_definition=FORMULAS[report['formula_version']])
                if hashlib.sha256(canonical(identity_hash).encode()).hexdigest() != report['evidence_hash']:
                    failures.append('FROZEN_EVIDENCE_HASH:' + str(report['id']))
                if calculate(report['technician_id'], report['period_start'], report['period_end'], report['formula_version'], report['evidence']) != report['report']:
                    failures.append('FROZEN_REPORT_REPLAY:' + str(report['id']))
            files = [dict(row) for row in c.execute(text('SELECT id,visit_id,uploaded_by,storage_key,filename,media_type,size_bytes,sha256 '
                'FROM visit_attachments ORDER BY id')).mappings()]
            checks['reports_replayed'] = len(reports)
            checks['attachments'] = len(files)
            if objects.is_symlink() or not objects.is_dir() or objects.stat().st_uid != os.geteuid() or stat.S_IMODE(objects.stat().st_mode) != 0o700:
                failures.append('PRIVATE_DIRECTORY_INVALID')
            else:
                expected = set()
                for item in files:
                    key = item['storage_key']; expected.add(key)
                    if not re.fullmatch(r'[a-f0-9]{32}\.(jpg|png|pdf)', key):
                        failures.append('UNSAFE_OBJECT_KEY:' + str(item['id'])); continue
                    try:
                        fd = os.open(objects / key, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                        with os.fdopen(fd, 'rb') as stream:
                            info = os.fstat(stream.fileno())
                            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) != 0o600:
                                failures.append('PRIVATE_OBJECT_INVALID:' + str(item['id'])); continue
                            content = stream.read(8 * 1024 * 1024 + 1)
                        if len(content) != item['size_bytes']:
                            failures.append('OBJECT_SIZE_MISMATCH:' + str(item['id']))
                        if hashlib.sha256(content).hexdigest() != item['sha256']:
                            failures.append('OBJECT_HASH_MISMATCH:' + str(item['id']))
                    except FileNotFoundError:
                        failures.append('OBJECT_MISSING:' + str(item['id']))
                    except OSError:
                        failures.append('OBJECT_UNREADABLE:' + str(item['id']))
                if {p.name for p in objects.iterdir()} - expected:
                    failures.append('UNREFERENCED_OBJECTS_RECONCILE_WITHOUT_DELETION')
            return {'format': 'workbalance-evidence-pair-v1', 'source': identity, 'revision': revision,
                'tables': tables, 'columns': columns, 'sequences': sequences, 'constraints': constraints,
                'triggers': triggers, 'files': files}, checks, failures
    finally:
        engine.dispose()


def exclusive_json(path, value):
    with path.open('x', encoding='utf-8') as out:
        os.chmod(path, 0o600)
        json.dump(value, out, sort_keys=True, indent=2, default=str)
        out.write('\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--database', required=True, choices=DATABASES)
    parser.add_argument('--system-id', required=True)
    parser.add_argument('--objects', required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--capture', type=Path)
    mode.add_argument('--baseline', type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    try:
        if not args.objects.is_absolute():
            raise ValueError('Private object path must be absolute.')
        actual, checks, failures = inspect_pair(os.environ['DATABASE_URL'], args.database, args.system_id, args.objects)
        if args.baseline:
            baseline = json.loads(args.baseline.read_text())
            if baseline.get('format') != actual['format']:
                failures.append('PAIR_FORMAT_MISMATCH')
            for key in ('revision', 'tables', 'columns', 'sequences', 'constraints', 'triggers', 'files'):
                equal = same_constraints(actual[key], baseline.get(key, [])) if key == 'constraints' else actual[key] == baseline.get(key)
                if not equal:
                    failures.append('PAIR_MISMATCH:' + key)
        if args.capture and not failures:
            exclusive_json(args.capture, actual)
        result = {'status': 'FAIL' if failures else 'PASS', 'checks': checks, 'failures': failures}
    except (ValueError, OSError, KeyError, TypeError, SQLAlchemyError) as exc:
        result = {'status': 'FAIL', 'failures': [str(exc)]}
    exclusive_json(args.output, result)
    print(json.dumps(result, sort_keys=True))
    return int(result['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
