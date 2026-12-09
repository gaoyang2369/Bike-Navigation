"""Build local WGS84 named-place index from the preserved OSM extract."""
import json
from pathlib import Path
import sqlite3
import sys
import time
from tempfile import NamedTemporaryFile
from contextlib import closing

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import osmium
import shapely
from services.elevation.core import GEOD
from scripts.setup_shenzhen_routing import digest, in_bounds


DISTRICTS = set("福田区 南山区 罗湖区 盐田区 宝安区 龙岗区 龙华区 坪山区 光明区 大鹏新区".split())
ROADS = set("primary secondary tertiary residential unclassified cycleway living_street service".split())
LABELS = dict(metro='地铁站', park='公园/海滩', parking='停车场', peak='山峰',
              landmark='地标', place='地名', road='道路', bus_stop='公交站')


def district_shapes(source):
    shapes = {}
    areas = osmium.FileProcessor(source).with_areas(
        osmium.filter.TagFilter(('boundary', 'administrative'))).with_filter(
        osmium.filter.EntityFilter(osmium.osm.AREA))
    factory = osmium.geom.WKBFactory()
    for area in areas:
        name = area.tags.get('name')
        if name in DISTRICTS and not area.from_way():
            if area.num_rings()[0] == 0:
                continue
            shape = shapely.from_wkb(bytes.fromhex(factory.create_multipolygon(area)))
            shapely.prepare(shape)
            shapes[name] = shape
    # Dapeng overlaps Longgang administratively. Prefer the smaller polygon.
    return sorted(shapes.items(), key=lambda item: item[1].area)


def kind(tags):
    if tags.get('highway') == 'bus_stop' or tags.get('public_transport') == 'platform':
        return 'bus_stop' if tags.get('bus') == 'yes' or tags.get('highway') == 'bus_stop' else None
    if tags.get('railway') == 'subway_entrance' or (tags.get('railway') == 'station' and
            (tags.get('station') == 'subway' or tags.get('subway') == 'yes')):
        return 'metro'
    if tags.get('amenity') == 'parking':
        return 'parking'
    if tags.get('leisure') in {'park','nature_reserve','garden','beach_resort'} or tags.get('natural') == 'beach':
        return 'park'
    if tags.get('natural') == 'peak':
        return 'peak'
    if tags.get('tourism') or tags.get('historic') or tags.get('leisure') == 'stadium' or tags.get('amenity') in {'townhall','university','arts_centre','theatre','library'}:
        return 'landmark'
    if tags.get('place') or tags.get('boundary') == 'administrative':
        return 'place'
    if tags.get('highway') in ROADS:
        return 'road'
    return None


def representative(points):
    """Nearest real vertex to bbox centre; never invent an entrance/coordinate."""
    lon = (min(p[0] for p in points)+max(p[0] for p in points))/2
    lat = (min(p[1] for p in points)+max(p[1] for p in points))/2
    return min(points,key=lambda p: ((p[0]-lon)*.924)**2+(p[1]-lat)**2)


def subtitle(tags, lon, lat, shapes=()):
    district = tags.get('addr:district')
    if district not in DISTRICTS:
        district = next((name for name, area in shapes if shapely.intersects_xy(area, lon, lat)), '区属待核')
    detail = tags.get('addr:street') or LABELS.get(kind(tags), '地点')
    return f'{district} · {detail}'


