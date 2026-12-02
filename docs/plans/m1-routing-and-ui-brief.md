# M1 执行任务书：深圳骑行自动规划与坡度分析闭环（M1-A + M1-B）

> 创建日期：2026-12-02  
> 适用里程碑：**M1 规划闭环**（见 [milestones.md](milestones.md)）  
> 核心原则：**先做好“输入目的地 → 自动规划深圳可骑路线 → 地图/海拔/坡度/爬坡分析”的完整体验，GPX 1.1 导出作为最后一步交付出口。**

---

## 整体拆分策略

为降低风险并保证每一步都可独立测试与审阅，M1 拆分为前后衔接的两个清晰子阶段：

- **M1-A（本次执行）**：后端自动算路 + 爬坡算法修复 + 深圳本地 WGS84 地点搜索 + `POST /api/v1/plan` 编排接口；
- **M1-B（M1-A 审阅通过后立即执行）**：`apps/web/` 手机优先交互式骑行规划页面（全屏地图 + 目的地搜索/选点 + 按坡度着色路线 + 触控联动海拔曲线 + 主要爬坡卡片 + 末步导出 GPX）。

---

## 第一部分：M1-A 任务清单（后端底座与自动算路）

### A1. 修复 `services/elevation/core.py` 单调爬坡拉直 Bug（升级至 `m1-v0.2`）
M0-B 审阅在真实碧三路输出中发现缺陷：`process()` 对平滑曲线仅保留回撤 ≥ 3 m 的极值点并线性插值，导致任何连续单调上坡被拉成一条笔直斜线，抹平了爬坡内部真实坡度变化（表现为 `steepest_100m == average_grade`）。

修复要求：
1. 将参数版本升级为 `VERSION = "m1-v0.2"`；
2. `elevation_processed` 直接保留距离域平滑曲线（`smooth_window(d, raw, a, b)`），确保局部 100 m 坡度、海拔剖面曲线与导出 GPX `<ele>` 保留真实起伏形态；
3. 将 `hysteresis_m`（默认 3 m）垂直滞回过滤移入专门的累计爬升/下降统计函数（如 `ascent_hysteresis(values, threshold)`）：在每个有效连续段内通过滞回锚点确认上升/下降，既过滤平路微抖动虚高，又不拉直单调爬坡；
4. 补充自动化回归测试：
   - 构造“前半缓坡（约 3%）+ 后半陡坡（约 10%）”的单调爬坡，断言 `steepest_100m > average_grade + 2.0`；
   - 构造平路 ±1.5 m 高频微抖动，断言滞回累计爬升为 `0`；
   - 原有 32 项测试继续全部通过（对应版本号与预期更新）；重跑碧三路 `SZ-01` 并记录 `m1-v0.2` 下两段爬坡的真实 `steepest_100m` 变化。

### A2. 深圳本地原生 GraphHopper 算路服务（`services/routing/`，零 Docker）
本机已具备 **Java 25 LTS** 与 Python `osmium`，无 Docker。
1. 编写幂等初始化脚本 `scripts/setup_shenzhen_routing.py`：
   - 从 Maven Central 下载官方 `graphhopper-web-10.2.jar`（或验证兼容 Java 25 的 10.x/11.x 稳定版，记录确切版本与 URL）至 `data/raw/graphhopper/`（gitignored）；
   - 下载 Geofabrik 广东 OSM 数据 `guangdong-latest.osm.pbf`（约 168 MB）至 `data/raw/`（gitignored）；
   - 使用 Python `osmium` 将其裁剪为深圳及必要边缘连通范围（建议 bbox：`113.70, 22.40, 114.68, 22.90`）输出至 `data/processed/shenzhen.osm.pbf`（gitignored），显著降低内存占用与构图时间；
   - 保留 `.gitignore` 规则，确保 `.jar`、`.pbf`、`*-gh/`、`.sqlite` 全部不被 Git 跟踪。
2. 编写 GraphHopper 配置与深圳自行车模型：
   - `services/routing/config.yml`：启用 `bike` 自定义权重模型，配置 `profiles_lm`（不使用刚性 CH，确保支持 `algorithm=alternative_route`），启用 `road_environment`、`road_class`、`surface`、`smoothness`、`bike_network`、`max_speed` 等 encoded values；
   - `services/routing/custom_models/shenzhen_bike.json`：普通自行车默认模式，禁止 `motorway` / `trunk` / `steps` / `ferry`，适度惩罚未知路面 `track`/`path`，偏好 `cycleway` 与明确骑行网络（严禁宣称未知路面为铺装，严禁将全部非机动车限行一刀切套用自行车）；
   - 提供一键启动脚本 `scripts/start_routing.py`（或 PowerShell 说明），在本地 `127.0.0.1:8989` 启动 GraphHopper 并实测冷启动/热启动内存、构建耗时与单次算路耗时。
3. 实现算路适配层 `services/routing/client.py`：
   - 调用本地 GraphHopper `/route`（`points_encoded=false`、`details=road_environment`、`details=road_class`、`details=surface`、`algorithm=alternative_route`、`alternative_route.max_paths=3`）；
   - 自动将 GraphHopper 返回的 `road_environment` 中的 `bridge` / `tunnel` 区间换算为沿线里程区间，注入 `uncertain_segments`（让每一条自动规划出的深圳路线都能自动识别桥隧并中断局部坡度、GPX 省略 `<ele>`！）；
   - 对备选路线做去重与有效差异过滤（无实质差异时不凑数）。

