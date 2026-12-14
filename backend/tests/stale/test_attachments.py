from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import hashlib
import io
from threading import Barrier
import uuid

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, TextStringObject
from sqlalchemy import select, func, text
from sqlalchemy.exc import DBAPIError
from app import models as m, attachments, evidence_storage as storage
from app.main import app
from app.security import hasher
from conftest import PASSWORD


def photo(kind='PNG', color='red'):
    stream = io.BytesIO()
    Image.new('RGB', (3, 3), color).save(stream, format=kind)
    return stream.getvalue()


def pdf(active=False, encrypted=False, pages=1):
    writer = PdfWriter()
    for _ in range(pages): writer.add_blank_page(width=150, height=150)
    if active:
        writer._root_object[NameObject('/OpenAction')] = DictionaryObject({NameObject('/S'): NameObject('/JavaScript'), NameObject('/JS'): TextStringObject('alert(1)')})
    if encrypted:
        writer.encrypt('secret')
    stream = io.BytesIO(); writer.write(stream)
    return stream.getvalue()


@pytest.fixture(autouse=True)
def evidence_dir(tmp_path, monkeypatch):
    root = tmp_path / 'private'
    monkeypatch.setenv('EVIDENCE_STORAGE_DIR', str(root))
    return root


@pytest.fixture
def ready(db, case):
    case['visit'].status = 'ON_SITE'; case['order'].status = 'IN_SERVICE'
    case['visit'].notes = 'Existing text evidence must remain unchanged.'
    case['visit'].evidence = 'Original diagnostic text evidence.'
    team = m.ServiceTeam(name='Attachment team ' + uuid.uuid4().hex)
    db.add(team); db.flush()
    db.add_all([m.TechnicianTeam(technician_id=case['tech'].id, team_id=team.id),
        m.ManagerTeam(manager_id=case['actors']['SERVICE_MANAGER'].id, team_id=team.id, can_view_evidence=True),
        m.ServiceEvent(visit_id=case['visit'].id, actor_id=case['actors']['TECHNICIAN'].id, action='VISIT_ON_SITE', details={'from': 'TRAVELING', 'to': 'ON_SITE'})])
    db.commit()
    return case, team


def path(case): return f"/api/visits/{case['visit'].id}"


def upload(client, case, content=None, filename='kanıt.png', media='image/png', version=None):
    version = client.get(path(case)).json()['version'] if version is None else version
    return client.post(path(case) + '/attachments', params={'filename': filename}, content=photo() if content is None else content,
        headers={'Content-Type': media, 'If-Match': f'"{version}"'})


def objects(root): return list(root.iterdir()) if root.exists() else []


@pytest.mark.parametrize('content,filename,media', [(photo(), 'ölçüm.png', 'image/png'), (photo('JPEG'), 'fotoğraf.jpeg', 'image/jpeg'), (pdf(), 'servis.pdf', 'application/pdf')])
def test_valid_private_upload_and_authorized_download(db, ready, clients, evidence_dir, content, filename, media):
    case, _ = ready; tech = clients['TECHNICIAN']; before = tech.get(path(case)).json()
    result = upload(tech, case, content, filename, media)
    assert result.status_code == 201, result.text
    detail = result.json(); item = detail['attachments'][0]
    assert item['filename'] == filename and item['sha256'] == hashlib.sha256(content).hexdigest()
    assert detail['version'] == before['version'] + 1 and detail['notes'] == before['notes'] and detail['evidence'] == before['evidence']
    assert 'storage_key' not in result.text and str(evidence_dir) not in result.text
    assert objects(evidence_dir)[0].name != filename
    assert objects(evidence_dir)[0].stat().st_mode & 0o777 == 0o600
    assert evidence_dir.stat().st_mode & 0o777 == 0o700
    for role in ('TECHNICIAN', 'SERVICE_MANAGER'):
        response = clients[role].get(path(case) + f"/attachments/{item['id']}/download")
        assert response.status_code == 200 and response.content == content
        assert response.headers['content-type'] == media
        assert response.headers['content-disposition'].startswith('attachment;') and 'filename*=UTF-8' in response.headers['content-disposition']
        assert response.headers['cache-control'] == 'no-store' and response.headers['x-content-type-options'] == 'nosniff'
        assert 'sandbox' in response.headers['content-security-policy']
    assert db.scalar(select(func.count()).select_from(m.AuditEvent).where(m.AuditEvent.entity_type == 'visit_attachments', m.AuditEvent.entity_id == item['id'], m.AuditEvent.action == 'EVIDENCE_ATTACHMENT_DOWNLOADED')) == 2


