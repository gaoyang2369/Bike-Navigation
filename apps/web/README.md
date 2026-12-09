# 骑向深圳 · M1-C

Vite + React + TypeScript + Leaflet 手机规划页。所有搜索、算路、分析与 GPX 均请求同源 FastAPI；不含硬编码路线结果。

## 本机启动

本仓库 M1-A 的 `.venv`、深圳 GraphHopper 图、POI SQLite 与 GLO-30 数据应已就绪。首次安装/更新前端后，在仓库根目录执行：

```powershell
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web run build
.\.venv\Scripts\python.exe scripts/start_app.py
```

打开终端打印的 `手机访问地址`，手机与电脑连接同一 Wi-Fi。只需首次允许 Python 在 Windows **专用网络**接收入站连接（如系统提示）。之后日常启动只执行最后一条命令。`Ctrl+C` 回收本脚本启动的 API / GraphHopper；复用的 GraphHopper 不会被停止。`--check` 可验证启动及回收，`--port 8001` 可换端口。

搜索并选择起终点，或点击地图设点 → 规划 → 比较候选、滑动海拔曲线、点击爬坡 → 在面板底部导出 GPX。编辑途经点会立即重算（最多 8 个；后端有途经点时返回一条路线）。手动导入 iGPSPORT App，再蓝牙同步 BSC300；实机结果待测。

局域网 HTTP 通常不允许定位或文件分享，地点搜索、地图选点和普通下载仍可使用。定位被拒不会阻塞规划。

## 开发与检查

```powershell
npm.cmd --prefix apps/web run dev
npm.cmd --prefix apps/web run typecheck
npm.cmd --prefix apps/web run test
npm.cmd --prefix apps/web run build
# 浏览器检查需要已启动的真实本地应用，默认 127.0.0.1:8000
Push-Location apps/web
npx.cmd playwright install chromium
npm.cmd run test:browser
Pop-Location
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/check_m1b_http.py
```

Vite 开发服务器将 `/api` 与 `/health` 代理至本机 8000。构建后的 `/` 与 `/assets/*` 由 FastAPI 同源提供，M0 内部检验页为 `/debug/m0`。

## 底图

默认 CyclOSM，可切换 OSM 标准。两者使用 WGS84 经纬度定位、Web Mercator 瓦片显示，无 GCJ-02 偏移。保留屏幕上的 OSM / CyclOSM / OSM France 署名。M1-C 通过同源 `/api/v1/tiles/` 按需缓存单张瓦片 7 天（深圳 z10–18），缓存位于 gitignored `data/processed/tile-cache/`；不提供批量预取或离线下载。首次新视野仍依赖外网，命中后从本机读取。

CARTO 自 2026 年 9 月起要求 key，无 key 实测返回占位水印。因此 Carto 选项未配置时隐藏，不影响其他底图。若需要启用，请本人在 [CARTO 官方页面](https://carto.com/basemaps/apikey/) 申请并确认适用条款，将 `VITE_CARTO_BASEMAP_KEY` 放入 gitignored 的 `apps/web/.env.local`，重新构建。它是浏览器可见的底图访问 key，应配置来源限制，不能填入服务端秘密。未开通付费服务；本次未验证带 key 的 Carto 瓦片。

## 文件职责

- `App.tsx`：规划、候选、途经点与抽屉状态；请求取消和代次校验。
- `SearchBox.tsx`：250 ms 防抖、中文候选和键盘选择。
- `MapView.tsx`：Canvas 轨迹、坡度分色、吸附图钉及原选点连线、路段 HUD、地图选点与爬坡聚焦。
- `ElevationChart.tsx`：分段 SVG 曲线、触控/键盘读数，使用原路线点索引与地图双向同步。
- `ExportControls.tsx`：校验 GPX 响应版本、拦截晚到下载、渐进文件分享。
- `model.ts` / `types.ts` / `api.ts`：显示规则、契约与 HTTP 边界。
- `*.test.ts(x)` / `browser/planner.spec.ts`：离线回归与真实浏览器链路。

桌面连续测试可用“清空重选”；搜索副标题辅助区分同名地点。鼠标悬停/点击路线或曲线可查看当前路段名与类型；>20 m 的吸附距离会提示，原点连线不是可骑路线。

浏览器回归使用瓦片夹具，避免自动化缩放批量请求公共瓦片；路由/搜索/高程/GPX 仍使用真实本地服务。详细实测与限制见 [M1-C 验证记录](../../docs/evidence/m1c-routing-quality.md)，历史交付见 [M1-B 验证记录](../../docs/evidence/m1b-verification.md)。
