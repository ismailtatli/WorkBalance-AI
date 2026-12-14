from copy import deepcopy
from datetime import datetime, timezone
import csv
import io
import json
from types import SimpleNamespace
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from app.main import app, translated_http_error, unexpected_error
from starlette.exceptions import HTTPException as StarletteHTTPException
from app import turkish
from app.routers import reporting


@pytest.mark.parametrize('original,translated', [
    ('Sign in to continue.', 'Oturumunuz sona erdi. Yeniden giriş yapın.'),
    ('This action is not permitted for your role.', 'Bu işlem için rolünüzün yetkisi bulunmuyor.'),
    ('Report snapshot not found.', 'Rapor anlık görüntüsü bulunamadı.'),
    ('This booking is not active.', 'Bu rezervasyon etkin değil.'),
    ('Only managers can verify visits.', 'Ziyaretleri yalnızca yöneticiler doğrulayabilir.'),
    ('Field keys must be unique.', 'Alan anahtarları benzersiz olmalıdır.'),
    ('Override rejected by the independent booking validator.', 'Yönetici seçimi bağımsız rezervasyon doğrulamasından geçemedi.'),
])
def test_error_messages_are_translated_without_changing_codes(original, translated):
    local = FastAPI()
    local.add_exception_handler(StarletteHTTPException, translated_http_error)
    @local.get('/denied')
    def denied():
        raise HTTPException(409, {'reason': 'STALE_SNAPSHOT', 'reasons': ['MISSING_SKILL'], 'message': original}, headers={'Retry-After': '7'})
    with TestClient(local) as client:
        response = client.get('/denied')
    assert response.status_code == 409 and response.headers['retry-after'] == '7'
    assert response.json()['detail'] == {'reason': 'STALE_SNAPSHOT', 'reasons': ['MISSING_SKILL'], 'message': translated}


def test_actual_auth_and_framework_errors_are_turkish_without_database_access():
    with TestClient(app) as client:
        assert client.get('/api/auth/me').json()['detail'] == 'Oturumunuz sona erdi. Yeniden giriş yapın.'
        assert client.get('/api/not-a-route').json()['detail'] == 'İstenen kaynak bulunamadı.'
        response = client.post('/api/auth/login', json={'email': [], 'password': 123})
        assert response.status_code == 422 and isinstance(response.json()['detail'], list)
        for item in response.json()['detail']:
            assert item['loc'][0] == 'body' and 'Geçerli' in item['msg'] and 'input' not in item


def test_validation_types_keep_request_shape_and_localize_constraints():
    assert turkish.validation_message({'type': 'missing'}) == 'Bu alan zorunludur.'
    assert '1,5' in turkish.validation_message({'type': 'greater_than_equal', 'ctx': {'ge': 1.5}})
    assert '12' in turkish.validation_message({'type': 'string_too_short', 'ctx': {'min_length': 12}})
    assert turkish.validation_message({'type': 'value_error', 'msg': 'Value error, Field keys must be unique.'}) == 'Alan anahtarları benzersiz olmalıdır.'
    assert turkish.text('Fault code: Bu alan zorunludur.') == 'Arıza kodu: Bu alan zorunludur.'


def test_unexpected_error_is_safe_turkish_without_technical_details():
    local = FastAPI(); local.add_exception_handler(Exception, unexpected_error)
    @local.get('/broken')
    def broken(): raise RuntimeError('/private/example.sql internal error')
    with TestClient(local, raise_server_exceptions=False) as client:
        response = client.get('/broken')
    assert response.status_code == 500 and response.json() == {'detail': 'Beklenmeyen bir hata oluştu. Daha sonra yeniden deneyin.'}