@pytest.mark.parametrize('content,name,media,status', [
    (photo(), '../escape.png', 'image/png', 422), (photo(), 'x\\escape.png', 'image/png', 422),
    (photo(), 'x\r\n.png', 'image/png', 422), (photo(), 'x.exe', 'image/png', 415),
    (b'<svg onload="alert(1)"/>', 'x.png', 'image/png', 415),
    (b'\x89PNG\r\n\x1a\ninvalid', 'x.png', 'image/png', 415),
    (photo()[:-8], 'x.png', 'image/png', 415), (photo('JPEG')[:20], 'x.jpg', 'image/jpeg', 415),
    (photo('JPEG'), 'x.png', 'image/png', 415), (photo(), 'x.png', 'text/html', 415),
    (b'%PDF-1.7\nnot a document\n%%EOF', 'x.pdf', 'application/pdf', 415),
    (pdf(active=True), 'x.pdf', 'application/pdf', 415), (pdf(encrypted=True), 'x.pdf', 'application/pdf', 415),
    (pdf(pages=101), 'x.pdf', 'application/pdf', 415), (photo()+b'<html>extra</html>', 'x.png', 'image/png', 415),
    (b'', 'x.png', 'image/png', 413), (b'x' * (storage.MAX_BYTES + 1), 'x.pdf', 'application/pdf', 413),
])
def test_invalid_upload_has_no_metadata_event_or_object(db, ready, clients, evidence_dir, content, name, media, status):
    case, _ = ready; tech = clients['TECHNICIAN']; before = tech.get(path(case)).json()
    result = upload(tech, case, content, name, media)
    assert result.status_code == status, result.text
    after = tech.get(path(case)).json()
    assert after == before and objects(evidence_dir) == []


@pytest.mark.parametrize('status', ['SCHEDULED', 'TRAVELING', 'SUBMITTED', 'VERIFIED', 'CANCELLED'])
def test_closed_or_non_service_states_cannot_receive_files(db, ready, clients, evidence_dir, status):
    case, _ = ready; case['visit'].status = status; db.commit()
    assert upload(clients['TECHNICIAN'], case).status_code == 409
    assert objects(evidence_dir) == []


def test_scope_revocation_self_and_cross_visit_access(db, ready, clients):
    case, team = ready; tech = clients['TECHNICIAN']; uploaded = upload(tech, case).json(); item = uploaded['attachments'][0]
    endpoint = path(case) + f"/attachments/{item['id']}/download"
    assert clients['CUSTOMER'].get(endpoint).status_code == 403
    assert clients['ADMINISTRATOR'].get(endpoint).status_code == 404
    assert clients['SERVICE_MANAGER'].post(path(case) + '/attachments', content=photo()).status_code == 403
    assert TestClient(app).get(endpoint).status_code == 401
    other = m.User(name='Other technician', role='TECHNICIAN', email=uuid.uuid4().hex+'@example.test', password_hash=hasher.hash(PASSWORD), active=True)
    db.add(other); db.flush(); db.add(m.TechnicianProfile(user_id=other.id)); db.commit()
    with TestClient(app) as outsider:
        assert outsider.post('/api/auth/login', json={'email': other.email, 'password': PASSWORD}).status_code == 200
        outsider.headers['X-CSRF-Token'] = outsider.cookies['wb_csrf']
        assert outsider.get(endpoint).status_code == 404
        assert outsider.post(path(case) + '/attachments', content=photo()).status_code == 404
    assignment = db.get(m.ManagerTeam, (case['actors']['SERVICE_MANAGER'].id, team.id)); assignment.can_view_evidence = False; db.commit()
    denied = clients['SERVICE_MANAGER'].get(path(case)).json()
    assert denied['attachments'] == [] and not denied['can_view_attachments']
    assert denied['events'][-1]['details'] == {'restricted': True}
    assert clients['SERVICE_MANAGER'].get(endpoint).status_code == 404
    assert tech.get(path(case) + f"/attachments/{item['id']+99999}/download").status_code == 404
    assert tech.get(f"/api/visits/{case['visit'].id+99999}/attachments/{item['id']}/download").status_code == 404
    db.add(m.ReportAccessGrant(user_id=case['actors']['ADMINISTRATOR'].id, technician_id=case['tech'].id, can_read=True, can_view_evidence=True, granted_by=case['actors']['ADMINISTRATOR'].id)); db.commit()
    assert clients['ADMINISTRATOR'].get(endpoint).status_code == 200


