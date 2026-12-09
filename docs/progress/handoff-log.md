# 进度与交接日志（Handoff Log）

按时间倒序记录每次重要工作会话的产出、关键决策、遗留问题与下一次接手建议。

---

## 2026-12-09 — M2-B 公路车、地点搜索与本地图层

- 基于 `363471c` 建立 `feat/m2b-road-bike-search-heatmap`，保存旧引擎同点实测。六 profile 新图与旧图分别存储；首次使用准备 v5 派生 PBF、v4 地点索引、走廊 GeoJSON 并构建前端。旧实例由启动器报告，按需显式重启。[启动步骤](../../README.md)
- 石井至 P1 固定端点的综合方案从 58.87 km、1,158 m 已知爬升、2.834 km 土路改为 77.94 km、1,133 m、0 m 明确非铺装。仍有 58.73 km 未标路面；金龟北接缺口需要实地许可与独立辅道证据。[逐段审计](../evidence/m2b-pingshan-dapeng-audit.md)
- 搜索首项选择实际站点与附近未命名停车场，另做端到端规划。个人热力使用合成轨迹验证。M2-C 接手高程和更大样本，M3 负责实体设备和现场核验。[验收、局限与回归命令](../evidence/m2b-verification.md)

---

## 2026-12-02 — M2 坡度感知多策略

- 基于 M1-C `92a4326` 建立 `feat/m2-multi-strategy-routing`。先审计两份 PBF，红蓝走廊保留 v3 判定。蓝线北接绕过 S359 机动车专用路段，沿海可分段连通。首轮六组检测到深南新洲立交高架主桥漏排，v4 按通告增加 13 条 way 排除，单独生成 M2 自行车 PBF。[OSM 审计](../evidence/m2-corridor-audit.md)
- GraphHopper 10.2 使用两块本地 GLO-30 的 HGT 输入和三个 LM 策略。策略并行与共享边合并支持途经点。快照、剖面和 GPX 沿用当前独立高程流水线。
- 石井 → 大梅沙三候选为 22.16 / 25.23 / 25.45 km，已知估计爬升为 510 / 372 / 508 m。少爬坡走溪坪路方向，含明确非铺装。绿道候选增加坪山河碧道，仍翻坪马线。
- 修复单位换行、审计详情滚动和终点 101 m 吸附线。六组默认规划返回 17 个候选，另有四个走廊探针，全部通过 GPX XSD 与逐点快照校验。[数据、最差样本与复现命令](../evidence/m2-multi-strategy-routing.md)
- 桌面多方案复核后再进入 M3 实车高程与 BSC300 流程。现有 M1-C 图和 M2 图可以在独立回环端口并存。

---

## 2026-12-02 — M1-C 路线质量、吸附对齐与桌面优化

