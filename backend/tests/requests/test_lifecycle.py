from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import pytest
from sqlalchemy import func, select, text
from app import models as m, services
from app.db import SessionLocal
from app.schemas import RequestContent
from fastapi import HTTPException

PATH = '/api/requests'
REVIEW = dict(decision='ACCEPT', manager_priority='LOW', note='Talep bilgileri kontrol edildi.')


def checked(response, status=200):
    assert response.status_code == status, response.text
    return response.json()


def headers(record):
    return {'If-Match': f'"{record["version"]}"'}


def change(client, record, action, body=None):
    return client.post(f'{PATH}/{record["id"]}/{action}', json=body or {}, headers=headers(record))


def content(intake):
    return {key: value for key, value in intake.items() if key not in ('machine_id', 'template_id')}


def totals(db, request_id):
    return (db.scalar(select(func.count()).select_from(m.AuditEvent).where(m.AuditEvent.entity_type == 'service_requests', m.AuditEvent.entity_id == request_id)),
        db.scalar(select(func.count()).select_from(m.WorkOrder).where(m.WorkOrder.request_id == request_id)))


def test_migration_preserves_all_legacy_states_and_work_order(db, migrate):
    for before in migrate['requests']:
        after = db.scalar(text('SELECT to_jsonb(r) FROM service_requests r WHERE id=:id'), {'id': before['id']})
        assert all(after[key] == value for key, value in before.items())
        assert after['version'] == 1 and after['service_type'] is None and after['contact_name'] is None
    assert db.scalar(text("SELECT to_jsonb(w) FROM work_orders w WHERE reference='WO-MIGRATION-REQUEST'")) == migrate['order']
    assert db.scalar(text('SELECT version_num FROM alembic_version')) == 'c4a28f9d6e12'


def test_complete_draft_information_resubmission_acceptance(db, case, clients, intake):
    customer, manager = clients['CUSTOMER'], clients['SERVICE_MANAGER']
    draft = checked(customer.post(PATH + '/drafts', json={k: intake[k] for k in ('machine_id', 'template_id')}), 201)
    assert draft['status'] == 'DRAFT' and draft['version'] == 1 and draft['summary'] == ''
    assert manager.get(f'{PATH}/{draft["id"]}').status_code == 404
    assert draft['id'] not in [r['id'] for r in checked(manager.get(PATH))]
    assert draft['id'] in [r['id'] for r in checked(customer.get(PATH))]
    assert change(customer, draft, 'submit').status_code == 422
    saved = checked(customer.put(f'{PATH}/{draft["id"]}', json=content(intake), headers=headers(draft)))
    submitted = checked(change(customer, saved, 'submit'))
    assert submitted['status'] == 'SUBMITTED' and submitted['customer_urgency'] == 'HIGH'
    assert submitted['preferred_start'].startswith('2027-01-15T06:00')
    info = checked(change(manager, submitted, 'review', dict(decision='REQUEST_INFORMATION', note='Titreşim ölçümünü ve hata kodunu açıklayın.')))
    assert info['status'] == 'NEEDS_INFORMATION' and info['work_order'] is None
    revised = checked(customer.put(f'{PATH}/{info["id"]}', headers=headers(info), json={**content(intake), 'answers': {'fault': 'E204: 4 mm/s', 'stopped': False}}))
    resubmitted = checked(change(customer, revised, 'submit'))
    assert resubmitted['status'] == 'SUBMITTED'
    assert change(manager, submitted, 'review', REVIEW).status_code == 409
    accepted = checked(change(manager, resubmitted, 'review', REVIEW))
    assert accepted['status'] == 'ACCEPTED' and accepted['manager_priority'] == 'LOW'
    before = totals(db, draft['id'])
    repeat = checked(change(manager, accepted, 'review', {**REVIEW, 'manager_priority': 'HIGH'}))
    assert repeat == accepted and totals(db, draft['id']) == before
    assert before[1] == 1 and change(manager, accepted, 'review', {**REVIEW, 'decision': 'REJECT'}).status_code == 409
    audit = checked(customer.get(f'{PATH}/{draft["id"]}'))['audit']
    actions = [a['action'] for a in audit]
    assert actions == ['REQUEST_DRAFT_CREATED', 'REQUEST_UPDATED', 'REQUEST_SUBMITTED', 'REQUEST_NEEDS_INFORMATION', 'REQUEST_UPDATED', 'REQUEST_RESUBMITTED', 'REQUEST_ACCEPTED', 'WORK_ORDER_CREATED']
    assert next(a for a in audit if a['action'] == 'REQUEST_SUBMITTED')['details']['submission']['answers']['fault'] == 'E204'
    assert next(a for a in audit if a['action'] == 'REQUEST_RESUBMITTED')['details']['submission']['answers']['fault'] == 'E204: 4 mm/s'


