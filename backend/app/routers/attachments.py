from urllib.parse import quote
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect
from .. import attachments, evidence_storage as storage, models as m
from ..db import get_db
from ..dispatch.policy import scheduling_lock
from ..security import roles
from ..services import audit

router = APIRouter(prefix='/api/visits')
field_access = roles('TECHNICIAN', 'SERVICE_MANAGER', 'ADMINISTRATOR')


@router.post('/{visit_id}/attachments', status_code=201)
async def upload(visit_id: int, request: Request, filename: str = '', if_match: str = Header(default=None),
                 user=Depends(field_access), db: Session = Depends(get_db)):
    # Authorization before reading, then again under the shared lock after
    # bounded streaming/decoding; role/session changes cannot slip through.
    await run_in_threadpool(attachments.scoped_visit, db, user, visit_id, True)
    if request.headers.get('content-encoding', 'identity') != 'identity':
        raise HTTPException(415, 'Sıkıştırılmış yükleme gövdesi desteklenmiyor.')
    try:
        length = int(request.headers.get('content-length', '0'))
    except ValueError:
        raise HTTPException(400, 'Dosya boyutu bilgisi geçersiz.') from None
    if length < 0 or length > storage.MAX_BYTES:
        raise HTTPException(413, 'Dosya en fazla 8 MiB olabilir.')
    content = bytearray()
    try:
        async for chunk in request.stream():
            if len(content) + len(chunk) > storage.MAX_BYTES:
                raise HTTPException(413, 'Dosya en fazla 8 MiB olabilir.')
            content.extend(chunk)
    except ClientDisconnect:
        raise HTTPException(400, 'Yükleme bağlantısı kesildi; dosya kaydedilmedi.') from None
    return await run_in_threadpool(attachments.save, db, user, visit_id, bytes(content), filename,
        request.headers.get('content-type', ''), if_match)


@router.get('/{visit_id}/attachments/{attachment_id}/download')
def download(visit_id: int, attachment_id: int, user=Depends(field_access), db: Session = Depends(get_db)):
    scheduling_lock(db)
    attachments.scoped_visit(db, user, visit_id)
    item = db.get(m.VisitAttachment, attachment_id)
    if not item or item.visit_id != visit_id:
        raise HTTPException(404, 'Kanıt dosyası bulunamadı.')
    try:
        content = storage.read(item)
    except (OSError, HTTPException):
        raise HTTPException(503, 'Kanıt dosyası şu anda güvenli biçimde okunamıyor. Servis yöneticisine başvurun.') from None
    audit(db, user, item, 'EVIDENCE_ATTACHMENT_DOWNLOADED', {'visit_id': visit_id, 'sha256': item.sha256})
    db.commit()
    extension = {'image/jpeg': 'jpg', 'image/png': 'png', 'application/pdf': 'pdf'}[item.media_type]
    return Response(content, media_type=item.media_type, headers={
        'Content-Disposition': f'attachment; filename="servis-kaniti-{item.id}.{extension}"; filename*=UTF-8\'\'{quote(item.filename, safe="")}',
        'Content-Security-Policy': "default-src 'none'; sandbox", 'X-Content-Type-Options': 'nosniff',
        'Cache-Control': 'no-store', 'Cross-Origin-Resource-Policy': 'same-origin'})