- 在改模型/POI 前保存五组真实 v2 基线与图/PBF/索引归档；随后完成 v3 固定相同 O/D、v3 新 POI 两轮对比，共 35 候选 GPX 全部通过 XSD 与快照校验。详见 [量化表、最差样本与复现命令](../evidence/m1c-routing-quality.md) 和 [机器可读记录](../evidence/m1c-metrics.json)。
- `sz-bike-access-v3`：未知路面 track/path/bridleway 权重 0.15；距离代价 180、明确自行车道 1.3、已知铺装常规城市道路 1.1。修正更具体 bicycle 许可优先级，释放 87 条、补禁 4 条，封禁总数 82,953 → 82,870。use_sidepath 73 条全部保留，缺少已映射辅道不作为放行主路证据。
- 原始 OSM/DEM 未换源；高程算法保持 `m1-v0.2`。固定点第一/二/四/五组距离减少 12.62% / 3.69% / 11.62% / 2.30%。碧三路组 6.339 km、22.94% 未改善，track/path 实际为 0；高坡度附近是无名 unclassified / 未知路面，不能称已消除野路或 DEM 误差。新 POI 后第二组反而长 0.63%，已明确记录。
- 主图钉改用当前候选 snapped_waypoints，>20 m 原选点连线与距离提示；紧凑 road_segments 米数区间穿过重采样仍可查询，地图/曲线同步路名与类型。POI v3 用 bbox 中心附近真实节点（不宣称入口），70,523 条，加入消歧副标题。新增清空重选与 details 自动滚动。
- 同源 `/api/v1/tiles/{style}/{z}/{x}/{y}.png` 仅 cycle/osm、深圳 bbox、z10–18，明确 UA/Referer，7 天按需缓存、并发合并和错误不缓存；CyclOSM z16 1497.53 → 1.46 ms，OSM z17 2116.15 → 1.54 ms。只请求两张指定瓦片和复访；浏览器回归使用瓦片夹具，避免自动化批量访问公共服务。
- 验证：76 pytest（1 条既有弃用警告）、23 Vitest、typecheck/build、5 浏览器场景、M1-B 同源三组/8 GPX 全过。新增浏览器检查实际图钉锚点与 Canvas 轨迹、吸附距离、HUD、详情可见性和清空；修复了清空仅消除选点但残留输入文本的问题。
- 交付 `feat/m1c-routing-quality-and-alignment`，按用户授权提交并推送，不推 main。既有用户更新的阶段状态和 M1-C 任务书随本次交付；数据、图、SQLite、tile-cache、dist、node_modules 均不跟踪。
- 下一步先桌面审阅路线、入口与无名路段；本轮不测手机/码表，不新增设备成功记录。日常 `.\.venv\Scripts\python.exe scripts/start_app.py`，现有本地数据已更新为 v3。

---

## 2026-12-02 — M1-B 手机 Web 规划闭环交付

- 基于已审阅 M1-A，完成 `apps/web/` React / TypeScript / Leaflet 全屏规划页：中文防抖搜索、地图起终点/途经点、定位拒绝退路、互换、三个实时规划快捷入口、Canvas 坡度分色与候选切换、移动抽屉、双向曲线、爬坡聚焦、末步版本一致 GPX 与渐进分享。
- 所有编辑立即废弃旧候选；迟到响应与下载二次核验防旧版导出。未知段留白、负/零海拔有效、累计爬升与净高差分列，未知路面不冒充铺装，系统分享不冒充码表导入。
- FastAPI 同源 `/` / `/assets/*`；原页转 `/debug/m0`。`scripts/start_app.py` 自动启动/复用 GraphHopper、API 监听 0.0.0.0、打印物理 WLAN 地址、Ctrl+C 清理自有进程树，实测相关端口无残留。
- 实测 21 Vitest、4 Chromium 真后端浏览器场景、56 pytest（1 条既有 Starlette 弃用警告）、3 组真实搜索→规划→GPX 全通过，8 GPX 通过 XSD/逐点与版本校验。构建合计 426,516 B；详见 [M1-B 完整证据](../evidence/m1b-verification.md)。
- 截图核验发现 CARTO 无 key 已返回水印占位图，按当前官方要求改为默认 CyclOSM / OSM 可切换；Carto 适配保留，未配置 key 禁用，带 key 瓦片待验证。没有注册/购买外部服务。Edge 自动化启动退出，验证实际使用 Chromium，不宣称 Edge 或小米实机已过。
- 日常命令 `.\.venv\Scripts\python.exe scripts/start_app.py`；首次 npm ci + build。手机同 Wi-Fi 打开打印地址（本轮 WLAN 10.154.76.250），搜索/选点→规划→看坡→末步导出→iGPSPORT 手动导入→蓝牙同步 BSC300，实机流程仍待用户核验。
- 用户明确授权创建 `feat/m1b-web-planner-ui`、Conventional Commit 并推送；包含用户提供的 M1-B 任务书。依赖、dist、日志、截图、大地理数据和 SQLite 不入 Git。后续：审阅 UI、真实小米与 BSC300 文件交付、正式样本 / holdout 和实骑坡度校准。

---

## 2026-12-02 — M1-A 自动算路与搜索后端交付

