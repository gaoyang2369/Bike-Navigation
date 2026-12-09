import html
import json
import os
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from services.api import store
from services.api import geocode
from services.api.overlays import overlay
from services.api.planning import Planner, dem_status
from services.routing.client import RoutingError
from services.api.gpx import export_gpx
from services.api.tiles import TileCache
from services.elevation.core import VERSION, runs

WEB_DIST = Path(__file__).resolve().parents[2]/'apps/web/dist'

SHARE_SCRIPT = '''<script>
document.querySelectorAll('[data-share-route]').forEach(async button => {
  if (!navigator.canShare || !navigator.share) return;
  const status = button.nextElementSibling;
  try {
    const id = button.dataset.shareRoute;
    const response = await fetch('/api/v1/routes/' + id + '/gpx');
    if (!response.ok || response.headers.get('X-Route-Version') !== id) return;
    const file = new File([await response.blob()], id + '.gpx', {type:'application/gpx+xml'});
    if (!navigator.canShare({files:[file]})) return;
    button.hidden = false;
    button.onclick = async () => {
      try {
        await navigator.share({files:[file]});
        status.textContent = '已唤起系统分享，不代表已导入或发送到码表；如未出现 iGPSPORT 请改用上方下载按钮手动导入';
      } catch (error) {
        status.textContent = error.name === 'AbortError' ? '分享已取消；可使用下载按钮手动导入。' : '分享不可用，请使用下载按钮手动导入。';
      }
    };
  } catch (_) { /* Standard download remains available. */ }
});
</script>'''


def page(r):
    esc = html.escape
    d, z = r['cumulative_distance'], r['elevation_processed']
    values = [x for x in z if x is not None]
    low, high = (min(values), max(values)) if values else (0,1)
    lines = []
    for a,b in runs(z):
        points = ' '.join(f'{10+580*d[i]/d[-1]:.1f},{170-150*(z[i]-low)/max(1,high-low):.1f}' for i in range(a,b))
        lines.append(f'<polyline points="{points}" fill="none" stroke="#087e8b" stroke-width="2"/>')
    rows = ''.join('<tr>'+''.join(f'<td>{c[k]:.2f}</td>' if c[k] is not None else '<td>未知</td>' for k in
                   ('start_m','length_m','cumulative_ascent','net_elevation_gain','average_grade','steepest_100m'))+'</tr>' for c in r['climbs'])
    s = r['summary']
    return f'''<article><h2>{esc(r['name'])}</h2><p>版本：<code>{r['route_version_id']}</code></p>
    <p>{esc(r['source']['attribution'])}</p><details><summary>数据来源与审计信息</summary><p>{esc(json.dumps(r['source'],ensure_ascii=False))}</p></details>
    <p>{s['distance_m']/1000:.3f} km；已知区间估计爬升 {s['known_ascent_m']:.1f} m / 下降 {s['known_descent_m']:.1f} m</p>
    <p>GLO-30 是约 30 m 地表模型；非实测道路高程。状态：{s['elevation_status']}。缺测不补零。</p>
    <p>不确定段：{esc(json.dumps(r['uncertain_segments'],ensure_ascii=False))}</p>
    <svg viewBox="0 0 600 200" role="img" aria-label="海拔剖面，空白表示未知">{''.join(lines)}
    <text x="5" y="195">0 — {d[-1]/1000:.2f} km / 海拔 {low:.1f} — {high:.1f} m</text></svg>
    <div style="overflow:auto"><table><tr><th>起点 m</th><th>坡长 m</th><th>累计爬升 m</th><th>净高差 m</th><th>均坡 %</th><th>最陡100m %</th></tr>{rows}</table></div>
    <p><a href="/api/v1/routes/{r['route_version_id']}/gpx">下载 GPX 1.1</a></p>
    <button hidden data-share-route="{r['route_version_id']}">系统文件分享</button><p role="status"></p></article>'''


class Location(BaseModel):
    lon: float = Field(ge=113.70,le=114.68,allow_inf_nan=False)
    lat: float = Field(ge=22.40,le=22.90,allow_inf_nan=False)
    name: str | None = Field(default=None,max_length=200)


class PlanRequest(BaseModel):
    origin: Location
    destination: Location
    waypoints: list[Location] = Field(default_factory=list,max_length=8)
    avoid_unpaved: bool = False
    alternatives: bool = True
    strategies: list[Literal['balanced', 'less_climb', 'greenway']] | None = Field(default=None, min_length=1, max_length=3)