### A3. 深圳本地 WGS84 地点搜索（`services/api/geocode.py`）
为了让用户直接在手机页面输入中文目的地（如“梧桐山”“深圳湾公园”“莲花山”“大梅沙”“市民中心”“碧三路”）：
1. 编写 `scripts/build_shenzhen_poi_index.py`：从 `data/processed/shenzhen.osm.pbf` 提取深圳有名称的公园、山峰、地铁站、地标、道路、行政区、景区等要素，生成本地轻量 SQLite 检索库 `data/processed/shenzhen_pois.sqlite`（gitignored，100% WGS84，零公网延迟，中国大陆网络下稳定可用）；
2. 在 `services/api/` 暴露 `GET /api/v1/geocode?q=<关键词>&limit=8`：
   - 优先查询本地 SQLite 索引（支持中文子串/分词匹配与常见类型排序）；
   - 当本地结果不足 3 条时，可选由后端代理查询 Komoot Photon（`https://photon.komoot.io/api/`，带 `lat=22.5431&lon=114.0579&lang=zh&bbox=113.7,22.4,114.7,22.9` 与超时保护），并严格过滤返回坐标在深圳 WGS84 范围内；外网不可达时优雅降级仅返回本地结果，不报错阻塞。

### A4. 自动规划编排接口（`POST /api/v1/plan`）与版本一致性
在 `services/api/app.py` 扩展（保留 M0 全部已有接口与测试兼容）：
1. 新增 `POST /api/v1/plan`：
   - 请求体：`origin: {lon, lat, name?}`、`destination: {lon, lat, name?}`、`waypoints?: [{lon, lat, name?}]`、`alternatives?: bool`；
   - 后端流程：校验 WGS84 深圳范围 → 调用 `services/routing` 获取 1–3 条合法候选路线与桥隧区间 → 用同一个 `services/elevation`（`m1-v0.2`）和真实 GLO-30 切片分析每条候选 → 通过 `services/api/store.py` 以不可变 `route_version_id`（如 `v1-<sha256[:24]>`，同时兼容读取历史 `m0-*`）持久化快照；
   - 返回体：
     - `candidates[]`：每条含 `route_version_id`、`name`、`summary`（`distance_m`、`known_ascent_m`、`known_descent_m`、`steepest_100m`、`elevation_status`、`uncertain_distance_m`）、相对主路线的 `delta_vs_primary`（`distance_delta_m`、`ascent_delta_m`）、`geometry_wgs84`、`cumulative_distance`、`elevation_processed`、`elevation_validity`、`grade_100m`、`climbs`、`uncertain_segments`、`surface_summary`（如实列出已知/未知路面占比，绝不把 unknown 标成铺装）、`gpx_url: "/api/v1/routes/{id}/gpx"`；
     - `routing_engine` 状态与必要 ODbL / Copernicus 署名字段。
2. 更新 `GET /health`：同时汇报 GraphHopper 算路服务可达状态、本地 POI 索引条数与 DEM 就绪状态。
3. 端到端实测验证：
   - 用至少 **3 组真实深圳起终点**（如：`深圳湾公园 → 莲花山公园` 平路、`莲花山公园 → 梧桐山村/登山口` 含长坡、`坪山/马峦山附近 → 碧三路` 含桥段与爬坡）实测 `GET /api/v1/geocode` → `POST /api/v1/plan` → `GET /api/v1/routes/{id}/gpx` 全链路，并确认导出的 GPX 全部通过官方 XSD 校验；
   - 同步更新 `docs/evidence/research-tracker.md`（GraphHopper 版本、深圳 PBF 裁剪范围、内存/耗时）、`docs/evidence/m1a-verification.md`、`docs/progress/status.md` 与 `docs/progress/handoff-log.md`。

---

## 第二部分：M1-B 规划蓝图（M1-A 审阅通过后立即执行）

M1-B 将在 `apps/web/` 使用 **Vite + TypeScript + React + Leaflet** 打造真正的手机优先骑行导航规划页（并构建静态产物挂载到 FastAPI `/` 取代现在的 M0 调试页）：
1. **全屏交互地图（100% WGS84）**：默认定位深圳，支持 CyclOSM（骑行专用底图）/ OSM / Carto 切换，支持**地图点击设起点/终点/途经点**与浏览器定位（定位被拒时无缝手动选点）；
2. **顶部浮动规划栏**：中文搜索框（调用 `/api/v1/geocode`）选起终点、一键互换、规划按钮；
3. **坡度着色路线与备选对比**：主路线按局部 100 m 坡度分段着色（缓坡绿 → 中坡黄 → 陡坡橙红，桥隧/未知段虚线灰）；存在有效备选时以清晰卡片展示对比（如“多骑 2.4 km，少爬 115 m”）；
4. **底部抽屉 + 触控联动海拔曲线**：滑动/点击海拔曲线，地图上实时移动高亮标记并显示距起点里程、海拔、100 m 均坡或桥隧提示；
5. **主要爬坡卡片列表**：点击任意爬坡卡片，地图自动聚焦该坡段并在曲线上高亮；
6. **末步交付入口**：“导出 GPX 1.1” 放在规划卡片底部作为最后一步，数据署名与桥隧明细收进简洁的折叠信息抽屉，彻底告别原始 JSON 墙。