- 按 A1–A4 完成，未开发 `apps/web/`。`m1-v0.2` 将距离平滑曲线与累计升降滞回分开；SZ-01 两坡最陡 100 m 从 5.925% / 6.107% 恢复为 10.325% / 9.923%，已知估计爬升 152.498 m。
- Java 25 原生 GraphHopper 10.2，广东源通过官方摘要校验，深圳完整 way 裁剪 33,082,924 字节；保守自行车副本、LM 6 子网、原生 JVM 内存监测和输入签名检查。冷就绪 12.268 s / 1.197 GB RSS，热就绪约 1.84 s / 280 MB RSS。
- 本地 OSM SQLite 70,523 条，支持中文检索和可选 Photon 失败降级；新增 geocode/plan/health，保留历史 `m0-*`，新规划不可变 `v1-*`，含桥隧、路面未知比例、差值、GPX URL 和全部 M1-B 字段。原始图/PBF 签名不同则拒绝规划。
- 53 项测试通过（1 条 Starlette 弃用警告）；真实 SZ-01 流水线/HTTP 通过；3 组真实深圳搜索 → 规划 → GPX 链路全部通过，8 候选 GPX 均经官方 XSD 和逐点快照校验。
- 最差问题与修复记录：数据摘要 URL 重定向、默认 LM 阈值、Windows Java 启动代理和路径分隔符均已处理。城区 DSM 高坡度值、最长 2.370 km 未知高程、碧三路 100% 未知路面、OSM 临时限制/门禁和实机均未冒称验证通过。
- 交付分支 `feat/m1a-routing-and-search`；用户明确授权提交全部本次代码及已有方向校准文档并推送，禁止直接推 main。数据/JAR/图/SQLite/venv 均不跟踪。
- 下一步：审阅 [完整实测与复现命令](../evidence/m1a-verification.md)，随后执行 M1-B 手机端交互规划页面；沿用同源或明确开发 CORS。约十组正式样本/Holdout、道路现场核验及小米 13 Ultra → BSC300 与实骑高程校准继续保留给后续阶段。

---

## 2026-12-02 — M0-B 审阅与产品方向校准（转入 M1 规划闭环优先）

### 审阅与校准结论
1. **M0-B 底座审阅通过**：
   - `feat/m0-minimal-verification`（`a432a71`）32 项测试、真实 GLO-30 切片、碧三路真实路线与官方 XSD 校验 GPX 1.1 全部复核通过；
   - 发现 1 个高价值算法缺陷：`services/elevation/core.py` 的 `process()` 对单调爬坡仅保留回撤极值点并线性插值，导致整段连续爬坡被拉直（`steepest_100m == average_grade`），已纳入 M1-A 升级 `m1-v0.2` 修复。
2. **用户真机反馈与方向校准**：
   - 手机实看 `http://10.154.76.250:8000/` 后确认：原 M0 静态单路线调试页只有原始 JSON 审计文本与下载链接，缺少地图、目的地搜索与自动算路，偏离了“先做好骑行规划与坡度分析页面，再在最后一步导出 GPX”的核心价值。
   - 已同步更新 `AGENTS.md`、`docs/plans/milestones.md`、`docs/product/v1-scope-and-flow.md`、`docs/progress/status.md`，并制定 [docs/plans/m1-routing-and-ui-brief.md](../plans/m1-routing-and-ui-brief.md)。

### 下一次会话建议入口
- 立即执行 **M1-A**（爬坡算法 `m1-v0.2` 修复 + 本地原生 Java 25 深圳 GraphHopper 算路 + 深圳本地 WGS84 地点搜索 + `POST /api/v1/plan`）；
- M1-A 审阅通过后紧接执行 **M1-B**（`apps/web/` 手机端骑行规划与坡度联动 UI，替换静态 M0 首页）。

---

## 2026-12-02 — M0-B real route and review fixes

