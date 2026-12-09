"""Benchmark fixed Shenzhen OD/waypoints with the production DEM and GPX contract."""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import httpx
import osmium
import psutil
from scripts.setup_shenzhen_routing import blocked
from services.api import store
from services.api.gpx import export_gpx
from services.api.planning import dem_manifest
from services.elevation.core import analyze, DEM, distances, VERSION, GEOD
from services.routing.client import current_graph, intervals, request_path, road_segments, surfaces, UNPAVED
from services.routing.rules import EXCLUDED_WAYS
from scripts.check_m1a_http import verify_gpx

DATA = ROOT/'data/processed/m2c'
OD = ROOT/'data/samples/shenzhen-benchmark-od.json'
CREDIT = '© OpenStreetMap contributors, ODbL 1.0 | Copernicus DEM GLO-30 © DLR e.V. 2010–2014, © Airbus Defence and Space GmbH 2014–2018'


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def load_cases():
    spec = json.loads(OD.read_text(encoding='utf-8'))
    cases = spec['cases']
    if spec['crs'] != 'EPSG:4326' or len(cases) != 15 or len({c['id'] for c in cases}) != 15:
        raise ValueError('Expected 15 unique WGS84 benchmark cases')
    return cases


def server_process(url):
    address = urlsplit(url)
    if address.hostname != '127.0.0.1':
        raise ValueError('Only local loopback benchmarks are supported')
    for conn in psutil.net_connections('tcp'):
        if conn.status == psutil.CONN_LISTEN and conn.laddr.port == address.port and conn.pid:
            return psutil.Process(conn.pid)
    raise RuntimeError(f'No listening process for {url}')


def hopper_request(client, points, profile):
    response = request_path(client.get,'/route', [
        ('profile', profile), ('instructions','false'), ('points_encoded','false'), ('way_point_max_distance',0),
        *[('point',f"{p['lat']},{p['lon']}") for p in points],
        *[('details', k) for k in ('road_environment','osm_way_id','road_class','surface','street_name')],
    ])
    response.raise_for_status()
    return response.json()['paths'][0]


def checked_analysis(geometry, uncertain, case, source, dem, tiles, output):
    sample = dict(name=case['id']+' '+case['scenario'], crs='EPSG:4326', direction='origin-to-destination',
                  geometry_wgs84=geometry, uncertain_segments=uncertain, requested_points=case['points'],
                  source=dict(source, attribution=CREDIT, dem=tiles),
                  data_updated_at=dict(osm=source['osm_date'], dem=[t['sha256'] for t in tiles]),
                  export_rights=dict(gpx=True, license='OSM ODbL 1.0', scope='local benchmark'))
    route = analyze(sample, dem)
    store.save(route, output/'snapshots')
    identity = route['route_version_id']
    frozen = store.read(identity, output/'snapshots')
    blob = export_gpx(frozen)
    gpx = verify_gpx(blob, route)
    (output/'snapshots'/f'{identity}.gpx').write_bytes(blob)
    return dict(id=identity, version=route['analysis_params_version'], **route['summary'], **gpx)


