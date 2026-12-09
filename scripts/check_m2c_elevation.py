"""Compare two elevation implementations on frozen WGS84 geometry and masks."""
from contextlib import ExitStack, closing
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.run_routing_benchmark import DATA, load_cases, write_json
from services.api.planning import dem_manifest
from services.elevation import core
from services.routing.client import intervals


def metrics(module, d, raw, flags, lo, hi):
    z = module.process(d, [v if ok else None for v, ok in zip(raw, flags)])
    local = [v for t,v in zip(d, raw) if lo <= t <= hi and v is not None]
    return dict(ascent=module.ascent_hysteresis(z)[0], peak=module.steepest(d,z,0,d[-1]),
                local_peak=module.steepest(d,z,lo,hi), local_grade=module.grade_at(d,z,lo,hi),
                jump=max((abs(y-x) for x,y in zip(local,local[1:])), default=None),
                climbs=module.climbs(d,z))


def main():
    history = ROOT/'data/processed/m0'
    m2 = json.loads((ROOT/'data/processed/m2/http-report.json').read_text(encoding='utf-8'))
    ids = ['v1-0f5b8c8216a973b4533f74c8', *[case['candidates'][0]['id'] for case in m2['cases']]]
    tiles = [ROOT/t['file'] for t in dem_manifest()]
    rows = []
    with ExitStack() as stack:
        tmp = Path(stack.enter_context(tempfile.TemporaryDirectory()))/'old.py'
        tmp.write_bytes(subprocess.check_output(['git','show','783d400:services/elevation/core.py'],cwd=ROOT))
        spec = importlib.util.spec_from_file_location('old_elevation',tmp)
        old = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(old)
        assert old.VERSION == 'm1-v0.2' and core.VERSION == 'm1-v0.3'
        old_dem = stack.enter_context(closing(old.DEM(tiles)))
        new_dem = stack.enter_context(closing(core.DEM(tiles)))
        for identity in ids:
            r = json.loads((history/(identity+'.json')).read_text(encoding='utf-8'))
            d = r['cumulative_distance']
            flags = [f=='valid' for f in r['elevation_validity']]
            lo,hi = (7400,7850) if identity=='v1-dc160e1231b60ffe8cb2f9ac' else (0,d[-1])
            before = metrics(old,d,r['elevation_raw'],flags,lo,hi)
            after = metrics(core,d,new_dem(r['geometry_wgs84']),flags,lo,hi)
            assert abs(before['ascent']-r['summary']['known_ascent_m']) < 1e-6
            rows.append(dict(id=identity,name=r['name'],before=before,after=after))
        for case in load_cases():
            p = DATA/'gh-before/paths'/(case['id']+'-road_bike_balanced.json')
            path = json.loads(p.read_text(encoding='utf-8'))
            g = [p[:2] for p in path['points']['coordinates']]
            gaps = intervals(path['details']['road_environment'],core.distances(g))
            g,d = core.resample(g,gaps)
            flags = [not any(s['start_m'] <= t <= s['end_m'] for s in gaps) for t in d]
            rows.append(dict(id=case['id'],name=case['scenario'],
                             before=metrics(old,d,old_dem(g),flags,0,d[-1]),
                             after=metrics(core,d,new_dem(g),flags,0,d[-1])))
    write_json(DATA/'fixed-elevation.json',rows)
    print(f'{len(rows)} frozen geometry comparisons')


if __name__ == '__main__':
    main()