def build(source, destination, boundary_source=None):
    started = time.perf_counter()
    signature = digest(source)
    builder_sha = digest(Path(__file__))
    boundary_source = boundary_source if boundary_source and boundary_source.is_file() else source
    boundary_sha = digest(boundary_source) if boundary_source != source else signature
    if destination.exists():
        with closing(sqlite3.connect(destination)) as db:
            metadata = dict(db.execute('select key,value from metadata'))
        if (metadata.get('source_sha256') == signature and metadata.get('index_version') == '4'
                and metadata.get('boundary_sha256') == boundary_sha and metadata.get('builder_sha256') == builder_sha):
            return dict(status='cached',**metadata)
    with NamedTemporaryFile(dir=destination.parent, suffix='.sqlite', delete=False) as tmp:
        part = Path(tmp.name)
    try:
        with closing(sqlite3.connect(part)) as db:
            metadata = populate(db, source, boundary_source, signature, boundary_sha, builder_sha, started)
        try:
            part.replace(destination)
        except PermissionError:
            # Windows cannot rename over an open SQLite reader. SQLite backup
            # publishes all pages as one destination transaction in this case.
            if sys.platform != 'win32' or not destination.exists():
                raise
            with closing(sqlite3.connect(part)) as src, closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
        return metadata
    finally:
        part.unlink(missing_ok=True)


def populate(db, source, boundary_source, signature, boundary_sha, builder_sha, started):
    db.executescript('''
        CREATE TABLE pois (osm_id TEXT PRIMARY KEY,name TEXT NOT NULL,aliases TEXT NOT NULL,
                           kind TEXT NOT NULL,lon REAL NOT NULL,lat REAL NOT NULL,subtitle TEXT NOT NULL);
        CREATE INDEX names ON pois(name);
        CREATE TABLE metadata (key TEXT PRIMARY KEY,value TEXT);
    ''')
    shapes = district_shapes(boundary_source)
    way_locations = {}
    named_node_locations = {}
    member_ways,member_nodes = set(),set()
    for obj in osmium.FileProcessor(source, osmium.osm.RELATION):
        if kind(dict(obj.tags)) and (obj.tags.get('name') or obj.tags.get('name:zh')):
            member_ways.update(m.ref for m in obj.members if m.type=='w')
            member_nodes.update(m.ref for m in obj.members if m.type=='n')
    for obj in osmium.FileProcessor(source).with_locations():
        if (not (obj.tags.get('name') or obj.tags.get('name:zh') or obj.tags.get('amenity') == 'parking')
                and not (obj.is_node() and obj.id in member_nodes)
                and not (obj.is_way() and obj.id in member_ways)):
            continue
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
        if category == 'parking' and not name:
            name = '停车场（未命名）'
        if not name or not category or not in_bounds(lon,lat):
            continue
        aliases = ' '.join(v for k,v in tags.items() if k=='name' or k.startswith('name:') or k in {'alt_name','short_name','official_name'})
        if category == 'metro':
            aliases += ' ' + name + '地铁站'
        db.execute('insert into pois values (?,?,?,?,?,?,?)',(identity,name,aliases,category,lon,lat,subtitle(tags,lon,lat,shapes)))
    stops = db.execute("SELECT name,lon,lat FROM pois WHERE kind='bus_stop' AND name LIKE '%停车场%'")
    for stop, lon, lat in stops.fetchall():
        nearby = db.execute("""SELECT osm_id,lon,lat FROM pois WHERE kind='parking' AND name='停车场（未命名）'
            AND ABS(lon-?) < .004 AND ABS(lat-?) < .004""", (lon, lat))
        for identity, x, y in nearby:
            if GEOD.inv(lon, lat, x, y)[2] < 300:
                db.execute("UPDATE pois SET aliases=aliases || ' ' || ? WHERE osm_id=?", (stop, identity))
    count = db.execute('select count(*) from pois').fetchone()[0]
    metadata = dict(index_version='4',source_sha256=signature,boundary_sha256=boundary_sha, builder_sha256=builder_sha, district_polygons=len(shapes), count=str(count),crs='EPSG:4326',
                    attribution='© OpenStreetMap contributors, ODbL 1.0',build_seconds=str(time.perf_counter()-started))
    db.executemany('insert into metadata values (?,?)',metadata.items())
    db.commit()
    return metadata


if __name__ == '__main__':
    print(json.dumps(build(ROOT/'data/processed/shenzhen.osm.pbf',ROOT/'data/processed/shenzhen_pois.sqlite',
                           ROOT/'data/raw/guangdong-latest.osm.pbf'),ensure_ascii=True,indent=2))
