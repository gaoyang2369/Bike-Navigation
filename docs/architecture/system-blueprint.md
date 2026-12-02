# 系统架构蓝图（System Blueprint）

> 更新日期：2026-12-01  
> 状态：M0 底座已验证；M1-A 扩展自动规划与本地搜索（2026-12-02）

## 1. 服务边界与分层架构

系统采用前后端分离与领域解耦设计，前端为适配手机浏览器的 Web 应用（同时支持桌面查看长路线），后端按职责划分为四个清晰边界：

```mermaid
flowchart LR
    Web["apps/web\n手机优先规划页面"] --> API["services/api\n编排 / 版本存储 / GPX 导出"]
    API --> Routing["services/routing\n算路适配与 GraphHopper (深圳)"]
    API --> Elevation["services/elevation\n独立高程采样与坡度分析"]
    Routing --> OSM["data/raw\n深圳 OSM PBF"]
    Elevation --> DEM["data/raw\nCopernicus GLO-30"]
```

各层职责：
- **规划前端（`apps/web`）**：起终点/途经点输入、路线地图、路线摘要、海拔曲线、爬坡分段列表、图谱联动交互、GPX 下载与导入指引。
- **应用编排与交付层（`services/api`）**：协调算路与高程分析、管理不可变路线版本（Route Versioning）、路线持久化保存、GPX 1.1 导出与校验。
- **算路服务层（`services/routing`）**：封装路线引擎（首轮为深圳本地 OSM + 自托管 GraphHopper），实施自行车通行规则与自定义权重，对外输出明确标注坐标体系与授权边界的原始路径。
- **高程与坡度分析服务（`services/elevation`）**：独立消费路线几何，执行沿线里程重采样、DEM 查询、缺测/异常/桥隧处理、距离平滑与爬坡段识别。**所有候选路线必须经由同一版本分析流程重算**，以消除多数据源统计口径差异。

> 地图展示、地点检索、算路和高程允许来自不同供应商，但**组合许可和坐标对齐必须同时成立**。

## 2. 内部路线对象契约（Canonical Route Object）

各层之间仅交换明确标注坐标系、来源与版本的路线对象。内部持久化几何**必须**是有权使用的 **WGS84（`EPSG:4326`）**。

每条路线版本至少包含以下核心元数据：

| 字段 | 含义与约束 |
| --- | --- |
| `route_version_id` | 全局唯一的不可变版本标识 |
| `source` | 路线来源（引擎、数据版本、供应商） |
| `direction` | 路线方向标识（往返/环线必须区分方向） |
| `crs` | 坐标基准（内部统一为 `EPSG:4326` / WGS84） |
| `geometry_wgs84` | 沿线 WGS84 坐标序列与沿线水平累计里程 |
| `elevation_raw` / `elevation_processed` | 原始采样高程与处理后高程（均须保留以便回溯） |
| `elevation_validity` | 高程有效性标记（区分有效值、零/负海拔与缺测） |
| `uncertain_segments` | 桥隧、缺测或其他不确定区间（起止里程、原因、处理方式） |
| `analysis_params_version` | 平滑滤波、滞回阈值与爬坡识别参数的版本号 |
| `data_updated_at` | 底层路网与 DEM 数据的更新时间 |
| `export_rights` | 明确的导出与再分发许可标志（无权导出者禁止进入 GPX 导出链路） |

## 3. 坐标基准与边界转换红线

- **内部基准**：全链路内部存储与 GPX 导出严格采用 **WGS84**；严禁将 GCJ-02 或其他偏移坐标系数值写入 WGS84 / GPX 同名字段。
- **转换边界**：任何面向第三方底图或检索接口的坐标适配，仅允许发生在明确的供应商适配器边界；**绝不将坐标偏移留给码表修正**。
- **不合规即替换**：若某商业路线服务无法提供适用坐标转换或导出授权，则更换路线来源，不得绕过约束。

## 4. 路线版本一致性原则（Version Consistency）

