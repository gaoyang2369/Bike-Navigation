import numpy as np
import pytest
import rasterio
from rasterio.transform import from_origin
from services.elevation.core import DEM, process, validate_sample, PARAMS
from tests.test_m0 import sample
from scripts.fetch_m0_data import eligible


def test_longitude_endpoints():
    for lon in (-180,180):
        s = sample()
        s['geometry_wgs84'] = [[lon,22],[lon,22.001]]
        validate_sample(s)


def test_tile_boundary_114(tmp_path):
    paths = []
    for west, value in ((113.8,0),(114.0,-3.5)):
        p = tmp_path/f'{west}.tif'
        with rasterio.open(p,'w',driver='GTiff',height=2,width=2,count=1,dtype='float32',
                           crs='EPSG:4326',transform=from_origin(west,22.7,.1,.1),nodata=-9999) as ds:
            ds.write(np.full((2,2),value,dtype='float32'),1)
        paths.append(p)
    for order in (paths,paths[::-1]):
        dem = DEM(order)
        try:
            assert dem([[113.999999,22.6],[114.0,22.6],[114.000001,22.6]]) == pytest.approx([-1.749965,-1.75,-1.750035])
        finally:
            dem.close()


def test_distance_smoothing_ignores_redundant_vertices():
    from services.elevation.core import steepest
    d = np.arange(0., 526., 25)
    z = np.interp(d, [0,150,325,525], [-3., 1., 26., 30.])
    dense = np.unique(np.r_[d, np.arange(160., 300., .7)])
    expected = process(d, z)
    actual = process(dense, np.interp(dense, d, z))
    assert actual == pytest.approx(np.interp(dense, d, expected), abs=1e-10)
    assert steepest(dense,actual,0,525) == pytest.approx(steepest(d,expected,0,525), abs=1e-10)
    assert process([0,25,50,75,100], [0,0,None,-3,-3]) == [0,0,None,-3,-3]


def test_bilinear_weights_on_both_axes(tmp_path):
    p = tmp_path/'slope.tif'
    with rasterio.open(p,'w',driver='GTiff',height=2,width=2,count=1,dtype='float32',
                       crs='EPSG:4326',transform=from_origin(114.,23.,.1,.1)) as tile:
        tile.write(np.array([[-4.,0.],[8.,20.]],dtype='float32'),1)
    dem = DEM([p])
    try:
        # One quarter east, three quarters south from the northwest centre.
        assert dem([[114.075,22.875]]) == pytest.approx([7.5])
        assert dem([[114.049,22.95],[114.05,22.951]]) == [None,None]
    finally:
        dem.close()


@pytest.mark.parametrize('tags',[
    {'highway':'motorway'},{'highway':'trunk'},{'highway':'steps'},
    {'highway':'secondary','bicycle':'no'}, {'highway':'secondary','bicycle':'private'},
    {'highway':'secondary','bicycle':'dismount'}, {'highway':'secondary','opening_hours':'24/7'},
    {'highway':'secondary','bicycle:conditional':'yes @ daylight'},
])
def test_corridor_exclusions(tags):
    assert not eligible(tags)


def test_cached_schema_and_antimeridian(monkeypatch):
    import services.api.gpx as gpx
    from services.elevation.core import analyze
    s = sample()
    s['geometry_wgs84'] = [[180,22],[180,22.001]]
    r = analyze(s,lambda g:[0]*len(g))
    monkeypatch.setattr(gpx.ET,'parse',lambda *args: pytest.fail('Schema recompiled'))
    blob = gpx.export_gpx(r)
    assert b'lon="-180.000000000"' in blob
    assert gpx.export_gpx(r) == blob


def test_web_share_branches():
    import subprocess
    from services.api.app import SHARE_SCRIPT
    script = SHARE_SCRIPT.removeprefix('<script>').removesuffix('</script>')
    harness = '''
const assert = require('node:assert/strict');
async function run(kind) {
  const button = {hidden:true,dataset:{shareRoute:'m0-test'},nextElementSibling:{textContent:''}};
  let task;
  const document = {querySelectorAll:()=>({forEach:fn=>{task=fn(button);}})};
  const navigator = kind==='absent' ? {} : {
    canShare:()=>kind!=='unsupported',
    share:async()=>{if(kind==='cancel') throw Object.assign(new Error(),{name:'AbortError'});}
  };
  const fetch=async()=>({ok:true,headers:{get:()=>kind==='wrong-version'?'other':'m0-test'},blob:async()=>new Blob(['GPX'])});
  eval(SCRIPT);
  await task;
  if(['absent','unsupported','wrong-version'].includes(kind)) assert.equal(button.hidden,true);
  else {
    assert.equal(button.hidden,false);
    await button.onclick();
    assert.match(button.nextElementSibling.textContent,kind==='cancel'?/取消/:/不代表已导入/);
  }
}
(async()=>{for(const kind of ['absent','unsupported','wrong-version','cancel','success']) await run(kind);})().catch(e=>{console.error(e);process.exit(1)});
'''
    import json
    subprocess.run(['node','-e','const SCRIPT='+json.dumps(script)+';'+harness],check=True)


def test_pbf_fallback_extraction(tmp_path):
    import osmium
    from scripts.fetch_m0_data import pbf_corridor
    p = tmp_path/'synthetic.osm.pbf'
    with osmium.SimpleWriter(str(p)) as writer:
        for i,x in enumerate((114.27,114.28),1):
            writer.add_node(osmium.osm.mutable.Node(id=i,location=(x,22.65)))
        writer.add_way(osmium.osm.mutable.Way(id=1,nodes=[1,2],version=3,
                       tags={'name':'碧三路','highway':'secondary'}))
    elements = pbf_corridor(p)['elements']
    assert len(elements) == 1
    assert elements[0]['geometry'] == [{'lon':114.27,'lat':22.65},{'lon':114.28,'lat':22.65}]
    assert elements[0]['version'] == 3
