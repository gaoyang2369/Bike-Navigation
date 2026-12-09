"""Real localhost HTTP: geocode -> plan -> immutable JSON -> XSD GPX.

Requires the local GraphHopper service and real DEM/index. No synthetic fallback.
"""
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import httpx
from lxml import etree as ET
from services.api.gpx import SCHEMA, NS, export_gpx


def verify_gpx(blob,route):
    root = ET.fromstring(blob)
    SCHEMA.assertValid(root)
    ns = {'g':NS}
    assert root.findtext('g:metadata/g:desc',namespaces=ns).split(' | ',1)[0] == route['route_version_id']
    assert root.findtext('g:trk/g:name',namespaces=ns).endswith(' '+route['route_version_id'])
    assert len(root.findall('.//{'+NS+'}trkseg'))==1
    points = root.findall('.//{'+NS+'}trkpt')
    assert len(points)==len(route['geometry_wgs84'])
    missing = 0
    for p,coords,z in zip(points,route['geometry_wgs84'],route['elevation_processed']):
        assert abs(float(p.get('lon'))-coords[0])<1e-8
        assert abs(float(p.get('lat'))-coords[1])<1e-8
        ele = p.find('{'+NS+'}ele')
        if z is None:
            assert ele is None
            missing += 1
        else:
            assert ele is not None and abs(float(ele.text)-z)<=.000501
    for flag,grade,z in zip(route['elevation_validity'],route['grade_100m'],route['elevation_processed']):
        if flag!='valid':
            assert grade is None and z is None
    assert blob==export_gpx(route)
    return dict(xsd='PASS',single_track=True,points=len(points),gpx_bytes=len(blob),
                omitted_ele=missing,gpx_sha256=hashlib.sha256(blob).hexdigest())


def main():
    output = ROOT/'data/processed/m1a'
    output.mkdir(parents=True,exist_ok=True)
    cases = json.loads((ROOT/'data/samples/m1a_cases.json').read_text(encoding='utf-8'))
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0)); port = sock.getsockname()[1]
    with (output/'http.log').open('w') as log:
        proc = subprocess.Popen([sys.executable,'-m','uvicorn','services.api.app:app','--host','127.0.0.1','--port',str(port)],
            cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform=='win32' else 0)
        try:
            with httpx.Client(base_url=f'http://127.0.0.1:{port}',timeout=90,trust_env=False) as client:
                for _ in range(80):
                    try:
                        response = client.get('/health')
                        response.raise_for_status()
                        break
                    except httpx.HTTPError:
                        if proc.poll() is not None:
                            raise RuntimeError('API exited; inspect data/processed/m1a/http.log')
                        time.sleep(.1)
                else:
                    raise RuntimeError('API readiness timeout')
                health = response.json()
                assert all(health[key]['ready'] for key in ('routing','poi_index','dem')),health
                results = []
                for case in cases:
                    selected,searches = {},[]
                    for side in ('origin','destination'):
                        start = time.perf_counter()
                        response = client.get('/api/v1/geocode',params=dict(q=case[side]['q'],limit=8))
                        response.raise_for_status()
                        results_found = response.json()['results']
                        location = next(x for x in results_found if x['id']==case[side]['osm_id'])
                        assert location['source']=='local_osm' and location['crs']=='EPSG:4326'
                        selected[side] = {k:location[k] for k in ('lon','lat','name')}
                        searches.append(dict(query=case[side]['q'],selected=location,
                                             elapsed_ms=(time.perf_counter()-start)*1000))
                    start = time.perf_counter()
                    response = client.post('/api/v1/plan',json=dict(selected,alternatives=True))
                    assert response.status_code==200,response.text
                    response_body = response.json()
                    elapsed = (time.perf_counter()-start)*1000
                    records = []
                    for r in response_body['candidates']:
                        identity = r['route_version_id']
                        stored = client.get('/api/v1/routes/'+identity)
                        stored.raise_for_status()
                        assert stored.json()=={k:v for k,v in r.items() if k!='gpx_url'}
                        download = client.get(r['gpx_url'])
                        download.raise_for_status()
                        assert download.headers['x-route-version']==identity
                        assert 'application/gpx+xml' in download.headers['content-type']
                        metrics = verify_gpx(download.content,stored.json())
                        (output/(identity+'.gpx')).write_bytes(download.content)
                        records.append(dict(route_version_id=identity,summary=r['summary'],climbs=r['climbs'],
                            delta_vs_primary=r['delta_vs_primary'],surface_summary=r['surface_summary'],
                            uncertain_segments=r['uncertain_segments'],snap_distances_m=r['snap_distances_m'],**metrics))
                    if case['id']=='M1A-02':
                        assert any(c['length_m']>=750 for r in records for c in r['climbs'])
                    if case['id']=='M1A-03':
                        assert any(s['reason']=='bridge' for r in records for s in r['uncertain_segments'])
                    results.append(dict(**case,searches=searches,plan_ms=elapsed,
                        routing_engine=response_body['routing_engine'],candidates=records))
                    print(json.dumps(dict(case=case['id'],status='PASS',candidates=len(records),plan_ms=elapsed)),flush=True)
                assert client.get('/api/v1/routes/v1-'+'0'*24+'/gpx').status_code==404
                report = dict(status='PASS',measured_at=datetime.now(timezone.utc).isoformat(),
                              analysis_params_version=health['analysis_params_version'],
                              routing=health['routing'],poi_index=health['poi_index'],dem=health['dem'],cases=results)
                (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
                print(json.dumps(dict(status='PASS',cases=len(results),gpx_files=sum(len(r['candidates']) for r in results))))
        finally:
            proc.terminate(); proc.wait(timeout=15)


if __name__ == '__main__':
    main()
