"""GraphHopper boundary: WGS84, path details, meaningful alternatives only."""
import json
import os
from pathlib import Path
import time
import httpx
from services.elevation.core import distances, GEOD

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_URL = 'http://127.0.0.1:8989'


class RoutingError(Exception):
    def __init__(self,message,status=503):
        super().__init__(message)
        self.status = status


def intervals(details,d):
    out = []
    for start,end,value in details:
        if not (0 <= start <= end < len(d)):
            raise RoutingError('Invalid routing path-detail indices',502)
        if str(value).lower() in {'bridge','tunnel'} and d[end]>d[start]:
            out.append(dict(start_m=d[start],end_m=d[end],reason=value.lower(),
                            treatment='omit elevation and break grade',source='GraphHopper road_environment'))
    return out


def surfaces(details,d):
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
    return dict(by_surface=[dict(surface=k,distance_m=v,fraction=v/d[-1]) for k,v in sorted(lengths.items())],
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


def distinct(candidate,accepted):
    edges = edge_lengths(candidate['geometry_wgs84'])
    length = sum(edges.values())
    for route in accepted:
        other = edge_lengths(route['geometry_wgs84'])
        shared = sum(min(v,other.get(k,0)) for k,v in edges.items())
        shorter = min(length,sum(other.values()))
        if shorter <= 0 or shared/shorter >= .90 or length-shared < max(300,length*.05):
            return False
    return True


class RoutingClient:
    def __init__(self,url=None):
        self.url = url or os.getenv('BIKE_ROUTING_URL',DEFAULT_URL)

    def status(self):
        try:
            response = httpx.get(self.url+'/info',timeout=.75,trust_env=False)
            response.raise_for_status()
            info = response.json()
            return dict(ready=True,engine='GraphHopper',version=info.get('version'),profiles=info.get('profiles'))
        except (httpx.HTTPError,ValueError):
            return dict(ready=False,engine='GraphHopper')

    def route(self,points,alternatives=True):
        params = [('profile','bike'),('points_encoded','false'),('instructions','false'),
                  ('calc_points','true'),('way_point_max_distance','0')]
        params += [('point',f"{p['lat']},{p['lon']}") for p in points]
        params += [('details',d) for d in ('road_environment','road_class','surface','smoothness','street_name')]
        # GH alternative_route supports two points only. Via requests use normal
        # LM routing across ALL via points, never silently discard a waypoint.
        if alternatives and len(points)==2:
            params += [('algorithm','alternative_route'),('alternative_route.max_paths','3')]
        started = time.perf_counter()
        try:
            response = httpx.get(self.url+'/route',params=params,timeout=35,trust_env=False)
        except httpx.HTTPError as exc:
            raise RoutingError('Local routing service unavailable') from exc
        if response.status_code != 200:
            raise RoutingError('No bicycle route found for these points' if response.status_code==400 else 'Routing engine failed',
                               422 if response.status_code==400 else 502)
        try:
            body = response.json()
            manifest = json.loads((ROOT/'data/processed/routing-manifest.json').read_text(encoding='utf-8'))
            graph_inputs = {k.replace('\\','/'):v for k,v in json.loads((ROOT/'data/processed/graph-input-signature.json').read_text(encoding='utf-8')).items()}
            if graph_inputs.get('data/processed/shenzhen-bike.osm.pbf') != manifest['bike_extract']['sha256']:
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
                if 'road_environment' not in details or 'road_class' not in details:
                    raise RoutingError('Routing response lacks required access/structure details',502)
                if any(str(v).lower() in {'motorway','trunk','steps'} for _,_,v in details['road_class']) or any(str(v).lower()=='ferry' for _,_,v in details['road_environment']):
                    raise RoutingError('Routing response violates bicycle model',502)
                snapped = path['snapped_waypoints']['coordinates']
                if len(snapped)!=len(points):
                    raise RoutingError('Routing response lost a waypoint',502)
                snap_m = [GEOD.inv(p['lon'],p['lat'],*s[:2])[2] for p,s in zip(points,snapped)]
                if max(snap_m)>500:
                    raise RoutingError('A location is over 500 m from a permitted bicycle road; choose a closer point',422)
                sample = dict(name=f"{points[0].get('name') or '起点'} → {points[-1].get('name') or '终点'}",
                    crs='EPSG:4326',direction='origin-to-destination',geometry_wgs84=g,
                    uncertain_segments=intervals(details['road_environment'],d),
                    surface_summary=surfaces(details.get('surface',[]),d),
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
                    road_segments=road_segments(details,d),
                    routing_note='OSM bicycle access model; obey temporary signs. Via requests return one candidate.')
                if distinct(sample,accepted):
                    accepted.append(sample)
            if not accepted:
                raise RoutingError('No connected bicycle route',422)
            return accepted[:3],dict(engine='GraphHopper',version=manifest['graphhopper_version'],ready=True,
                                     elapsed_ms=(time.perf_counter()-started)*1000,
                                     alternatives_requested=alternatives,alternatives_supported=len(points)==2)
        except (KeyError,ValueError,IndexError,OSError) as exc:
            raise RoutingError('Invalid routing response or missing data manifest',502) from exc
