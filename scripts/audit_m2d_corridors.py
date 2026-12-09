"""Replay the two reviewed corridors against raw OSM ways and the common DEM."""
import json
from collections import Counter
from contextlib import closing
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import osmium
from shapely.geometry import Point
from scripts.benchmark_brouter_vs_gh import EXP, GRID_SHA, RoadAudit, xy
from scripts.run_routing_benchmark import DATA, checked_analysis, load_cases, write_json
from services.api.planning import dem_manifest
from services.elevation.core import DEM, distances
from services.routing.rules import EXCLUDED_WAYS

OUTPUT = DATA.parent/'m2d'
PBF = DATA.parent/'shenzhen.osm.pbf'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def directed_distances(audit, geometry):
    points = [Point(xy(*p)) for p in geometry]
    chainage = distances(geometry)
    forward, reverse = Counter(), Counter()
    for i,(a,b) in enumerate(zip(points,points[1:])):
        matches = audit.edge_matches(a,b)
        if len(matches) == 1:
            index, start, end = matches[0]
            tally = forward if end >= start else reverse
            tally[audit.ways[index][0]] += chainage[i+1]-chainage[i]
    return forward, reverse


def main():
    audit = RoadAudit(PBF)
    tiles = dem_manifest()
    cases = {c['id']:c for c in load_cases()}
    arms = [
        ('M2C-GH', DATA/'gh-after/paths','road_bike_balanced','m2b'),
        ('M2C-BR', EXP/'paths','road-climb',None),
        ('M2D-GH', OUTPUT/'gh-after/paths','road_bike_balanced','m2d'),
        ('M2D-GH-less', OUTPUT/'gh-after/paths','road_bike_less_climb','m2d'),
    ]
    rows = []
    with closing(DEM([ROOT/t['file'] for t in tiles])) as dem:
        for cid in ('SZB-03','SZB-11'):
            for label, directory, profile, generation in arms:
                path = read(directory/f'{cid}-{profile}.json')
                coords = path['points' if generation else 'geometry']['coordinates']
                g = [p[:2] for p in coords]
                forward, reverse = directed_distances(audit,g)
                gaps, metrics = audit.inspect(g)
                manifest = read(DATA.parent/f'routing-manifest-{generation or "m2b"}.json')
                source = dict(engine=label, profile=profile, osm_date=manifest['data_timestamp'] if generation
                              else '2026-12-09 tile modification date', audit_sha256=manifest['extract']['sha256'],
                              input_sha256=manifest['bike_extract']['sha256'] if generation else GRID_SHA)
                counts = checked_analysis(g,gaps,cases[cid],source,dem,tiles,OUTPUT/'corridor-audit')
                if generation == 'm2d':
                    assert EXCLUDED_WAYS.isdisjoint(way for _,_,way in path['details']['osm_way_id'])
                rows.append(dict(case=cid, arm=label, analysis=counts, audit=metrics,
                                 forward_m=forward, reverse_m=reverse))
    ids = {w for row in rows for w in (*row['forward_m'], *row['reverse_m'])}
    tags = {w.id:dict(w.tags) for w in osmium.FileProcessor(PBF,osmium.osm.WAY) if w.id in ids}
    write_json(OUTPUT/'corridor-audit/report.json',dict(ways=tags,cases=rows))
    print(f'{len(rows)} common-mask GPXs checked; direction and raw way tags saved')


if __name__ == '__main__':
    main()
