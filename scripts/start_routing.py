"""Start native GraphHopper; record observed readiness time and process RSS.

--measure-only stops after readiness (cold/warm benchmark). Default stays alive.
"""
import argparse
from ipaddress import ip_address
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import urlopen
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from scripts.setup_shenzhen_routing import GH_VERSION, digest, prepare_elevation
import psutil


def java_executable():
    # Oracle's javapath launcher spawns a JVM child on Windows. Resolve java.home
    # so memory measurements and lifecycle target the JVM, not the 10 MB shim.
    probe = subprocess.run(['java','-XshowSettings:properties','-version'],capture_output=True,text=True,check=True)
    for line in probe.stderr.splitlines():
        if line.strip().startswith('java.home ='):
            return str(Path(line.split('=',1)[1].strip())/'bin'/('java.exe' if os.name=='nt' else 'java'))
    raise RuntimeError('Cannot resolve native java.home')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--measure-only',action='store_true')
    parser.add_argument('--heap',default='2g')
    parser.add_argument('--port',type=int,default=8989,help='Loopback HTTP port. Admin uses port + 1.')
    args = parser.parse_args()
    graph = ROOT/'data/processed/shenzhen-m2d-gh'
    config = ROOT/'services/routing/config.yml'
    models = sorted((ROOT/'services/routing/custom_models').glob('*.json'))
    pbf = ROOT/'data/processed/shenzhen-m2d-bike.osm.pbf'
    if not pbf.is_file():
        raise SystemExit('Run scripts/setup_shenzhen_routing.py to prepare the M2 bicycle extract first.')
    jar = ROOT/f'data/raw/graphhopper/graphhopper-web-{GH_VERSION}.jar'
    elevation = prepare_elevation(ROOT/'data/raw', ROOT/'data/processed/gh-elevation')
    signature = {p.relative_to(ROOT).as_posix():digest(p) for p in (config,*models,pbf,jar,*elevation)}
    stamp = ROOT/'data/processed/m2d-graph-input-signature.json'
    warm = (graph/'properties').exists()
    previous = {k.replace('\\','/'):v for k,v in json.loads(stamp.read_text()).items()} if stamp.exists() else {}
    if warm and previous != signature:
        raise SystemExit(f'Graph inputs changed. Move {graph} to an archival directory, then rebuild.')
    url = f'http://127.0.0.1:{args.port}'
    try:
        with urlopen(url+'/info',timeout=1):
            raise SystemExit(f'Port {args.port} already serves GraphHopper; stop it or use another port.')
    except OSError:
        pass
    log_path = ROOT/'data/processed'/('m2d-routing-warm.log' if warm else 'm2d-routing-cold.log')
    started = time.perf_counter()
    with log_path.open('w',encoding='utf-8') as log:
        proc = subprocess.Popen([java_executable(),'-Xms256m',f'-Xmx{args.heap}',
            f'-Ddw.server.application_connectors[0].port={args.port}',
            f'-Ddw.server.admin_connectors[0].port={args.port+1}',
            '-Dhttp.proxyHost=127.0.0.1','-Dhttp.proxyPort=9',
            '-Dhttps.proxyHost=127.0.0.1','-Dhttps.proxyPort=9',
            '-jar',str(jar),'server',str(config)],
            cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform=='win32' else 0)
        peak = 0
        network_samples = 0
        observed_egress = set()
        monitor = psutil.Process(proc.pid)
        try:
            while time.perf_counter()-started < 1200:
                if proc.poll() is not None:
                    raise RuntimeError(f'GraphHopper exited {proc.returncode}; inspect {log_path}')
                peak = max(peak,monitor.memory_info().rss)
                for connection in monitor.net_connections(kind='inet'):
                    peer = connection.raddr
                    if peer and (not ip_address(peer.ip).is_loopback or peer.port == 9):
                        observed_egress.add(f'{peer.ip}:{peer.port}')
                network_samples += 1
                try:
                    with urlopen(url+'/info',timeout=.5) as response:
                        info = json.load(response)
                    break
                except OSError:
                    time.sleep(.25)
            else:
                raise TimeoutError('GraphHopper startup exceeded 1200 seconds')
            ready_rss = monitor.memory_info().rss
            record = dict(mode='warm' if warm else 'cold',ready_seconds=time.perf_counter()-started,
                          peak_sampled_rss_bytes=max(peak,ready_rss),ready_rss_bytes=ready_rss,
                          network_samples=network_samples, observed_egress=sorted(observed_egress),
                          heap_limit=args.heap,pid=proc.pid,graphhopper_version=GH_VERSION,
                          measured_at=datetime.now(timezone.utc).isoformat(),info=info)
            if not info.get('elevation') or not {'average_slope','max_slope'} <= info.get('encoded_values', {}).keys():
                raise RuntimeError('GraphHopper did not load the elevation-aware graph')
            temporary_stamp = stamp.with_suffix('.part')
            temporary_stamp.write_text(json.dumps(signature,indent=2),encoding='utf-8')
            temporary_stamp.replace(stamp)
            with (ROOT/'data/processed/m2-routing-startups.jsonl').open('a',encoding='utf-8') as out:
                out.write(json.dumps(record)+'\n')
            print(json.dumps(record,ensure_ascii=True),flush=True)
            if not args.measure_only:
                print(f'Routing ready at {url}; Ctrl+C stops the server.',flush=True)
                proc.wait()
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=20)


if __name__ == '__main__':
    main()
