"""Build a local WGS84 OSM cycling infrastructure layer."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import osmium
from shapely.geometry import LineString, box
from services.api.overlays import DATA, write_collection
from scripts.setup_shenzhen_routing import BBOX


def build(source, target):
    routes = {}
    roots = []
    for rel in osmium.FileProcessor(source, osmium.osm.RELATION):
        if rel.tags.get('route') == 'bicycle':
            roots.append(rel.id)
        routes[rel.id] = [(m.type, m.ref) for m in rel.members if m.type in ('w', 'r')]
    members, visited = set(), set()
    while roots:
        relation = roots.pop()
        if relation not in visited:
            visited.add(relation)
            for kind, ref in routes.get(relation, []):
                if kind == 'w':
                    members.add(ref)
                else:
                    roots.append(ref)
    features = []
    bounds = box(*BBOX)
    for way in osmium.FileProcessor(source).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)):
        cycleway = way.tags.get('highway') == 'cycleway'
        if not cycleway and way.id not in members:
            continue
        points = [(n.lon, n.lat) for n in way.nodes]
        if len(points) < 2:
            continue
        clipped = bounds.intersection(LineString(points))
        parts = clipped.geoms if hasattr(clipped, 'geoms') else [clipped]
        for line in parts:
            if line.geom_type != 'LineString' or line.is_empty:
                continue
            coords = [[round(x, 5), round(y, 5)] for x, y in line.simplify(.00005).coords]
            if len(set(map(tuple, coords))) < 2:
                continue
            features.append(dict(type='Feature', geometry=dict(type='LineString', coordinates=coords),
                                 properties=dict(way_id=way.id, cycleway=cycleway, bicycle_route=way.id in members)))
    write_collection(target, features, attribution='© OpenStreetMap contributors · ODbL 1.0')
    return len(features)


if __name__ == '__main__':
    print(build(DATA/'shenzhen.osm.pbf', DATA/'shenzhen-cycling-overlay.geojson'), 'features')
