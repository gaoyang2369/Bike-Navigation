"""Build local WGS84 named-place index from the preserved OSM extract."""
import json
from pathlib import Path
import sqlite3
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import osmium
from scripts.setup_shenzhen_routing import digest, in_bounds


def kind(tags):
    if tags.get('leisure') in {'park','nature_reserve','garden'}:
        return 'park'
    if tags.get('natural') == 'peak':
        return 'peak'
    if tags.get('railway') in {'station','halt','subway_entrance'}:
        return 'station'
    if tags.get('tourism') or tags.get('historic') or tags.get('amenity') in {'townhall','university','arts_centre','theatre','library'}:
        return 'landmark'
    if tags.get('place') or tags.get('boundary') == 'administrative':
        return 'place'
    if tags.get('highway'):
        return 'road'
    return None


def representative(points):
    """Nearest real vertex to bbox centre; never invent an entrance/coordinate."""
    lon = (min(p[0] for p in points)+max(p[0] for p in points))/2
    lat = (min(p[1] for p in points)+max(p[1] for p in points))/2
    return min(points,key=lambda p: ((p[0]-lon)*.924)**2+(p[1]-lat)**2)


def subtitle(tags,lon,lat):
    parts = [tags[k] for k in ('addr:district','addr:street','name:en') if tags.get(k)]
    return ' · '.join(parts)[:100] if parts else f'位置 {lon:.3f}°E, {lat:.3f}°N'


def build(source, destination):
    started = time.perf_counter()
    signature = digest(source)
    if destination.exists():
        with sqlite3.connect(destination) as db:
            metadata = dict(db.execute('select key,value from metadata'))
        if metadata.get('source_sha256') == signature and metadata.get('index_version') == '3':
            return dict(status='cached',**metadata)
    part = destination.with_suffix('.part.sqlite')
    part.unlink(missing_ok=True)
    db = sqlite3.connect(part)
    db.executescript('''
        CREATE TABLE pois (osm_id TEXT PRIMARY KEY,name TEXT NOT NULL,aliases TEXT NOT NULL,
                           kind TEXT NOT NULL,lon REAL NOT NULL,lat REAL NOT NULL,subtitle TEXT NOT NULL);
        CREATE INDEX names ON pois(name);
        CREATE TABLE metadata (key TEXT PRIMARY KEY,value TEXT);
    ''')
    way_locations = {}
    named_node_locations = {}
    member_ways,member_nodes = set(),set()
    for obj in osmium.FileProcessor(source):
        if obj.is_relation() and kind(dict(obj.tags)) and (obj.tags.get('name') or obj.tags.get('name:zh')):
            member_ways.update(m.ref for m in obj.members if m.type=='w')
            member_nodes.update(m.ref for m in obj.members if m.type=='n')
    for obj in osmium.FileProcessor(source).with_locations():
        tags = dict(obj.tags)
        name = tags.get('name:zh') or tags.get('name')
        category = kind(tags)
        if obj.is_node():
            if not obj.location.valid():
                continue
            lon, lat = obj.location.lon, obj.location.lat
            identity = f'node/{obj.id}'
            if obj.id in member_nodes:
                named_node_locations[obj.id] = (lon,lat)
        elif obj.is_way():
            points = [(n.lon,n.lat) for n in obj.nodes if n.location.valid() and in_bounds(n.lon,n.lat)]
            if not points:
                continue
            # A real OSM vertex (not a fabricated access point/entrance).
            lon, lat = representative(points) if category in {'park','place','landmark'} else points[len(points)//2]
            identity = f'way/{obj.id}'
            if obj.id in member_ways:
                way_locations[obj.id] = points
        elif obj.is_relation() and name and category:
            points = [p for m in obj.members if m.type=='w' and m.ref in way_locations for p in way_locations[m.ref]]
            points += [named_node_locations[m.ref] for m in obj.members if m.type=='n' and m.ref in named_node_locations]
            if not points:
                continue
            lon,lat = representative(points)
            identity = f'relation/{obj.id}'
        else:
            continue
        if not name or not category or not in_bounds(lon,lat):
            continue
        aliases = ' '.join(v for k,v in tags.items() if k=='name' or k.startswith('name:') or k in {'alt_name','short_name','official_name'})
        db.execute('insert into pois values (?,?,?,?,?,?,?)',(identity,name,aliases,category,lon,lat,subtitle(tags,lon,lat)))
    count = db.execute('select count(*) from pois').fetchone()[0]
    metadata = dict(index_version='3',source_sha256=signature,count=str(count),crs='EPSG:4326',
                    attribution='© OpenStreetMap contributors, ODbL 1.0',build_seconds=str(time.perf_counter()-started))
    db.executemany('insert into metadata values (?,?)',metadata.items())
    db.commit(); db.close()
    part.replace(destination)
    return metadata


if __name__ == '__main__':
    print(json.dumps(build(ROOT/'data/processed/shenzhen.osm.pbf',ROOT/'data/processed/shenzhen_pois.sqlite'),ensure_ascii=True,indent=2))
