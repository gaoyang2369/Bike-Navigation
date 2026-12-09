"""Verify Shenzhen search, both surface modes, real corridors and versioned GPX."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import httpx
import osmium
from scripts.check_m1a_http import verify_gpx
from scripts.setup_shenzhen_routing import POLICY_VERSION
from services.routing.rules import EXCLUDED_WAYS
from services.routing.client import DEFAULT_URL, STRATEGIES, UNPAVED
from services.elevation.core import GEOD


def call(response):
    response.raise_for_status()
    return response.json()


def place(client, query, identity):
    result = call(client.get('/api/v1/geocode', params={'q': query}))
    return next(p for p in result['results'] if p['id'] == identity and p['source'] == 'local_osm')


def verify_case(client, points, output, **options):
    started = time.perf_counter()
    result = call(client.post('/api/v1/plan', json=dict(
        origin=points[0], waypoints=points[1:-1], destination=points[-1], **options)))
    elapsed = round((time.perf_counter()-started)*1000, 1)
    routes = result['candidates']
    assert len(routes) == len({r['route_version_id'] for r in routes}) <= 3
    candidates = []
    for route in routes:
        identity = route['route_version_id']
        assert identity.startswith('v1-') and route['analysis_params_version'] == 'm1-v0.3'
        assert route['source']['access_policy'] == POLICY_VERSION
        assert len(route['snapped_waypoints']) == len(points)
        stored = call(client.get('/api/v1/routes/'+identity))
        assert stored == {k: v for k, v in route.items() if k != 'gpx_url'}
        gpx = client.get(route['gpx_url'])
        gpx.raise_for_status()
        assert gpx.headers['x-route-version'] == identity and identity in gpx.headers['content-disposition']
        metrics = verify_gpx(gpx.content, stored)
        (output/f'{identity}.gpx').write_bytes(gpx.content)
        roads, surfaces = Counter(), Counter()
        for segment in route['road_segments']:
            length = segment['end_m']-segment['start_m']
            roads[segment['street_name'] or '无名路段'] += length
            surfaces[segment['surface'] or '未标'] += length
        way_ids = list(dict.fromkeys(w for _, _, w in route['routing_details']['osm_way_id']))
        assert EXCLUDED_WAYS.isdisjoint(way_ids)
        assert {595769382,595802772,1190391726,1191853505,595769386,1466655367}.isdisjoint(way_ids)
        if options.get('avoid_unpaved'):
            assert route['avoid_unpaved'] and not UNPAVED.intersection(surfaces)
        risk = route['surface_summary']['risk_distance_m']
        assert abs(sum(risk.values()) - max(r['end_m'] for r in route['road_segments'])) < .01
        candidates.append(dict(id=identity, strategies=route['strategy_tags'], summary=route['summary'],
                               snap_m=route['snap_distances_m'], warnings=route['access_warnings'],
                               roads=roads.most_common(), surfaces=surfaces,
                               risk_distance_m=risk, way_ids=way_ids,
                               delta=route['delta_vs_primary'], **metrics))
    return dict(candidates=candidates, engine=result['routing_engine'], http_ms=elapsed)


def verify_raw_surfaces(cases):
    way_ids = {way for case in cases for row in case['candidates'] for way in row['way_ids']}
    observed, surfaces = set(), Counter()
    source = ROOT/'data/processed/shenzhen.osm.pbf'
    for way in osmium.FileProcessor(source, osmium.osm.WAY):
        if way.id not in way_ids:
            continue
        observed.add(way.id)
        tags = way.tags
        surface = tags.get('surface', 'missing')
        assert surface not in UNPAVED and tags.get('motorroad') != 'yes', way.id
        assert tags.get('bicycle') not in {'no','use_sidepath','dismount','private'}, way.id
        surfaces[surface] += 1
    assert observed == way_ids
    return surfaces


def sample_slopes(client, cases):
    edges = {}
    for case in cases:
        params = [('point', f"{p['lat']},{p['lon']}") for p in case['points']]
        params += [('profile', 'bike_balanced'), ('instructions', 'false'), ('points_encoded', 'false'),
                   ('way_point_max_distance','0')]
        params += [('details', key) for key in ('edge_id', 'osm_way_id', 'average_slope', 'max_slope')]
        path = call(client.get('/route', params=params))['paths'][0]
        details = path['details']
        for start, end, edge in details['edge_id'][1:-1]:
            def at(key):
                return next(value for left, right, value in details[key] if left <= start < right)
            edges.setdefault(edge, dict(edge=edge, way=at('osm_way_id'), average_slope=at('average_slope'),
                                        max_slope=at('max_slope'), case=case['name']))
    population = sorted(edges.values(), key=lambda row: row['edge'])
    sampled = random.Random(20261202).sample(population, 12)
    assert any(row['average_slope'] != 0 for row in sampled)
    return dict(population=len(population), nonzero_population=sum(
        row['average_slope'] != 0 for row in population), sampled=sampled)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', default='http://127.0.0.1:8000')
    parser.add_argument('--routing-url', default=DEFAULT_URL)
    args = parser.parse_args()
    output = ROOT/'data/processed/m2c/http'
    gpx = output/'checked-gpx'
    gpx.mkdir(parents=True, exist_ok=True)
    history = json.loads((ROOT/'docs/evidence/m1c-metrics.json').read_text(encoding='utf-8'))
    prior = next(record['cases'] for record in history if record['label'] == 'v3')
    endpoints = [
        [['石井地铁站', 'node/9063460833'], ['大梅沙', 'node/11455834335']],
        *[[(p['name'], p['id']) for p in case['points']] for case in prior],
    ]
    with httpx.Client(base_url=args.base_url, timeout=90, trust_env=False) as api:
        cases = []
        for ends in endpoints:
            points = [place(api, *entry) for entry in ends]
            name = ' → '.join(p['name'] for p in points)
            comparison = verify_case(api, points, gpx, avoid_unpaved=True)
            assert comparison['engine']['strategies_requested'] == list(STRATEGIES)
            assert not comparison['engine']['strategy_failures']
            cases.append(dict(name=name, points=points, **comparison))
            print(f"{name}: {len(comparison['candidates'])} GPX/XSD PASS", flush=True)
        start, end = cases[0]['points']
        head = cases[0]['candidates']
        # With the urban cost curve the first two strategies share a corridor.
        # The API merges their badges and returns a distinct balanced alternative.
        assert [row['strategies'] for row in head] == [
            ['balanced','less_climb'], ['greenway'], ['alternative']]
        for candidate in head[1:]:
            assert candidate['delta']['ascent_delta_m'] == candidate['summary']['known_ascent_m'] - head[0]['summary']['known_ascent_m']
        searches = {}
        for query, expected in [('大梅沙','park'),('石井地铁站','metro'),('天文台P1停车场','parking'),
                                ('莲花山','peak'),('深圳湾公园','park'),('梧桐山','peak')]:
            rows = call(api.get('/api/v1/geocode',params={'q':query}))['results']
            assert rows[0]['kind'] == expected
            for i, row in enumerate(rows):
                for other in rows[:i]:
                    if (row['name'],row['kind']) == (other['name'],other['kind']):
                        assert GEOD.inv(row['lon'],row['lat'],other['lon'],other['lat'])[2] >= 500
            searches[query] = rows
        all_dameisha = call(api.get('/api/v1/geocode',params={'q':'大梅沙','limit':20}))['results']
        seaside = next(i for i,p in enumerate(all_dameisha) if p['name']=='大梅沙海滨公园' and p['kind']=='park')
        stops = [i for i,p in enumerate(all_dameisha) if p['name']=='大梅沙' and p['kind']=='bus_stop']
        assert len(stops) == 1 and seaside < stops[0]
        parking = place(api, '天文台P1停车场', 'node/9071150578')
        for a,b in [(start, parking), (searches['石井地铁站'][0],searches['天文台P1停车场'][0]),
                    (searches['石井地铁站'][0],searches['大梅沙'][0])]:
            result = verify_case(api,[a,b],gpx,avoid_unpaved=True)
            assert not result['engine']['strategy_failures']
            cases.append(dict(name=a['name']+' → '+b['name'], points=[a,b], **result))
        standard = [verify_case(api, c['points'], gpx, avoid_unpaved=False) for c in cases[:7]]
        blue = [
            dict(lon=114.3854819, lat=22.678705, name='S359 荔景南路北端'),
            dict(lon=114.4157, lat=22.629, name='葵涌坪葵路'),
            dict(lon=114.406, lat=22.6149, name='S360 深葵公路'),
            dict(lon=114.3225, lat=22.6045, name='小梅沙盐梅路'),
        ]
        red = [dict(lon=114.2898898, lat=22.665012, name='碧岭公园入口附近')]
        probes = {
            'red_via': verify_case(api, [start, *red, end], gpx, alternatives=False),
            'blue_via': verify_case(api, [start, *blue, end], gpx, alternatives=False),
            'blue_coastal_leg': verify_case(api, blue[1:]+[end], gpx, alternatives=False),
            'blue_northern_gap': verify_case(api, blue[:2], gpx, alternatives=False),
        }
    with httpx.Client(base_url=args.routing_url, timeout=40, trust_env=False) as hopper:
        info = call(hopper.get('/info'))
        assert info['elevation'] is True
        slopes = sample_slopes(hopper, cases)
    report = dict(measured_at=datetime.now(timezone.utc).isoformat(), graphhopper=info['version'],
                  cases=cases, standard_cases=standard, raw_way_surfaces=verify_raw_surfaces(cases),
                  searches=searches, corridor_probes=probes, graph_slopes=slopes)
    (output/'http-report.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    print(f"PASS: {len(cases)} cases, {sum(len(c['candidates']) for c in cases)} candidates, "
          f"{sum(len(c['candidates']) for c in standard)} standard candidates, {len(probes)} corridor probes, {len(slopes['sampled'])} graph edge slope samples", flush=True)


if __name__ == '__main__':
    main()
