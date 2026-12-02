"""Offline fixtures: access semantics, resampling-safe details, POI and tile cache."""
import asyncio
import base64
import os
import time

from fastapi.testclient import TestClient
import httpx
import pytest

from scripts.setup_shenzhen_routing import blocked
from scripts.build_shenzhen_poi_index import representative, subtitle
from services.api.app import create_app
from services.api.tiles import TileCache, tile_xy, TTL, USER_AGENT
from services.routing.client import road_segments, RoutingError

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j8ioAAAAASUVORK5CYII=')


@pytest.mark.parametrize('access',['destination','no','private','customers'])
def test_specific_bicycle_permission(access):
    assert not blocked(dict(highway='cycleway',bicycle='yes',access=access))
    assert blocked(dict(highway='service',access=access))


@pytest.mark.parametrize('tags',[
    dict(highway='trunk',bicycle='yes'),dict(highway='steps',bicycle='yes'),
    dict(highway='motorway',bicycle='yes'),dict(route='ferry',bicycle='yes'),
    dict(bicycle='no',access='yes'),dict(bicycle='private',access='yes'),
    dict(bicycle='dismount'),dict(bicycle='use_sidepath'),
    dict(highway='cycleway',bicycle='yes',opening_hours='24/7'),
])
def test_v3_never_relaxes_red_lines(tags):
    assert blocked(tags)


def test_distance_details_survive_new_sampling_indices():
    rows = road_segments({'street_name':[[0,1,'甲路'],[1,3,'乙路']],
                          'road_class':[[0,3,'secondary']],
                          'surface':[[0,2,'asphalt'],[2,3,'missing']]},[0,50,120,300])
    assert [(r['start_m'],r['end_m']) for r in rows]==[(0,50),(50,120),(120,300)]
    assert rows[1]['street_name']=='乙路' and rows[2]['surface'] is None
    assert rows[0]['road_class']=='secondary'
    with pytest.raises(RoutingError): road_segments({'street_name':[[0,4,'坏索引']]},[0,30])


def test_poi_uses_real_central_vertex_not_arbitrary_member_order():
    points = [(114,22.5),(114.01,22.6),(114.04,22.51),(114.08,22.6)]
    assert representative(points)==representative(list(reversed(points)))
    assert representative(points) in points
    assert representative(points)!=points[0]
    assert subtitle({'addr:district':'南山区','addr:street':'测试路'},114,22.5)=='南山区 · 测试路'


def test_tile_cache_hit_expiry_and_attribution_headers(tmp_path):
    calls=[]
    def upstream(req):
        calls.append(req)
        return httpx.Response(200,content=PNG,headers={'content-type':'image/png'})
    cache = TileCache(tmp_path/'tiles',httpx.MockTransport(upstream))
    x,y = tile_xy(114.0579,22.5431,16)
    with TestClient(create_app(tmp_path,tile_cache=cache)) as client:
        url=f'/api/v1/tiles/osm/16/{x}/{y}.png'
        first=client.get(url,headers={'Referer':'http://localhost:8000/'})
        second=client.get(url)
        assert first.content==second.content==PNG
        assert first.headers['x-tile-cache']=='MISS' and second.headers['x-tile-cache']=='HIT'
        assert second.headers['cache-control']=='public, max-age=604800'
        assert len(calls)==1 and calls[0].headers['user-agent']==USER_AGENT
        assert calls[0].headers['referer']=='http://localhost:8000/'
        assert str(calls[0].url)==f'https://tile.openstreetmap.org/16/{x}/{y}.png'
        path=tmp_path/'tiles/osm/16'/str(x)/f'{y}.png'
        os.utime(path,(time.time()-TTL-1,)*2)
        assert client.get(url).headers['x-tile-cache']=='MISS' and len(calls)==2
        for bad in [f'/api/v1/tiles/arbitrary/16/{x}/{y}.png','/api/v1/tiles/osm/19/1/1.png',
                    '/api/v1/tiles/osm/16/0/0.png','/api/v1/tiles/osm/16/-1/0.png']:
            assert client.get(bad).status_code==404
        assert len(calls)==2


@pytest.mark.parametrize('status',[200,403,503])
def test_tile_upstream_errors_not_cached(tmp_path,status):
    cache = TileCache(tmp_path/'tiles',httpx.MockTransport(lambda req:httpx.Response(status,content=b'<html>error</html>')))
    x,y=tile_xy(114,22.55,17)
    with TestClient(create_app(tmp_path,tile_cache=cache)) as client:
        assert client.get(f'/api/v1/tiles/cycle/17/{x}/{y}.png').status_code==502
    assert not list(tmp_path.rglob('*.png'))


def test_same_tile_concurrent_requests_fetch_once(tmp_path):
    calls=[]
    async def upstream(req):
        calls.append(req)
        await asyncio.sleep(.01)
        return httpx.Response(200,content=PNG)
    async def run():
        cache=TileCache(tmp_path,httpx.MockTransport(upstream))
        x,y=tile_xy(114,22.55,16)
        responses=await asyncio.gather(*(cache.get('cycle',16,x,y) for _ in range(5)))
        assert [r.headers['x-tile-cache'] for r in responses].count('MISS')==1
    asyncio.run(run())
    assert len(calls)==1
