"""Time one explicitly chosen visible tile, then revisit exactly the same tile.

No loops over coordinates/zoom levels, cache eviction, warming or prefetch.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import httpx
from services.api.tiles import tile_xy,PNG


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--style',choices=['cycle','osm'],required=True)
    parser.add_argument('--zoom',type=int,choices=range(10,19),default=16)
    parser.add_argument('--lon',type=float,default=114.0579)
    parser.add_argument('--lat',type=float,default=22.5431)
    args=parser.parse_args()
    x,y=tile_xy(args.lon,args.lat,args.zoom)
    path=f'/api/v1/tiles/{args.style}/{args.zoom}/{x}/{y}.png'
    records=[]
    with httpx.Client(base_url='http://127.0.0.1:8000',timeout=25,trust_env=False) as client:
        for attempt in ('requested','revisited'):
            started=time.perf_counter()
            response=client.get(path,headers={'Referer':'http://127.0.0.1:8000/'})
            record=dict(attempt=attempt,status=response.status_code,ms=(time.perf_counter()-started)*1000)
            if response.status_code==200:
                assert response.content.startswith(PNG)
                record.update(cache=response.headers['x-tile-cache'],bytes=len(response.content),sha256=hashlib.sha256(response.content).hexdigest())
            records.append(record)
    report=dict(style=args.style,path=path,records=records)
    out=ROOT/'data/processed/m1c';out.mkdir(parents=True,exist_ok=True)
    (out/f'tile-{args.style}-z{args.zoom}.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
    if not all(r['status']==200 for r in records):raise SystemExit(1)
    assert records[0]['sha256']==records[1]['sha256']
    assert records[1]['cache']=='HIT'


if __name__=='__main__':main()
