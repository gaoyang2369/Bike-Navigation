"""Verify the running same-origin Web app and every real demo planning chain."""
import argparse
import json
from pathlib import Path
import re
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import httpx
from scripts.check_m1a_http import verify_gpx


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url',default='http://127.0.0.1:8000')
    args = parser.parse_args()
    with httpx.Client(base_url=args.base_url,timeout=90,trust_env=False) as client:
        home = client.get('/'); home.raise_for_status()
        assert '<div id="root"></div>' in home.text and '骑向深圳' in home.text
        assets = re.findall(r'(?:src|href)="(/assets/[^"<>]+)"',home.text)
        assert any(a.endswith('.js') for a in assets) and any(a.endswith('.css') for a in assets)
        sizes = {}
        for asset in assets:
            response = client.get(asset); response.raise_for_status()
            assert len(response.content)>0
            assert ('javascript' if asset.endswith('.js') else 'css') in response.headers['content-type']
            sizes[asset] = len(response.content)
        health_response = client.get('/health'); health_response.raise_for_status()
        health = health_response.json()
        assert all(health[k]['ready'] for k in ('routing','poi_index','dem')),health
        debug = client.get('/debug/m0'); debug.raise_for_status(); assert 'M0' in debug.text
        cases = json.loads((ROOT/'data/samples/m1a_cases.json').read_text(encoding='utf-8'))
        records = []
        for case in cases:
            locations = {}
            for side in ('origin','destination'):
                response = client.get('/api/v1/geocode',params={'q':case[side]['q'],'limit':8}); response.raise_for_status()
                place = next(p for p in response.json()['results'] if p['id']==case[side]['osm_id'])
                locations[side] = {k:place[k] for k in ('name','lon','lat')}
            started = time.perf_counter()
            response = client.post('/api/v1/plan',json=dict(locations,alternatives=True)); response.raise_for_status()
            routes = response.json()['candidates']
            assert routes, f"{case['id']}: no route candidates"
            assert len({r['route_version_id'] for r in routes})==len(routes)
            candidates = []
            for route in routes:
                identity = route['route_version_id']
                stored = client.get('/api/v1/routes/'+identity); stored.raise_for_status()
                assert stored.json()=={k:v for k,v in route.items() if k!='gpx_url'}
                gpx = client.get(route['gpx_url']); gpx.raise_for_status()
                assert gpx.headers['x-route-version']==identity
                assert identity in gpx.headers['content-disposition']
                metrics = verify_gpx(gpx.content,stored.json())
                candidates.append(dict(route_version_id=identity,summary=route['summary'],**metrics))
            record = dict(case=case['id'],status='PASS',elapsed_ms=(time.perf_counter()-started)*1000,candidates=candidates)
            records.append(record)
            print(json.dumps(dict(case=case['id'],status='PASS',gpx_files=len(candidates))),flush=True)
        report = dict(status='PASS',measured_at=datetime.now(timezone.utc).isoformat(),assets=sizes,
            dependencies={k:health[k] for k in ('routing','poi_index','dem')},cases=records)
        out = ROOT/'data/processed/m1b'; out.mkdir(parents=True,exist_ok=True)
        (out/'http-report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(dict(status='PASS',frontend=True,assets=len(assets),dependencies=3,cases=len(records),gpx_files=sum(len(r['candidates']) for r in records))))


if __name__=='__main__':
    main()