def test_stale_upload_duplicate_and_limits_preserve_history(db, ready, clients, evidence_dir, monkeypatch):
    case, _ = ready; tech = clients['TECHNICIAN']; version = tech.get(path(case)).json()['version']
    first = upload(tech, case, version=version).json()
    assert upload(tech, case, photo(color='blue'), version=version).status_code == 409
    assert upload(tech, case).json() == first  # Current-version duplicate is a no-op.
    monkeypatch.setattr(storage, 'MAX_FILES', 1)
    assert upload(tech, case, photo(color='blue')).status_code == 409
    assert tech.get(path(case)).json() == first and len(objects(evidence_dir)) == 1
    with pytest.raises(DBAPIError):
        db.execute(text('UPDATE visit_attachments SET filename=\'changed.png\' WHERE visit_id=:id'), {'id': case['visit'].id}); db.commit()
    db.rollback()
    with pytest.raises(DBAPIError):
        db.execute(text('DELETE FROM visit_attachments WHERE visit_id=:id'), {'id': case['visit'].id}); db.commit()
    db.rollback()


def test_upload_csrf_and_revoked_session_are_enforced(db, ready, clients, evidence_dir):
    case, _ = ready; tech = clients['TECHNICIAN']; csrf = tech.headers.pop('X-CSRF-Token')
    assert upload(tech, case).status_code == 403
    tech.headers['X-CSRF-Token'] = csrf
    case['actors']['TECHNICIAN'].active = False; db.commit()
    assert tech.post(path(case) + '/attachments', content=photo()).status_code == 401
    assert objects(evidence_dir) == []


@pytest.mark.parametrize('fault', ['write', 'audit', 'commit'])
def test_failed_upload_rolls_back_and_removes_only_new_object(db, ready, clients, evidence_dir, monkeypatch, fault):
    case, _ = ready; tech = clients['TECHNICIAN']; first = upload(tech, case).json()
    def fail(*args, **kwargs): raise OSError('Synthetic failure')
    if fault == 'write': monkeypatch.setattr(storage, 'put', fail)
    elif fault == 'audit': monkeypatch.setattr('app.visits.record_event', fail)
    else: monkeypatch.setattr('sqlalchemy.orm.Session.commit', fail)
    assert upload(tech, case, photo(color='blue')).status_code == 503
    assert tech.get(path(case)).json() == first and len(objects(evidence_dir)) == (2 if fault == 'commit' else 1)


def test_lost_commit_acknowledgement_never_deletes_committed_evidence(db, ready, clients, evidence_dir, monkeypatch):
    case, _ = ready; tech = clients['TECHNICIAN']
    from sqlalchemy.orm import Session
    original = Session.commit
    def lost(session): original(session); raise OSError('Lost acknowledgement')
    monkeypatch.setattr(Session, 'commit', lost)
    assert upload(tech, case).status_code == 503
    detail = tech.get(path(case)).json(); assert len(detail['attachments']) == 1 and len(objects(evidence_dir)) == 1
    monkeypatch.setattr(Session, 'commit', original)
    assert tech.get(path(case)+f"/attachments/{detail['attachments'][0]['id']}/download").status_code == 200


@pytest.mark.parametrize('fault', ['missing', 'changed', 'symlink'])
def test_missing_corrupt_or_symlink_objects_fail_closed(db, ready, clients, evidence_dir, tmp_path, fault):
    case, _ = ready; tech = clients['TECHNICIAN']; item = upload(tech, case).json()['attachments'][0]
    blob = objects(evidence_dir)[0]
    if fault == 'changed': blob.write_bytes(b'changed')
    else:
        blob.unlink()
        if fault == 'symlink':
            other = tmp_path / 'secret'; other.write_bytes(photo()); blob.symlink_to(other)
    response = tech.get(path(case)+f"/attachments/{item['id']}/download")
    assert response.status_code == 503 and str(evidence_dir) not in response.text and 'changed' not in response.text


