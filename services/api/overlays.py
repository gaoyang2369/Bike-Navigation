"""Local derived layers. Only these two public filenames are served."""
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import HTTPException
from fastapi.responses import FileResponse

DATA = Path(__file__).resolve().parents[2] / 'data/processed'
LAYERS = {
    'cycling-network': ('shenzhen-cycling-overlay.geojson', '尚未构建本地骑行网。'),
    'personal-heatmap': ('personal-heatmap.geojson', '尚无可显示的本地骑行热力数据。'),
}


def overlay(name: str):
    if name not in LAYERS:
        raise HTTPException(404)
    filename, message = LAYERS[name]
    path = DATA / filename
    if path.is_file():
        return FileResponse(path, media_type='application/geo+json', headers={'Cache-Control': 'no-store'})
    return dict(type='FeatureCollection', features=[], message=message)


def write_collection(path, features, **metadata):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        tmp = Path(temp.name)
    try:
        with tmp.open('w', encoding='utf-8') as output:
            json.dump(dict(type='FeatureCollection', features=features, **metadata),
                      output, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