- 已解除真实路线阻塞，交付碧三路 4.367141 km / 379 点 / 26650 字节 GPX，版本 `m0-258c3f0f054de6c973990508`。5 桥段不伪造高程。
- O(N) 平滑、经度边界、跨瓦片、XSD 缓存、渐进 Web Share 和默认真实 HTTP 自检均完成，32 项测试通过。
- 用户已授权在 `feat/m0-minimal-verification` 提交全部变更并推送；没有修改 main。
- 实机 App 导入、BSC300 同步/导航与海拔准确度保持待测；[完整来源、输出与手机步骤](../evidence/m0b-verification.md)。


## 2026-12-01 — M0 implementation and offline verification

- 已完整阅读 AGENTS.md、M0 任务书、架构蓝图与高程/GPX 规范。保留会话开始时已有 status.md 修改及未跟踪任务书；创建 `feat/m0-verification` 分支，无提交或推送。
- 实现 D2 独立分析、D3 不可变快照与只读 API/手机下载页、D4 获取/流水线/真实 HTTP 自检及 18 个离线测试。Python 3.13.13 原生 venv；无 Docker。官方 GPX 1.1 XSD 校验通过。
- D1：N22E113/N22E114 GLO-30 下载成功，均在忽略目录。OSM 请求连接失败、406 或超时，未生成真实 SZ-01 文件；真实默认流水线明确退出 1。D5 已如实回填，M0 未完成验收。
- 修复缺测插值与 Windows TEMP 权限问题。合成流水线生成独立测试 GPX，真实 HTTP 自检通过，但这些结果不代表深圳高程可信度或 BSC300 兼容性。
- 下次先执行数据获取脚本，取得并审查真实路线，再跑真实流水线、登记文件指标，最后做小米 13 Ultra → iGPSPORT → BSC300 导入/同步/导航与独立海拔核验。
- 复现命令、阻塞 URL、文件指标和人工核验清单见 [运行记录](../evidence/m0-runbook.md)。设计参数与已知局限见 [实现补充](../architecture/m0-implementation.md)。

## 2026-12-01 — Project Initialization

### 完成事项
1. **Git 与基础配置**：
   - 在仓库根目录初始化 Git 仓库（默认分支 `main`，暂未自动提交，待确认后首次 commit）。
   - 创建 `.gitignore`，显式屏蔽 `.env` 密钥、大体积地理数据（`data/raw/*`、`data/processed/*`、`*.osm.pbf`、`*.tif`、`*-gh/`）及隐私轨迹（`*.fit`、`data/private/`）。
   - 编写根目录 `README.md`。
2. **目录骨架搭建**：
   - 预建前端与解耦服务目录：`apps/web/`、`services/api/`、`services/elevation/`、`services/routing/`。
   - 预建数据、脚本与测试目录：`data/raw/`、`data/processed/`、`data/samples/`、`scripts/`、`tests/`。
3. **编写英文 `AGENTS.md`**：
   - 明确 V1 深圳/小米 13 Ultra/BSC300 目标、显式非目标、WGS84 坐标系红线、商业许可/合规红线、海拔缺测与桥隧原则、路线版本一致性、证据优先（最差样本汇报）以及分支/Commit/安全 Git 规范。
4. **建立并填充 6 类 `docs/` 目录**：
   - `docs/intent/`：`README.md`、`project-intent.md`
   - `docs/product/`：`v1-scope-and-flow.md`、`decisions-and-open-choices.md`
   - `docs/architecture/`：`system-blueprint.md`、`routing-and-data-sources.md`、`elevation-and-gpx-spec.md`
   - `docs/plans/`：`milestones.md`、`research-agenda.md`、`budget-and-gates.md`
   - `docs/evidence/`：`README.md`、`research-tracker.md`、`shenzhen-route-benchmarks.md`、`bsc300-compatibility-log.md`
   - `docs/progress/`：`status.md`、`handoff-log.md`

### 保留未动项
- 根目录原有三份历史/方案文档（`深圳骑行路线规划与坡度分析实施方案.md`、`自行车骑行导航可行性复核与试点建议.md`、`自行车骑行导航软件调研与可行性分析报告.md`）保持原样未删除或移动，已在 `docs/intent/README.md` 中索引；后续可按需决定是否归档或移入 `docs/intent/`。