def test_successful_review_freezes_manifest_and_return_only_appends(db, ready, clients):
    case, team = ready; tech, manager = clients['TECHNICIAN'], clients['SERVICE_MANAGER']
    first = upload(tech, case).json()
    def change(client, action, body):
        version = client.get(path(case)).json()['version']
        return client.post(path(case)+'/'+action, json=body, headers={'If-Match': f'"{version}"'})
    submission = dict(status='SUBMITTED', notes='Existing text evidence and photos reviewed.', outcome='RESOLVED', checklist_results={key: True for key in first['work_order']['checklist']}, evidence='Diagnostic text is still preserved.')
    assert change(tech, 'transition', submission).status_code == 200
    assert upload(tech, case).status_code == 409
    assignment = db.get(m.ManagerTeam, (case['actors']['SERVICE_MANAGER'].id, team.id)); assignment.can_view_evidence = False; db.commit()
    assert change(manager, 'verify', dict(decision='VERIFY', note='Unauthorised evidence review attempt.')).status_code == 403
    assignment.can_view_evidence = True; db.commit()
    assert change(manager, 'verify', dict(decision='RETURN', note='Additional photo evidence is requested.')).status_code == 200
    added = upload(tech, case, photo(color='blue')).json(); assert len(added['attachments']) == 2
    assert added['attachments'][0] == first['attachments'][0]
    assert change(tech, 'transition', submission).status_code == 200
    verified = change(manager, 'verify', dict(decision='VERIFY', note='Text and both attachments were verified.'))
    assert verified.status_code == 200, verified.text
    frozen = deepcopy(verified.json()['events'][-1]['details']['verified_evidence'])
    assert frozen['attachments'] == added['attachments'] and frozen['diagnostic_evidence'] == submission['evidence']
    assert upload(tech, case, photo(color='green')).status_code == 409
    assert tech.get(path(case)).json()['events'][-1]['details']['verified_evidence'] == frozen
    assignment.can_view_evidence = False; db.commit()
    restricted = manager.get(path(case)).json()
    assert 'attachments' not in restricted['events'][-1]['details']['verified_evidence']
    assert tech.get(path(case)).json()['events'][-1]['details']['verified_evidence'] == frozen


def test_simultaneous_uploads_use_visit_version(db, ready, clients, evidence_dir):
    case, _ = ready; tech = clients['TECHNICIAN']; version = tech.get(path(case)).json()['version']; barrier = Barrier(2)
    cookies = dict(tech.cookies); headers = {'X-CSRF-Token': tech.headers['X-CSRF-Token']}
    def send(color):
        with TestClient(app, cookies=cookies, headers=headers) as client:
            barrier.wait()
            return upload(client, case, photo(color=color), version=version).status_code
    with ThreadPoolExecutor(2) as pool: statuses = list(pool.map(send, ['red', 'blue']))
    assert sorted(statuses) == [201, 409] and len(objects(evidence_dir)) == 1


def test_body_limit_is_enforced_without_trusting_content_length(ready, clients, evidence_dir):
    case, _ = ready; tech = clients['TECHNICIAN']; version = tech.get(path(case)).json()['version']
    result = tech.post(path(case)+'/attachments?filename=x.png', content=iter([b'x'*1024*1024 for _ in range(9)]),
        headers={'Content-Type': 'image/png', 'Content-Length': '0', 'If-Match': f'"{version}"'})
    assert result.status_code == 413 and objects(evidence_dir) == []


def test_session_is_rechecked_after_content_validation(db, ready, clients, evidence_dir, monkeypatch):
    case, _ = ready; original = attachments.validate
    def revoke(*args):
        result = original(*args)
        case['actors']['TECHNICIAN'].active = False; db.commit()
        return result
    monkeypatch.setattr(attachments, 'validate', revoke)
    assert upload(clients['TECHNICIAN'], case).status_code == 401
    assert objects(evidence_dir) == []


def test_partial_object_is_removed_on_flush_failure(ready, clients, evidence_dir, monkeypatch):
    case, _ = ready; original = storage.os.fsync; calls = []
    def fail_once(fd):
        calls.append(fd)
        if len(calls) == 1: raise OSError('Synthetic disk failure')
        return original(fd)
    monkeypatch.setattr(storage.os, 'fsync', fail_once)
    assert upload(clients['TECHNICIAN'], case).status_code == 503
    assert objects(evidence_dir) == [] and clients['TECHNICIAN'].get(path(case)).json()['attachments'] == []


