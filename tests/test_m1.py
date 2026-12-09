"""Offline regressions; these synthetic fixtures are not field evidence."""
import copy
import hashlib
import json
import sqlite3
from threading import Barrier
from pathlib import Path

import httpx
import numpy as np
import osmium
import pytest
from fastapi.testclient import TestClient

from services.elevation.core import process, ascent_hysteresis, steepest, analyze, distances
from services.api import store, geocode, planning
from services.api.app import create_app
from services.api.gpx import export_gpx
from services.routing.client import distinct, intervals, surfaces, RoutingClient, RoutingError
from scripts.setup_shenzhen_routing import clip, bike_input, blocked
from scripts.build_shenzhen_poi_index import build
from tests.test_m0 import sample


def test_monotonic_climb_keeps_internal_grade():
    d = list(range(0,1001,25))
    raw = [min(x,500)*.03+max(0,x-500)*.10 for x in d]
    z = process(d,raw)
    average = (z[-1]-z[0])*100/d[-1]
    assert steepest(d,z,0,d[-1]) > average+2.0
    assert z != pytest.approx(np.linspace(z[0],z[-1],len(z)))


def test_hysteresis_noise_and_gaps():
    assert ascent_hysteresis([-1.5,1.5]*100)==(0,0)
    assert ascent_hysteresis([0,10,9,20,18])==(20,0)
    assert ascent_hysteresis([0,10,6,20])==(24,4)
    assert ascent_hysteresis([0,10,None,100,110])==(20,0)
    assert ascent_hysteresis([10,0])==(0,10)
    with pytest.raises(ValueError):
        ascent_hysteresis([0,10],-1)


def test_path_details_and_unknown_surface():
    d = [0,40,100,200]
    assert intervals([[0,1,'road'],[1,2,'bridge'],[2,3,'tunnel']],d)[0]['start_m']==40
    summary = surfaces([[0,1,'asphalt'],[1,2,'missing']],d)
    assert summary['unknown_fraction']==.8
    assert sum(s['fraction'] for s in summary['by_surface'])==1
    with pytest.raises(RoutingError):
        intervals([[0,99,'bridge']],d)
    with pytest.raises(RoutingError):
        surfaces([[0,2,'asphalt'],[1,3,'gravel']],d)


def test_duplicate_alternatives():
    a = sample()
    assert not distinct(copy.deepcopy(a),[a])
    b = sample()
    b['geometry_wgs84'].insert(1,[114.005,22.56])
    assert distinct(b,[a])


@pytest.mark.parametrize('tags',[
    {'highway':'steps'},{'highway':'motorway'},{'highway':'trunk'},
    {'bicycle':'no'},{'bicycle':'dismount'},{'access':'private'},
    {'bicycle:conditional':'yes @ 06:00-18:00'},{'opening_hours':'24/7'},{'route':'ferry'},
    {'highway':'footway'},{'highway':'pedestrian'},
])
def test_bike_import_exclusions(tags):
    assert blocked(tags)


def test_reference_complete_clip_and_poi_index(tmp_path):
    source, extracted, bike, index = [tmp_path/x for x in ('source.osm.pbf','sz.osm.pbf','bike.osm.pbf','poi.sqlite')]
    with osmium.SimpleWriter(str(source)) as w:
        for ident,lon in ((1,113.69),(2,113.71),(3,114.1),(4,115)):
            w.add_node(osmium.osm.mutable.Node(id=ident,location=(lon,22.6),tags={'name':'测试公园' if ident==3 else '点','leisure':'park'}))
        w.add_way(osmium.osm.mutable.Way(id=10,nodes=[1,2],tags={'highway':'secondary','name':'边缘路'}))
        w.add_way(osmium.osm.mutable.Way(id=11,nodes=[2,3],tags={'highway':'path','name':'禁骑路','bicycle':'dismount'}))
        w.add_way(osmium.osm.mutable.Way(id=12,nodes=[4],tags={'highway':'path'}))
    counts = clip(source,extracted)
    assert counts['nodes']==3 and counts['ways']==2
    assert bike_input(extracted,bike)==1
    for o in osmium.FileProcessor(bike).with_locations():
        if o.is_way():
            assert all(n.location.valid() for n in o.nodes)
            if o.id==11:
                assert o.tags['bicycle']=='no'
    assert int(build(extracted,index)['count'])==3
    assert build(extracted,index)['status']=='cached'
    assert geocode.search('测试 公园',path=index,photon=False)[0]['lon']==114.1
    assert geocode.search('%',path=index,photon=False)==[]
    assert geocode.search('不存在',path=index,photon=False)==[]


def test_photon_failure_and_bounds(monkeypatch,tmp_path):
    monkeypatch.setattr(httpx,'get',lambda *a,**k: (_ for _ in ()).throw(httpx.ConnectError('offline')))
    assert geocode.search('公园',path=tmp_path/'missing',photon=True)==[]
    response = httpx.Response(200,json={'features':[
        {'geometry':{'coordinates':[116,40]},'properties':{'name':'外地'}},
        {'geometry':{'coordinates':[114,22.6]},'properties':{'name':'深圳测试','osm_id':1}}]},request=httpx.Request('GET','https://example.invalid'))
    monkeypatch.setattr(httpx,'get',lambda *a,**k:response)
    rows = geocode.search('公园',path=tmp_path/'missing',photon=True)
    assert len(rows)==1 and rows[0]['crs']=='EPSG:4326'