- 每次新增/移动/删除途经点或重新规划，都必须生成新的不可变 `route_version_id`；切换备选时激活该候选已经分配的独立版本，不能继续导出先前候选。
- 页面地图轨迹、距离/爬升摘要、海拔曲线、主要爬坡列表以及下载的 GPX 文件，**必须严格由同一个 `route_version_id` 生成**。
- 下载按钮在任何竞态或重算状态下都不得导出上一次算路的旧结果。

## 5. M1-A 后端接口与运行边界

- `GET /api/v1/geocode?q=...&limit=8` 返回 `{results:[{id,name,kind,lon,lat,crs,source}],crs,attribution}`。本地 SQLite 为默认，支持中文子串和空格分词；同名同类型结果去重。道路/公园位置为实际 OSM 节点或途经节点代表点，不承诺是入口。`BIKE_PHOTON=1` 可选启用 2 秒超时的公网补充，失败只返回本地结果。
- `POST /api/v1/plan` 接收 `origin`、`destination`（`{lon,lat,name?}`）、`waypoints`（最多 8 个）和 `alternatives`。输入与输出均限制在深圳及连通边缘 bbox `[113.70,22.40,114.68,22.90]`，并非行政边界判定；坐标只接受 WGS84。
- 规划返回 `candidates`，包含完整内部对象、`summary.uncertain_distance_m`（不确定区间并集长度）、`delta_vs_primary`、`surface_summary`、`gpx_url`；顶层包含 `routing_engine` 和署名。`gpx_url` 从版本号派生，不纳入内容哈希。`GET /api/v1/routes/{id}` 返回已存储的规范对象，前端可按相同规则构造 URL。
- 每次规划记录新的 `planning_request_id`，内容摘要产生不可变 `v1-<sha256前24位>`；保留历史 `m0-*` 读取、验证和导出。共用现有 `data/processed/m0/` 存储目录以保持兼容。单个候选包含相对当次主路线的差值，不在下载时重新算路。
- 同一请求所有候选使用 `m1-v0.2` 和通过摘要检查的同一组 GLO-30 数据。差值比较的是排除各自未知区间后的已知估计爬升；未知覆盖率不同，不能解读为全程精确爬升优劣。
- GraphHopper 只监听 `127.0.0.1:8989`。普通自行车 LM 模型，无 CH；有途经点时保留全部途经点并返回一条路线（GraphHopper 的备选算法仅支持两个端点）。返回 `requested_points`、`snapped_waypoints`、`snap_distances_m`；任一点吸附超过 500 m 则拒绝，不伪造连接线。
- 原始深圳提取文件保留完整途经路段与引用节点。单独的 `shenzhen-bike.osm.pbf` 将已知禁骑/推行/私人/未核实条件与营业时间路段标为自行车不可通行；不推断未知路面为铺装。配置禁止 motorway、trunk、steps、ferry，禁止逆向骑行。临时管制与 OSM 缺失仍需实地核验。
- 备选去重以原几何边（经纬度保留 5 位）的共享长度判断：共享超过较短路线的 90%，或候选独有长度不足 `max(300 m,5%)` 即丢弃。M1-C 的 `sz-bike-access-v3` 沿用该阈值，不是“全城最优”保证。
- `GET /health` 的 `routing.ready`、`poi_index.ready/count`、`dem.ready` 分别报告依赖状态；顶层 `status=ok` 仅指 API 存活。依赖失败规划返回 503，非法输入/无路/吸附过远为 422，引擎协议异常为 502；不存在的版本为 404。
- M1-B 静态前端采用同源；开发默认允许 `localhost:5173` 与 `127.0.0.1:5173` 的 GET/POST。局域网开发可通过 `BIKE_CORS_ORIGINS` 指定明确来源，不开放带凭据的通配 CORS。

## 6. M1-B 页面、状态与启动契约

