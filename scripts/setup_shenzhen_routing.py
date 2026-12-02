"""Native, repeatable downloads and reference-complete Shenzhen OSM extraction."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import osmium

BBOX = (113.70, 22.40, 114.68, 22.90)
GH_VERSION = '10.2'
JAR_URL = f'https://repo.maven.apache.org/maven2/com/graphhopper/graphhopper-web/{GH_VERSION}/graphhopper-web-{GH_VERSION}.jar'
PBF_URL = 'https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf'
MANIFEST = ROOT/'data/processed/routing-manifest.json'
POLICY_VERSION = 'sz-bike-access-v3'


def digest(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    with Path(path).open('rb') as f:
        for block in iter(lambda: f.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def in_bounds(lon, lat):
    return BBOX[0] <= lon <= BBOX[2] and BBOX[1] <= lat <= BBOX[3]


def download(url, target, checksum_suffix, algorithm):
    target.parent.mkdir(parents=True, exist_ok=True)
    checksum = target.with_suffix(target.suffix+'.'+algorithm)
    # Cached verified files pin the input; --refresh explicitly opts into new data.
    if target.exists() and checksum.exists() and digest(target,algorithm) == checksum.read_text().split()[0]:
        return
    resolved = subprocess.run(['curl.exe','-fsSLI','--connect-timeout','20','--max-time','60',
                              '-o',os.devnull,'-w','%{url_effective}',url],check=True,capture_output=True,text=True).stdout
    subprocess.run(['curl.exe','-fsSL','--retry','2','--connect-timeout','20','--max-time','60',
                    '-o',str(checksum),resolved+checksum_suffix],check=True)
    expected = checksum.read_text().split()[0]
    if target.exists() and digest(target,algorithm) == expected:
        return
    partial = target.with_suffix(target.suffix+'.part')
    subprocess.run(['curl.exe','-fL','--retry','3','--connect-timeout','20','--max-time','1800',
                    '-C','-','-o',str(partial),resolved],check=True)
    if digest(partial,algorithm) != expected:
        # Never concatenate different dated extracts: retry from byte zero.
        subprocess.run(['curl.exe','-fL','--retry','2','--max-time','1800','-o',str(partial),resolved],check=True)
    if digest(partial,algorithm) != expected:
        raise RuntimeError(f'Checksum mismatch: {url}')
    partial.replace(target)


def blocked(tags):
    """Conservative exclusions where time-dependent access cannot be verified."""
    bicycle_allowed = tags.get('bicycle') in {'yes','designated','permissive','official'}
    # More specific bicycle permission overrides generic vehicle/access tags.
    # use_sidepath is a compulsory sidepath restriction: missing mapped sidepaths
    # are NOT evidence that riding the main carriageway is legal.
    return (tags.get('bicycle') in {'no','private','dismount','use_sidepath'}
            or (not bicycle_allowed and tags.get('access') in {'no','private','customers','destination'})
            or (not bicycle_allowed and tags.get('vehicle') in {'no','private','destination'})
            or any('conditional' in k or 'opening_hours' in k for k in tags)
            or tags.get('highway') in {'motorway','motorway_link','trunk','trunk_link','steps'}
            or (tags.get('highway') in {'footway','pedestrian'} and tags.get('bicycle') not in {'yes','designated','permissive'})
            or tags.get('route') == 'ferry')


def clip(source, destination):
    """Keep complete ways touching bbox and all referenced nodes; trim relations.

    Restriction relations survive only if complete. Network/area relations keep
    their in-extract members; no artificial node or connector is introduced.
    """
    selected_nodes, selected_ways, referenced = set(), set(), set()
    for obj in osmium.FileProcessor(source).with_locations():
        if obj.is_node() and obj.location.valid() and in_bounds(obj.location.lon,obj.location.lat):
            selected_nodes.add(obj.id)
        elif obj.is_way() and any(n.ref in selected_nodes for n in obj.nodes):
            selected_ways.add(obj.id)
            referenced.update(n.ref for n in obj.nodes)
    nodes = selected_nodes | referenced
    counts = dict(nodes=0,ways=0,relations=0)
    part = destination.with_name(destination.stem+'.part.osm.pbf')
    with osmium.SimpleWriter(str(part),overwrite=True) as writer:
        for obj in osmium.FileProcessor(source):
            if obj.is_node() and obj.id in nodes:
                writer.add_node(obj); counts['nodes'] += 1
            elif obj.is_way() and obj.id in selected_ways:
                writer.add_way(obj); counts['ways'] += 1
            elif obj.is_relation():
                members = [m for m in obj.members if (m.type=='n' and m.ref in nodes) or (m.type=='w' and m.ref in selected_ways)]
                if members and (obj.tags.get('type') != 'restriction' or len(members)==len(obj.members)):
                    writer.add_relation(obj.replace(members=members)); counts['relations'] += 1
    part.replace(destination)
    return counts


def bike_input(source, destination):
    part = destination.with_name(destination.stem+'.part.osm.pbf')
    excluded = 0
    with osmium.SimpleWriter(str(part),overwrite=True) as writer:
        for obj in osmium.FileProcessor(source):
            if obj.is_way() and blocked(dict(obj.tags)):
                tags = dict(obj.tags)
                tags['bicycle'] = 'no'
                writer.add_way(obj.replace(tags=tags)); excluded += 1
            else:
                writer.add(obj)
    part.replace(destination)
    return excluded


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--refresh',action='store_true')
    args = parser.parse_args()
    raw, processed = ROOT/'data/raw', ROOT/'data/processed'
    processed.mkdir(parents=True,exist_ok=True)
    jar, pbf = raw/f'graphhopper/graphhopper-web-{GH_VERSION}.jar', raw/'guangdong-latest.osm.pbf'
    if args.refresh:
        for p in (jar.with_suffix('.jar.sha1'), pbf.with_suffix('.pbf.md5')):
            p.unlink(missing_ok=True)
    download(JAR_URL,jar,'.sha1','sha1')
    download(PBF_URL,pbf,'.md5','md5')
    signature = dict(source_sha256=digest(pbf),bbox=BBOX,policy=POLICY_VERSION)
    old = json.loads(MANIFEST.read_text(encoding='utf-8')) if MANIFEST.exists() else {}
    clipped, bike = processed/'shenzhen.osm.pbf', processed/'shenzhen-bike.osm.pbf'
    if old.get('signature') == json.loads(json.dumps(signature)) and all(p.exists() and digest(p)==old.get(k,{}).get('sha256') for p,k in ((clipped,'extract'),(bike,'bike_extract'))):
        print(json.dumps(dict(status='cached',**old),ensure_ascii=True)); return
    start = time.perf_counter()
    reuse_clip = (old.get('signature',{}).get('source_sha256') == signature['source_sha256']
                  and old.get('signature',{}).get('bbox') == list(BBOX)
                  and clipped.exists() and digest(clipped)==old.get('extract',{}).get('sha256'))
    counts = {k:old['extract'][k] for k in ('nodes','ways','relations')} if reuse_clip else clip(pbf,clipped)
    excluded = bike_input(clipped,bike)
    with osmium.io.Reader(str(pbf)) as reader:
        timestamp = reader.header().get('osmosis_replication_timestamp')
    record = dict(signature=signature,graphhopper_version=GH_VERSION,jar_url=JAR_URL,jar_sha256=digest(jar),
                  source_url=PBF_URL,source_bytes=pbf.stat().st_size,data_timestamp=timestamp,
                  acquired_at=datetime.now(timezone.utc).isoformat(),
                  extract=dict(bytes=clipped.stat().st_size,sha256=digest(clipped),**counts),
                  bike_extract=dict(bytes=bike.stat().st_size,sha256=digest(bike),excluded_ways=excluded),
                  extraction_seconds=old['extraction_seconds'] if reuse_clip else time.perf_counter()-start,
                  preparation_seconds=time.perf_counter()-start,attribution='© OpenStreetMap contributors, ODbL 1.0; Geofabrik extract')
    MANIFEST.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(record,ensure_ascii=True,indent=2))


if __name__ == '__main__':
    main()