def test_plan_version_contract_waypoints_and_errors(monkeypatch,tmp_path):
    class FakeRouting:
        def status(self):
            return {'ready':True}
        def route(self,points,alternatives,avoid_unpaved=False):
            self.points = points
            s = sample()
            s['uncertain_segments'] = [dict(start_m=401,end_m=450,reason='bridge')]
            s['surface_summary'] = surfaces([],distances(s['geometry_wgs84']))
            return [s],{'ready':True}
    class FakeDEM:
        def __init__(self,paths): pass
        def __call__(self,g): return [d*.05 for d in distances(g)]
        def close(self): pass
    monkeypatch.setattr(planning,'dem_manifest',lambda:[])
    monkeypatch.setattr(planning,'DEM',FakeDEM)
    routing = FakeRouting()
    planner = planning.Planner(routing)
    req = dict(origin=dict(lon=114,lat=22.55),destination=dict(lon=114.01,lat=22.55),
               waypoints=[dict(lon=114.005,lat=22.551)],alternatives=True)
    with TestClient(create_app(tmp_path,planner,tmp_path/'poi.sqlite')) as client:
        response = client.post('/api/v1/plan',json=req)
        assert response.status_code==200
        r = response.json()['candidates'][0]
        ident = r['route_version_id']
        assert ident.startswith('v1-') and len(routing.points)==3
        assert r['summary']['uncertain_distance_m']==49
        assert r['delta_vs_primary']==dict(distance_delta_m=0,ascent_delta_m=0)
        downloaded = client.get(r['gpx_url'])
        stored = client.get('/api/v1/routes/'+ident).json()
        assert downloaded.content==export_gpx(stored)
        assert downloaded.headers['x-route-version']==ident
        assert client.post('/api/v1/plan',json=req).json()['candidates'][0]['route_version_id']!=ident
        assert client.get('/api/v1/routes/'+ident).json()==stored
        assert any(r['route_version_id'] == ident for r in client.get('/health').json()['routes'])
        assert client.get('/health?include_routes=false').json()['routes'] == []
        assert client.get('/api/v1/routes/v1-'+'0'*24).status_code==404
        for change in ({'origin':{'lon':116,'lat':40}},{'waypoints':[req['origin']]*9}):
            assert client.post('/api/v1/plan',json=dict(req,**change)).status_code==422
        assert client.get('/api/v1/geocode?q=公园&limit=0').status_code==422
        assert client.get('/api/v1/geocode?q=公园').json()['results']==[]
        preflight = client.options('/api/v1/plan',headers={'Origin':'http://localhost:5173','Access-Control-Request-Method':'POST'})
        assert preflight.headers['access-control-allow-origin']=='http://localhost:5173'
        monkeypatch.setattr(routing,'route',lambda *a, **kw: (_ for _ in ()).throw(RoutingError('offline')))
        assert client.post('/api/v1/plan',json=req).status_code==503


def test_historical_m0_snapshot(tmp_path):
    r = analyze(sample(),lambda g:[0]*len(g))
    body = dict(r); body.pop('route_version_id')
    body['analysis_params_version'] = 'm0-v0.1'
    body['route_version_id'] = 'm0-'+hashlib.sha256(store.encoded(body)).hexdigest()[:24]
    store.save(body,tmp_path)
    assert store.read(body['route_version_id'],tmp_path)==body


def test_routing_unavailable_and_via_algorithm(monkeypatch):
    monkeypatch.setattr(RoutingClient, 'status', lambda self: {'ready': True})
    calls = []
    def offline(url,**kwargs):
        calls.append(kwargs['params'])
        raise httpx.ConnectError('offline')
    monkeypatch.setattr(httpx,'get',offline)
    with pytest.raises(RoutingError):
        RoutingClient().route([{'lon':114,'lat':22.55}]*3,True)
    assert len(calls) == 3
    assert all(not any(k=='algorithm' for k,v in call) for call in calls)
    with pytest.raises(RoutingError):
        RoutingClient()._query([{'lon':114,'lat':22.55}]*2, 'balanced', alternative=True)
    assert ('algorithm','alternative_route') in calls[-1]


def test_strategies_run_in_parallel_with_via_and_merge_tags(monkeypatch):
    gate = Barrier(3, timeout=3)
    routing = RoutingClient()
    monkeypatch.setattr(routing, 'status', lambda: {'ready': True})
    points = [{'lon':114,'lat':22.55}]*3

    def query(received, strategy, alternative=False, avoid_unpaved=False):
        assert received == points and not alternative
        gate.wait()
        route = sample()
        route['source']['version'] = '10.2'
        if strategy == 'greenway':
            route['geometry_wgs84'].insert(1,[114.005,22.56])
        return [route]

    monkeypatch.setattr(routing, '_query', query)
    routes, engine = routing.route(points, strategies=['greenway', 'less_climb', 'balanced'])
    assert [r['strategy'] for r in routes] == ['balanced', 'greenway']
    assert routes[0]['strategy_tags'] == ['balanced', 'less_climb']
    assert routes[1]['strategy_tags'] == ['greenway']
    assert engine['strategies_requested'] == ['balanced', 'less_climb', 'greenway']
    assert not engine['strategy_failures']