def benchmark(url, output, baseline=False):
    cases = load_cases()
    generation = 'm2b' if baseline else 'm2d'
    manifest = json.loads((DATA.parent/f'routing-manifest-{generation}.json').read_text(encoding='utf-8'))
    tiles = dem_manifest()
    process = server_process(url)
    rows = []
    used_ways = set()
    with httpx.Client(base_url=url, timeout=90, trust_env=False) as client, closing(DEM([ROOT/t['file'] for t in tiles])) as dem:
        info = client.get('/info').json()
        profiles = ['road_bike_balanced','road_bike_less_climb']
        if not set(profiles) <= {p['name'] for p in info['profiles']}:
            raise ValueError(f'Expected strict profiles at {url}')
        if ('urban_density' in info.get('encoded_values', {})) == baseline:
            raise ValueError('Expected the original M2-B graph for --baseline or the current tuned graph')
        if not baseline and not current_graph(info):
            raise ValueError('GraphHopper import does not match the active local routing graph')
        for profile in profiles:
            hopper_request(client,cases[0]['points'],profile)
        for i, case in enumerate(cases):
            for profile in (profiles if i%2 == 0 else profiles[::-1]):
                row = dict(case=case['id'], split=case['split'], profile=profile)
                then = time.perf_counter()
                try:
                    path = hopper_request(client,case['points'],profile)
                    row.update(ms=(time.perf_counter()-then)*1000,rss_mb=process.memory_info().rss/1e6)
                    write_json(output/'paths'/f"{case['id']}-{profile}.json",path)
                    g = [p[:2] for p in path['points']['coordinates']]
                    d = distances(g)
                    details = path['details']
                    segs = road_segments(details,d)
                    risk = surfaces(details['surface'],d,segs)
                    assert not any(v in UNPAVED for _,_,v in details['surface'])
                    excluded = EXCLUDED_WAYS.intersection(v for _,_,v in details['osm_way_id'])
                    if baseline:
                        row['historical_ways_now_excluded'] = sorted(excluded)
                    else:
                        assert not excluded, excluded
                        used_ways.update(way for _,_,way in details['osm_way_id'])
                    snaps = path['snapped_waypoints']['coordinates']
                    assert len(snaps) == len(case['points'])
                    row['snap_m'] = [GEOD.inv(p['lon'],p['lat'],*q[:2])[2] for p,q in zip(case['points'],snaps)]
                    assert max(row['snap_m']) <= 500
                    source = dict(engine='GraphHopper',profile=profile,version=info['version'],import_date=info['import_date'],
                                  osm_date=manifest['data_timestamp'],osm_sha256=manifest['bike_extract']['sha256'])
                    row.update(checked_analysis(g,intervals(details['road_environment'],d),case,source,dem,tiles,output),
                               risk_m=risk['risk_distance_m'])
                except httpx.HTTPError as exc:
                    row['error'] = str(exc)
                rows.append(row)
    if used_ways:
        observed = set()
        for way in osmium.FileProcessor(DATA.parent/'shenzhen.osm.pbf',osmium.osm.WAY):
            if way.id in used_ways:
                tags = dict(way.tags)
                assert not blocked(tags) and tags.get('motorroad') != 'yes', way.id
                assert tags.get('surface') not in UNPAVED | {'earth','clay'}, way.id
                observed.add(way.id)
        assert used_ways == observed, used_ways - observed
    write_json(output/'report.json',dict(version=VERSION, engine=info, cases=rows,
                                        raw_ways_checked=len(used_ways), osm_date=manifest['data_timestamp'],
                                        osm_sha256=manifest['bike_extract']['sha256']))
    if not baseline and not any('error' in row for row in rows):
        by_case = {(row['case'],row['profile']):row for row in rows}
        for case_id in ('SZB-02','SZB-05','SZB-13'):
            balanced, less = (by_case[case_id,profile] for profile in profiles)
            if less['known_ascent_m'] > balanced['known_ascent_m'] + .01:
                raise ValueError(f'{case_id}: less-climb adds known ascent on the urban regression route')
        balanced, less = (by_case['SZB-03',profile] for profile in profiles)
        if less['known_ascent_m'] >= balanced['known_ascent_m']:
            raise ValueError('SZB-03: the hill route lost its less-climb benefit')
    return rows


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--routing-url', default='http://127.0.0.1:8989')
    parser.add_argument('--baseline', action='store_true', help='Measure the original M2-B cost model')
    parser.add_argument('--output',type=Path)
    args = parser.parse_args()
    output = args.output or (DATA/'gh-before' if args.baseline else DATA.parent/'m2d/gh-after')
    rows = benchmark(args.routing_url, output, args.baseline)
    failures = [r for r in rows if 'error' in r]
    print(f'{len(rows)-len(failures)} / {len(rows)} GPX XSD + immutable snapshots; {len(failures)} routing failures')
    for r in failures:
        print(r['case'],r['profile'],r['error'])
    sys.exit(bool(failures))
