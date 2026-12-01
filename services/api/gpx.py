from pathlib import Path
from lxml import etree as ET
from services.elevation.core import validate_sample

NS = 'http://www.topografix.com/GPX/1/1'
XSD = Path(__file__).resolve().parents[2] / 'tests/gpx-1.1.xsd'
SCHEMA = ET.XMLSchema(ET.parse(str(XSD)))


def export_gpx(r):
    validate_sample(r)
    if not (len(r['geometry_wgs84']) == len(r['elevation_processed']) == len(r['elevation_validity'])):
        raise ValueError('Route arrays differ in length')
    root = ET.Element('{'+NS+'}gpx', nsmap={None:NS}, version='1.1', creator='Bike-Navigation M0')
    def sub(parent, name, text=None, **attrs):
        el = ET.SubElement(parent, '{'+NS+'}'+name, **attrs)
        el.text = text
        return el
    meta = sub(root, 'metadata')
    sub(meta, 'name', r['name'])
    sub(meta, 'desc', r['route_version_id']+' | '+r['source']['attribution']+' | '+r['summary']['note'])
    trk = sub(root, 'trk')
    sub(trk, 'name', r['name']+' '+r['route_version_id'])
    seg = sub(trk, 'trkseg')
    for (lon,lat), z, valid in zip(r['geometry_wgs84'], r['elevation_processed'],r['elevation_validity']):
        # GPX longitudeType excludes +180; -180 is the same WGS84 meridian.
        lon = -180 if lon == 180 else lon
        point = sub(seg, 'trkpt', lat=f'{lat:.9f}', lon=f'{lon:.9f}')
        if z is not None and valid == 'valid':
            sub(point, 'ele', f'{z:.3f}')
    blob = ET.tostring(root, xml_declaration=True, encoding='UTF-8')
    SCHEMA.assertValid(ET.fromstring(blob))
    return blob
