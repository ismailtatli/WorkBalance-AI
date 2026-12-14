from fastapi import FastAPI, Depends, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exception_handlers import http_exception_handler
from starlette.exceptions import HTTPException as StarletteHTTPException
from . import turkish
import json
import logging
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from sqlalchemy.orm import Session as DBSession
from .db import get_db
from .security import ALLOWED_ORIGINS
from .routers import auth, catalog, operations, scheduling, reporting, users, attachments

app = FastAPI(title='WorkBalance AI', version='3.0.0', description='Saha servis atamaları, güvenli rezervasyonlar ve doğrulanmış servis ziyaretleri.')

@app.exception_handler(Exception)
async def unexpected_error(request, exc):
    logging.getLogger(__name__).error('Beklenmeyen API hatası', exc_info=exc)
    return JSONResponse(status_code=500, content={'detail': 'Beklenmeyen bir hata oluştu. Daha sonra yeniden deneyin.'})

@app.exception_handler(RequestValidationError)
async def identity_validation(request, exc):
    if request.url.path.startswith(('/api/admin/users', '/api/requests', '/api/scheduling/calendar', '/api/technicians')) or request.url.path.endswith(('/replanning-options', '/replace')):
        labels = {'name': 'Ad soyad', 'email': 'E-posta', 'password': 'Parola', 'role': 'Rol',
            'active': 'Hesap durumu', 'customer_id': 'Müşteri kurumu', 'summary': 'Özet',
            'description': 'Açıklama', 'service_type': 'Servis türü', 'contact_name': 'İletişim kişisi',
            'contact_email': 'İletişim e-postası', 'contact_phone': 'İletişim telefonu',
            'preferred_start': 'Tercih edilen başlangıç', 'preferred_end': 'Tercih edilen bitiş',
            'customer_urgency': 'Müşteri aciliyeti', 'note': 'İnceleme gerekçesi', 'decision': 'Karar',
            'manager_priority': 'Yönetici önceliği', 'machine_id': 'Makine', 'template_id': 'Form',
            'work_order_version': 'İş emri sürümü', 'candidate_id': 'Atama önerisi',
            'appointment_start': 'Planlama başlangıcı', 'appointment_end': 'Planlama bitişi',
            'work_hours': 'Çalışma saatleri', 'holiday_work_dates': 'Tatil çalışma onayı', 'holidays': 'Tatil tarihleri',
            'starts_at': 'Aralık başlangıcı', 'ends_at': 'Aralık bitişi', 'reason': 'Gerekçe'}
        messages = []
        for error in exc.errors():
            label = labels.get(error['loc'][-1], 'Bilgiler')
            message = turkish.validation_message(error)
            messages.append(label + ': ' + message)
        # Validation responses must never echo a password or an entire request body.
        return JSONResponse(status_code=422, content={'detail': ' '.join(messages)})
    response = await request_validation_exception_handler(request, exc)
    payload = json.loads(response.body)
    for original, error in zip(exc.errors(), payload['detail']):
        error['msg'] = turkish.FIELD_LABELS.get(original['loc'][-1], 'Bilgiler') + ': ' + turkish.validation_message(original)
        if request.url.path == '/api/auth/login': error.pop('input', None)
    return JSONResponse(status_code=response.status_code, content=payload)


@app.exception_handler(StarletteHTTPException)
async def translated_http_error(request, exc):
    detail = exc.detail
    if isinstance(detail, str): detail = turkish.text(detail)
    elif isinstance(detail, dict) and isinstance(detail.get('message'), str):
        detail = {**detail, 'message': turkish.text(detail['message'])}
    return await http_exception_handler(request, StarletteHTTPException(exc.status_code, detail, headers=exc.headers))

@app.exception_handler(StaleDataError)
async def stale_record(request, exc):
    return JSONResponse(status_code=409, content={'detail': {'reason': 'STALE_VERSION',
        'message': 'Kayıt değişmiş. Sayfayı yenileyip işlemi yeniden değerlendirin.'}})

@app.middleware('http')
async def security_headers(request: Request, call_next):
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin')
        if origin and origin not in ALLOWED_ORIGINS:
            return JSONResponse({'detail': "Bu kaynaktan gelen isteğe izin verilmiyor."}, status_code=403)
        if request.url.path == '/api/auth/login' and request.headers.get('content-type', '').split(';')[0] != 'application/json':
            return JSONResponse({'detail': "İstek JSON biçiminde olmalıdır."}, status_code=415)
    response = await call_next(request)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'same-origin'
    response.headers['Cache-Control'] = 'no-store'
    return response

@app.exception_handler(IntegrityError)
async def integrity_error(request, exc):
    return JSONResponse({'detail': "Bu değişiklik mevcut kayıt veya ilişkiyle çakışıyor."}, status_code=409)

@app.get('/api/health')
def health(db: DBSession = Depends(get_db)):
    db.execute(text('SELECT 1'))
    return {'status': 'ok', 'phase': 3}


app.include_router(auth.router)
app.include_router(catalog.router)
app.include_router(operations.router)

app.include_router(scheduling.router)

app.include_router(reporting.router)
app.include_router(users.router)
app.include_router(attachments.router)
