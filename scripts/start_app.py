"""One command: native routing + same-origin LAN app. Stop only owned processes."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import httpx
import psutil
from services.routing.client import DEFAULT_URL, RoutingClient, configured_profiles


def routing_ready():
    return RoutingClient().status()['ready']


def project_listener(port):
    """Accept only the listening JVM for this checkout and our recorded launch."""
    from scripts.setup_shenzhen_routing import GH_VERSION
    from datetime import datetime
    jar = ROOT/f'data/raw/graphhopper/graphhopper-web-{GH_VERSION}.jar'
    config = ROOT/'services/routing/config.yml'
    for conn in psutil.net_connections(kind='tcp'):
        if conn.status != psutil.CONN_LISTEN or conn.laddr.port != port or not conn.pid:
            continue
        try:
            proc = psutil.Process(conn.pid)
            argv = proc.cmdline()
            if (proc.name().lower() not in ('java','java.exe') or
                    argv[-4:] != ['-jar',str(jar),'server',str(config)]):
                continue
            for log in (ROOT/'data/processed').glob('*routing-startups.jsonl'):
                for line in reversed(log.read_text(encoding='utf-8').splitlines()):
                    event = json.loads(line)
                    if event['pid'] == proc.pid and abs(datetime.fromisoformat(event['measured_at']).timestamp()
                            - event['ready_seconds'] - proc.create_time()) < 5:
                        return proc
        except (psutil.Error, ValueError, KeyError, OSError):
            continue
    return None


def prepare_routing(restart=False):
    url = os.getenv('BIKE_ROUTING_URL', DEFAULT_URL)
    status = RoutingClient(url).status()
    if url != DEFAULT_URL:
        if restart or not status['ready']:
            raise RuntimeError(f'Check profiles at {url}/info. --restart-routing applies only to {DEFAULT_URL}.')
        return True
    with socket.socket() as probe:
        probe.settimeout(.5)
        occupied = probe.connect_ex(('127.0.0.1',8989)) == 0
    if not occupied:
        return False
    if status['ready'] and not restart:
        return True
    owner = project_listener(8989)
    if restart and owner:
        owner.terminate()
        owner.wait(timeout=20)
        return False
    expected = sorted(configured_profiles())
    observed = status.get('profiles', [])
    hint = ('Stop this project engine with Ctrl+C in its launcher or run scripts/start_app.py --restart-routing.'
            if owner else 'Stop the listener in its own console (Ctrl+C); ownership could not be verified.')
    raise RuntimeError(f'Port 8989 occupied: expected {expected}, observed {observed}. {hint}')


def lan_addresses(adapters):
    """Prefer physical WLAN, then physical Ethernet; reject virtual/benchmark IPs."""
    candidates = []
    for adapter in adapters:
        name = str(adapter.get('Name',''))
        description = str(adapter.get('Description',''))
        combined = (name+' '+description).lower()
        if any(x in combined for x in ('loopback','vethernet','virtual','vmware','hyper-v','docker','wsl','tun','tap','vpn','clash','tailscale')):
            continue
        if adapter.get('Physical') is False:
            continue
        for address in adapter.get('Addresses',[]):
            try:
                ip = ipaddress.IPv4Address(address)
            except ipaddress.AddressValueError:
                continue
            if ip.is_loopback or ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip in ipaddress.IPv4Network('198.18.0.0/15'):
                continue
            if not any(ip in ipaddress.IPv4Network(network) for network in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
                continue
            wireless = any(x in combined for x in ('wi-fi','wifi','wlan','wireless','无线'))
            candidates.append((0 if wireless else 1,name,str(ip)))
    return sorted(set(candidates))


def discover_lan():
    if sys.platform=='win32':
        command = '''[Console]::OutputEncoding=[System.Text.Encoding]::UTF8;
        $adapters = @(Get-NetAdapter -Physical | Where-Object Status -eq 'Up' | ForEach-Object {
          [PSCustomObject]@{Name=$_.Name; Description=$_.InterfaceDescription; Physical=$true;
          Addresses=@(Get-NetIPAddress -InterfaceIndex $_.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty IPAddress)}
        }); ConvertTo-Json -InputObject $adapters -Depth 4 -Compress'''
        try:
            result = subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',command],capture_output=True,encoding='utf-8-sig',timeout=15,check=True,
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            return lan_addresses(json.loads(result.stdout))
        except (subprocess.SubprocessError,ValueError):
            pass
    addresses,stats = psutil.net_if_addrs(),psutil.net_if_stats()
    return lan_addresses([dict(Name=name,Addresses=[a.address for a in values if a.family==socket.AF_INET])
                          for name,values in addresses.items() if stats.get(name) and stats[name].isup])


def stop_tree(proc):
    if proc.poll() is not None:
        return
    try:
        parent = psutil.Process(proc.pid)
        processes = parent.children(recursive=True)+[parent]
        for p in reversed(processes):
            try: p.terminate()
            except psutil.NoSuchProcess: pass
        _,alive = psutil.wait_procs(processes,timeout=8)
        for p in alive:
            try: p.kill()
            except psutil.NoSuchProcess: pass
    except psutil.NoSuchProcess:
        pass
    proc.wait(timeout=10)


def spawn(args,log):
    return subprocess.Popen(args,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
                            creationflags=subprocess.CREATE_NO_WINDOW if sys.platform=='win32' else 0)


def main():
    if hasattr(sys.stdout,'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser()
    parser.add_argument('--port',type=int,default=8000)
    parser.add_argument('--check',action='store_true',help='Start, verify readiness, print URLs, then cleanly stop owned processes')
    parser.add_argument('--restart-routing', action='store_true', help='Restart the verified project JVM on port 8989')
    args = parser.parse_args()
    if not (ROOT/'apps/web/dist/index.html').is_file():
        raise SystemExit('Frontend missing. Run: cd apps/web; npm ci; npm run build')
    # Fail before starting routing if another app already occupies the API port.
    with socket.socket() as sock:
        try: sock.bind(('0.0.0.0',args.port))
        except OSError: raise SystemExit(f'Port {args.port} is occupied. Stop that service or use --port.')
    logs = ROOT/'data/processed/m1b'; logs.mkdir(parents=True,exist_ok=True)
    routing = api = None
    with (logs/'routing-launcher.log').open('w',encoding='utf-8') as routing_log, (logs/'api.log').open('w',encoding='utf-8') as api_log:
        try:
            if prepare_routing(args.restart_routing):
                print(f"Reusing GraphHopper at {os.getenv('BIKE_ROUTING_URL', DEFAULT_URL)}.",flush=True)
            elif os.getenv('BIKE_ROUTING_URL', DEFAULT_URL) != DEFAULT_URL:
                raise RuntimeError('Configured BIKE_ROUTING_URL has no ready M2 GraphHopper')
            else:
                print('Starting GraphHopper...',flush=True)
                routing = spawn([sys.executable,'scripts/start_routing.py'],routing_log)
                deadline = time.monotonic()+1200
                while not routing_ready():
                    if routing.poll() is not None: raise RuntimeError('Routing startup failed. Inspect data/processed/m1b/routing-launcher.log')
                    if time.monotonic()>deadline: raise TimeoutError('Routing startup timed out')
                    time.sleep(.25)
            api = spawn([sys.executable,'-m','uvicorn','services.api.app:app','--host','0.0.0.0','--port',str(args.port)],api_log)
            deadline = time.monotonic()+30
            while True:
                try:
                    response = httpx.get(f'http://127.0.0.1:{args.port}/health',
                                         params={'include_routes': False},timeout=2,trust_env=False)
                    response.raise_for_status(); health = response.json(); break
                except (httpx.HTTPError,ValueError):
                    if api.poll() is not None or time.monotonic()>deadline: raise RuntimeError('API startup failed. Inspect data/processed/m1b/api.log')
                    time.sleep(.2)
            missing = [k for k in ('routing','poi_index','dem') if not health.get(k,{}).get('ready')]
            if missing: raise RuntimeError('Dependencies not ready: '+', '.join(missing))
            print(f'Local: http://127.0.0.1:{args.port}/',flush=True)
            for _,name,ip in discover_lan():
                print(f'手机访问地址: http://{ip}:{args.port}/ ({name})',flush=True)
            print('Same Wi-Fi required. Ctrl+C stops owned services. Logs: data/processed/m1b/',flush=True)
            if args.check: return
            while api.poll() is None:
                if routing is not None and routing.poll() is not None: raise RuntimeError('Routing service exited')
                time.sleep(.5)
            raise RuntimeError('API service exited')
        except KeyboardInterrupt:
            print('\nStopping owned services...',flush=True)
        finally:
            if api is not None: stop_tree(api)
            if routing is not None: stop_tree(routing)


if __name__=='__main__':
    main()
