"""Turkish presentation only; never changes persisted evidence or wire keys."""
from copy import deepcopy
from datetime import timezone
from decimal import Decimal
import json
from pathlib import Path

CATALOG = json.loads(Path(__file__).with_name('tr.json').read_text(encoding='utf-8'))


def text(value):
    if not isinstance(value, str):
        return value
    translated = CATALOG['errors'].get(value) or CATALOG['text'].get(value)
    if translated:
        return translated
    for original, target in CATALOG['text'].items():
        if value.startswith(original + ':'):
            return target + value[len(original):]
    return value


def label(value):
    return CATALOG['labels'].get(value, text(value))


FIELD_LABELS = {
    'email': 'E-posta', 'password': 'Parola', 'name': 'Ad', 'role': 'Rol', 'active': 'Etkinlik',
    'customer_id': 'Müşteri', 'machine_id': 'Makine', 'model_id': 'Model', 'site_id': 'Tesis',
    'duration_minutes': 'Servis süresi', 'level': 'Seviye', 'min_level': 'Asgari seviye',
    'starts_at': 'Başlangıç', 'ends_at': 'Bitiş', 'period_start': 'Dönem başlangıcı', 'period_end': 'Dönem bitişi',
    'summary': 'Özet', 'description': 'Açıklama', 'note': 'Gerekçe', 'notes': 'Notlar',
    'rating': 'Değerlendirme', 'comment': 'Yorum', 'fields': 'Alanlar', 'key': 'Alan anahtarı',
    'address': 'Adres', 'serial_number': 'Seri numarası', 'asset_tag': 'Varlık etiketi',
}


def validation_message(error):
    kind, ctx = error['type'], error.get('ctx') or {}
    if kind == 'value_error':
        return text(error['msg'].removeprefix('Value error, '))
    if kind == 'missing': return 'Bu alan zorunludur.'
    if kind == 'string_too_short': return f"En az {ctx.get('min_length')} karakter girin."
    if kind == 'string_too_long': return f"En fazla {ctx.get('max_length')} karakter girin."
    if kind == 'greater_than_equal': return f"Değer en az {number(ctx.get('ge'))} olmalıdır."
    if kind == 'less_than_equal': return f"Değer en fazla {number(ctx.get('le'))} olmalıdır."
    if kind == 'greater_than': return f"Değer {number(ctx.get('gt'))} değerinden büyük olmalıdır."
    if kind == 'less_than': return f"Değer {number(ctx.get('lt'))} değerinden küçük olmalıdır."
    if kind in ('enum', 'literal_error'): return 'Geçerli seçeneklerden birini seçin.'
    if kind.startswith(('datetime_', 'date_')): return 'Geçerli bir tarih ve saat girin.'
    return 'Geçerli biçimde bir değer girin.'


def number(value):
    if value is None: return 'Hesaplanamadı'
    raw = f'{Decimal(str(value)):,.2f}'.rstrip('0').rstrip('.')
    return raw.replace(',', '_').replace('.', ',').replace('_', '.')


def export_date(value):
    return value.astimezone(timezone.utc).strftime('%d.%m.%Y %H:%M')


def report_presentation(report):
    result = deepcopy(report)
    # Text fields only. JSON numbers, enum/status codes, dates and field names
    # remain machine-readable; the original snapshot is not mutated.
    for metric in result.get('metrics', []):
        for key in ('title', 'formula'):
            if key in metric: metric[key] = text(metric[key])
        period = metric.get('reporting_period', {})
        if 'basis' in period: period['basis'] = text(period['basis'])
        context = metric.get('context', {})
        if 'interpretation' in context: context['interpretation'] = text(context['interpretation'])
    if 'interpretation' in result.get('context', {}):
        result['context']['interpretation'] = text(result['context']['interpretation'])
    for key, value in result.get('formula_definition', {}).items():
        if isinstance(value, str): result['formula_definition'][key] = text(value)
    if 'basis' in result.get('reporting_period', {}):
        result['reporting_period']['basis'] = text(result['reporting_period']['basis'])
    return result
