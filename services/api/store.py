"""Immutable, exclusive-create snapshots; readers verify content-addressed identity."""
import hashlib
import json
import re
from pathlib import Path

DEFAULT = Path(__file__).resolve().parents[2] / 'data/processed/m0'


def encoded(r):
    return json.dumps(r, sort_keys=True, allow_nan=False).encode()


def verify(r):
    body = dict(r)
    identity = body.pop('route_version_id')
    if not re.fullmatch(r'(?:m0|v1)-[0-9a-f]{24}',identity) or identity.split('-')[1] != hashlib.sha256(encoded(body)).hexdigest()[:24]:
        raise ValueError('Snapshot identity mismatch')


def save(r, directory=DEFAULT):
    verify(r)
    directory = Path(directory)
    directory.mkdir(parents=True,exist_ok=True)
    p = directory / (r['route_version_id']+'.json')
    content = encoded(r)
    try:
        with p.open('xb') as f:
            f.write(content)
    except FileExistsError:
        if p.read_bytes() != content:
            raise ValueError('Immutable snapshot collision')
    return p


def read(identity, directory=DEFAULT):
    if not re.fullmatch(r'(?:m0|v1)-[0-9a-f]{24}',identity):
        raise FileNotFoundError(identity)
    r = json.loads((Path(directory)/(identity+'.json')).read_text(encoding='utf-8'))
    verify(r)
    return r
