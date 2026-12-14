"""Read-only cold-restore/migration verifier for networkless rehearsal targets.

Does not run migrations, seeders, application requests, or restore commands.
Captures hashes rather than record/credential contents. Refuses normal endpoints.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from sqlalchemy import MetaData, Table, create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from scripts.verify_evidence_pair import constraint_definition, exclusive_json

SOURCE_SYSTEM = '7706900682057609250'
OLD = '4977dcf39129'
HEAD = 'e64a1b7c903d'
DATABASES = {'reader': 'workbalance', 'baseline': 'workbalance_rehearsal',
    'migrated': 'workbalance_rehearsal', 'rollback': 'workbalance_rollback'}


def fingerprint(c, table, columns=None):
    columns = columns or list(table.columns.keys())
    rows = [dict(row) for row in c.execute(select(*(table.c[k] for k in columns)).order_by(*table.primary_key.columns)).mappings()]
    encoded = json.dumps(rows, sort_keys=True, default=str, separators=(',', ':')).encode()
    return {'columns': columns, 'count': len(rows), 'sha256': hashlib.sha256(encoded).hexdigest()}


def verify(url, mode, system_id, baseline=None, expected_counts=None):
    parsed = make_url(url)
    if (mode not in DATABASES or parsed.get_backend_name() != 'postgresql' or parsed.database != DATABASES[mode]
            or parsed.username != 'workbalance' or parsed.host != '127.0.0.1' or parsed.port != 5432 or parsed.query):
        raise ValueError('Refusing endpoint outside the isolated rehearsal allowlist.')
    if mode != 'reader' and str(system_id) == SOURCE_SYSTEM:
        raise ValueError('Refusing original application system identifier for a write-target rehearsal.')
    engine = create_engine(url, connect_args={'options': '-c default_transaction_read_only=on'})
    try:
        with engine.connect() as c:
            c.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'))
            identity = tuple(c.execute(text('SELECT current_database(),current_user,system_identifier::text FROM pg_control_system()')).one())
            assert identity == (DATABASES[mode], 'workbalance', str(system_id)), 'Target identity mismatch'
            assert c.scalar(text('SHOW transaction_read_only')) == 'on'
            assert c.scalar(text('SHOW server_version_num')).startswith('16')
            if mode == 'reader':
                assert str(system_id) == SOURCE_SYSTEM
                assert c.scalar(text('SHOW hba_file')) == '/recovery-hba.conf', 'Refusing ordinary application configuration'
                assert c.scalar(text('SHOW listen_addresses')) == '127.0.0.1'
            revision = c.scalar(text('SELECT version_num FROM alembic_version'))
            assert revision == (HEAD if mode == 'migrated' else OLD), 'Unexpected migration revision'
            inspector = inspect(c)
            names = sorted(inspector.get_table_names(schema='public'))
            tables = {name: Table(name, MetaData(), autoload_with=c) for name in names}
            snapshots = {name: fingerprint(c, table) for name, table in tables.items()}
            if expected_counts:
                assert {k: v['count'] for k, v in snapshots.items()} == expected_counts, 'Cold backup baseline counts differ'
            q = engine.dialect.identifier_preparer.quote
            sequences = {name: dict(c.execute(text('SELECT last_value,is_called FROM public.' + q(name))).mappings().one())
                for name in c.scalars(text("SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY sequencename"))}
            constraints = [dict(row) for row in c.execute(text("SELECT conrelid::regclass::text AS relation,conname AS name,contype::text AS type,"
                "pg_get_constraintdef(oid) AS definition,convalidated AS validated FROM pg_constraint WHERE connamespace='public'::regnamespace ORDER BY relation,name")).mappings()]
            for row in constraints:
                row['definition'] = constraint_definition(row['definition'])
            triggers = [dict(row) for row in c.execute(text("SELECT cl.relname AS relation,t.tgname AS name,t.tgenabled::text AS enabled,pg_get_triggerdef(t.oid) AS definition "
                "FROM pg_trigger t JOIN pg_class cl ON cl.oid=t.tgrelid WHERE NOT t.tgisinternal AND cl.relnamespace='public'::regnamespace ORDER BY relation,name")).mappings()]
            orphans = foreign_keys = 0
            for name in names:
                for fk in inspector.get_foreign_keys(name):
                    present = ' AND '.join('c.' + q(k) + ' IS NOT NULL' for k in fk['constrained_columns'])
                    equal = ' AND '.join('c.' + q(k) + '=p.' + q(v) for k, v in zip(fk['constrained_columns'], fk['referred_columns']))
                    orphans += c.scalar(text('SELECT count(*) FROM ' + q(name) + ' c WHERE ' + present + ' AND NOT EXISTS(SELECT 1 FROM ' + q(fk['referred_table']) + ' p WHERE ' + equal + ')'))
                    foreign_keys += 1
            collisions = c.scalar(text('SELECT count(*) FROM (SELECT lower(email) FROM users GROUP BY lower(email) HAVING count(*)>1) x'))
            overlaps = c.scalar(text("SELECT count(*) FROM bookings a JOIN bookings b ON a.id<b.id AND a.technician_id=b.technician_id AND a.status IN ('CONFIRMED','COMPLETED') AND b.status IN ('CONFIRMED','COMPLETED') AND tstzrange(a.starts_at,a.ends_at,'[)') && tstzrange(b.starts_at,b.ends_at,'[)')"))
            duplicates = c.scalar(text("SELECT count(*) FROM (SELECT work_order_id FROM bookings WHERE status='CONFIRMED' GROUP BY work_order_id HAVING count(*)>1) x"))
            assert not (orphans or collisions or overlaps or duplicates)
            assert all(row['validated'] for row in constraints)
            assert foreign_keys == (50 if mode == 'migrated' else 48)
            protected = {'audit_events', 'service_events', 'report_snapshots', 'customer_feedback'}
            if mode == 'migrated': protected.add('visit_attachments')
            assert protected <= {row['relation'] for row in triggers if row['name'] == 'immutable_history' and row['enabled'] == 'O'}
            from app.reporting.engine import FORMULAS, canonical, calculate
            reports = list(c.execute(select(tables['report_snapshots']).order_by(tables['report_snapshots'].c.id)).mappings())
            for report in reports:
                record = {key: report[key] for key in ('technician_id', 'formula_version', 'evidence')}
                record.update(period_start=report['period_start'].isoformat(), period_end=report['period_end'].isoformat(), formula_definition=FORMULAS[report['formula_version']])
                assert hashlib.sha256(canonical(record).encode()).hexdigest() == report['evidence_hash']
                assert calculate(report['technician_id'], report['period_start'], report['period_end'], report['formula_version'], report['evidence']) == report['report']
            preserved_tables = preserved_rows = 0
            if baseline:
                if mode != 'migrated':
                    assert snapshots == baseline['tables'], 'Legacy table payload/schema mismatch'
                    assert sequences == baseline['sequences'], 'Legacy sequence inventory mismatch'
                    assert constraints == baseline['constraints'], 'Legacy constraint inventory mismatch'
                    assert triggers == baseline['triggers'], 'Legacy trigger inventory mismatch'
                expected_names = set(baseline['tables']) | ({'scheduling_calendar', 'visit_attachments'} if mode == 'migrated' else set())
                assert set(names) == expected_names
                for name, expected in baseline['tables'].items():
                    if name == 'alembic_version': continue
                    assert fingerprint(c, tables[name], expected['columns']) == expected, 'Original record payload changed: ' + name
                    preserved_tables += 1; preserved_rows += expected['count']
                for name, expected in baseline['sequences'].items(): assert sequences[name] == expected
                lookup = {(row['relation'], row['name']): row for row in constraints}
                changed = {('service_requests', 'request_status'), ('service_requests', 'review_requires_priority')} if mode == 'migrated' else set()
                for row in baseline['constraints']:
                    if (row['relation'], row['name']) not in changed:
                        assert lookup.get((row['relation'], row['name'])) == row, 'Existing constraint changed'
                for row in baseline['triggers']: assert row in triggers
            if mode == 'migrated':
                for name in ('sites', 'installed_machines', 'work_orders', 'technician_profiles', 'technician_skills', 'service_visits', 'users', 'service_requests'):
                    assert c.scalar(text('SELECT count(*) FROM ' + q(name) + ' WHERE version IS DISTINCT FROM 1')) == 0
                assert c.scalar(text("SELECT count(*) FROM technician_profiles WHERE holiday_work_dates::text<>'[]'")) == 0
                assert tuple(c.execute(text('SELECT id,holidays::text,version FROM scheduling_calendar')).one()) == (1, '[]', 1)
                assert snapshots['visit_attachments']['count'] == 0
                assert c.scalar(text('SELECT count(*) FROM service_requests WHERE service_type IS NOT NULL OR contact_name IS NOT NULL OR contact_email IS NOT NULL OR contact_phone IS NOT NULL OR preferred_start IS NOT NULL OR preferred_end IS NOT NULL')) == 0
            manifest = {'revision': revision, 'tables': snapshots, 'sequences': sequences, 'constraints': constraints, 'triggers': triggers}
            summary = {'status': 'PASS', 'mode': mode, 'database': identity[0], 'system_id': identity[2], 'revision': revision,
                'table_count': len(names), 'sequence_count': len(sequences), 'foreign_keys': foreign_keys, 'orphans': orphans,
                'email_collision_groups': collisions, 'overlapping_bookings': overlaps, 'duplicate_confirmed_orders': duplicates,
                'frozen_reports_replayed': len(reports), 'preserved_original_tables': preserved_tables, 'preserved_original_rows': preserved_rows,
                'counts': {k: v['count'] for k, v in snapshots.items()}, 'read_only': True}
            return manifest, summary
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=DATABASES, required=True)
    parser.add_argument('--system-id', required=True)
    parser.add_argument('--baseline', type=Path)
    parser.add_argument('--expected-counts', type=Path)
    parser.add_argument('--capture', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    baseline = json.loads(args.baseline.read_text()) if args.baseline else None
    counts = json.loads(args.expected_counts.read_text())['counts'] if args.expected_counts else None
    manifest, summary = verify(os.environ['DATABASE_URL'], args.mode, args.system_id, baseline, counts)
    if args.capture: exclusive_json(args.capture, manifest)
    exclusive_json(args.output, summary)
    print(json.dumps(summary, sort_keys=True))


if __name__ == '__main__': main()
