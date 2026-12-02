# M1-B Web 规划与坡度分析验证

日期：2026-12-02（Asia/Shanghai）。基线：`feat/m1a-routing-and-search` / `9d66d76`。交付分支：`feat/m1b-web-planner-ui`。

## 结论与范围

已完成真实搜索 → 自动规划 → 坡度地图 / 双向联动曲线 / 爬坡 → 当前候选 GPX 的同源 Web 闭环。替换首页，保留 `/debug/m0`。工程检查通过；浏览器验证使用 Chromium 桌面及 412 × 915 触控模拟，**不是小米 13 Ultra 或 BSC300 实机通过记录**。

默认 CyclOSM 和可切换 OSM 已显示真实深圳瓦片。Carto 适配已保留，但当前官方要求 key，本机未配置，选项诚实禁用，带 key 的 Carto 显示待验证。这是外部服务条件变化，未开通任何付费服务。

## 设计与版本约束

- 前端：React 19.3.1、TypeScript 7.0.2、Vite 8.4.0、Leaflet 1.9.4；版本由 lockfile 固定。Leaflet `preferCanvas: true`，以 WGS84 经纬度定位；没有坐标偏移转换。
- 起终点 250 ms 防抖搜索、键盘选择、地图设点、定位失败退回手选、起终点互换、最多 8 个途经点。三个快捷入口都实时 geocode + plan，无固定几何结果。
- 备选在主路线下面绘制，点击可切换；候选标签同时给出距离、已知爬升和相对主线差值。未知路面不会被推断成铺装。
- 距离与海拔使用后端快照；曲线与地图共享原始采样点索引。未知段不连线、不补零，零及负海拔保留。触控、鼠标与键盘均可读数；爬坡卡片聚焦地图并标出曲线区间，累计爬升与净高差分列。
- 编辑/开始重算立即清除旧候选并禁用导出；AbortController + 请求代次拒绝迟到结果。候选切换直接激活后端已分配的相应不可变版本，地图/指标/曲线/爬坡/下载同步切换。
- GPX 请求 URL 由当前版本派生，额外验证 `X-Route-Version`；下载请求返回后再次核验当前版本，防止中途切换后的旧文件下载。文件分享只在实际 `canShare({files})` 成功时展示，提示明确不等于导入/同步码表。
- FastAPI `/` 返回 dist，`/assets/*` 同源服务；未构建返回 503 与构建说明。历史 API、404 和 `/debug/m0` 继续可用。
- `start_app.py` 仅监听 GraphHopper 本机接口，API 监听 `0.0.0.0:8000`；识别物理 WLAN，排除虚拟适配器和 198.18/15，复用已运行引擎，仅清理自己启动的进程树。

## 自动化真实输出

运行环境：Windows / PowerShell、Python 3.13 `.venv`、Node 24 / npm 11、Java 25；没有 Docker。

```text
npm run typecheck
> tsc --noEmit
退出码 0，零错误

npm run test
Test Files  2 passed (2)
Tests       21 passed (21)
Duration    2.40s

npm run build
vite v8.4.0
24 modules transformed
dist/index.html                   0.64 kB | gzip: 0.44 kB
dist/assets/index-CpzDqOCR.css    29.67 kB | gzip: 10.11 kB
dist/assets/index-CNy5hyHS.js    396.19 kB | gzip: 122.57 kB
built in 199ms

npm run test:browser
4 passed (13.2s)

python -m pytest -q
56 passed, 1 warning in 1.53s

python scripts/check_m1b_http.py
{"case": "M1A-01", "status": "PASS", "gpx_files": 3}
{"case": "M1A-02", "status": "PASS", "gpx_files": 3}
{"case": "M1A-03", "status": "PASS", "gpx_files": 2}
{"status": "PASS", "frontend": true, "assets": 2, "dependencies": 3, "cases": 3, "gpx_files": 8}
```

构建产物实占：HTML 643 B、JS 396,196 B、CSS 29,677 B，总计 **426,516 B**。上述 gzip 数为 Vite 构建估计，不声称 FastAPI 已启用传输压缩。首次 npm 安装审计 0 vulnerabilities。

Vitest 覆盖坡度边界、桥/隧/缺测、零与负高程、SVG 留白、距离到 WGS84 原点映射、晚到请求、当前候选下载、响应版本错误、StrictMode、分享能力/诚实提示、搜索防抖。pytest 保留原 53 项并新增静态挂载/构建缺失/404/路径越界、WLAN 过滤、真实进程树回收。唯一 Python 警告来自 Starlette TestClient 的 httpx 弃用提示，未影响断言。

Playwright 四项真实链路：

1. 点击实际 Canvas 路线像素同步曲线；邻近地图点加途经点触发真实重算为一条候选，删除再重算，互换起终点再次规划；版本均更新。
2. 手机尺寸真实碧三路规划、备选切换、曲线触控/键盘同步地图、爬坡高亮、下载文件名严格匹配选中版本；无脚本错误或水平溢出。
3. 中文搜索、地图设终点、编辑后旧下载失效；显式模拟拒绝定位并验证友好退路。
4. 桌面 1440 × 1000、CyclOSM / OSM 切换、未配置 Carto 禁用、署名、无水平溢出。