def sample():
    return {'metrics': [{'key': 'resolution_rate', 'title': 'Supported resolution rate', 'value': 66.67,
        'status': 'PARTIAL_DATA', 'numerator': 4, 'denominator': 6, 'unit': 'percent',
        'formula': '100 × supported resolved visits / documented verified outcomes',
        'source_visit_ids': [1, 2], 'source_service_event_ids': [3], 'source_feedback_ids': [], 'excluded_records': []}],
        'context': {'interpretation': 'Unresolved work is not automatically technician fault.'}}


def test_historical_snapshot_is_copied_not_rewritten():
    original = sample(); before = deepcopy(original)
    display = turkish.report_presentation(original)
    assert original == before and display is not original
    assert display['metrics'][0]['title'] == 'Kanıtla desteklenen çözüm oranı'
    for key in ('key', 'value', 'status', 'unit', 'source_visit_ids'):
        assert display['metrics'][0][key] == original['metrics'][0][key]
    assert display['context']['interpretation'] != before['context']['interpretation']


@pytest.mark.parametrize('format', ['json', 'csv'])
def test_export_labels_and_formatting_preserve_raw_history(monkeypatch, format):
    report = sample(); before = deepcopy(report)
    item = SimpleNamespace(id=9, technician_id=4, revision=2, period_start=datetime(2026,12,14,tzinfo=timezone.utc),
        period_end=datetime(2026,12,15,tzinfo=timezone.utc), formula_version='service-evidence-v1', evidence_hash='a'*64, report=report)
    monkeypatch.setattr(reporting, 'snapshot_for', lambda *args: item)
    monkeypatch.setattr(reporting, 'snapshot_view', lambda value: dict(vars(value)))
    monkeypatch.setattr(reporting.access, 'audit_access', lambda *args: None)
    db = SimpleNamespace(commit=lambda: None)
    result = reporting.export(9, format, SimpleNamespace(id=1), db)
    assert report == before and 'no-store' == result.headers['cache-control']
    assert 'teknisyen-raporu-9' in result.headers['content-disposition']
    if format == 'json':
        value = json.loads(result.body)
        assert value['report']['metrics'][0]['value'] == 66.67
        assert value['report']['metrics'][0]['status'] == 'PARTIAL_DATA'
        assert value['report']['metrics'][0]['title'] == 'Kanıtla desteklenen çözüm oranı'
        assert value['evidence_hash'] == item.evidence_hash
    else:
        rows = list(csv.reader(io.StringIO(result.body.decode())))
        assert rows[0][7:10] == ['Gösterge', 'Değer', 'Durum']
        assert rows[1][3] == '14.12.2026 00:00' and rows[1][8] == '66,67'
        assert rows[1][9] == 'Kısmi veri' and rows[1][12] == 'Yüzde'
        assert json.loads(rows[1][14]) == [1, 2]


def test_turkish_numbers_and_missing_values():
    assert turkish.number(1234.5) == '1.234,5'
    assert turkish.number(None) == 'Hesaplanamadı'
    assert turkish.number(100) == '100'


def test_formula_definitions_and_evidence_hash_inputs_remain_original():
    from app.reporting.engine import calculate, FORMULAS, FORMULA_VERSION, canonical
    import hashlib
    definitions = deepcopy(FORMULAS)
    evidence = {'qualified_visits': [], 'customer_feedback': [], 'excluded_visits': []}
    original_hash = hashlib.sha256(canonical({'formula': FORMULAS, 'evidence': evidence}).encode()).hexdigest()
    raw = calculate(1, datetime(2026,12,1,tzinfo=timezone.utc), datetime(2027,1,1,tzinfo=timezone.utc), FORMULA_VERSION, evidence)
    display = turkish.report_presentation(raw)
    assert raw['metrics'][0]['title'] == 'Verified service visits'
    assert display['metrics'][0]['title'] == 'Doğrulanmış servis ziyaretleri'
    assert display['formula_definition']['arrival_policy'] != raw['formula_definition']['arrival_policy']
    assert definitions == FORMULAS
    assert original_hash == hashlib.sha256(canonical({'formula': FORMULAS, 'evidence': evidence}).encode()).hexdigest()
