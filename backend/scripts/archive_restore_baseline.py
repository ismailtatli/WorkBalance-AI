"""Summarize pg_restore --data-only --file=- from stdin; never executes SQL.

Records COPY payload digests/counts and sequence state without exposing records.
The archive must match its independently recorded SHA-256 before accepting input.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--archive', required=True)
parser.add_argument('--sha256', required=True)
parser.add_argument('--output', required=True)
args = parser.parse_args()
archive = Path(args.archive)
assert hashlib.sha256(archive.read_bytes()).hexdigest() == args.sha256
tables, sequences = {}, {}
current = None
for line in sys.stdin.buffer:
    if current is not None:
        if line == b'\\.\n':
            tables[current]['sha256'] = digest.hexdigest()
            current = None
        else:
            digest.update(line)
            tables[current]['count'] += 1
        continue
    match = re.fullmatch(rb'COPY public\.(\w+) \(([^)]+)\) FROM stdin;\n', line)
    if match:
        current = match[1].decode()
        assert current not in tables
        tables[current] = {'columns': match[2].decode().split(', '), 'count': 0}
        digest = hashlib.sha256()
    match = re.fullmatch(rb"SELECT pg_catalog.setval\('public\.(\w+)', (\d+), (true|false)\);\n", line)
    if match:
        sequences[match[1].decode()] = {'last_value': int(match[2]), 'is_called': match[3] == b'true'}
assert current is None and len(tables) == 32 and sequences
result = {'archive': archive.name, 'archive_sha256': args.sha256,
    'provenance': 'COPY payloads and setval statements recorded in the checksum-verified backup; not live data.',
    'tables': tables, 'sequences': sequences}
Path(args.output).write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
print(json.dumps({'archive_tables': len(tables), 'archive_sequences': len(sequences)}))
