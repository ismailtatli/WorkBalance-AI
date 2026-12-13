"""Read-only restore validation; refuses ordinary application/test database names.

Run in a temporary backend-image container sharing ONLY the restore container's
network namespace. Supply its independently inspected PostgreSQL system ID.
"""
import argparse
import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--system-id', required=True)
    parser.add_argument('--baseline', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--archive-baseline', required=True)
    args = parser.parse_args()
    url = make_url(os.environ['DATABASE_URL'])
    if (url.get_backend_name() != 'postgresql' or url.database != 'workbalance_restore_verify'
            or url.username != 'restore_operator' or url.host != '127.0.0.1' or url.port != 5432):
        raise SystemExit('Refusing a destination other than the isolated restore endpoint.')
    # These imports create no connection; DATABASE_URL is already restricted above.
    from app import models as m
    from app.reporting.engine import calculate, canonical, FORMULAS
    from scripts.acceptance_runtime import fingerprints

    baseline_path = Path(args.baseline)
    baseline = json.loads(baseline_path.read_text())
    engine = create_engine(url, connect_args={'options': '-c default_transaction_read_only=on'})
    result = {'baseline': str(baseline_path),
        'baseline_sha256': hashlib.sha256(baseline_path.read_bytes()).hexdigest()}
    failures = []
    archive_baseline = json.loads(Path(args.archive_baseline).read_text())
    with engine.connect() as connection:
        connection.execute(text('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY'))
        identity = dict(connection.execute(text('SELECT current_database() AS database, current_user AS username, '
            'system_identifier::text AS system_id FROM pg_control_system()')).mappings().one())
        assert identity == {'database': url.database, 'username': url.username, 'system_id': args.system_id}, identity
        assert connection.scalar(text('SHOW transaction_read_only')) == 'on'
        assert connection.scalar(text('SHOW server_version_num')).startswith('16')
        result['identity'] = identity
        result['read_only'] = True
        inspector = inspect(connection)
        tables = sorted(inspector.get_table_names(schema='public'))
        assert set(tables) == set(m.Base.metadata.tables) | {'alembic_version'}, tables
        for table in m.Base.metadata.sorted_tables:
            assert {c['name'] for c in inspector.get_columns(table.name)} == set(table.columns.keys()), table.name
        with Session(bind=connection) as db:
            migration = connection.scalar(text('SELECT version_num FROM alembic_version'))
            actual = fingerprints(db)
            result.update(migration=migration, table_count=len(tables), fingerprints=actual,
                counts={name: connection.scalar(text('SELECT count(*) FROM public."' + name + '"')) for name in tables})
            result['baseline_differences'] = [name for name in sorted(set(actual) | set(baseline['tables']))
                if actual.get(name) != baseline['tables'].get(name)]
            if migration != baseline['migration']:
                failures.append('Historical migration differs.')
            quote = lambda value: '"' + value.replace('"', '""') + '"'
            assert set(tables) == set(archive_baseline['tables'])
            payloads = {}
            for name, expected in archive_baseline['tables'].items():
                digest = hashlib.sha256()
                count = 0
                sql = 'COPY public.' + quote(name) + ' (' + ', '.join(map(quote, expected['columns'])) + ') TO STDOUT'
                with connection.connection.driver_connection.cursor() as cursor:
                    with cursor.copy(sql) as copy:
                        for record in copy:
                            digest.update(record)
                            count += 1
                payloads[name] = {'count': count, 'sha256': digest.hexdigest()}
                assert payloads[name] == {key: expected[key] for key in ('count', 'sha256')}, name
            result['archive_payloads'] = payloads
            result['archive_sha256'] = archive_baseline['archive_sha256']
            result['archive_sequences'] = {}
            for name, expected in archive_baseline['sequences'].items():
                actual_sequence = dict(connection.execute(text('SELECT last_value, is_called FROM public.' + quote(name))).mappings().one())
                assert actual_sequence == expected, name
                result['archive_sequences'][name] = actual_sequence
            fk_checks = []
            for name in tables:
                for fk in inspector.get_foreign_keys(name):
                    cols = fk['constrained_columns']
                    joins = ' AND '.join('c.' + quote(c) + '=p.' + quote(p)
                        for c, p in zip(cols, fk['referred_columns']))
                    nonnull = ' AND '.join('c.' + quote(c) + ' IS NOT NULL' for c in cols)
                    sql = 'SELECT count(*) FROM public.' + quote(name) + ' c WHERE ' + nonnull + \
                        ' AND NOT EXISTS (SELECT 1 FROM public.' + quote(fk['referred_table']) + ' p WHERE ' + joins + ')'
                    fk_checks.append({'constraint': fk['name'], 'orphans': connection.scalar(text(sql))})
            result['foreign_keys'] = fk_checks
            assert all(row['orphans'] == 0 for row in fk_checks)
            invalid = connection.scalar(text("SELECT count(*) FROM pg_constraint WHERE connamespace='public'::regnamespace AND NOT convalidated"))
            result['unvalidated_constraints'] = invalid
            assert invalid == 0
            triggers = list(connection.execute(text("SELECT event_object_table FROM information_schema.triggers WHERE trigger_name='immutable_history' GROUP BY event_object_table ORDER BY event_object_table")).scalars())
            result['immutable_history_tables'] = triggers
            assert set(triggers) == {'audit_events', 'service_events', 'report_snapshots', 'customer_feedback'}
            assert connection.scalar(text("SELECT count(*) FROM pg_trigger WHERE NOT tgisinternal AND tgenabled='D'")) == 0
            constraints = dict(connection.execute(text("SELECT conname, pg_get_constraintdef(oid) FROM pg_constraint WHERE conname IN ('technician_booking_no_overlap')")).all())
            result['booking_constraints'] = constraints
            assert 'technician_booking_no_overlap' in constraints
            assert connection.scalar(text("SELECT count(*) FROM pg_indexes WHERE schemaname='public' AND indexname='one_confirmed_booking_per_order'")) == 1
            checks = {
                'booking_without_visit': 'SELECT count(*) FROM bookings b LEFT JOIN service_visits v ON v.booking_id=b.id WHERE v.id IS NULL',
                'verified_without_completed_booking': "SELECT count(*) FROM service_visits v JOIN bookings b ON b.id=v.booking_id WHERE v.status='VERIFIED' AND b.status<>'COMPLETED'",
                'verified_without_event': "SELECT count(*) FROM service_visits v WHERE v.status='VERIFIED' AND NOT EXISTS (SELECT 1 FROM service_events e WHERE e.visit_id=v.id AND e.action='VISIT_VERIFIED')",
                'duplicate_confirmed_order': "SELECT count(*) FROM (SELECT work_order_id FROM bookings WHERE status='CONFIRMED' GROUP BY work_order_id HAVING count(*)>1) q",
                'overlapping_service': "SELECT count(*) FROM bookings a JOIN bookings b ON a.id<b.id AND a.technician_id=b.technician_id AND a.status IN ('CONFIRMED','COMPLETED') AND b.status IN ('CONFIRMED','COMPLETED') AND a.starts_at<b.ends_at AND b.starts_at<a.ends_at",
            }
            result['workflow_violations'] = {name: connection.scalar(text(sql)) for name, sql in checks.items()}
            assert all(n == 0 for n in result['workflow_violations'].values())
            reports = []
            for snapshot in db.scalars(select(m.ReportSnapshot).order_by(m.ReportSnapshot.id)):
                identity = {'technician_id': snapshot.technician_id, 'period_start': snapshot.period_start.isoformat(),
                    'period_end': snapshot.period_end.isoformat(), 'formula_version': snapshot.formula_version,
                    'formula_definition': FORMULAS[snapshot.formula_version], 'evidence': snapshot.evidence}
                hash_matches = hashlib.sha256(canonical(identity).encode()).hexdigest() == snapshot.evidence_hash
                recalculated = calculate(snapshot.technician_id, snapshot.period_start, snapshot.period_end,
                    snapshot.formula_version, snapshot.evidence)
                reports.append({'id': snapshot.id, 'evidence_hash_matches': hash_matches,
                    'report_matches_frozen_evidence': recalculated == snapshot.report})
            result['report_replay'] = reports
            assert reports and all(r['evidence_hash_matches'] and r['report_matches_frozen_evidence'] for r in reports)
        connection.rollback()
    engine.dispose()
    result['failures'] = failures
    result['status'] = 'FAIL' if failures else 'PASS'
    result['verified_at_utc'] = datetime.now(timezone.utc).isoformat()
    Path(args.output).write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'status': result['status'], 'tables': result['table_count'],
        'baseline_matched': len(actual) - len(result['baseline_differences']),
        'differences': result['baseline_differences'], 'foreign_keys': len(fk_checks), 'reports': len(reports)}))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
