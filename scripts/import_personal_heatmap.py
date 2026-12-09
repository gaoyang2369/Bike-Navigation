"""Aggregate authorized local GPX tracks into anonymous 100 m frequency cells."""
import argparse
from collections import Counter
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lxml import etree
from pyproj import Transformer
from shapely.geometry import LineString, Point
from shapely.ops import substring
from shapely import STRtree
from services.api.overlays import DATA, write_collection
from scripts.setup_shenzhen_routing import in_bounds

LOCAL = '+proj=aeqd +lat_0=22.6 +lon_0=114.2 +datum=WGS84 +units=m'
PROJECT = Transformer.from_crs('EPSG:4326', LOCAL, always_xy=True)
WGS84 = Transformer.from_crs(LOCAL, 'EPSG:4326', always_xy=True)
CELL = 100


def segments(file):
    root = etree.parse(str(file), etree.XMLParser(resolve_entities=False, no_network=True))
    for seg in root.findall('.//{*}trk/{*}trkseg'):
        coords = []
        for point in seg.findall('{*}trkpt'):
            lon, lat = float(point.get('lon')), float(point.get('lat'))
            if not in_bounds(lon, lat):
                if len(coords) > 1:
                    yield LineString(coords)
                coords = []
                continue
            coords.append(PROJECT.transform(lon, lat))
        if len(coords) > 1:
            yield LineString(coords)


def aggregate(files, trim=500):
    if not math.isfinite(trim) or trim < 0:
        raise ValueError('privacy trim must be finite and non-negative')
    rides = [list(segments(file)) for file in files]
    endpoints = STRtree([Point(line.coords[i]) for ride in rides for line in ride for i in (0, -1)])
    counts = Counter()
    for ride in rides:
        cells = set()
        for line in ride:
            if line.length <= 2 * trim:
                continue
            interior = substring(line, trim, line.length - trim)
            # Each file counts once per cell regardless of GPX sampling frequency.
            steps = math.ceil(interior.length / (CELL / 2))
            for i in range(steps + 1):
                p = interior.interpolate(i / steps, normalized=True)
                cells.add((math.floor(p.x / CELL), math.floor(p.y / CELL)))
        counts.update(cells)
    features = []
    for (x, y), count in sorted(counts.items()):
        center = Point((x + .5) * CELL, (y + .5) * CELL)
        # Exclude the entire cell near ANY start/end, including return visits.
        if trim and endpoints.query(center, predicate='dwithin', distance=trim + CELL / math.sqrt(2) + 1).size:
            continue
        lon, lat = WGS84.transform(center.x, center.y)
        features.append(dict(type='Feature', geometry=dict(type='Point', coordinates=[round(lon, 6), round(lat, 6)]),
                             properties=dict(count=count)))
    return features


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--privacy-trim-m', type=float, default=500)
    args = parser.parse_args()
    features = aggregate(sorted((ROOT/'data/private/rides').glob('*.gpx')), args.privacy_trim_m)
    write_collection(DATA/'personal-heatmap.geojson', features, cell_m=CELL, privacy_trim_m=args.privacy_trim_m,
                     message='' if features else '尚无裁剪后可显示的个人轨迹。')
    print(len(features), 'cells')
