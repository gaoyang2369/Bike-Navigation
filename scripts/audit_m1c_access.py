"""Audit observed v2/v3 exclusions on the same preserved OSM file (no edits)."""
import json
from collections import Counter
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import osmium
from scripts.setup_shenzhen_routing import blocked


def v2(tags):
    return (tags.get('bicycle') in {'no','private','dismount','use_sidepath'}
        or tags.get('access') in {'no','private','customers','destination'}
        or tags.get('vehicle') in {'no','private'}
        or any('conditional' in k or 'opening_hours' in k for k in tags)
        or tags.get('highway') in {'motorway','motorway_link','trunk','trunk_link','steps'}
        or (tags.get('highway') in {'footway','pedestrian'} and tags.get('bicycle') not in {'yes','designated','permissive'})
        or tags.get('route')=='ferry')


def main():
    counts=Counter();changed=[];sidepaths=[]
    for obj in osmium.FileProcessor(ROOT/'data/processed/shenzhen.osm.pbf').with_locations():
        if not obj.is_way():continue
        tags=dict(obj.tags);old,new=v2(tags),blocked(tags)
        if old:counts['v2_excluded']+=1
        if new:counts['v3_excluded']+=1
        if old and tags.get('highway'):counts['v2_highway_'+tags['highway']]+=1
        if old!=new or tags.get('bicycle')=='use_sidepath':
            points=[(n.lon,n.lat) for n in obj.nodes if n.location.valid()]
            record=dict(id=obj.id,tags=tags,first_node=points[0] if points else None,blocked_v2=old,blocked_v3=new)
            if old!=new:changed.append(record)
            else:sidepaths.append(record)
    report=dict(counts=counts,changed=changed,use_sidepath=sidepaths)
    out=ROOT/'data/processed/m1c/access-audit.json'
    out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(dict(counts=counts,changed=len(changed),use_sidepath=len(sidepaths))))


if __name__=='__main__':main()