def test_uncertain_commit_retains_unreferenced_object_for_safe_reconciliation(ready, clients, evidence_dir, monkeypatch):
    case, _ = ready
    def fail(*args, **kwargs): raise OSError('Database unavailable')
    monkeypatch.setattr('sqlalchemy.orm.Session.commit', fail)
    assert upload(clients['TECHNICIAN'], case).status_code == 503
    assert clients['TECHNICIAN'].get(path(case)).json()['attachments'] == []
    assert len(objects(evidence_dir)) == 1  # Never guess that an uncertain commit failed.


def test_submission_and_upload_share_version_and_transaction_lock(ready, clients, evidence_dir):
    case, _ = ready; tech = clients['TECHNICIAN']; visit = tech.get(path(case)).json(); barrier = Barrier(2)
    def send(operation):
        with TestClient(app, cookies=dict(tech.cookies), headers={'X-CSRF-Token': tech.headers['X-CSRF-Token']}) as client:
            barrier.wait()
            if operation == 'upload': return upload(client, case, version=visit['version']).status_code
            return client.post(path(case)+'/transition', headers={'If-Match': f'"{visit["version"]}"'}, json={
                'status': 'SUBMITTED', 'outcome': 'RESOLVED', 'notes': 'Concurrent submission with immutable attachment set.',
                'checklist_results': {key: True for key in visit['work_order']['checklist']}}).status_code
    with ThreadPoolExecutor(2) as pool: statuses = list(pool.map(send, ['upload', 'submit']))
    assert sorted(statuses) in ([200, 409], [201, 409])
    final = tech.get(path(case)).json()
    assert len(final['attachments']) == len(objects(evidence_dir))
    if final['status'] == 'SUBMITTED':
        assert final['events'][-1]['details']['attachments'] == final['attachments'] == []


@pytest.mark.parametrize('mode', ['unconfigured', 'public', 'not-private', 'symlink'])
def test_invalid_storage_configuration_never_writes_a_blob(ready, clients, evidence_dir, tmp_path, monkeypatch, mode):
    case, _ = ready
    if mode == 'unconfigured': monkeypatch.delenv('EVIDENCE_STORAGE_DIR')
    elif mode == 'public':
        from pathlib import Path
        monkeypatch.setenv('EVIDENCE_STORAGE_DIR', str(Path(__file__).resolve().parents[3]/'frontend'/'public'/'forbidden-evidence'))
    elif mode == 'not-private': evidence_dir.mkdir(mode=0o755)
    else:
        target = tmp_path/'other'; target.mkdir(mode=0o700); evidence_dir.symlink_to(target)
    assert upload(clients['TECHNICIAN'], case).status_code == 503
    assert objects(evidence_dir) == []


def test_pixel_bombs_and_validation_timeout_are_bounded(ready, clients, evidence_dir, monkeypatch):
    case, _ = ready; stream = io.BytesIO(); Image.new('1', (4001, 4001)).save(stream, format='PNG')
    assert upload(clients['TECHNICIAN'], case, stream.getvalue()).status_code == 415
    def timeout(*args, **kwargs): raise attachments.subprocess.TimeoutExpired('validator', 5)
    monkeypatch.setattr(attachments.subprocess, 'run', timeout)
    assert upload(clients['TECHNICIAN'], case).status_code == 422
    assert objects(evidence_dir) == []


def test_legacy_null_snapshot_survives_scoped_view_without_history_rewrite(db, ready, clients):
    case, team = ready
    legacy = m.ServiceEvent(visit_id=case['visit'].id, actor_id=case['actors']['SERVICE_MANAGER'].id,
        action='VISIT_VERIFIED', details={'verified_evidence': None, 'legacy': True})
    db.add(legacy)
    db.get(m.ManagerTeam, (case['actors']['SERVICE_MANAGER'].id, team.id)).can_view_evidence = False
    db.commit()
    for role in ('SERVICE_MANAGER', 'TECHNICIAN'):
        result = clients[role].get(path(case))
        assert result.status_code == 200 and result.json()['events'][-1]['details'] == {'verified_evidence': None, 'legacy': True}
    db.refresh(legacy); assert legacy.details == {'verified_evidence': None, 'legacy': True}


def test_outdated_or_missing_validator_fails_closed(ready, clients, evidence_dir, monkeypatch):
    from types import SimpleNamespace
    case, _ = ready
    monkeypatch.setattr(attachments.subprocess, 'run', lambda *args, **kwargs: SimpleNamespace(returncode=3, stdout=b''))
    assert upload(clients['TECHNICIAN'], case).status_code == 503
    assert objects(evidence_dir) == []
