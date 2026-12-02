# M1-C 路线质量、吸附对齐与桌面验证

实测日期：2026-12-02，Asia/Shanghai。基线 `feat/m1b-web-planner-ui` / `03fa215`，交付分支 `feat/m1c-routing-quality-and-alignment`。没有进行手机或码表实机测试。

## 结论

已实现吸附图钉/原选点连线与距离提示、`sz-bike-access-v3` 路网和权重模型、距离分段路段属性/HUD、按需瓦片缓存、POI 代表点及消歧、副标题、清空重选和详情自动滚动。五组样本全通过真实算路/高程/GPX XSD。

固定同一组起终点，四组主路线分别缩短 12.62%、3.69%、11.62%、2.30%，碧三路组未改善。POI 优化后的完整体验变化单列，不把更换起终点造成的距离变化归功于算路模型。不存在“全城最短/最安全/未知路面已铺装”的结论。

## C1 / C3 界面与接口

- 规划成功后主图钉使用激活候选的 `snapped_waypoints`，并从该候选的 `requested_points` 追溯原始点。吸附大于 20 m 时绘制小圆点、细灰虚线与距离提示；未规划时仍显示原选点。前端没有改写 WGS84 或 GPX。
- Leaflet 瓦片 `updateWhenZooming: false`、`keepBuffer: 4`，原生缩放 10–18，限制深圳显示瓦片范围。`keepBuffer` 留存已经加载的邻近瓦片，不是批量预抓取。
- GraphHopper 增加 `details=street_name`，保留原明细；客户端将原几何索引转换为 `road_segments[{start_m,end_m,street_name,road_class,surface}]`。高程重采样后仍按累计米数查询，避免拿原几何索引误查密化后的点。新增字段在快照落库和哈希计算前生成。
- 地图/曲线共享当前采样点，HUD 显示路段名称、道路类型及未知高程提示。无名/未标路面如实保留；未推断为铺装。历史快照没有 `road_segments` 时显示未知而非套用其他路线信息。
- POI 索引版本 3：公园/区域/地标 way 取 bbox 中心附近真实节点；relation 合并成员真实节点再选代表点。不是虚构几何中心，也不宣称它是入口。保留道路代表点原规则，便于同一碧三路走廊比较。
- 索引仍为 70,523 条，重建 117.380 s。消歧副标题来自地址/英文名，缺失时显示坐标位置；保留相隔较远的同名地点，兼容旧 SQLite schema。
- 展开详情平滑滚入当前面板视野，尊重减少动画偏好；编辑态“清空重选”取消旧请求并同时清空选点、候选、搜索文本与导出状态。浏览器回归曾发现仅清空选点而保留输入文本的问题，已修复并复测。

## C2：先审计，再改变规则

同一份 Geofabrik 广东源，时间戳 `2026-12-01T20:58:13Z`，SHA256 `388cf8cb35caf6bc6135dcaafa1d48953b5ef793b7ba16f4b5b3813df4c64956`；深圳原始提取 SHA256 `ee9360a3511176c51fc4b7889494734de9b4aee29abded71998bf1ccabd35a36`，没有为了对比更换底层数据。

### 限制标签审计

