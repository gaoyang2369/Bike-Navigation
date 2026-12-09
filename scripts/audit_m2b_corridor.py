"""Inspect the direct Shijing–Kuichong corridor on the local, unmodified OSM extract."""
from collections import Counter, defaultdict, deque
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import osmium
from scripts.setup_shenzhen_routing import blocked
from services.routing.rules import EXCLUDED_WAYS

NAMES = ('金龟', '坪葵', '葵坝', '东纵', '绿梓', '荔景南', '老坪葵')
WEST, SOUTH, EAST, NORTH = 114.365, 22.615, 114.45, 22.711
REGULAR = set('primary secondary tertiary residential unclassified service cycleway living_street'.split())


def run(source):
    inventory = defaultdict(list)
    graph, points = defaultdict(set), {}
    for way in osmium.FileProcessor(source).with_locations().with_filter(osmium.filter.KeyFilter('highway')):
        if not way.is_way():
            continue
        inside = {n.ref: (n.lon,n.lat) for n in way.nodes
                  if WEST <= n.lon <= EAST and SOUTH <= n.lat <= NORTH}
        if not inside:
            continue
        t = dict(way.tags)
        for name in NAMES:
            if name in t.get('name',''):
                inventory[name].append((way.id, t['highway'], t.get('motorroad','-'), t.get('bicycle','-')))
        if (t['highway'] not in REGULAR or blocked(t) or t.get('motorroad') == 'yes' or way.id in EXCLUDED_WAYS
                or t.get('surface','') not in {'','asphalt','paved','concrete','paving_stones','sett','cobblestone'}):
            continue
        for a,b in zip(way.nodes,list(way.nodes)[1:]):
            if a.ref in inside and b.ref in inside:
                graph[a.ref].add(b.ref)
                graph[b.ref].add(a.ref)
                points.update(((a.ref,inside[a.ref]), (b.ref,inside[b.ref])))
    for name in NAMES:
        rows = inventory[name]
        print(name, len(rows), dict(Counter((r[1],r[2]) for r in rows)), 'examples', rows[:4])
    # Undirected reachability is deliberately permissive about one-way restrictions.
    def nearest(lon,lat):
        return min(points, key=lambda n: ((points[n][0]-lon)*.924)**2+(points[n][1]-lat)**2)
    start, end = nearest(114.3854819,22.678705), nearest(114.4157,22.629)
    queue, seen = deque([start]), {start}
    while queue:
        node = queue.popleft()
        for neighbour in graph[node] - seen:
            queue.append(neighbour)
            seen.add(neighbour)
    print('start, end, reached, component, all:',start,end,end in seen,len(seen),len(points))


if __name__ == '__main__':
    run(ROOT/'data/processed/shenzhen.osm.pbf')
