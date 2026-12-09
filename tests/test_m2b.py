import json
from math import dist
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from scripts import start_app
from scripts.build_shenzhen_poi_index import kind
from scripts.import_personal_heatmap import aggregate, PROJECT
from services.api import overlays
from services.api.app import create_app
from services.routing.client import surfaces, road_segments, configured_profiles


def write_track(path, segments):
    content = ''.join('<trkseg>' + ''.join(f'<trkpt lat="22.60" lon="{x}"/>' for x in line)
                      + '</trkseg>' for line in segments)
    path.write_text(f'<gpx xmlns="http://www.topografix.com/GPX/1/1"><trk>{content}</trk></gpx>')
    return path


def test_privacy_cells_count_once_and_protect_return_visits(tmp_path):
    # Loop revisits its start. Two segments separated by a gap, and one short ride.
    a = write_track(tmp_path/'a.gpx', [[114.0,114.03,114.0,114.03], [114.06,114.061]])
    b = write_track(tmp_path/'b.gpx', [[114.03,114.0]])
    cells = aggregate([a,b])
    assert cells and {c['properties']['count'] for c in cells} == {2}
    for cell in cells:
        xy = PROJECT.transform(*cell['geometry']['coordinates'])
        for end in [114.0,114.03,114.06,114.061]:
            assert dist(xy, PROJECT.transform(end,22.6)) > 500
        assert 114 < cell['geometry']['coordinates'][0] < 114.03
        assert cell['properties'].keys() == {'count'}
    assert aggregate([a,b],0) != cells
    assert aggregate([a,b],5000) == []
    with pytest.raises(ValueError):
        aggregate([a],-1)


def test_overlay_allowlist_and_empty_hint(tmp_path, monkeypatch):
    monkeypatch.setattr(overlays,'DATA',tmp_path)
    with TestClient(create_app(tmp_path)) as api:
        uri = '/api/v1/overlays/'
        assert api.get(uri+'personal-heatmap').json()['message']
        assert api.get(uri+'roads').status_code == 404
        data = {'type':'FeatureCollection','features':[]}
        (tmp_path/'shenzhen-cycling-overlay.geojson').write_text(json.dumps(data))
        assert api.get(uri+'cycling-network').json() == data


def test_surface_class_crossing_and_profile_gate(monkeypatch):
    d = [0, 30, 50, 100, 130, 200]
    details = dict(surface=[[0,1,'asphalt'],[1,3,'missing'],[3,4,'dirt'],[4,5,'paving_stones']],
                   road_class=[[0,2,'primary'],[2,5,'path']])
    summary = surfaces(details['surface'],d,road_segments(details,d))
    assert summary['unknown_fraction'] == .35
    assert summary['risk_distance_m'] == dict(confirmed_paved=30, unknown_regular_road=20,
                                               unknown_high_risk=50, confirmed_unpaved_or_rough=100)
    assert set(configured_profiles()) == {prefix+s for prefix in ('bike_','road_bike_')
                                          for s in ('balanced','less_climb','greenway')}
    monkeypatch.delenv('BIKE_ROUTING_URL', raising=False)
    monkeypatch.setattr(start_app.RoutingClient, 'status', lambda self: dict(ready=False, profiles=[{'name':'bike'}]))
    sock = Mock()
    sock.__enter__ = lambda self: self
    sock.__exit__ = lambda *args: False
    sock.connect_ex.return_value = 0
    monkeypatch.setattr(start_app.socket,'socket',lambda: sock)
    owner = Mock()
    monkeypatch.setattr(start_app,'project_listener',lambda port: owner)
    with pytest.raises(RuntimeError,match='--restart-routing'):
        start_app.prepare_routing()
    owner.terminate.assert_not_called()
    assert start_app.prepare_routing(True) is False
    owner.terminate.assert_called_once()
    monkeypatch.setattr(start_app,'project_listener',lambda port: None)
    with pytest.raises(RuntimeError,match='ownership'):
        start_app.prepare_routing(True)


@pytest.mark.parametrize('tags, expected', [
    ({'name':'天文台P1停车场','highway':'bus_stop'}, 'bus_stop'),
    ({'highway':'service','public_transport':'platform','bus':'yes'}, 'bus_stop'),
    ({'railway':'station','station':'subway'},'metro'), ({'natural':'beach'}, 'park'),
    ({'amenity':'parking'}, 'parking'), ({'highway':'track'}, None)
])
def test_poi_tags_over_name(tags, expected):
    assert kind(tags) == expected