@pytest.mark.parametrize('role', ['SERVICE_MANAGER', 'ADMINISTRATOR', 'TECHNICIAN'])
def test_staff_cannot_edit_or_submit_customer_drafts(clients, intake, role):
    draft = checked(clients['CUSTOMER'].post(PATH + '/drafts', json=intake), 201)
    actor = clients[role]
    assert actor.post(PATH + '/drafts', json=intake).status_code == 403
    assert actor.put(f'{PATH}/{draft["id"]}', json=content(intake), headers=headers(draft)).status_code == 403
    assert change(actor, draft, 'submit').status_code == 403
    assert change(actor, draft, 'review', REVIEW).status_code == (403 if role == 'TECHNICIAN' else 404)


def test_ownership_anonymous_csrf_and_customer_review(clients, intake, client):
    draft = checked(clients['CUSTOMER'].post(PATH + '/drafts', json=intake), 201)
    other = clients['OTHER_CUSTOMER']
    assert other.get(f'{PATH}/{draft["id"]}').status_code == 404
    assert other.put(f'{PATH}/{draft["id"]}', json=content(intake), headers=headers(draft)).status_code == 404
    assert change(other, draft, 'submit').status_code == 404
    assert other.post(PATH + '/drafts', json=intake).status_code == 404
    assert change(clients['CUSTOMER'], draft, 'review', REVIEW).status_code == 403
    assert client.post(PATH + '/drafts', json=intake).status_code == 401
    assert clients['CUSTOMER'].put(f'{PATH}/{draft["id"]}', json=content(intake), headers={**headers(draft), 'X-CSRF-Token': ''}).status_code == 403


@pytest.mark.parametrize('state', ['SUBMITTED', 'ACCEPTED', 'REJECTED'])
def test_terminal_and_noneditable_states(db, clients, intake, state):
    req = checked(clients['CUSTOMER'].post(PATH, json=intake), 201)
    if state != 'SUBMITTED':
        req = checked(change(clients['SERVICE_MANAGER'], req, 'review', {**REVIEW, 'decision': 'ACCEPT' if state == 'ACCEPTED' else 'REJECT'}))
    before = totals(db, req['id'])
    assert clients['CUSTOMER'].put(f'{PATH}/{req["id"]}', json=content(intake), headers=headers(req)).status_code == 409
    assert change(clients['CUSTOMER'], req, 'submit').status_code == (200 if state == 'SUBMITTED' else 409)
    assert totals(db, req['id']) == before


@pytest.mark.parametrize('precondition', [None, '1', '"0"', 'W/"1"'])
def test_missing_or_invalid_preconditions_never_write(db, clients, intake, precondition):
    req = checked(clients['CUSTOMER'].post(PATH, json=intake), 201)
    before = totals(db, req['id'])
    response = clients['SERVICE_MANAGER'].post(f'{PATH}/{req["id"]}/review', json=REVIEW, headers={} if precondition is None else {'If-Match': precondition})
    assert response.status_code == 409 and response.json()['detail']['reason'] == 'STALE_VERSION'
    assert totals(db, req['id']) == before