- v2 的 82,953 条封禁记录中有 81,305 条 highway；其中 **54,644 条 footway、7,828 条 steps**，另外包含高速/快速路等。不能把总数直接解释为 82,953 条“深圳可骑道路误封”。
- `bicycle=use_sidepath` 共 73 条，原始首节点纬度全部在 22.41647–22.45874°N，位于本次提取范围南部；例如南運路 Nam Wan Road（way/49613637）。本轮没有证据表明它们是五组深圳城区绕行的根因。
- 该标签语义是应使用旁侧自行车道；“未映射独立辅道”不能证明机动车主路合法可骑，因此 **v3 保留这 73 条限制**，没有凭地图缺失去掉限制或伪造辅道。[OSM 标签定义](https://wiki.openstreetmap.org/wiki/Tag:bicycle%3Duse_sidepath)
- 修正可证实的许可优先级：更具体的 `bicycle=yes/designated/permissive/official` 可以覆盖泛化的 `access` / `vehicle` 限制；明确 bicycle 禁止、dismount、motorway/trunk/steps/ferry 和未核实 conditional/opening_hours 继续拒绝。单行方向标签不变，沿用 GraphHopper 的方向约束。[GraphHopper 10.2 自行车访问解析](https://github.com/graphhopper/graphhopper/blob/10.2/core/src/main/java/com/graphhopper/routing/util/parsers/BikeCommonAccessParser.java)
- 审计共释放 **87 条**明确有自行车许可的记录，同时新增拒绝 **4 条**无自行车豁免的 `vehicle=destination`；净减少 83，v3 最终封禁 **82,870 条**。其中只有 **5 条**是 `access=destination` 且明确许可自行车：way/358733293、776917137、776917138、776917139、1428327443。前四条在福田铺装服务道/停车通道，后一条为定原路；没有把所有目的地通道当成可自由穿行的公园入口。

完整逐 way 标签/位置审计保存在 gitignored `data/processed/m1c/access-audit.json`，可用 `scripts/audit_m1c_access.py` 重现。没有将未核实开放时间或现场临时管制声明为已解决。

### 模型参数与重建

- `(TRACK || PATH || BRIDLEWAY) && surface == MISSING` 乘 **0.15**；已标 asphalt/concrete/paved 的小路不受此条重罚。
- `distance_influence` 70 → **180**，加强距离代价以减少为路网偏好付出的大绕行；CYCLEWAY 1.2 → **1.3**，已知铺装 residential/tertiary/secondary 乘 **1.1**，保留 bike_priority 与 bike_network。是本轮统一模型，不针对个别样本设置例外。
- 继续禁止高速/快速路/台阶/轮渡及明确禁骑；没有改写单行方向，没有把 unknown 标成 paved。
- v3 自行车 PBF **33,111,676 B**，SHA256 `ca9b277f063da7a4c6f503fbbc3dc59b0d719eec32a28dc372252b570e455543`。旧 PBF、POI、模型、配置、manifest、图输入签名与 graph 保留在 `data/processed/m1c/baseline-v2/`。
- GraphHopper 10.2 / Java 25 原生重建：冷启动就绪 **12.941 s**，采样峰值 RSS **1,215,119,360 B**，heap 上限 2g。全程没有 Docker。

## C4：五组量化对比

下面均为主候选。`track/path` 是 OSM road_class 的长度比例，只能作路类代理指标，**不等于已证实野路比例**；未知路面也不等于未铺装。爬升为已知区间 GLO-30 估计。所有阶段使用相同 `m1-v0.2`，没有调高程算法。

### 固定 O/D 的公平模型比较

| 起终点 | v2 km | v3 固定点 km | 距离减少 | 爬升 m：v2 → v3 | 最陡 100 m：v2 → v3 | track/path：v2 → v3 | 起/终吸附 m（两版相同） | 桥隧段：v2 → v3 | XSD |
| --- | ---: | ---: | ---: | --- | --- | --- | --- | --- | --- |
| 深圳湾公园 → 莲花山公园 | 23.150 | 20.228 | 12.62% | 229.4 → 160.4 | 19.42% → 12.03% | 0.019% → 0.022% | 23.5 / 8.9 | 11 → 7 | PASS |
| 莲花山公园 → 梧桐山社区 | 23.444 | 22.579 | 3.69% | 376.6 → 381.6 | 15.10% → 15.23% | 0 → 0 | 8.9 / 6.5 | 5 → 11 | PASS |
| 碧三路 → 盐三路 | 6.339 | 6.339 | 0% | 269.5 → 269.5 | 22.94% → 22.94% | 0 → 0 | 0.1 / <0.1 | 5 → 5 | PASS |
| 市民中心 → 深圳湾公园 | 21.484 | 18.987 | 11.62% | 167.0 → 110.0 | 15.25% → 6.73% | 0.021% → 0.024% | 39.8 / 23.5 | 10 → 6 | PASS |
| 大沙河生态长廊 → 莲花山公园 | 16.357 | 15.981 | 2.30% | 303.2 → 313.5 | 17.79% → 17.25% | 0 → 0 | 3.7 / 8.9 | 3 → 3 | PASS |

第一组 v3 主候选相当于 v2 已存在的较短备选：主要是代价权重和排序变化，不能将缩短的 2.922 km 全部归因于“解封道路”。第二、五组固定点主路线虽缩短，爬升略有增加，第二组桥隧也增加，不能宣传为全面更优。

### 新 POI 代表点后的最终 Web 体验

| 起终点（同上顺序） | v3 新 POI km | 相比 v2 距离变化 | 已知爬升 m | 最陡 100 m | track/path | 起/终吸附 m | 桥隧段 | 未知路面 | 候选/XSD |
| --- | ---: | --- | ---: | ---: | ---: | --- | ---: | ---: | --- |
| 深圳湾公园 → 莲花山公园 | 19.456 | 短 15.96% | 183.0 | 19.02% | 0.023% | 47.4 / 16.9 | 11 | 46.00% | 3/3 PASS |
| 莲花山公园 → 梧桐山社区 | 23.592 | **长 0.63%** | 369.8 | 15.03% | 0 | 16.9 / 6.5 | 6 | 87.59% | 3/3 PASS |
| 碧三路 → 盐三路 | 6.339 | 不变 | 269.5 | **22.94%** | 0 | 0.1 / <0.1 | 5 | **100%** | 2/2 PASS |
| 市民中心 → 深圳湾公园 | 16.304 | 短 24.11% | 99.2 | 6.73% | 0.027% | 39.8 / 47.4 | 5 | 43.81% | 3/3 PASS |
| 大沙河生态长廊 → 莲花山公园 | 13.525 | 短 17.31% | 128.3 | 9.68% | 0 | 9.1 / 16.9 | 2 | 81.17% | 2/2 PASS |

五组端点的 OSM ID 与具体 WGS84 坐标、全部候选指标、快照 ID、GPX SHA256、图输入哈希均在 [机器可读对比记录](m1c-metrics.json)。`市民中心` 使用搜索返回的同名**地铁站代表点 node/6715085279**，不是虚构市政建筑入口。其余关键对象为深圳湾公园 relation/8133384、莲花山公园 way/41281446、梧桐山社区 node/7090396472、碧三路 way/1034098626、盐三路 way/1255188632、大沙河生态长廊 relation/15626532。

v2 共 12 候选、v3 固定点 10 候选、v3 新 POI 13 候选，**合计 35 个 GPX** 全部经过官方 GPX 1.1 XSD、单连续 trkseg、逐点坐标/有效 ele/未知省略 ele 和快照一致性校验。文件保存在 `data/processed/m1c/routes/`，未入 Git。

### 最差样本与未消除的问题

1. 碧三路组主线距离、爬升与 22.94% 最陡 100 m **完全未改善**。该主线 road_class 的 track/path 为 0，最大采样点 100 m 均坡附近（约 2.456 km）是无名 `unclassified` 且 surface 未知；新 track/path 惩罚不作用于这类道路。不能称已经消除了野路或 DEM 高坡度异常。需人工核查实际路段与 GLO-30 DSM 偏差。较短备选仍可比较，不强行宣布主路线最优。
2. 新公园代表点改变了实际起终点，莲花山 → 梧桐山最终路线比旧版长 0.148 km；深圳湾公园吸附距离从 23.5 m 增至 47.4 m。中心附近真实节点未必是最佳入口，界面必须显示连线和距离。
3. 87.59% / 100% 等未知路面比例仍高；仅凭 OSM road_class 不能断言道路铺装、宽度或现场开放。公共路网边界、门禁、临时管制与 BSC300 导航仍未实机验证。

## 单张瓦片缓存实测

接口仅支持 `cycle/osm`、z10–18、与深圳 bbox `[113.70,22.40,114.68,22.90]` 相交的合法瓦片。固定上游模板，无任意 URL 代理；并发上游限制为 4，同张请求合并，最大响应 2 MiB，仅缓存 PNG 成功响应。明确应用 User-Agent（含仓库联系 URL），转发真实 Referer，7 天缓存；失败返回 502，不将 HTML/错误页面保存为瓦片。

| 用户指定单张瓦片 | 首次 | 复访 | 大小 | 内容一致 |
| --- | --- | --- | ---: | --- |
| CyclOSM z16 / 53531 / 28553 | MISS **1497.53 ms** | HIT **1.46 ms** | 16,865 B | SHA256 相同 |
| OSM z17 / 107063 / 57107 | MISS **2116.15 ms** | HIT **1.54 ms** | 13,005 B | SHA256 相同 |

本次仅这两张明确指定瓦片及各一次复访，没有网格扫描、批量预抓取、缓存强制清除或多缩放级别预热。缓存目录 `data/processed/tile-cache/` 已被现有 data/processed 忽略规则覆盖。浏览器回归拦截瓦片并使用测试夹具，**不借自动缩放测试批量访问公共上游**。

[CyclOSM 官方项目说明](https://github.com/cyclosm/cyclosm-cartocss-style/blob/master/README.md) 指定上述 OSM France 瓦片地址并引用通用 OSM 瓦片政策；不将 OSM 数据许可等同于无限量瓦片服务授权。

首次视野仍受上游延迟/可用性影响；本次单张命中不等于完整视野或公网性能 SLA，后续 zoom 到未缓存瓦片仍需网络。响应 `Cache-Control: public, max-age=604800`，同时提供 `ETag` / `X-Tile-Cache` 便于审阅。遵循 [OSM 瓦片使用政策](https://operations.osmfoundation.org/policies/tiles/)，没有新增离线下载或预取功能。

## 全量验证真实输出

```text
python -m pytest -q
76 passed, 1 warning in 1.89s

npm run typecheck
tsc --noEmit  (exit 0)

npm run test
Test Files  2 passed (2)
Tests       23 passed (23)
Duration    1.90s

npm run build
vite v8.4.0; 24 modules transformed
index.html                0.64 kB (gzip 0.44)
index-DFDqlV9o.css        30.35 kB (gzip 10.26)
index-JEw5m9jZ.js        398.47 kB (gzip 123.50)
built in 203ms

npm run test:browser
5 passed (15.9s)

python scripts/check_m1b_http.py
M1A-01 PASS: 3 GPX
M1A-02 PASS: 3 GPX
M1A-03 PASS: 2 GPX
{"status":"PASS","frontend":true,"assets":2,"dependencies":3,"cases":3,"gpx_files":8}
```

唯一 Python 警告仍为 Starlette TestClient/httpx 弃用提示。新增 20 项 Python 回归覆盖更具体自行车许可、全部禁行红线、距离化属性、真实中心节点选择、瓦片边界/TTL/命中/并发合并/上游错误。前端补测吸附端点与途经点、路段距离边界；新增真实浏览器场景验证 Canvas 轨迹与图钉锚点、吸附距离提示、HUD 同步、详情可见性、清空输入与旧导出。

浏览器像素检查等待 Leaflet 动画稳定，考虑未知段虚线间隙；坐标使用 12 位小数容差（重采样浮点尾差），没有将亚毫米浮点差异当成真实偏移。手机尺寸回归只是桌面 Chromium 模拟，不是手机/码表实机测试。

## 复现与下一步

已有本轮图和索引时，日常仍为：

```powershell
.\.venv\Scripts\python.exe scripts/start_app.py
```

复查 v3 对比（须原生 GraphHopper 已运行）：

```powershell
.\.venv\Scripts\python.exe scripts/check_m1c_routes.py --label v3-fixed --points-from data/processed/m1c/v2.json
.\.venv\Scripts\python.exe scripts/check_m1c_routes.py --label v3
.\.venv\Scripts\python.exe scripts/audit_m1c_access.py
.\.venv\Scripts\python.exe scripts/check_m1b_http.py
```

对比脚本校验实际 policy，不允许将 v3 标成 v2，也不覆盖已保存 v2 基线。v2 在修改模型/索引之前采集；要复现旧引擎须使用归档 v2 模型/PBF/图/manifest 与 M1-B 源码，不能只换报告 label。原始报告位于 `data/processed/m1c/{v2,v3-fixed,v3}.json`。

本轮应继续在桌面审阅五组路线的具体街道、吸附点和备选，尤其无名 unclassified 山路与公园入口。用户明确本轮不上手机测码表，因此没有新增设备成功记录；公网部署、道路现场核验和约十组正式 holdout 仍待后续阶段。
