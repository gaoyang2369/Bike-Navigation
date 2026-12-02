"""Read-only way-level audit of the preserved Shenzhen extract and bike input."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import osmium
from scripts.setup_shenzhen_routing import digest


# Overlapping boxes include unnamed connectors and parallel paths. Membership
# denotes a search area, not proof that a way forms part of a through route.
BOXES = {
    'red': [(114.265, 22.582, 114.387, 22.694)],
    'blue': [(114.344, 22.623, 114.447, 22.704), (114.295, 22.575, 114.447, 22.642)],
}
NAMES = {
    'red': ('马峦山', '坪马', '碧岭', '叠翠'),
    'blue': ('坪葵', '深葵', '盐梅', '小梅沙', 'S360'),
}
IGNORED = {'motorway', 'motorway_link', 'trunk', 'trunk_link', 'steps'}


def audit(raw, bike):
    ways = {}
    for way in osmium.FileProcessor(raw).with_locations().with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)):
        tags = dict(way.tags)
        if 'highway' not in tags:
            continue
        points = [(node.lon, node.lat) for node in way.nodes if node.location.valid()]
        corridors = [
            key for key, boxes in BOXES.items()
            if any(w <= lon <= e and s <= lat <= n for w, s, e, n in boxes for lon, lat in points)
        ]
        if not corridors:
            continue
        named = [key for key in corridors if any(
            name in ' '.join(tags.get(k, '') for k in ('name', 'ref')) for name in NAMES[key]
        )]
        ways[way.id] = dict(way_id=way.id, corridors=corridors, named=named,
                            tags=tags, end_nodes=[way.nodes[0].ref, way.nodes[-1].ref],
                            endpoints=[points[0], points[-1]])
    for way in osmium.FileProcessor(bike).with_filter(osmium.filter.EntityFilter(osmium.osm.WAY)):
        record = ways.get(way.id)
        if record is not None:
            record['bike_bicycle'] = way.tags.get('bicycle')
    totals = {key: Counter() for key in BOXES}
    for record in ways.values():
        state = ('missing_from_bike_input' if 'bike_bicycle' not in record else
                 'import_ignored' if record['tags']['highway'] in IGNORED else
                 'bicycle_no' if record['bike_bicycle'] == 'no' else 'passed_prefilter')
        record['baseline_state'] = state
        tags = record['tags']
        if state == 'passed_prefilter':
            if tags.get('motorroad') == 'yes':
                record['engine_check'] = 'motorroad=yes; no generic bicycle access'
            elif tags['highway'] == 'construction':
                record['engine_check'] = 'highway=construction; no through route'
        for key in record['corridors']:
            totals[key][state] += 1
    return dict(inputs={p.name: digest(p) for p in (raw, bike)}, totals=totals, ways=list(ways.values()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'data/processed/m2/corridor-audit.json')
    args = parser.parse_args()
    data = ROOT/'data/processed'
    result = audit(data/'shenzhen.osm.pbf', data/'shenzhen-bike.osm.pbf')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(dict(inputs=result['inputs'], totals=result['totals'])))


if __name__ == '__main__':
    main()
