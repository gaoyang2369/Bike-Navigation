"""Reproduce the loopback-only BRouter experiment; no production adapters."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing, contextmanager
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import httpx
import osmium
import psutil
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree
from scripts.run_routing_benchmark import DATA, checked_analysis, load_cases, write_json
from scripts.setup_shenzhen_routing import blocked, digest
from scripts.start_routing import java_executable
from services.api.planning import dem_manifest
from services.elevation.core import DEM, distances, GEOD
from services.routing.client import UNPAVED
from services.routing.rules import EXCLUDED_WAYS

EXP = ROOT/'data/processed/brouter-exp'
RELEASE = 'brouter-1.7.10'
ZIP_URL = 'https://github.com/abrensch/brouter/releases/download/v1.7.10/brouter-1.7.10.zip'
GRID_URL = 'https://brouter.de/brouter/segments4/E110_N20.rd5'
ZIP_SHA = '023fec3ba997758e8cd7ab9e1bae52e962af3f00b57683e3de86b84ffad01532'
GRID_SHA = '60f8e6943e6b2d9476979bcc3175c54386368b7b080aa72df2a7fc396dd932f0'


def prepare():
    for url, sha, path in [(ZIP_URL, ZIP_SHA, EXP/(RELEASE+'.zip')),
                           (GRID_URL, GRID_SHA, EXP/'segments4/E110_N20.rd5')]:
        path.parent.mkdir(parents=True,exist_ok=True)
        if not path.exists():
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
                part = Path(tmp.name)
            try:
                subprocess.run(['curl','-fLsS','--retry','2','--max-time','480','-o',str(part),url],check=True)
                if digest(part) != sha:
                    raise ValueError(f'Upstream input changed; this benchmark requires {sha} for {path.name}')
                part.replace(path)
            finally:
                part.unlink(missing_ok=True)
        if digest(path) != sha:
            raise ValueError(f'Benchmark input checksum mismatch: {path.name}')
    # Extract only the verified server JAR, lookup table and stock profile.
    install = EXP/RELEASE
    with zipfile.ZipFile(EXP/(RELEASE+'.zip')) as archive:
        for name in [RELEASE+'-all.jar','profiles2/lookups.dat','profiles2/fastbike.brf']:
            entry = next(n for n in archive.namelist() if n.endswith('/'+name) or n==name)
            target = install/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(archive.read(entry))
    profile = (install/'profiles2/fastbike.brf').read_text(encoding='utf-8')
    profile = profile.replace('assign uphillcost         = 0 ', 'assign uphillcost         = 100 ')
    guard = ('  switch surface=dirt|mud|earth|clay|ground|sand|grass|gravel|fine_gravel|pebblestone|compacted|unpaved 10000\n'
             '  switch highway=trunk|trunk_link|motorway|motorway_link|steps 10000\n'
             '  switch motorroad=yes 10000\n  switch not bikeaccess 10000\n')
    assert 'assign uphillcost         = 100 ' in profile and 'assign costfactor\n' in profile
    (install/'profiles2/road-climb.brf').write_text(profile.replace('assign costfactor\n','assign costfactor\n'+guard),encoding='utf-8')
    return install


@contextmanager
def server(port):
    install = prepare()
    with socket.socket() as probe:
        probe.bind(('127.0.0.1',port))
    with (EXP/'server.log').open('w',encoding='utf-8') as log:
        proc = subprocess.Popen([java_executable(),'-Xmx2g','-cp',str(install/(RELEASE+'-all.jar')),
            'btools.server.RouteServer',str(EXP/'segments4'),str(install/'profiles2'),'custom',
            str(port),'1','127.0.0.1'], cwd=EXP,stdout=log,stderr=subprocess.STDOUT)
        try:
            for _ in range(150):
                if proc.poll() is not None:
                    raise RuntimeError('BRouter startup failed; inspect '+str(EXP/'server.log'))
                with socket.socket() as probe:
                    if probe.connect_ex(('127.0.0.1',port)) == 0:
                        break
                time.sleep(.1)
            else:
                raise TimeoutError('BRouter readiness timeout')
            yield psutil.Process(proc.pid)
        finally:
            if proc.poll() is None:
                proc.terminate()
            proc.wait(timeout=15)


def request(client, case, profile):
    res = client.get('/brouter',params=dict(lonlats='|'.join(f"{p['lon']},{p['lat']}" for p in case['points']),
                                           profile=profile,alternativeidx=0,format='geojson'))
    if res.status_code != 200:
        raise ValueError(f'HTTP {res.status_code}: {res.text[:220]}')
    return res.json()['features'][0]


def collect(port, output):
    records = []
    cases = load_cases()
    with server(port) as proc, httpx.Client(base_url=f'http://127.0.0.1:{port}',trust_env=False,timeout=120) as client:
        for profile in ['fastbike','road-climb']:
            request(client,cases[0],profile)
        for i,case in enumerate(cases):
            modes = ['fastbike','road-climb']
            for profile in (modes if i%2==0 else modes[::-1]):
                row = dict(case=case['id'],split=case['split'],profile=profile)
                start = time.perf_counter()
                try:
                    feature = request(client,case,profile)
                    row.update(ms=(time.perf_counter()-start)*1000,rss_mb=proc.memory_info().rss/1e6)
                    write_json(output/'paths'/f"{case['id']}-{profile}.json",feature)
                except (ValueError,httpx.HTTPError) as exc:
                    row['error'] = str(exc)
                records.append(row)
    return records


def xy(lon, lat):
    # Local tangent approximation solely for metre-scale OSM matching.
    return ((lon-114)*102800, (lat-22.6)*110750)


class RoadAudit:
    """Match both engines' raw edges against the same unsimplified local OSM ways."""
    def __init__(self, pbf):
        self.ways, lines = [], []
        signals = {}
        processor = osmium.FileProcessor(pbf).with_locations().with_filter(osmium.filter.KeyFilter('highway'))
        for obj in processor:
            if obj.is_node() and obj.tags.get('highway') == 'traffic_signals':
                signals[obj.id] = Point(xy(obj.location.lon, obj.location.lat))
            if not obj.is_way() or len(obj.nodes) < 2:
                continue
            line = LineString([xy(n.lon,n.lat) for n in obj.nodes])
            t = dict(obj.tags)
            hazards = []
            if obj.id in EXCLUDED_WAYS:
                hazards.append('local_exclusion')
            if t['highway'] in ('trunk','trunk_link','motorway','motorway_link') or t.get('motorroad') == 'yes':
                hazards.append('motor_mainline')
            if t['highway'] == 'steps':
                hazards.append('steps')
            if t.get('bicycle') in ('no','private','dismount','use_sidepath'):
                hazards.append('bicycle_restriction')
            if blocked(t):
                hazards.append('local_access_policy')
            if t.get('surface') in UNPAVED | {'earth','clay'}:
                hazards.append('unpaved')
            structure = next((k for k in ('bridge','tunnel') if t.get(k) not in (None,'no')), None)
            signal_positions = [(n.ref,line.project(signals[n.ref])) for n in obj.nodes if n.ref in signals]
            self.ways.append((obj.id,structure,hazards,signal_positions,bool(t.get('surface'))))
            lines.append(line)
        self.index = STRtree(lines)

    def edge_matches(self, a, b):
        """Return way index and directed offsets for each geometrically plausible match."""
        mid = Point((a.x+b.x)/2,(a.y+b.y)/2)
        matches = []
        for j in self.index.query(mid,predicate='dwithin',distance=1.5):
            way = self.index.geometries[j]
            if max(way.distance(a),way.distance(b)) > 1.5:
                continue
            start, end = way.project(a), way.project(b)
            if abs(abs(end-start)-a.distance(b)) <= 2:
                matches.append((int(j),start,end))
        return matches

    def inspect(self, geometry):
        points = [Point(xy(*p)) for p in geometry]
        d = distances(geometry)
        risk, examples, signals, gaps = Counter(), defaultdict(set), set(), []
        untagged = 0.
        for i,(a,b) in enumerate(zip(points,points[1:])):
            length = d[i+1]-d[i]
            if length == 0:
                continue
            matches = self.edge_matches(a,b)
            reason = None
            if len(matches) != 1:
                reason = 'ambiguous' if matches else 'unmatched'
                risk[reason] += length
            else:
                j,start,end = matches[0]
                l,r = sorted((start,end))
                identity,reason,hazards,stops,tagged = self.ways[j]
                if not tagged:
                    untagged += length
                for risk_type in hazards:
                    risk[risk_type] += length
                    examples[risk_type].add(identity)
                signals.update(node for node,pos in stops if l-1.5 <= pos <= r+1.5)
            if reason:
                if gaps and gaps[-1]['reason'] == reason and gaps[-1]['end_m'] == d[i]:
                    gaps[-1]['end_m'] = d[i+1]
                else:
                    gaps.append(dict(start_m=d[i],end_m=d[i+1],reason=reason,
                                     treatment='omit elevation and break grade'))
        return gaps, dict(risk_m=dict(risk), example_ways={k:sorted(v) for k,v in examples.items()},
                          signals=len(signals), surface_untagged_m=untagged)


