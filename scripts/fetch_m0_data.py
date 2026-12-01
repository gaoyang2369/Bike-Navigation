"""Fetch public DEM and OSM cycleways. Fail explicitly rather than invent geometry."""
import argparse
import hashlib
import heapq
import json
import sys
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from services.elevation.core import GEOD, distances

QUERY = '[out:json][timeout:25];way[highway][name="碧三路"](22.60,114.23,22.75,114.35);out meta geom;'
PBF_URL = 'https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf'
ACCESS_NOTICE = 'https://szjj.sz.gov.cn/ZWGK/ZCFG/ZCFKS/content/post_12991724.html'
ENDPOINTS = ['https://overpass-api.de/api/interpreter','https://overpass.kumi.systems/api/interpreter']
DEM_CREDIT = ('produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH '
              '2014-2018 provided under COPERNICUS by the European Union and ESA; all rights reserved. '
              'The organisations in charge of the Copernicus programme by law or by delegation do not incur any liability for any use of the Copernicus WorldDEM-30.')


def fetch(url, path, data=None):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp = path.with_suffix(path.suffix+'.part')
    headers = path.with_suffix(path.suffix+'.headers')
    command = ['curl.exe' if sys.platform == 'win32' else 'curl','--fail','--silent','--show-error',
               '--location','--connect-timeout','15','--max-time','60' if data else ('1800' if url.endswith('.pbf') else '180'),'--dump-header',str(headers),
               '--output',str(temp),url]
    command += ['--user-agent','Bike-Navigation-M0/0.1 (local research)',
                '--header','Accept: application/json' if data else 'Accept: */*']
    if data is not None:
        command += ['--data',data.decode()]
    subprocess.run(command,check=True)
    modified = next((line.split(':',1)[1].strip() for line in headers.read_text().splitlines()
                     if line.lower().startswith('last-modified:')),None)
    temp.replace(path)
    return dict(url=url, file=str(path.relative_to(ROOT)), downloaded_at=datetime.now(timezone.utc).isoformat(),
                last_modified=modified, bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def eligible(tags):
    allowed = {'cycleway','residential','unclassified','tertiary','secondary','service'}
    return (tags.get('highway') in allowed
            and tags.get('bicycle') not in ('no','private','dismount')
            and tags.get('access') not in ('no','private','destination','customers')
            and tags.get('vehicle') not in ('no','private')
            and not any('conditional' in k or 'opening_hours' in k for k in tags))


def pbf_corridor(path):
    import osmium
    class Corridor(osmium.SimpleHandler):
        def __init__(self):
            super().__init__()
            self.elements = []
        def way(self, w):
            tags = dict(w.tags)
            if tags.get('name') != '碧三路' or not eligible(tags):
                return
            points = [dict(lon=n.lon,lat=n.lat) for n in w.nodes]
            if not all(114.23 <= p['lon'] <= 114.35 and 22.60 <= p['lat'] <= 22.75 for p in points):
                return
            self.elements.append(dict(id=w.id,nodes=[n.ref for n in w.nodes],geometry=points,
                                      tags=tags,version=w.version,timestamp=w.timestamp.isoformat()))
    handler = Corridor()
    handler.apply_file(str(path),locations=True)
    return dict(elements=handler.elements,osm3s={'timestamp_osm_base':None})


def extract(osm, endpoint, min_length=10000):
    """Pick a simple shortest path on explicitly mapped cycleways, never add connectors."""
    graph, coords, ways = {}, {}, {}
    for w in osm['elements']:
        t = w.get('tags',{})
        if not eligible(t):
            continue
        ways[w['id']] = w
        for n,p in zip(w['nodes'], w['geometry']):
            coords[n] = [p['lon'],p['lat']]
        one = t.get('oneway:bicycle',t.get('oneway','no'))
        for a,b in zip(w['nodes'],w['nodes'][1:]):
            length = GEOD.inv(*coords[a],*coords[b])[2]
            if length <= 0:
                continue
            for u,v in ([(a,b)] if one in ('yes','1','true') else [(b,a)] if one == '-1' else [(a,b),(b,a)]):
                graph.setdefault(u,[]).append((v,length,w['id']))
    best = None
    # Deterministic selection for M0 fixture only, not a routing API.
    nodes = sorted(graph)
    for start in nodes[::max(1,len(nodes)//150)]:
        dist, prev, queue = {start:0}, {}, [(0,start)]
        while queue:
            cost,u = heapq.heappop(queue)
            if cost != dist[u] or cost > 30000:
                continue
            if min_length <= cost <= 30000 and (best is None or abs(cost-15000) < best[0]):
                path, edges, v = [u], [], u
                while v != start:
                    v,wid = prev[v]
                    path.append(v)
                    edges.append(wid)
                best = (abs(cost-15000),path[::-1],edges[::-1])
            for v,length,wid in graph.get(u,[]):
                new = cost+length
                if new < dist.get(v,float('inf')) and new <= 30000:
                    dist[v],prev[v] = new,(u,wid)
                    heapq.heappush(queue,(new,v))
    if best is None:
        raise RuntimeError('No connected permitted corridor path. No fabricated connector; manual source review needed.')
    _, path, edges = best
    geometry = [coords[n] for n in path]
    d = distances(geometry)
    uncertain = []
    for i,wid in enumerate(edges):
        tags = ways[wid]['tags']
        for reason in ('bridge','tunnel'):
            if tags.get(reason) not in (None,'no'):
                if uncertain and uncertain[-1]['osm_way'] == wid and uncertain[-1]['reason'] == reason and uncertain[-1]['end_m'] == d[i]:
                    uncertain[-1]['end_m'] = d[i+1]
                else:
                    uncertain.append(dict(start_m=d[i],end_m=d[i+1],reason=reason,
                                          treatment='omit elevation and break grade',osm_way=wid))
    return dict(name='SZ-01 碧三路真实骑行走廊',crs='EPSG:4326',direction='OSM node order '+str(path[0])+' to '+str(path[-1]),
                geometry_wgs84=geometry,uncertain_segments=uncertain,
                source=dict(provider='OpenStreetMap',url=endpoint,query=QUERY,
                            osm_base_timestamp=osm.get('osm3s',{}).get('timestamp_osm_base'),
                            node_ids=path,edge_way_ids=edges,access_notice=ACCESS_NOTICE,
                            attribution='© OpenStreetMap contributors, ODbL 1.0 https://www.openstreetmap.org/copyright',
                            ways=[dict(id=w,version=ways[w].get('version'),timestamp=ways[w].get('timestamp'),tags=ways[w]['tags']) for w in sorted(set(edges))]),
                data_updated_at=dict(osm=osm.get('osm3s',{}).get('timestamp_osm_base')),
                extracted_at=datetime.now(timezone.utc).isoformat(),
                export_rights=dict(gpx=True,license='ODbL 1.0',scope='local research; preserve attribution and database obligations'),
                access_status='碧三路：2026-10-01至2027-09-30通告明确不禁自行车；仍须遵守临时封闭和现场告示；未知路面不承诺公路车适用')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh',action='store_true')
    parser.add_argument('--refresh-route',action='store_true',help='Refresh OSM only; reuse verified DEM downloads')
    args = parser.parse_args()
    raw = ROOT/'data/raw'
    manifest_path = raw/'m0-manifest.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8')) if manifest_path.exists() else {'dem':[],'errors':[]}
    for tile in manifest['dem']:
        tile['attribution'] = DEM_CREDIT
    manifest['errors'] = []
    for lon in (113,114):
        name = f'Copernicus_DSM_COG_10_N22_00_E{lon}_00_DEM'
        url = f'https://copernicus-dem-30m.s3.amazonaws.com/{name}/{name}.tif'
        p = raw/(name+'.tif')
        try:
            if args.refresh or not p.exists() or not any(x['url'] == url for x in manifest['dem']):
                info = fetch(url,p)
                info.update(vertical_datum='EGM2008',release='2021',sampling='nearest pixel',attribution=DEM_CREDIT,
                            license_url='https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf')
                manifest['dem'] = [x for x in manifest['dem'] if x['url'] != url]+[info]
        except Exception as e:
            manifest['errors'].append(dict(url=url,error=str(e)))
        manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    osm_path = raw/'m0-bisan.json'
    endpoint = manifest.get('osm',{}).get('url',ENDPOINTS[0])
    if args.refresh or args.refresh_route or not osm_path.exists():
        cached_endpoint = endpoint
        for endpoint in ENDPOINTS:
            try:
                manifest['osm'] = fetch(endpoint,osm_path,urlencode({'data':QUERY}).encode())
                manifest['osm']['query'] = QUERY
                break
            except Exception as e:
                manifest['errors'].append(dict(url=endpoint,error=str(e)))
        else:
            endpoint = cached_endpoint
    try:
        if not osm_path.exists():
            endpoint = PBF_URL
            pbf = raw/'guangdong-latest.osm.pbf'
            if args.refresh or not pbf.exists() or 'pbf' not in manifest:
                manifest['pbf'] = fetch(PBF_URL,pbf)
            osm_path.write_text(json.dumps(pbf_corridor(pbf),ensure_ascii=False),encoding='utf-8')
            manifest['osm'] = dict(url=PBF_URL,file=str(osm_path.relative_to(ROOT)),query=QUERY)
        sample = extract(json.loads(osm_path.read_text(encoding='utf-8')),endpoint,min_length=1000)
        sample['source']['raw_sha256'] = hashlib.sha256(osm_path.read_bytes()).hexdigest()
        sample['source']['acquisition'] = manifest.get('osm',{})
        if endpoint == PBF_URL:
            sample['source']['pbf'] = manifest['pbf']
        (ROOT/'data/samples/sz_01_m0.json').write_text(json.dumps(sample,ensure_ascii=False,indent=2),encoding='utf-8')
        success = True
    except Exception as e:
        success = False
        manifest['errors'].append(dict(url=endpoint,error=str(e)))
    manifest_path.write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(manifest,ensure_ascii=True,indent=2))
    if not success or len(manifest['dem']) != 2:
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