def test_stale_customer_edits_and_duplicate_submission(db, clients, intake):
    draft = checked(clients['CUSTOMER'].post(PATH + '/drafts', json=intake), 201)
    saved = checked(clients['CUSTOMER'].put(f'{PATH}/{draft["id"]}', json={**content(intake), 'summary': 'Düzeltilmiş özet'}, headers=headers(draft)))
    before = totals(db, draft['id'])
    assert clients['CUSTOMER'].put(f'{PATH}/{draft["id"]}', json=content(intake), headers=headers(draft)).status_code == 409
    assert change(clients['CUSTOMER'], draft, 'submit').status_code == 409
    assert totals(db, draft['id']) == before
    submitted = checked(change(clients['CUSTOMER'], saved, 'submit'))
    before = totals(db, draft['id'])
    assert change(clients['CUSTOMER'], saved, 'submit').status_code == 409
    assert checked(change(clients['CUSTOMER'], submitted, 'submit')) == submitted
    assert totals(db, draft['id']) == before and before[1] == 0


@pytest.mark.parametrize('values', [
    {'service_type': 'UNKNOWN'}, {'contact_email': 'broken'}, {'contact_phone': '123'},
    {'preferred_start': '2027-01-15T09:00:00'}, {'preferred_end': None},
    {'preferred_end': '2027-01-15T09:00:00+03:00'}, {'preferred_end': '2027-01-15T08:00:00+03:00'},
    {'service_type': None}, {'contact_name': ''}, {'contact_email': None},
    {'answers': {}}, {'answers': {'fault': 'E204', 'stopped': 'false'}},
])
def test_intake_validation_in_turkish(db, clients, intake, values):
    before = db.scalar(select(func.count()).select_from(m.ServiceRequest))
    result = clients['CUSTOMER'].post(PATH, json={**intake, **values})
    assert result.status_code == 422 and isinstance(result.json()['detail'], str), result.text
    assert db.scalar(select(func.count()).select_from(m.ServiceRequest)) == before


def test_pinned_forms_new_publications_retirement_and_immutable_links(db, case, clients, intake):
    draft = checked(clients['CUSTOMER'].post(PATH + '/drafts', json=intake), 201)
    db.add(m.ServiceTemplate(model_id=case['model'].id, name='New form', version=2, fields=[])); db.commit()
    assert clients['CUSTOMER'].post(PATH + '/drafts', json=intake).status_code == 409
    assert clients['CUSTOMER'].put(f'{PATH}/{draft["id"]}', json={**content(intake), 'machine_id': 999}, headers=headers(draft)).status_code == 422
    submitted = checked(change(clients['CUSTOMER'], draft, 'submit'))
    assert submitted['template_snapshot'] == draft['template_snapshot']
    info = checked(change(clients['SERVICE_MANAGER'], submitted, 'review', dict(decision='REQUEST_INFORMATION', note='Ek açıklama gerekli.')))
    case['template'].active = False; db.commit()
    assert change(clients['CUSTOMER'], info, 'submit').status_code == 409


@pytest.mark.parametrize('role', ['SERVICE_MANAGER', 'ADMINISTRATOR'])
def test_legacy_missing_intake_can_still_be_reviewed_and_staff_create(db, case, clients, intake, role):
    req = m.ServiceRequest(reference='LEGACY-' + case['machine'].serial_number, customer_id=case['machine'].customer_id,
        machine_id=case['machine'].id, model_id=case['model'].id, template_id=case['template'].id, template_snapshot={'name': 'Legacy', 'version': 1, 'fields': case['template'].fields},
        answers=intake['answers'], summary='Legacy summary', description='Legacy description', customer_urgency='HIGH', created_by=case['actors']['CUSTOMER'].id)
    db.add(req); db.commit()
    row = checked(clients[role].get(f'{PATH}/{req.id}'))
    assert row['service_type'] is None and row['version'] == 1
    assert checked(change(clients[role], row, 'review', REVIEW))['work_order']['request_id'] == req.id
    assert checked(clients[role].post(PATH, json=intake), 201)['created_by'] == case['actors'][role].id


