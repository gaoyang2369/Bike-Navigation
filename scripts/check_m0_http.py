"""Real HTTP smoke test on loopback; synthetic data requires --synthetic-test."""
import json
import argparse
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--synthetic-test',action='store_true')
    args = parser.parse_args()
    directory = 'data/processed/synthetic-test' if args.synthetic_test else 'data/processed/m0'
    report = json.loads((ROOT/directory/'report.json').read_text(encoding='utf-8'))
    with socket.socket() as s:
        s.bind(('127.0.0.1',0))
        port = s.getsockname()[1]
    code = f"from services.api.app import create_app; import uvicorn; uvicorn.run(create_app({directory!r}),host='127.0.0.1',port={port})"
    proc = subprocess.Popen([sys.executable,'-c',code],cwd=ROOT,
                            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
    base = f'http://127.0.0.1:{port}'
    try:
        for _ in range(50):
            try:
                with urlopen(base+'/health',timeout=1) as response:
                    assert response.status == 200
                break
            except OSError:
                time.sleep(.1)
        else:
            raise RuntimeError('Server did not become ready')
        with urlopen(base+'/debug/m0') as response:
            assert report['route_version_id'] in response.read().decode()
        with urlopen(base+'/api/v1/routes/'+report['route_version_id']) as response:
            route = json.load(response)
            assert route['route_version_id'] == report['route_version_id']
            assert len(route['geometry_wgs84']) == report['points']
        with urlopen(base+'/api/v1/routes/'+report['route_version_id']+'/gpx') as response:
            blob = response.read()
            assert blob == Path(report['gpx']).read_bytes()
            assert response.headers['Content-Type'] == 'application/gpx+xml; charset=utf-8'
            print(json.dumps(dict(http='PASS',bytes=len(blob),content_type=response.headers['Content-Type'],
                                  content_disposition=response.headers['Content-Disposition'],mode=report['mode'])))
    finally:
        proc.terminate()
        proc.wait(timeout=10)


if __name__ == '__main__':
    main()
