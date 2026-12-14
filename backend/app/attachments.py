"""Append-only attachment metadata and durable private objects."""
import hashlib
import json
import logging
from pathlib import Path
import subprocess
import sys
import unicodedata
import uuid
from sqlalchemy import select, func
from fastapi import HTTPException
from . import models as m, evidence_storage as storage
from .concurrency import check_version
from .dispatch.policy import scheduling_lock
from .reporting.access import permissions

logger = logging.getLogger(__name__)


def metadata(item):
    return {key: getattr(item, key) for key in ('id', 'visit_id', 'filename', 'media_type', 'size_bytes', 'sha256', 'uploaded_by', 'created_at')}


def manifest(db, visit_id):
    from fastapi.encoders import jsonable_encoder
    return jsonable_encoder([metadata(item) for item in db.scalars(select(m.VisitAttachment).where(
        m.VisitAttachment.visit_id == visit_id).order_by(m.VisitAttachment.id))])


def can_read(db, user, booking):
    return permissions(db, user, booking.technician_id)['evidence']


def scoped_visit(db, user, visit_id, upload=False, lock=False):
    from .visits import get_visit
    try:
        visit, booking, order = get_visit(db, visit_id, user, lock)
    except HTTPException as exc:
        raise HTTPException(exc.status_code, 'Bu servis kaydına erişim yetkiniz bulunmuyor.') from None
    if upload:
        if user.role != 'TECHNICIAN':
            raise HTTPException(403, 'Kanıtı yalnızca atanmış teknisyen yükleyebilir.')
        if visit.status not in ('ON_SITE', 'RETURNED') or booking.status != 'CONFIRMED' or order.status != 'IN_SERVICE':
            raise HTTPException(409, 'Dosya yalnızca sahadaki veya düzeltmeye dönen açık servise eklenebilir.')
    elif not can_read(db, user, booking):
        raise HTTPException(404, 'Kanıt dosyası yetkili kapsamınızda bulunamadı.')
    return visit, booking, order


def validate(content, filename, declared_type):
    if not filename or len(filename) > 180 or '/' in filename or '\\' in filename or any(unicodedata.category(c).startswith('C') for c in filename):
        raise HTTPException(422, 'Dosya adı geçersiz; klasör yolu veya kontrol karakteri kullanmayın.')
    suffix = Path(filename).suffix.lower()
    if suffix not in ('.jpg', '.jpeg', '.png', '.pdf'):
        raise HTTPException(415, 'Yalnızca JPEG, PNG fotoğraf veya statik PDF belgesi yükleyin.')
    if not 0 < len(content) <= storage.MAX_BYTES:
        raise HTTPException(413, 'Dosya boş olmamalı ve 8 MiB sınırını aşmamalıdır.')
    try:
        result = subprocess.run([sys.executable, '-m', 'app.attachment_validation'], input=content,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5,
            cwd=Path(__file__).resolve().parents[1], check=False)
    except subprocess.TimeoutExpired:
        raise HTTPException(422, 'Dosya doğrulama sınırını aştı. Daha küçük ve sade bir dosya seçin.') from None
    except OSError:
        raise HTTPException(503, 'Dosya doğrulama servisi kullanılamıyor. Daha sonra yeniden deneyin.') from None
    if result.returncode == 3:
        raise HTTPException(503, 'Güvenli dosya doğrulama bağımlılıkları eksik veya eski. Servis yöneticisine başvurun.')
    if result.returncode != 0:
        raise HTTPException(415, 'Dosya içeriği geçersiz veya desteklenmiyor. JPEG/PNG ya da şifresiz, etkileşimsiz PDF seçin.')
    media_type, extension = json.loads(result.stdout)
    expected = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.pdf': 'application/pdf'}[suffix]
    if expected != media_type or declared_type.split(';')[0].lower() not in (media_type, 'application/octet-stream'):
        raise HTTPException(415, 'Dosya uzantısı, içerik türü ve gerçek içerik eşleşmiyor.')
    return media_type, extension


def save(db, user, visit_id, content, filename, declared_type, precondition):
    media_type, extension = validate(content, filename, declared_type)
    scheduling_lock(db)
    visit, _, _ = scoped_visit(db, user, visit_id, upload=True, lock=True)
    check_version(visit, precondition)
    digest = hashlib.sha256(content).hexdigest()
    existing = db.scalar(select(m.VisitAttachment).where(m.VisitAttachment.visit_id == visit_id, m.VisitAttachment.sha256 == digest))
    if existing:
        from .visits import view
        return view(db, visit, user)
    if db.scalar(select(func.count()).select_from(m.VisitAttachment).where(m.VisitAttachment.visit_id == visit_id)) >= storage.MAX_FILES:
        raise HTTPException(409, 'Bir ziyarete en fazla 10 kanıt dosyası eklenebilir.')
    key = uuid.uuid4().hex + '.' + extension
    written, committing = False, False
    try:
        storage.put(key, content)
        written = True
        item = m.VisitAttachment(visit_id=visit_id, uploaded_by=user.id, storage_key=key, filename=filename,
            media_type=media_type, size_bytes=len(content), sha256=digest)
        db.add(item)
        visit.version += 1
        from .visits import record_event, view
        db.flush()
        record_event(db, user, visit, 'EVIDENCE_ATTACHMENT_ADDED', manifest(db, visit_id)[-1])
        committing = True
        db.commit()
        return view(db, visit, user)
    except Exception:
        try:
            db.rollback()
        except Exception:
            logger.exception('Evidence transaction rollback could not be confirmed')
        # Even an absent row on a second connection cannot prove an in-flight
        # COMMIT failed. Retain all uncertain objects for offline reconciliation.
        if written:
            if committing:
                logger.warning('Commit acknowledgement uncertain; retained evidence object: %s', key)
            else:
                try:
                    storage.remove_uncommitted(key)
                except Exception:
                    logger.exception('Evidence object requires reconciliation: %s', key)
        logger.exception('Evidence upload could not be completed')
        raise HTTPException(503, 'Dosya kaydedilemedi. Ziyareti yenileyip kayıtlı dosyaları kontrol ederek yeniden deneyin.') from None
