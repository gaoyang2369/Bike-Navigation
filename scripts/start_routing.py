"""Start native GraphHopper; record observed readiness time and process RSS.

--measure-only stops after readiness (cold/warm benchmark). Default stays alive.
"""
import argparse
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
from scripts.setup_shenzhen_routing import GH_VERSION, digest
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
    args = parser.parse_args()
    graph = ROOT/'data/processed/shenzhen-bike-gh'
    config = ROOT/'services/routing/config.yml'
    model = ROOT/'services/routing/custom_models/shenzhen_bike.json'
    pbf = ROOT/'data/processed/shenzhen-bike.osm.pbf'
    signature = {p.relative_to(ROOT).as_posix():digest(p) for p in (config,model,pbf)}
    stamp = ROOT/'data/processed/graph-input-signature.json'
    warm = (graph/'properties').exists()
    previous = {k.replace('\\','/'):v for k,v in json.loads(stamp.read_text()).items()} if stamp.exists() else {}
    if warm and previous != signature:
        raise SystemExit('Graph inputs changed. Move data/processed/shenzhen-bike-gh to an archival directory, then rebuild.')
    try:
        with urlopen('http://127.0.0.1:8989/info',timeout=1):
            raise SystemExit('Port 8989 already serves GraphHopper; stop it before measuring another start.')
    except OSError:
        pass
    log_path = ROOT/'data/processed'/('routing-warm.log' if warm else 'routing-cold.log')
    started = time.perf_counter()
    with log_path.open('w',encoding='utf-8') as log:
        proc = subprocess.Popen([java_executable(),'-Xms256m',f'-Xmx{args.heap}','-jar',
            str(ROOT/f'data/raw/graphhopper/graphhopper-web-{GH_VERSION}.jar'),'server',str(config)],
            cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform=='win32' else 0)
        peak = 0
        monitor = psutil.Process(proc.pid)
        try:
            while time.perf_counter()-started < 1200:
                if proc.poll() is not None:
                    raise RuntimeError(f'GraphHopper exited {proc.returncode}; inspect {log_path}')
                peak = max(peak,monitor.memory_info().rss)
                try:
                    with urlopen('http://127.0.0.1:8989/info',timeout=.5) as response:
                        info = json.load(response)
                    break
                except OSError:
                    time.sleep(.25)
            else:
                raise TimeoutError('GraphHopper startup exceeded 1200 seconds')
            ready_rss = monitor.memory_info().rss
            record = dict(mode='warm' if warm else 'cold',ready_seconds=time.perf_counter()-started,
                          peak_sampled_rss_bytes=max(peak,ready_rss),ready_rss_bytes=ready_rss,
                          heap_limit=args.heap,pid=proc.pid,graphhopper_version=GH_VERSION,
                          measured_at=datetime.now(timezone.utc).isoformat(),info=info)
            stamp.write_text(json.dumps(signature,indent=2),encoding='utf-8')
            with (ROOT/'data/processed/routing-startups.jsonl').open('a',encoding='utf-8') as out:
                out.write(json.dumps(record)+'\n')
            print(json.dumps(record,ensure_ascii=True),flush=True)
            if not args.measure_only:
                print('Routing ready at http://127.0.0.1:8989; Ctrl+C stops the server.',flush=True)
                proc.wait()
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=20)


if __name__ == '__main__':
    main()
