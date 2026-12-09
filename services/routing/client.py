"""GraphHopper boundary: WGS84, path details, meaningful alternatives only."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import time
import httpx
import yaml
from services.routing.rules import EXCLUDED_WAYS, RULES
from services.elevation.core import distances, GEOD

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_URL = 'http://127.0.0.1:8989'
STRATEGY_LABELS = {
    'balanced': '综合推荐',
    'less_climb': '少爬坡优先',
    'greenway': '绿道休闲',
}
STRATEGIES = tuple(STRATEGY_LABELS)
def configured_profiles():
    config = yaml.safe_load((ROOT/'services/routing/config.yml').read_text(encoding='utf-8'))
    return {profile['name'] for profile in config['graphhopper']['profiles']}


def current_graph(info):
    """Successive cost models share profile names; bind readiness to the actual import."""
    properties = ROOT/'data/processed/shenzhen-m2d-gh/properties.txt'
    try:
        with properties.open(encoding='utf-8') as file:
            return any(line.rstrip() == 'datareader.import.date='+str(info.get('import_date')) for line in file)
    except OSError:
        return False


UNPAVED = set('unpaved dirt mud ground gravel grass sand compacted fine_gravel pebblestone'.split())
REGULAR = set('primary secondary tertiary residential unclassified service living_street cycleway'.split())


def access_warnings(details):
    ways = {way for _, _, way in details.get('osm_way_id', ())}
    warnings = [rule['reason'] for rule in RULES if rule['action'] == 'warn' and ways.intersection(rule['way_ids'])]
    if any(str(surface).lower() in UNPAVED for _, _, surface in details.get('surface', ())):
        warnings.append('含 OSM 标记的非铺装路段。')
    streets = {v for _, _, v in details.get('street_name', ())}
    if {'盘山路', '梧桐山南路', '盐梅路'} <= streets:
        warnings.append('盐田港沿岸的骑行通道在当前路网缺少已核实的连续连接，本候选向内陆山地绕行。请核对全程距离和已知爬升。')
    if '葵坝公路' in streets and '坪山金田路' in streets:
        warnings.append('坪山至大鹏绕经小桂方向。金龟隧道及快速路主道受限，尚未核实贯通的可骑辅道；沿途部分路面未标。')
    return warnings


class RoutingError(Exception):
    def __init__(self,message,status=503):
        super().__init__(message)
        self.status = status


def request_path(get, url, params, **options):
    """Retry a landmark component mismatch on the identical directed graph."""
    result = get(url, params=params, **options)
    if result.status_code == 400 and 'Different subnetworks' in result.text:
        return get(url, params=[*params, ('lm.disable','true')], **options)
    return result


def intervals(details,d):
    out = []
    for start,end,value in details:
        if not (0 <= start <= end < len(d)):
            raise RoutingError('Invalid routing path-detail indices',502)
        if str(value).lower() in {'bridge','tunnel'} and d[end]>d[start]:
            out.append(dict(start_m=d[start],end_m=d[end],reason=value.lower(),
                            treatment='omit elevation and break grade',source='GraphHopper road_environment'))
    return out


def surfaces(details,d,segments=None):
    lengths = {}
    covered = 0.0
    previous = 0
    for start,end,value in details:
        if not 0 <= previous <= start <= end < len(d):
            raise RoutingError('Invalid surface path-detail indices',502)
        previous = end
        key = str(value).lower() if value else 'unknown'
        if key in {'missing','other'}:
            key = 'unknown'
        length = d[end]-d[start]
        lengths[key] = lengths.get(key,0)+length
        covered += length
    lengths['unknown'] = lengths.get('unknown',0)+max(0,d[-1]-covered)
    if segments is None:
        segments = road_segments({'surface': details}, d)
    risk = dict(confirmed_paved=0., unknown_regular_road=0., unknown_high_risk=0., confirmed_unpaved_or_rough=0.)
    for segment in segments:
        surface = (segment['surface'] or 'missing').lower()
        if surface in {'asphalt','concrete','paved'}:
            tier = 'confirmed_paved'
        elif surface in UNPAVED | {'cobblestone','sett','paving_stones','wood'}:
            tier = 'confirmed_unpaved_or_rough'
        else:
            tier = 'unknown_regular_road' if segment['road_class'] in REGULAR else 'unknown_high_risk'
        risk[tier] += segment['end_m'] - segment['start_m']
    return dict(risk_distance_m=risk, by_surface=[dict(surface=k,distance_m=v,fraction=v/d[-1]) for k,v in sorted(lengths.items())],
                unknown_fraction=lengths['unknown']/d[-1],note='OSM tags only; unknown is not paved')


def road_segments(details,d):
    """Distance-based intervals survive elevation resampling; GH indices do not."""
    keys = ('street_name','road_class','surface')
    boundaries = {0,len(d)-1}
    for key in keys:
        previous = 0
        for start,end,_ in details.get(key,[]):
            if not 0 <= previous <= start <= end < len(d):
                raise RoutingError('Invalid road detail indices',502)
            previous = end
            boundaries.update((start,end))
    cursors = dict.fromkeys(keys,0)
    out = []
    for a,b in zip(sorted(boundaries),sorted(boundaries)[1:]):
        if d[b]<=d[a]: continue
        segment = dict(start_m=d[a],end_m=d[b])
        for key in keys:
            rows = details.get(key,[])
            while cursors[key]<len(rows) and rows[cursors[key]][1]<=a:
                cursors[key] += 1
            row = rows[cursors[key]] if cursors[key]<len(rows) else None
            value = row[2] if row and row[0]<=a<row[1] else None
            segment[key] = value if value not in ('','missing','MISSING') else None
        out.append(segment)
    return out


def edge_lengths(geometry):
    result = {}
    for a,b in zip(geometry,geometry[1:]):
        key = tuple(sorted((tuple(round(v,5) for v in a),tuple(round(v,5) for v in b))))
        result[key] = result.get(key,0)+GEOD.inv(*a,*b)[2]
    return result


def equivalent_route(candidate, accepted):
    edges = edge_lengths(candidate['geometry_wgs84'])
    length = sum(edges.values())
    for route in accepted:
        other = edge_lengths(route['geometry_wgs84'])
        shared = sum(min(v,other.get(k,0)) for k,v in edges.items())
        shorter = min(length,sum(other.values()))
        if shorter <= 0 or shared/shorter >= .90 or length-shared < max(300,length*.05):
            return route
    return None


def distinct(candidate,accepted):
    return equivalent_route(candidate, accepted) is None


class RoutingClient:
    def __init__(self,url=None):
        self.url = url or os.getenv('BIKE_ROUTING_URL',DEFAULT_URL)

    def status(self):
        try:
            response = httpx.get(self.url+'/info',timeout=.75,trust_env=False)
            response.raise_for_status()
            info = response.json()
            profiles = info.get('profiles', [])
            return dict(ready=info.get('elevation') is True
                        and 'urban_density' in info.get('encoded_values', {})
                        and current_graph(info)
                        and configured_profiles() == {p['name'] for p in profiles},
                        engine='GraphHopper',version=info.get('version'),profiles=profiles)
        except (httpx.HTTPError,ValueError,AttributeError,TypeError,KeyError):
            return dict(ready=False,engine='GraphHopper')

    def route(self, points, alternatives=True, strategies=None, avoid_unpaved=False):
        requested = tuple(s for s in STRATEGIES if s in strategies) if strategies is not None else (
            STRATEGIES if alternatives else ('balanced',)
        )
        if not requested:
            raise RoutingError('Select at least one bicycle strategy', 422)
        if not self.status()['ready']:
            raise RoutingError('Active GraphHopper graph or profiles do not match this planner, or the engine is unavailable')

        started = time.perf_counter()
        accepted, failures, errors = [], {}, []
        with ThreadPoolExecutor(max_workers=len(requested)) as pool:
            pending = {s: pool.submit(self._query, points, s, avoid_unpaved=avoid_unpaved) for s in requested}
            # Stable order regardless of which profile returns first.
            for strategy, future in pending.items():
                try:
                    sample = future.result()[0]
                except RoutingError as exc:
                    failures[strategy] = dict(status=exc.status, message=str(exc))
                    errors.append(exc)
                    continue
                existing = equivalent_route(sample, accepted)
                if existing is not None:
                    existing['strategy_tags'].append(strategy)
                else:
                    sample.update(strategy=strategy, strategy_label=STRATEGY_LABELS[strategy],
                                  strategy_tags=[strategy])
                    accepted.append(sample)

        if not accepted:
            raise next((error for error in errors if error.status != 422), errors[0])
        if (alternatives and len(points) == 2 and len(accepted) < 3
                and 'balanced' in requested and 'balanced' not in failures):
            try:
                extra = self._query(points, 'balanced', alternative=True, avoid_unpaved=avoid_unpaved)
            except RoutingError as exc:
                failures['alternative'] = dict(status=exc.status, message=str(exc))
            else:
                for sample in extra:
                    if distinct(sample, accepted):
                        sample.update(strategy='alternative', strategy_label='备选路线', strategy_tags=['alternative'])
                        accepted.append(sample)
                        if len(accepted) == 3:
                            break
        return accepted, dict(engine='GraphHopper',version=accepted[0]['source']['version'],ready=True,
                              elapsed_ms=(time.perf_counter()-started)*1000,
                              strategies_requested=list(requested), strategy_failures=failures,
                              alternatives_requested=alternatives, alternatives_supported=True)

    def _query(self, points, strategy, alternative=False, avoid_unpaved=False):
        prefix = "road_bike" if avoid_unpaved else "bike"
        params = [('profile',f'{prefix}_{strategy}'),('points_encoded','false'),('instructions','false'),
                  ('calc_points','true'),('way_point_max_distance','0')]
        params += [('point',f"{p['lat']},{p['lon']}") for p in points]
        params += [('details',d) for d in ('road_environment','road_class','surface','smoothness','street_name','osm_way_id')]
        if alternative:
            params += [('algorithm','alternative_route'),('alternative_route.max_paths','3')]
        try:
            response = request_path(httpx.get,self.url+'/route',params,timeout=35,trust_env=False)
        except httpx.HTTPError as exc:
            raise RoutingError('Local routing service unavailable') from exc
        if response.status_code != 200:
            raise RoutingError('No bicycle route found for these points' if response.status_code==400 else 'Routing engine failed',
                               422 if response.status_code==400 else 502)
        try:
            body = response.json()
            manifest = json.loads((ROOT/'data/processed/routing-manifest-m2d.json').read_text(encoding='utf-8'))
            graph_inputs = json.loads((ROOT/'data/processed/m2d-graph-input-signature.json').read_text(encoding='utf-8'))
            if graph_inputs.get('data/processed/shenzhen-m2d-bike.osm.pbf') != manifest['bike_extract']['sha256']:
                raise RoutingError('Routing graph and OSM manifest differ; rebuild/restart GraphHopper')
            accepted = []
            for path in body['paths']:
                g = [p[:2] for p in path['points']['coordinates']]
                if any(not (113.70 <= p[0] <= 114.68 and 22.40 <= p[1] <= 22.90) for p in g):
                    continue
                d = distances(g)
                if len(g)<2 or d[-1]<=0:
                    continue
                details = path['details']
                if not {'road_environment', 'road_class', 'osm_way_id','surface'} <= details.keys():
                    raise RoutingError('Routing response lacks required access/structure details',502)
                if any(way in EXCLUDED_WAYS for _,_,way in details['osm_way_id']):
                    raise RoutingError('Routing response includes a locally excluded way; check the graph build',502)
                if any(str(v).lower() in {'motorway','trunk','steps'} for _,_,v in details['road_class']) or any(str(v).lower()=='ferry' for _,_,v in details['road_environment']):
                    raise RoutingError('Routing response violates bicycle model',502)
                snapped = [p[:2] for p in path['snapped_waypoints']['coordinates']]
                if len(snapped)!=len(points):
                    raise RoutingError('Routing response lost a waypoint',502)
                snap_m = [GEOD.inv(p['lon'],p['lat'],*s[:2])[2] for p,s in zip(points,snapped)]
                if max(snap_m)>500:
                    raise RoutingError('A location is over 500 m from a permitted bicycle road; choose a closer point',422)
                segments = road_segments(details, d)
                if avoid_unpaved and any(r['surface'] in UNPAVED for r in segments):
                    raise RoutingError('Strict profile returned explicitly unpaved road', 502)
                sample = dict(avoid_unpaved=avoid_unpaved, name=f"{points[0].get('name') or '起点'} → {points[-1].get('name') or '终点'}",
                    crs='EPSG:4326',direction='origin-to-destination',geometry_wgs84=g,
                    uncertain_segments=intervals(details['road_environment'],d),
                    surface_summary=surfaces(details.get('surface',[]),d,segments),
                    requested_points=points,snapped_waypoints=snapped,snap_distances_m=snap_m,
                    source=dict(engine='GraphHopper',version=manifest['graphhopper_version'],
                                osm_sha256=manifest['signature']['source_sha256'],
                                extract_sha256=manifest['bike_extract']['sha256'],
                                graph_inputs=graph_inputs,
                                access_policy=manifest['signature']['policy'],
                                attribution=manifest['attribution']),
                    data_updated_at=dict(osm=manifest['data_timestamp']),
                    export_rights=dict(gpx=True,license='OSM ODbL 1.0'),
                    routing_details=details,
                    road_segments=segments,
                    access_warnings=access_warnings(details),
                    routing_note='OSM bicycle access model; obey temporary signs.')
                if distinct(sample,accepted):
                    accepted.append(sample)
            if not accepted:
                raise RoutingError('No connected bicycle route',422)
            return accepted
        except (KeyError,ValueError,IndexError,OSError) as exc:
            raise RoutingError('Invalid routing response or missing data manifest',502) from exc