- `apps/web/` 使用 Vite / React / TypeScript / Leaflet；`GET /` 返回 dist/index.html，`/assets/*` 为同源静态资源。未构建首页返回 503 和构建命令；内部旧页迁至 `/debug/m0`，不影响版本 JSON 与 GPX API。
- 页面选中的候选对象是地图、统计、曲线、爬坡与导出的唯一数据源。海拔曲线与地图使用同一索引定位到 `geometry_wgs84` 原点；不得用显示平滑重新计算路线或海拔。
- 编辑或开始重算时立即清除旧候选，禁止导出；请求取消 + 代次 ID 丢弃迟到结果。GPX 下载前后都核验当前激活 ID，并校验响应 `X-Route-Version`。文件分享不代表已导入。
- 备选差值保留当次主线基准；途经点最多 8 个，加/删即重算，有途经点返回一条路线。坐标使用搜索或浏览器 WGS84 / 手选结果，无 GCJ-02 适配。
- 默认 CyclOSM，支持 OSM；Carto 需 `VITE_CARTO_BASEMAP_KEY` 构建配置，未提供时禁用，防止当前无 key 服务返回水印占位图。外部瓦片网络不作为本地搜索/算路/下载的硬依赖；保留屏幕署名，无瓦片批量缓存。
- `scripts/start_app.py` 验证/复用 8989 `/info` 的 bike profile，未就绪则启动原生路由；启动 FastAPI `0.0.0.0:8000`，检查 routing / poi_index / dem 均 ready，打印物理 WLAN IPv4。Ctrl+C 只清理本脚本启动的服务，不结束复用的引擎。
- 复现、测试与实机限制见 [M1-B 验证记录](../evidence/m1b-verification.md)。

## 7. M1-C 吸附、路段属性与按需瓦片

- 当前候选的 `requested_points`、`snapped_waypoints`、`snap_distances_m` 一一对应（起、途经点、终）。主图钉取吸附坐标，原始点距离 >20 m 时以小圆点/细虚线与文字提示；该连线只是选点解释，不写入导航几何或 GPX。
- GraphHopper `street_name` 是边名称明细，不是数值 encoded_value。客户端在高程重采样前把原索引明细转换为 `road_segments[{start_m,end_m,street_name,road_class,surface}]`；区间按累计米数覆盖，内部边界取后一段，终点允许取末段。无名或 missing 保留 null。
- `routing_details` 保留原引擎索引用于审计，**不能拿它索引重采样后的 geometry_wgs84**。前端 HUD 必须以当前候选的累计米数查询 road_segments。新字段参与不可变快照哈希；历史快照字段缺失时诚实退回未知。
- POI index_version=3：大型对象选择 bbox 中心附近真实节点；不生成假入口。geocode 新增 `subtitle`，源自地址/别名或位置坐标；兼容 v2 索引缺少此列的情况。相隔较远的同名对象可同时返回。
- `sz-bike-access-v3` 不再让泛化 access/vehicle 限制覆盖明确自行车许可；use_sidepath 保留限制。未知 surface 的 TRACK/PATH/BRIDLEWAY 权重 0.15，distance_influence=180；方向与硬禁行保持。规则审计、输入哈希与固定 O/D 对比见 [M1-C 证据](../evidence/m1c-routing-quality.md)。
- `GET /api/v1/tiles/{style}/{z}/{x}/{y}.png`：仅 cycle/osm、z10–18 与深圳 bbox 相交瓦片；固定 HTTPS 上游，无 URL 参数代理，无预取。明确 UA / 转发 Referer，最大 2 MiB，4 个并发上游，同瓦片请求合并；PNG 成功响应按需落地 tile-cache，7 天缓存，响应带 ETag / X-Tile-Cache，非法范围 404、上游失败 502。
- 默认两个底图通过同源缓存代理加载；Leaflet updateWhenZooming=false / keepBuffer=4，只留存已查看邻近瓦片。公共上游初次加载仍可能慢；不将单张缓存命中结果当成全图清晰度或时延保证。Carto 可选配置保持原规则。
