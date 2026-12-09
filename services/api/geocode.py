"""Offline-first search. Optional Photon is off unless explicitly configured."""
import os
from pathlib import Path
from contextlib import closing
import sqlite3
import httpx
from services.elevation.core import GEOD

ROOT = Path(__file__).resolve().parents[2]
DEFAULT = ROOT/'data/processed/shenzhen_pois.sqlite'
BBOX = (113.70,22.40,114.68,22.90)


def in_bounds(lon,lat):
    return BBOX[0] <= lon <= BBOX[2] and BBOX[1] <= lat <= BBOX[3]


def connect(path):
    return sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)


def status(path=DEFAULT):
    if not Path(path).exists():
        return dict(ready=False,count=0)
    try:
        with closing(connect(path)) as db:
            meta = dict(db.execute('select key,value from metadata'))
            return dict(ready=meta.get('index_version') == '4',index_version=meta.get('index_version'),count=int(meta['count']),source_sha256=meta['source_sha256'])
    except (sqlite3.Error,KeyError,ValueError):
        return dict(ready=False,count=0)


def search(query,limit=8,path=DEFAULT,photon=None):
    query = query.strip()
    if not query:
        return []
    result = []
    if Path(path).exists():
        # Escape LIKE wildcard characters: the user's text is always literal.
        terms = [t.replace('\\','\\\\').replace('%','\\%').replace('_','\\_') for t in query.split()]
        where = ' AND '.join("(name LIKE ? ESCAPE '\\' OR aliases LIKE ? ESCAPE '\\')" for _ in terms)
        params = [v for t in terms for v in (f'%{t}%',f'%{t}%')]
        try:
            with closing(connect(path)) as db:
                version = db.execute("SELECT value FROM metadata WHERE key='index_version'").fetchone()
                if version != ('4',):
                    return []
                rows = db.execute(f'''SELECT osm_id,name,kind,lon,lat,subtitle FROM pois WHERE {where}
                    ORDER BY (kind='bus_stop'),(subtitle LIKE '区属待核%'),(name=?) DESC,CASE kind WHEN 'park' THEN 0 WHEN 'peak' THEN 1
                    WHEN 'metro' THEN 1 WHEN 'parking' THEN 1 WHEN 'landmark' THEN 2 WHEN 'place' THEN 4 ELSE 5 END,
                    length(name),osm_id''',params+[query])
                for identity,name,kind,lon,lat,subtitle in rows:
                    if not in_bounds(lon,lat) or any(
                        p['name'] == name and p['kind'] == kind and GEOD.inv(lon,lat,p['lon'],p['lat'])[2] < 500
                        for p in result
                    ):
                        continue
                    result.append(dict(id=identity,name=name,kind=kind,lon=lon,lat=lat,subtitle=subtitle,
                                       crs='EPSG:4326',source='local_osm'))
                    if len(result)==limit:
                        break
        except sqlite3.Error:
            pass
    enabled = os.getenv('BIKE_PHOTON','0')=='1' if photon is None else photon
    if enabled and len(result)<min(3,limit):
        try:
            response = httpx.get('https://photon.komoot.io/api/',params=dict(q=query,limit=limit,
                lat=22.5431,lon=114.0579,lang='zh',bbox=','.join(map(str,BBOX))),timeout=2)
            response.raise_for_status()
            for item in response.json().get('features',[]):
                lon,lat = item['geometry']['coordinates'][:2]
                prop = item['properties']
                if not in_bounds(lon,lat) or any(r['name']==prop.get('name') for r in result):
                    continue
                result.append(dict(id=f"photon/{prop.get('osm_type')}/{prop.get('osm_id')}",name=prop.get('name',query),
                    kind=prop.get('osm_value','place'),lon=lon,lat=lat,crs='EPSG:4326',source='photon_osm'))
        except (httpx.HTTPError,ValueError,KeyError,TypeError):
            pass
    return result[:limit]
