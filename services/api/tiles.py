"""Demand-only Shenzhen raster cache. Fixed upstreams, no prefetch or URL proxy."""
import asyncio
import hashlib
import math
from pathlib import Path
import time

import httpx
from fastapi import HTTPException
from fastapi.responses import Response

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT/'data/processed/tile-cache'
TTL = 604800
PNG = b'\x89PNG\r\n\x1a\n'
UPSTREAMS = {'osm':'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
             'cycle':'https://a.tile-cyclosm.openstreetmap.fr/cyclosm/{z}/{x}/{y}.png'}
USER_AGENT = 'Bike-Navigation/0.1 (local Shenzhen research; https://github.com/gaoyang2369/Bike-Navigation)'


def tile_xy(lon,lat,z):
    n = 2**z
    return int((lon+180)/360*n),int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*n)


def validate(style,z,x,y):
    if style not in UPSTREAMS or not 10<=z<=18:
        raise HTTPException(404,'Unsupported tile')
    west,south = tile_xy(113.70,22.40,z)
    east,north = tile_xy(114.68,22.90,z)
    if not (west<=x<=east and north<=y<=south):
        raise HTTPException(404,'Outside Shenzhen tile coverage')


class TileCache:
    def __init__(self,directory=CACHE,transport=None):
        self.directory = Path(directory)
        self.transport = transport
        self.locks = [asyncio.Lock() for _ in range(64)]
        self.limit = asyncio.Semaphore(4)

    async def get(self,style,z,x,y,referer=None):
        validate(style,z,x,y)
        path = self.directory/style/str(z)/str(x)/f'{y}.png'
        lock = self.locks[int.from_bytes(hashlib.sha256(str(path).encode()).digest()[:2])%64]
        async with lock:
            cached = path.read_bytes() if path.is_file() else None
            if cached and cached.startswith(PNG) and time.time()-path.stat().st_mtime < TTL:
                return self.response(cached,'HIT')
            headers = {'User-Agent':USER_AGENT,'Accept':'image/png'}
            if referer: headers['Referer'] = referer
            try:
                async with self.limit:
                    async with httpx.AsyncClient(timeout=httpx.Timeout(12,connect=4),transport=self.transport,
                                                 follow_redirects=False) as client:
                        async with client.stream('GET',UPSTREAMS[style].format(z=z,x=x,y=y),headers=headers) as upstream:
                            upstream.raise_for_status()
                            blob = bytearray()
                            async for chunk in upstream.aiter_bytes():
                                blob.extend(chunk)
                                if len(blob)>2*1024*1024: raise ValueError('Oversized raster')
                            content = bytes(blob)
                            if not content.startswith(PNG): raise ValueError('Non-PNG upstream response')
                path.parent.mkdir(parents=True,exist_ok=True)
                part = path.with_suffix('.part')
                part.write_bytes(content); part.replace(path)
                return self.response(content,'MISS')
            except (httpx.HTTPError,ValueError) as exc:
                # Never cache upstream errors/HTML; allow a visible UI fallback.
                raise HTTPException(502,'Basemap temporarily unavailable; try another style') from exc

    @staticmethod
    def response(blob,state):
        return Response(blob,media_type='image/png',headers={
            'Cache-Control':f'public, max-age={TTL}','X-Tile-Cache':state,
            'ETag':'"'+hashlib.sha256(blob).hexdigest()+'"'})
