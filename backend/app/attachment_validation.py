"""Bounded, separate-process decoding of untrusted photo/PDF bytes. No DB imports."""
import io
import json
import re
import sys
import warnings

MAX_BYTES = 8 * 1024 * 1024


class ValidatorUnavailable(Exception):
    pass


def inspect_content(content):
    if content.startswith((b'\x89PNG\r\n\x1a\n', b'\xff\xd8')):
        from PIL import Image, __version__
        if int(__version__.split('.')[0]) < 13:
            raise ValidatorUnavailable('Use the pinned patched image decoder')
        Image.MAX_IMAGE_PIXELS = 16_000_000
        with warnings.catch_warnings():
            warnings.simplefilter('error')
            with Image.open(io.BytesIO(content), formats=['PNG', 'JPEG']) as image:
                kind = image.format
                if kind not in ('PNG', 'JPEG') or image.width * image.height > 16_000_000 or getattr(image, 'n_frames', 1) != 1:
                    raise ValueError('Unsupported image')
                image.verify()
            with Image.open(io.BytesIO(content), formats=['PNG', 'JPEG']) as image:
                image.load()
        if kind == 'PNG' and not content.endswith(b'\x00\x00\x00\x00IEND\xaeB`\x82'):
            raise ValueError('Trailing data')
        if kind == 'JPEG' and not content.endswith(b'\xff\xd9'):
            raise ValueError('Trailing data')
        return ('image/png', 'png') if kind == 'PNG' else ('image/jpeg', 'jpg')
    if not re.match(br'%PDF-(?:1\.[0-7]|2\.0)[\r\n]', content) or not content.rstrip().endswith(b'%%EOF'):
        raise ValueError('Unsupported content')
    from pypdf import PdfReader
    from pypdf import __version__
    if tuple(int(part) for part in __version__.split('.')[:3]) < (6, 21, 4):
        raise ValidatorUnavailable('Use the pinned patched document parser')
    from pypdf.generic import DictionaryObject, IndirectObject
    reader = PdfReader(io.BytesIO(content), strict=True)
    if reader.is_encrypted or not 1 <= len(reader.pages) <= 100:
        raise ValueError('Encrypted or too many pages')
    objects = [(generation, number) for generation, entries in reader.xref.items() for number in entries if number]
    objects += [(0, number) for number in reader.xref_objStm]
    if len(objects) > 10_000:
        raise ValueError('Too many objects')
    # Static documents only: reject actions, scripts, forms and embedded files.
    forbidden = {'/A', '/AA', '/OpenAction', '/JS', '/JavaScript', '/Launch', '/EmbeddedFiles', '/RichMedia', '/AcroForm', '/XFA'}
    stack = [reader.trailer] + [reader.get_object(IndirectObject(number, generation, reader)) for generation, number in objects]
    seen = set()
    while stack:
        obj = stack.pop()
        if id(obj) in seen:
            continue
        seen.add(id(obj))
        if len(seen) > 50_000:
            raise ValueError('Complex document')
        if isinstance(obj, DictionaryObject):
            if forbidden.intersection(obj):
                raise ValueError('Active content')
            stack.extend(obj.values())
        elif isinstance(obj, list):
            stack.extend(obj)
    return 'application/pdf', 'pdf'


if __name__ == '__main__':
    # Linux deployment also caps address space. Wall-clock timeout is enforced
    # by the parent on every platform; no decompressed file reaches storage.
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (3, 3))
    if sys.platform.startswith('linux'):
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024, 512 * 1024 * 1024))
    try:
        content = sys.stdin.buffer.read(MAX_BYTES + 1)
        if not 0 < len(content) <= MAX_BYTES:
            raise ValueError('Size')
        print(json.dumps(inspect_content(content)))
    except (ValidatorUnavailable, ImportError):
        sys.exit(3)
    except Exception:
        sys.exit(2)