def test_graphhopper_details_reach_elevation(monkeypatch,tmp_path):
    import services.routing.client as client_module
    monkeypatch.setattr(RoutingClient, 'status', lambda self: {'ready': True})
    root = tmp_path/'data/processed'
    root.mkdir(parents=True)
    (root/'routing-manifest-m2d.json').write_text(json.dumps(dict(graphhopper_version='test',
        signature={'source_sha256':'fixture','policy':'test'},bike_extract={'sha256':'test'},
        attribution='Synthetic OSM response',data_timestamp='2026-12-02')))
    (root/'m2d-graph-input-signature.json').write_text(json.dumps({'data/processed/shenzhen-m2d-bike.osm.pbf':'test'}))
    monkeypatch.setattr(client_module,'ROOT',tmp_path)
    g = [[114,22.55],[114.002,22.55],[114.004,22.55],[114.009,22.55]]
    path = dict(points={'coordinates':[[*p, 999] for p in g]},
                snapped_waypoints={'coordinates':[[*g[0], 999], [*g[-1], 999]]},
                details={'road_environment':[[0,1,'road'],[1,2,'bridge'],[2,3,'road']],
                         'road_class':[[0,3,'secondary']],'surface':[[0,3,'missing']],
                         'osm_way_id':[[0,3,582208380]]})
    response = httpx.Response(200,json={'paths':[path,path]},request=httpx.Request('GET','http://localhost/route'))
    monkeypatch.setattr(httpx,'get',lambda *a,**k:response)
    samples,_ = RoutingClient().route([{'lon':p[0],'lat':p[1]} for p in (g[0],g[-1])])
    assert len(samples)==1
    assert samples[0]['strategy_tags'] == ['balanced', 'less_climb', 'greenway']
    assert samples[0]['snapped_waypoints'] == [g[0],g[-1]]
    assert samples[0]['geometry_wgs84'] == g
    assert '06:00–18:00' in samples[0]['access_warnings'][0]
    r = analyze(samples[0],lambda g:[0]*len(g))
    assert 'bridge' in r['elevation_validity']
    for i,v in enumerate(r['elevation_validity']):
        if v=='bridge':
            assert r['elevation_processed'][i] is None and r['grade_100m'][i] is None
    assert r['surface_summary']['unknown_fraction']==1
    (root/'m2d-graph-input-signature.json').write_text(json.dumps({'data/processed/shenzhen-m2d-bike.osm.pbf':'stale'}))
    with pytest.raises(RoutingError,match='manifest differ'):
        RoutingClient().route([{'lon':p[0],'lat':p[1]} for p in (g[0],g[-1])])


def test_landmark_mismatch_retries_only_same_filtered_profile():
    from services.routing.client import request_path
    calls = []
    def get(url, params):
        calls.append(params)
        if len(calls) == 1:
            return httpx.Response(400,json={'message':'Connection between locations not found. Different subnetworks 7 vs. 4'})
        return httpx.Response(200)
    params = [('profile','road_bike_less_climb'), ('point','22.56,114.24'), ('point','22.60,114.32')]
    assert request_path(get,'/route',params).status_code == 200
    assert calls == [params, [*params, ('lm.disable','true')]]
    denied = httpx.Response(400,json={'message':'Connection between locations not found'})
    assert request_path(lambda *args,**kwargs:denied,'/route',params) is denied


def test_direct_planner_rejects_other_graph_import(monkeypatch, tmp_path):
    import services.routing.client as client_module
    properties = tmp_path/'data/processed/shenzhen-m2d-gh/properties.txt'
    properties.parent.mkdir(parents=True)
    properties.write_text('datareader.import.date=current\n', encoding='utf-8')
    monkeypatch.setattr(client_module, 'ROOT', tmp_path)
    def info(url, **kwargs):
        assert url.endswith('/info')
        return httpx.Response(200, request=httpx.Request('GET', url),
                              json={'import_date': 'old', 'elevation': True, 'encoded_values': {'urban_density': True}})
    monkeypatch.setattr(httpx, 'get', info)
    assert client_module.current_graph({'import_date': 'current'})
    with pytest.raises(RoutingError, match='graph or profiles'):
        RoutingClient().route([{'lon':114,'lat':22.55}]*2)


def test_carriageway_tunnels_and_reviewed_yantian_bans():
    from scripts.setup_shenzhen_routing import blocked
    from services.routing.rules import EXCLUDED_WAYS
    assert {223114717,1174546253,1174546254,101316120,564005930} <= EXCLUDED_WAYS
    assert blocked({'highway':'primary','tunnel':'yes','bicycle':'yes','surface':'asphalt'})
    assert not blocked({'highway':'cycleway','tunnel':'yes','bicycle':'designated'})
