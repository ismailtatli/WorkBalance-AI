"""Private immutable local objects. All filesystem names are generated keys."""
import hashlib
import os
from pathlib import Path
import re
import stat
from contextlib import contextmanager
from fastapi import HTTPException

MAX_BYTES = 8 * 1024 * 1024
MAX_FILES = 10


@contextmanager
def directory():
    configured = os.getenv('EVIDENCE_STORAGE_DIR', '')
    root = Path(configured)
    backend = Path(__file__).resolve().parents[1]
    if not configured or not root.is_absolute() or root.is_symlink():
        raise HTTPException(503, 'Özel kanıt depolaması yapılandırılmamış.')
    resolved = root.resolve()
    for public in (backend.parent / 'frontend', backend / 'static', backend / 'public'):
        if public == resolved or public in resolved.parents:
            raise HTTPException(503, 'Kanıt depolaması özel bir dizin olmalıdır.')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
            raise HTTPException(503, 'Kanıt dizini yalnızca servis hesabına açık olmalıdır (0700).')
        yield fd
    finally:
        os.close(fd)


def validate_key(key):
    if not re.fullmatch(r'[a-f0-9]{32}\.(jpg|png|pdf)', key):
        raise OSError('Invalid evidence key')


def put(key, content):
    validate_key(key)
    with directory() as folder:
        fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=folder)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.fsync(folder)
        except BaseException:
            os.unlink(key, dir_fd=folder)
            os.fsync(folder)
            raise


def remove_uncommitted(key):
    validate_key(key)
    with directory() as folder:
        os.unlink(key, dir_fd=folder)
        os.fsync(folder)


def read(item):
    validate_key(item.storage_key)
    with directory() as folder:
        fd = os.open(item.storage_key, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != item.size_bytes:
                raise OSError('Evidence size mismatch')
            content = stream.read(MAX_BYTES + 1)
    if len(content) != item.size_bytes or hashlib.sha256(content).hexdigest() != item.sha256:
        raise OSError('Evidence integrity mismatch')
    return content
