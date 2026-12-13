"""Explicit HTTP preconditions, checked after authorization and transaction locks."""
import re
from fastapi import HTTPException
from sqlalchemy import Column, Integer, FetchedValue, text
from sqlalchemy.orm import declared_attr

INTERNAL = object()


class Versioned:
    version = Column(Integer, nullable=False, server_default=text('1'), server_onupdate=FetchedValue())

    @declared_attr
    def __mapper_args__(cls):
        return {'version_id_col': cls.version, 'version_id_generator': False, 'eager_defaults': True}


def check_version(record, precondition):
    # Existing trusted system workflows have no client decision to validate.
    # HTTP routes always pass their header explicitly, including missing headers.
    if precondition is INTERNAL:
        return
    match = re.fullmatch(r'"([0-9]+)"', precondition or '')
    if not match or int(match[1]) != (record.version if record is not None else 0):
        raise HTTPException(409, {'reason': 'STALE_VERSION',
            'message': 'Kayıt değişmiş veya sürüm bilgisi eksik. Sayfayı yenileyip kararınızı yeniden değerlendirin.'})
