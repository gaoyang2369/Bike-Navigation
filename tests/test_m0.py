"""Synthetic inputs only. These tests are NOT Shenzhen field evidence."""
import copy
import json
import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from fastapi.testclient import TestClient
from lxml import etree as ET
from services.elevation.core import analyze, ascent, climbs, DEM, GEOD, grade_at, resample, steepest
from services.api.gpx import export_gpx, NS, XSD
from services.api.store import save, read
from services.api.app import create_app


def sample():
    return dict(name='SYNTHETIC TEST ONLY',crs='EPSG:4326',direction='east',
                source={'attribution':'Synthetic test fixture, not real route'},data_updated_at={'test':'2026-12-01'},
                export_rights={'gpx':True,'license':'test'},uncertain_segments=[],
                geometry_wgs84=[[114,22.55], list(GEOD.fwd(114,22.55,90,1000)[:2])])


def xml(r):
    return ET.fromstring(export_gpx(r))


@pytest.mark.parametrize('height',[0.0,-3.5])
def test_valid_zero_negative(height):
    r = analyze(sample(),lambda g:[height]*len(g))
    assert set(r['elevation_validity']) == {'valid'}
    assert set(r['elevation_processed']) == {height}
    assert {float(e.text) for e in xml(r).findall('.//{'+NS+'}ele')} == {height}


@pytest.mark.parametrize('reason',['bridge','tunnel','nodata'])
def test_unknown_breaks_grade_not_track(reason):
    s = sample()
    s['uncertain_segments'] = [dict(start_m=401,end_m=409,reason=reason)]
    r = analyze(s,lambda g:[12]*len(g))
    points = xml(r).findall('.//{'+NS+'}trkpt')
    assert len(points) == len(r['geometry_wgs84'])
    assert len(xml(r).findall('.//{'+NS+'}trkseg')) == 1
    for i,valid in enumerate(r['elevation_validity']):
        if valid != 'valid':
            assert r['grade_100m'][i] is None
            assert points[i].find('{'+NS+'}ele') is None
    assert r['summary']['elevation_status'] == 'partial_estimate'
    assert grade_at(r['cumulative_distance'],r['elevation_processed'],375,475) is None


def test_actual_missing_samples():
    r = analyze(sample(),lambda g:[None if i in (8,9) else 0 for i in range(len(g))])
    assert r['uncertain_segments'][0]['reason'] == 'nodata'
    assert r['summary']['known_ascent_m'] == 0
    assert r['grade_100m'][8] is None


def test_climb_ascent_is_not_net():
    d = list(range(0,601,100))
    z = [0,10,20,16,30,40,50]
    c = climbs(d,z)[0]
    assert c['cumulative_ascent'] == 54
    assert c['net_elevation_gain'] == 50
    assert c['average_grade'] == pytest.approx(50/600*100)
    assert c['steepest_100m'] == 14


def test_exact_window_and_short_route():
    d,z = [0,60,130,230],[0,6,20,20]
    assert steepest(d,z,0,230) == pytest.approx(17)
    assert steepest([0,50],[0,10],0,50) is None


def test_schema_and_bounds():
    r = analyze(sample(),lambda g:[10]*len(g))
    root = xml(r)
    ET.XMLSchema(ET.parse(str(XSD))).assertValid(root)
    for p in root.findall('.//{'+NS+'}trkpt'):
        assert 113.7 < float(p.get('lon')) < 114.7
        assert 22.4 < float(p.get('lat')) < 22.9
    assert r['route_version_id'] in ET.tostring(root).decode()
    root.set('version','1.0')
    assert not ET.XMLSchema(ET.parse(str(XSD))).validate(root)


def test_api_versions_and_404(tmp_path):
    r = analyze(sample(),lambda g:[10]*len(g))
    newer = analyze(sample(),lambda g:[20]*len(g))
    assert newer['route_version_id'] != r['route_version_id']
    save(r,tmp_path)
    save(newer,tmp_path)
    with TestClient(create_app(tmp_path)) as client:
        for route in (r,newer):
            ident = route['route_version_id']
            assert client.get('/api/v1/routes/'+ident).json() == route
            response = client.get('/api/v1/routes/'+ident+'/gpx')
            assert response.content == export_gpx(route)
            assert response.headers['content-type'] == 'application/gpx+xml; charset=utf-8'
            assert ident in response.headers['content-disposition']
            assert ident in client.get('/debug/m0').text
        assert client.get('/api/v1/routes/missing').status_code == 404
        assert client.get('/api/v1/routes/missing/gpx').status_code == 404
        assert client.get('/health').json()['analysis_params_version'] == 'm1-v0.3'
    corrupt = copy.deepcopy(r)
    corrupt['name'] = 'changed'
    with pytest.raises(ValueError):
        save(corrupt,tmp_path)
    p = tmp_path/(r['route_version_id']+'.json')
    p.write_text(json.dumps(corrupt))
    with pytest.raises(ValueError):
        read(r['route_version_id'],tmp_path)


@pytest.mark.parametrize('change',[{'crs':'GCJ-02'},{'export_rights':{'gpx':False}}, {'geometry_wgs84':[[181,22],[114,22]]}])
def test_contract_rejection(change):
    s = sample()
    s.update(change)
    with pytest.raises(ValueError):
        analyze(s,lambda g:[0]*len(g))


def test_dem_masks_and_boundaries(tmp_path):
    p = tmp_path/'synthetic.tif'
    with rasterio.open(p,'w',driver='GTiff',height=2,width=2,count=1,dtype='float32',
                       crs='EPSG:4326',transform=from_origin(114,23,0.1,0.1),nodata=-9999) as ds:
        ds.write(np.array([[0,-3.5],[-9999,np.nan]],dtype='float32'),1)
    dem = DEM([p])
    try:
        assert dem([[114.05,22.95],[114.15,22.95],[114.05,22.85],[114.15,22.85],[115,22]]) == [0,-3.5,None,None,None]
        # Interpolation requires every positive-weight neighbour, including at the outer edge.
        assert dem([[114.10,22.95],[114.10,22.90],[114.001,22.95]]) == pytest.approx([-1.75,None,None])
    finally:
        dem.close()


def test_preserve_corners_and_gap_endpoints():
    g = [[114,22.55],[114.001,22.551],[114.002,22.55]]
    out,d = resample(g,[dict(start_m=41,end_m=42)])
    assert 41 in d and 42 in d
    for point in g:
        assert any(np.allclose(point,p,rtol=0,atol=1e-9) for p in out)


@pytest.mark.parametrize('bicycle',['yes','no','dismount'])
def test_osm_extraction_permissions_and_direction(bicycle):
    from scripts.fetch_m0_data import extract
    g = [list(GEOD.fwd(114,22.55,90,d)[:2]) for d in (0,5000,10000,15000)]
    osm = {'elements':[{'id':1,'nodes':[1,2,3,4],
           'geometry':[dict(lon=x,lat=y) for x,y in g],
           'tags':{'highway':'cycleway','oneway':'yes','bicycle':bicycle}}]}
    if bicycle != 'yes':
        with pytest.raises(RuntimeError,match='No connected'):
            extract(osm,'synthetic test')
    else:
        result = extract(osm,'synthetic test')
        assert result['geometry_wgs84'] == g
        assert result['source']['ways'][0]['id'] == 1