### 下一次会话建议入口
- 确认开发语言/运行时环境（Python / Node / Java or Docker）与 M0 首条深圳测试路线；
- 启动 **M0 最小验证**：数据切片准备 → 高程分析与 GPX 1.1 导出脚本/服务 → 小米 13 Ultra + BSC300 实机导入测试。

## 2026-12-09 · M2-C 高程与离线引擎对照

- 基线为已验收 M2-B 的 `783d400`，交付分支 `exp/m2c-elevation-and-brouter-benchmark`。生产采用六配置 GraphHopper 10.2，使用独立 m2c 图与输入签名，启动时检查 urban_density。基准旧/新引擎分别使用回环 8992/8998，HTTP 验收用 8024 独立快照目录，BRouter 在 17777 按次启动退出。旧里程碑缓存与既有服务可继续使用。
- C1 回放 7 条历史轨迹与 15 组基准。坪马线 27.12% → 18.95%；碧三路两坡保留。C2 城区两例分别为同路同爬升和多走 39 m 少爬 2.63 m，保留集梧桐山社区样本失去旧少坡策略约 74 m 的收益。[算法报告](../evidence/m2c-elevation-v03-report.md)
- C3 跑完 15 × 4 配置。建议保留 GH；两套 BR 都走了市民中心样本中 275 m 本地排除桥面。单次时延、内存、信号灯、匹配缺口、红线 way 与复现命令已随报告存档。模型变化后石井→大梅沙综合与少坡按既有规则合并，仍展示绿道与独立备选。[逐组引擎对照](../evidence/m2c-brouter-vs-graphhopper.md)
- 验收使用 `pytest -q`、Web typecheck/test/build/test:browser、M1-B/M2 HTTP、15 组 GH 与 BRouter 对照。Python 87 项通过（1 条 Starlette 依赖弃用提醒），Web 单测 23 项、浏览器 7 项通过。浏览器途经点测试原先偏移 15 像素会误点另一条候选，改为选择实际路线附近的空白画布后全套通过。M1-B 下载 8 份 GPX，M2 验收 9 场景 21 条公路车候选、18 条标准候选、4 个走廊探针与 12 条图边坡度抽样。两版 GH 的 60 份 GPX 与同口径对照的 60 份 GPX 均经官方 XSD、坐标和快照校验。
- M3 接手 8 条路线与 R2–R8 模板。优先复测坪马线、盐三路和深圳湾往返；R3/R4 的气压计误差与 BSC300 实机交付尚无观测。[实骑清单](../evidence/shenzhen-route-benchmarks.md)

## 2026-12-09 · M2-D 公路车走廊与少坡调优

- 从 M2-C `4b32ae7` 建立 `fix/m2d-road-bike-corridor-and-climb-tuning`。新图 `shenzhen-m2d-gh` 与旧代隔离。以原生 way、唯一几何匹配及单行方向核查两引擎，补齐盐田临海路、恩上公路排除以及未核实独立骑行设施的机动车下穿。仅 LM 报不同子网时用同模型完整搜索重试。
- 原始 15 组公路车综合/少坡几何完全相同的由 10 组降至 5 组。03 少坡 21.38 km / 162.7 m。11 的 16.36 km 历史短线含禁行及逆行段，原端点现综合为 48.24 km / 827.4 m；东侧另起的短段不能代替完整 OD。01 是少坡相对本版综合最差样本，多爬 32.3 m。坪马线目视复核位置为两条无名小径 `813925170`、`764080783`。[全表、回退与复现](../evidence/m2d-corridor-and-climb-tuning.md)
- Python 90、Web 单测 23、浏览器 7、类型检查、构建、M1-B/M2 HTTP 均通过。15 组 30 条基准 GPX 与 8 条跨引擎复核轨迹通过官方 XSD / 版本检查。15 组原生路径共复核 1083 条不同 OSM way。接手时优先核查盐田沿海专用道出入口与连接方向；设备交付和气压实骑仍待验证。