## 真实三组路线与 GPX

全部使用本地 GraphHopper 10.2、70,523 条 POI、2 张真实 Copernicus GLO-30；三个 `/health` 依赖均 ready。每个候选验证存储 JSON 与响应一致、GPX 响应版本/文件名、官方 GPX 1.1 XSD、单 `<trkseg>`、逐点坐标和有效海拔，未知点省略 `<ele>`。

| 路线 | 候选 | 主线 km | 已知估计爬升 m | 最陡 100 m | 主线未知高程 km | 主线 GPX 点数 / 字节 | 全候选 XSD |
| --- | ---: | ---: | ---: | ---: | ---: | --- | --- |
| 深圳湾公园 → 莲花山公园 | 3 | 23.150 | 229.4 | 19.42% | 0.824 | 1,739 / 120,903 | 3/3 PASS |
| 莲花山公园 → 梧桐山社区 | 3 | 23.444 | 376.6 | 15.10% | 2.370 | 1,711 / 118,015 | 3/3 PASS |
| 碧三路 → 盐三路 | 2 | 6.339 | 269.5 | 22.94% | 0.286 | 517 / 36,917 | 2/2 PASS |

备选距离 / 已知估计爬升：第一组 20.228 km / 160.4 m、20.015 km / 162.4 m；第二组 22.314 km / 374.2 m、24.659 km / 446.0 m；第三组 5.934 km / 234.2 m。全组 HTTP 规划+快照+下载校验耗时 3,130 / 2,251 / 378 ms（该轮与浏览器检查同时运行，不是性能基准）。

最差样本仍是第二组主线 2.370 km 未知高程、第三组主线 22.94% DSM 估计局部坡度；第三组路面属性 100% 未知。全候选最大 GPX 127,606 B / 1,815 点。界面展示这些限制，没有把已知估计当成全程精确值。

机器可读报告：gitignored `data/processed/m1b/http-report.json`（含各版本 ID、摘要、GPX SHA256、未知 ele 数）；浏览器截图 `mobile-empty.png`、`mobile-planned.png`、`mobile-profile.png`、`desktop-planned.png` 位于同目录，已查看核验。真实新规划会生成新版本 ID，报告复跑会覆盖。

## 启动、失败样本与处理

实测输出：

```text
Starting GraphHopper...
Local: http://127.0.0.1:8000/
手机访问地址: http://10.154.76.250:8000/ (WLAN)
Same Wi-Fi required. Ctrl+C stops owned services.
Stopping owned services...
PASS: Ctrl+C cleanup; no listeners on 8000, 8001, 8989
```

- `--check` 在引擎未运行时自动启动、等候 ready、验证三依赖并回收；另外 `--port 8001 --check` 复用原有 GraphHopper，退出后原服务仍可完成浏览器测试。最终 Ctrl+C 实测回收自有进程，相关端口均不再监听。
- CARTO 无 key 返回 HTTP 成功但图像是 “API KEY REQUIRED”，不能只靠网络状态当作地图通过。已以实际截图发现并修正为默认 CyclOSM、无 key 禁用 Carto。依据：[CARTO 官方 key 要求](https://carto.com/basemaps/apikey/)。带 key 的显示未验证。
- 最初 Edge 自动化在启动时自行退出，尚未进入页面；改用 Playwright Chromium 后四项实测通过。正式浏览器脚本使用 Chromium；不能将 Edge 启动失败归因于页面或当作 Edge 兼容通过。
- 公共瓦片可能慢或失败：加载错误/首次等候超过 8 秒提供切换提示，地图图层、搜索、算路与本地 GPX 相互独立。保留 [OSM 署名与瓦片使用约束](https://operations.osmfoundation.org/policies/tiles/)，不批量预取。
- 初版浏览器截图暴露手机面板遮挡端点，已调整 fitBounds 避让顶部规划栏和底部抽屉，并重跑触控测试。

## 用户复现与待实机项

首次前端安装与构建：

```powershell
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web run build
```

日常仅需：

```powershell
.\.venv\Scripts\python.exe scripts/start_app.py
```

手机连接同一 Wi-Fi → 打开脚本打印的地址（本轮 `http://10.154.76.250:8000/`，网络变化后以新输出为准）→ 搜索起终点或选一个体验入口 → 规划、选候选、滑动曲线/点击爬坡 → 向上滚动抽屉到末尾导出 GPX → iGPSPORT App 手动导入并保存路书 → 蓝牙同步 BSC300。仅在实际 App / 码表确认后认定导入或同步成功。

待人工核验：小米真实浏览器触控与系统缩放、局域网/防火墙、HTTP 定位拒绝后的操作、GPX 下载目录/Android 打开方式、当前 iGPSPORT App 导入入口、BSC300 同步与连续轨迹/缺 ele、道路现场通行及 DSM 坡度误差。约十组正式样本与 holdout、实骑高程校准仍属后续工作。未对公网部署合规或真机导航成功作结论。

完整命令与模块分工见 [apps/web/README.md](../../apps/web/README.md)。依赖目录、构建产物、日志、截图、路网、图缓存、DEM 与 SQLite 全部留在 Git 忽略路径。