@pytest.mark.parametrize('operation', ['submit', 'review', 'edit-submit'])
def test_concurrent_operations_have_one_winner(db, clients, intake, operation):
    req = checked(clients['CUSTOMER'].post(PATH if operation == 'review' else PATH + '/drafts', json=intake), 201)
    barrier = Barrier(2)
    def act(index):
        barrier.wait(timeout=10)
        if operation == 'review':
            return change(clients['SERVICE_MANAGER'] if index == 0 else clients['ADMINISTRATOR'], req, 'review', REVIEW if index == 0 else dict(decision='REQUEST_INFORMATION', note='Eşzamanlı ek bilgi isteği.'))
        if operation == 'edit-submit' and index == 0:
            return clients['CUSTOMER'].put(f'{PATH}/{req["id"]}', json={**content(intake), 'summary': 'Eşzamanlı düzeltme'}, headers=headers(req))
        return change(clients['CUSTOMER'], req, 'submit')
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(act, [0, 1]))
    assert sorted(r.status_code for r in responses) == [200, 409]
    assert totals(db, req['id'])[1] <= 1


def test_audit_failure_rolls_back_acceptance_and_work_order(db, clients, intake, monkeypatch):
    req = checked(clients['CUSTOMER'].post(PATH, json=intake), 201)
    original = services.audit
    def fail(db, actor, entity, action, details):
        if action == 'WORK_ORDER_CREATED':
            raise RuntimeError('Synthetic audit failure')
        original(db, actor, entity, action, details)
    monkeypatch.setattr(services, 'audit', fail)
    before = totals(db, req['id'])
    with pytest.raises(RuntimeError, match='Synthetic audit failure'):
        change(clients['SERVICE_MANAGER'], req, 'review', REVIEW)
    assert totals(db, req['id']) == before
    assert checked(clients['CUSTOMER'].get(f'{PATH}/{req["id"]}'))['version'] == 1


@pytest.mark.parametrize('operation', ['edit', 'submit'])
@pytest.mark.parametrize('precondition', [None, '"0"'])
def test_customer_preconditions_are_mandatory(db, clients, intake, operation, precondition):
    req = checked(clients['CUSTOMER'].post(PATH + '/drafts', json=intake), 201)
    before = totals(db, req['id'])
    options = {'headers': {} if precondition is None else {'If-Match': precondition}}
    response = clients['CUSTOMER'].put(f'{PATH}/{req["id"]}', json=content(intake), **options) if operation == 'edit' else clients['CUSTOMER'].post(f'{PATH}/{req["id"]}/submit', **options)
    assert response.status_code == 409 and totals(db, req['id']) == before


def test_phone_only_contact_and_optional_preference(clients, intake):
    result = checked(clients['CUSTOMER'].post(PATH, json={**intake, 'contact_email': None, 'contact_phone': '+90 555 111 22 33', 'preferred_start': None, 'preferred_end': None}), 201)
    assert result['contact_phone'] == '+90 555 111 22 33' and result['preferred_start'] is None


def test_inactive_machine_cannot_be_submitted(db, case, clients, intake):
    req = checked(clients['CUSTOMER'].post(PATH + '/drafts', json=intake), 201)
    case['machine'].active = False; db.commit()
    before = totals(db, req['id'])
    assert change(clients['CUSTOMER'], req, 'submit').status_code == 409
    assert totals(db, req['id']) == before


def test_trigger_and_lock_reload_reject_cached_request(db, case, clients, intake):
    req = checked(clients['CUSTOMER'].post(PATH + '/drafts', json=intake), 201)
    cached = db.get(m.ServiceRequest, req['id'])
    assert cached.version == 1
    with SessionLocal.begin() as other:
        other.execute(text('UPDATE service_requests SET summary=:summary WHERE id=:id'), {'id': req['id'], 'summary': 'Dış işlem düzeltmesi'})
    with pytest.raises(HTTPException) as rejected:
        services.edit_request(db, case['actors']['CUSTOMER'], req['id'], RequestContent(**content(intake)), '"1"')
    assert rejected.value.status_code == 409
    assert cached.version == 2 and cached.summary == 'Dış işlem düzeltmesi'