def create_app(directory=store.DEFAULT,planner=None,poi_path=geocode.DEFAULT,web_dist=WEB_DIST,tile_cache=None):
    app = FastAPI(title='Bike-Navigation')
    web_dist = Path(web_dist)
    app.mount('/assets',StaticFiles(directory=web_dist/'assets',check_dir=False),name='web-assets')
    app.get('/api/v1/overlays/{name}')(overlay)
    planner = planner or Planner()
    tile_cache = tile_cache or TileCache()
    @app.get('/api/v1/tiles/{style}/{z}/{x}/{y}.png')
    async def tile(style: str,z: int,x: int,y: int,request: Request):
        return await tile_cache.get(style,z,x,y,request.headers.get('referer'))
    app.add_middleware(CORSMiddleware,
        allow_origins=os.getenv('BIKE_CORS_ORIGINS','http://localhost:5173,http://127.0.0.1:5173').split(','),
        allow_methods=['GET','POST'],allow_headers=['Content-Type'],
        expose_headers=['X-Route-Version','Content-Disposition'])
    def get(identity):
        try:
            return store.read(identity,directory)
        except FileNotFoundError:
            raise HTTPException(404,'Route version not found')
    @app.get('/health')
    def health(include_routes: bool = True):
        versions = [get(p.stem) for pattern in ('m0-*.json','v1-*.json')
                    for p in sorted(Path(directory).glob(pattern))] if include_routes else []
        return dict(status='ok',analysis_params_version=VERSION,
                    routing=planner.routing.status(),poi_index=geocode.status(poi_path),dem=dem_status(),
                    routes=[dict(route_version_id=r['route_version_id'], data_updated_at=r['data_updated_at']) for r in versions])
    @app.get('/api/v1/geocode')
    def search(q: str = Query(min_length=1,max_length=100),limit: int = Query(default=8,ge=1,le=20)):
        return dict(results=geocode.search(q,limit,poi_path),crs='EPSG:4326',
                    attribution='© OpenStreetMap contributors, ODbL 1.0')
    @app.post('/api/v1/plan')
    def plan(request: PlanRequest):
        try:
            return planner.plan(request.model_dump(),directory)
        except RoutingError as exc:
            raise HTTPException(exc.status,str(exc)) from exc
    @app.get('/api/v1/routes/{identity}')
    def route(identity: str):
        return get(identity)
    @app.get('/api/v1/routes/{identity}/gpx')
    def gpx(identity: str):
        r = get(identity)
        return Response(export_gpx(r),media_type='application/gpx+xml; charset=utf-8',
                        headers={'Content-Disposition':f'attachment; filename="{identity}.gpx"',
                                 'X-Route-Version':identity, 'Cache-Control':'no-store'})
    @app.get('/',response_class=HTMLResponse)
    def home():
        if (web_dist/'index.html').is_file():
            return FileResponse(web_dist/'index.html',headers={'Cache-Control':'no-cache'})
        return HTMLResponse('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>骑向深圳 · 构建前端</title><h1>前端尚未构建</h1><p>在 apps/web 目录执行 npm ci 和 npm run build，然后刷新此页。</p><a href="/debug/m0">M0 内部检验页</a></html>',status_code=503)
    @app.get('/debug/m0',response_class=HTMLResponse)
    def debug_m0():
        report = Path(directory)/'report.json'
        if report.exists():
            identity = json.loads(report.read_text(encoding='utf-8'))['route_version_id']
            items = [page(get(identity))]
        else:
            items = [page(get(p.stem)) for pattern in ('m0-*.json','v1-*.json') for p in sorted(Path(directory).glob(pattern))]
        return '''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
        <title>M0 GPX 自检</title><style>body{font:16px system-ui;max-width:850px;margin:auto;padding:16px;overflow-wrap:anywhere}td,th{padding:8px;border:1px solid #ddd}a{display:inline-block;padding:16px;background:#def}svg{width:100%}</style>
        <h1>M0 局域网文件验证</h1><p>仅本机/局域网研究；下载不表示已导入或已发送到码表。实机验证待完成。</p>'''+(''.join(items) or '<p>尚无真实路线。先运行数据获取与流水线。</p>')+SHARE_SCRIPT+'</html>'
    return app


app = create_app()
