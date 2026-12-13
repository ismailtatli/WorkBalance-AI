"""Explicit current-record preconditions for existing happy-path workflow tests.

Stale/missing-token regressions use ordinary TestClient requests instead.
"""
import re


def conditional(client, method, path, **kwargs):
    match = re.search(r'/api/(?:admin/)?(requests|visits|work-orders|technicians|sites|machines)/(\d+)', path)
    kind, entity_id = match.group(1), int(match.group(2))
    if kind == 'requests':
        response = client.get(f'/api/requests/{entity_id}')
    elif kind == 'visits':
        response = client.get(f'/api/visits/{entity_id}')
    elif kind == 'machines':
        response = client.get(f'/api/machines/{entity_id}')
    else:
        response = client.get('/api/' + ('scheduling/orders' if kind == 'work-orders' else kind))
    if response.status_code == 200:
        record = response.json()
        if isinstance(record, list):
            record = next((row for row in record if row['id'] == entity_id), None)
        if record is not None:
            if kind == 'technicians' and path.endswith('/skills'):
                record = next((row for row in record['skills'] if row['skill_id'] == kwargs['json']['skill_id']), {'version': 0})
            kwargs['headers'] = {**kwargs.get('headers', {}), 'If-Match': f'"{record["version"]}"'}
    return getattr(client, method)(path, **kwargs)
