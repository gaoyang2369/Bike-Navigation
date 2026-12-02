"""Five real local routes; preserve fixed O/D comparisons separately from POI changes."""
import argparse
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from services.api import geocode
from services.api.planning import Planner
from services.api.gpx import export_gpx
from services.routing.client import RoutingClient, RoutingError
from services.elevation.core import distances
from scripts.check_m1a_http import verify_gpx

CASES = [('深圳湾公园','莲花山公园'),('莲花山公园','梧桐山社区'),('碧三路','盐三路'),
         ('市民中心','深圳湾公园'),('大沙河生态长廊','莲花山公园')]


class Capture(RoutingClient):
    def route(self,*args,**kwargs):
        result = super().route(*args,**kwargs)
        self.samples = result[0]
        return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--label',required=True,choices=['v2','v3-fixed','v3'])
    parser.add_argument('--points-from',type=Path)
    args = parser.parse_args()
    out = ROOT/'data/processed/m1c'; out.mkdir(exist_ok=True,parents=True)
    manifest = json.loads((ROOT/'data/processed/routing-manifest.json').read_text(encoding='utf-8'))
    expected = 'sz-bike-access-v2' if args.label=='v2' else 'sz-bike-access-v3'
    if manifest['signature']['policy']!=expected:
        raise SystemExit(f'Expected {expected}; refuse to label another policy as this baseline')
    if args.label=='v2' and (out/'v2.json').exists():
        raise SystemExit('Existing v2 baseline is preserved; archive deliberately before collecting another baseline')
    fixed = json.loads(args.points_from.read_text(encoding='utf-8'))['cases'] if args.points_from else None
    records = []
    for i,(start,end) in enumerate(CASES):
        record = dict(case=f'M1C-{i+1:02}',names=[start,end])
        try:
            if fixed:
                points = fixed[i]['points']
            else:
                points = []
                for query in (start,end):
                    results = geocode.search(query)
                    exact = [p for p in results if p['name']==query]
                    if not exact: raise ValueError(f'No exact local POI: {query}; results={results}')
                    points.append(exact[0])
            record['points'] = points
            client = Capture()
            result = Planner(client).plan(dict(origin=points[0],destination=points[1],alternatives=True),out/'routes')
            candidates = []
            for route,sample in zip(result['candidates'],client.samples):
                d = distances(sample['geometry_wgs84'])
                rough = sum(d[b]-d[a] for a,b,v in sample['routing_details']['road_class'] if v.lower() in {'track','path'})
                blob = export_gpx({k:v for k,v in route.items() if k!='gpx_url'})
                verification = verify_gpx(blob,route)
                (out/'routes'/f"{route['route_version_id']}.gpx").write_bytes(blob)
                candidates.append(dict(route_version_id=route['route_version_id'],summary=route['summary'],
                    track_path_fraction=rough/d[-1],snap_distances_m=route['snap_distances_m'],
                    structure_segments=sum(s['reason'] in ('bridge','tunnel') for s in route['uncertain_segments']),
                    **verification))
            record.update(status='PASS',candidates=candidates)
        except (RoutingError,ValueError,KeyError) as exc:
            record.update(status='FAIL',error=str(exc))
        records.append(record)
        print(json.dumps(record,ensure_ascii=True),flush=True)
    report = dict(label=args.label,access_policy=expected,source_sha256=manifest['signature']['source_sha256'],
                  measured_at=datetime.now(timezone.utc).isoformat(),cases=records)
    (out/(args.label+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    if any(r['status']!='PASS' for r in records): raise SystemExit(1)


if __name__=='__main__':
    main()
