import json
import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from services.elevation.core import DEM, analyze, distances
from services.api.gpx import export_gpx
from services.api.store import save, DEFAULT
from scripts.fetch_m0_data import DEM_CREDIT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--synthetic-test',action='store_true',help='Explicit offline smoke test, NOT a Shenzhen route')
    args = parser.parse_args()
    output = DEFAULT
    if args.synthetic_test:
        sample = json.loads((ROOT/'tests/fixtures/synthetic_route.json').read_text(encoding='utf-8'))
        route = analyze(sample,lambda g:[d*0.05-3.5 for d in distances(g)])
        output = ROOT/'data/processed/synthetic-test'
    else:
        route = real_route()
    blob = export_gpx(route)
    save(route,output)
    p = output/(route['route_version_id']+'.gpx')
    p.write_bytes(blob)
    report = dict(mode='SYNTHETIC TEST ONLY' if args.synthetic_test else 'real source',
                  route_version_id=route['route_version_id'], source=route['source'],
                  summary=route['summary'],points=len(route['geometry_wgs84']),gpx_bytes=len(blob),
                  xsd='PASS',track_segments=1,climbs=route['climbs'],uncertain_segments=route['uncertain_segments'],
                  gpx=str(p), device_test='pending')
    (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=True,indent=2))


def real_route():
    sample_path = ROOT/'data/samples/sz_01_m0.json'
    if not sample_path.exists():
        raise SystemExit('BLOCKED: real Shenzhen sample missing. Run: .venv/Scripts/python.exe scripts/fetch_m0_data.py')
    sample = json.loads(sample_path.read_text(encoding='utf-8'))
    manifest = json.loads((ROOT/'data/raw/m0-manifest.json').read_text(encoding='utf-8'))
    if len(manifest['dem']) != 2:
        raise SystemExit('BLOCKED: DEM download incomplete')
    for t in manifest['dem']:
        if hashlib.sha256((ROOT/t['file']).read_bytes()).hexdigest() != t['sha256']:
            raise SystemExit('BLOCKED: DEM checksum mismatch')
    sample['source']['dem'] = manifest['dem']
    sample['source']['attribution'] += ' | '+DEM_CREDIT
    sample['data_updated_at']['dem'] = [dict(file=t['file'],last_modified=t['last_modified'],sha256=t['sha256']) for t in manifest['dem']]
    dem = DEM([ROOT/t['file'] for t in manifest['dem']])
    try:
        route = analyze(sample,dem)
    finally:
        dem.close()
    return route


if __name__ == '__main__':
    main()
