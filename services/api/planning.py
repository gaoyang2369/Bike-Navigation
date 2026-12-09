"""Routing -> independent elevation -> immutable version storage."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import uuid
from services.elevation.core import DEM, analyze, identify
from services.routing.client import RoutingClient, RoutingError
from services.api import store

ROOT = Path(__file__).resolve().parents[2]


@lru_cache(maxsize=8)
def checked_digest(path,size,mtime):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def dem_manifest():
    manifest = json.loads((ROOT/'data/raw/m0-manifest.json').read_text(encoding='utf-8'))['dem']
    if len(manifest)!=2:
        raise ValueError('Both Shenzhen DEM tiles required')
    for t in manifest:
        p = ROOT/t['file']
        stat = p.stat()
        if checked_digest(str(p),stat.st_size,stat.st_mtime_ns)!=t['sha256']:
            raise ValueError('DEM checksum mismatch')
    return manifest


def dem_status():
    try:
        tiles = dem_manifest()
        return dict(ready=True,tiles=len(tiles),source='Copernicus DEM GLO-30',crs='EPSG:4326')
    except (OSError,ValueError,KeyError):
        return dict(ready=False,tiles=0)


class Planner:
    def __init__(self,routing=None):
        self.routing = routing or RoutingClient()

    def plan(self,request,directory):
        points = [request['origin'],*request.get('waypoints',[]),request['destination']]
        routing_options = {'strategies': request['strategies']} if request.get('strategies') is not None else {}
        routing_options["avoid_unpaved"] = request.get("avoid_unpaved", False)
        samples,engine = self.routing.route(points,request.get('alternatives',True),**routing_options)
        try:
            tiles = dem_manifest()
        except (OSError,ValueError,KeyError) as exc:
            raise RoutingError('Verified Shenzhen GLO-30 tiles not ready') from exc
        dem = DEM([ROOT/t['file'] for t in tiles])
        candidates = []
        request_id = str(uuid.uuid4())
        try:
            for sample in samples:
                sample['source']['dem'] = tiles
                sample['source']['attribution'] += ' | Copernicus DEM GLO-30 © DLR e.V. 2010-2014, © Airbus Defence and Space GmbH 2014-2018'
                sample['data_updated_at']['dem'] = [dict(sha256=t['sha256'],last_modified=t['last_modified']) for t in tiles]
                sample['planning_request_id'] = request_id
                route = analyze(sample,dem)
                primary = candidates[0]['summary'] if candidates else route['summary']
                route['delta_vs_primary'] = dict(distance_delta_m=route['summary']['distance_m']-primary['distance_m'],
                                                ascent_delta_m=route['summary']['known_ascent_m']-primary['known_ascent_m'])
                identify(route)
                # gpx_url is derived from the identity, not part of its hash.
                store.save(route,directory)
                candidates.append(route)
        finally:
            dem.close()
        return dict(candidates=[dict(r,gpx_url=f"/api/v1/routes/{r['route_version_id']}/gpx") for r in candidates],
                    routing_engine=engine,attribution=candidates[0]['source']['attribution'])