def compare(gh, output, port):
    records = collect(port, EXP)
    gh_report = json.loads((gh/'report.json').read_text(encoding='utf-8'))
    if gh_report['version'] != 'm1-v0.3' or 'urban_density' not in gh_report['engine']['encoded_values']:
        raise ValueError('Run the v0.3 GraphHopper benchmark first')
    records += gh_report['cases']
    cases = {c['id']:c for c in load_cases()}
    audit = RoadAudit(ROOT/'data/processed/shenzhen.osm.pbf')
    tiles = dem_manifest()
    local = json.loads((ROOT/'data/processed/routing-manifest-m2b.json').read_text(encoding='utf-8'))
    with closing(DEM([ROOT/t['file'] for t in tiles])) as dem:
        for row in records:
            if 'error' in row:
                continue
            br = row['profile'] in ('fastbike','road-climb')
            directory = EXP if br else gh
            path = json.loads((directory/'paths'/f"{row['case']}-{row['profile']}.json").read_text(encoding='utf-8'))
            coords = path['geometry' if br else 'points']['coordinates']
            g = [p[:2] for p in coords]
            gaps, metrics = audit.inspect(g)
            case = cases[row['case']]
            source = dict(engine='BRouter' if br else 'GraphHopper', profile=row['profile'],
                          version=RELEASE if br else gh_report['engine']['version'],
                          osm_date='2026-12-09 tile timestamp; exact edit cutoff unverified' if br else gh_report.get('osm_date', local['data_timestamp']),
                          input_sha256=GRID_SHA if br else gh_report.get('osm_sha256', local['bike_extract']['sha256']),
                          audit_sha256=local['extract']['sha256'], mask='OSM 1.5 m unique-way audit')
            if br:
                # Distance to engine geometry for every via, separately report actual endpoint offsets.
                line = LineString([xy(*p) for p in g])
                via = [line.distance(Point(xy(p['lon'],p['lat']))) for p in case['points'][1:-1]]
                endpoints = [GEOD.inv(p['lon'],p['lat'],*q)[2] for p,q in
                             ((case['points'][0],g[0]),(case['points'][-1],g[-1]))]
                row['snap_m'] = [endpoints[0],*via,endpoints[-1]]
                if max(row['snap_m']) > 500:
                    row['error'] = 'Requested point exceeds the production 500 m snap limit'
                    continue
            row['audit'] = metrics
            row['common_analysis'] = checked_analysis(g,gaps,case,source,dem,tiles,output)
    write_json(output/'comparison.json',dict(cases=records,grid_sha256=GRID_SHA,zip_sha256=ZIP_SHA))
    print(len(records), 'arms;', sum('common_analysis' in r for r in records), 'analyzed and XSD checked')
    if any('error' in r for r in records):
        raise SystemExit('Some routes failed; see the per-arm results')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--gh',type=Path,default=DATA/'gh-after')
    parser.add_argument('--output',type=Path,default=DATA/'comparison')
    parser.add_argument('--port',type=int,default=17777)
    args = parser.parse_args()
    compare(args.gh,args.output,args.port)
