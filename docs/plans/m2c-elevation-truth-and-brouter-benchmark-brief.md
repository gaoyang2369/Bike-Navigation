# M2-C 执行任务书：高程去伪陡坡（`m1-v0.3`）、15 组深圳回归集与 BRouter 对照实验

> 创建日期：2026-12-09\
> 前置基线：须在 **M2-B**（`feat/m2b-road-bike-search-heatmap`，完成公路车防土路、未知路面分层、搜索重构与旧引擎防串味）合并或切出新分支后执行。\
> 战略背景：经行业方案复盘（`cycle.travel` / `BRouter` / `Ride with GPS` / `GraphHopper`）与 M2 实测逐点诊断，确认本阶段不推倒重写架构、不急于堆砌前端或手机实时导航，而是集中解决两个底层算法真问题：**（1）消除山路 DSM 侧坡锯齿造成的虚假 25%+ 100 m 陡坡；（2）用 15 组深圳实测基准客观对比 GraphHopper 与 BRouter，解决“城区平路少爬坡策略反增爬升”与避坡/红绿灯建模瓶颈。**

---

## 1. 已定位的 2 个底层算法根因

1. **坪马线 `27.12%` 最陡 100 m 坡度为 DSM 采样与平滑叠加出的“伪陡坡”**：
   - 实测核查 M2 快照 `v1-dc160e1231b60ffe8cb2f9ac`（石井地铁站 → 大梅沙综合推荐）在 `d = 7400 m ~ 7850 m`（坪马线 `tertiary` Y241）：450 m 真实总爬升约 40 m（均坡 ~8.9%），但 `elevation_raw` 在崖壁/树冠 30 m 像元边界出现单步 ±18 m 剧烈锯齿（`86.46 → 106.86 → 101.85 → 118.61 → 105.92 → 122.51`）。
   - `services/elevation/core.py` 当前存在两处放大缺陷：
     - `DEM.__call__()` 使用 `ds.sample(...)` **最近邻采样**，像元边界呈阶梯跳变（而 GraphHopper 导图已使用双线性插值）；
     - `smooth_window()` 在 `±50 m` 内按**点数简单平均**，而 `resample()` 同时保留了不等距原始 OSM 顶点与 25 m 步长点，导致弯道密集顶点严重偏权。
2. **GraphHopper 边级静态坡度在城区存在 DSM 噪声误杀，需与 BRouter 路径级缓冲对照**：
   - M2 实测中，`深圳湾公园 → 莲花山公园` 与 `市民中心 → 深圳湾公园` 的 `bike_less_climb` 反而比 `bike_balanced` **多爬 6.2 m / 13.7 m**（且最陡坡升至 `13.25%`）。
   - 原因：GraphHopper 边级 `average_slope` 无路径级滞回缓冲，高楼密集区 30 m DSM 噪声让平坦主干道短边出现虚假 `3%~5%` 坡度，`bike_less_climb.json` 从 `average_slope >= 3%` 起重罚误杀了平坦大道。
   - BRouter 内置路径级有效爬升缓冲（`uphillcutoff` / `elevationbufferreduce`）及原生 `traffic_signals` / `turncost`，值得做一次低成本离线 A/B 对照，用数据决定后续算路架构。

---

## 2. 本次交付清单（C1–C4）

### C1. 高程分析流水线升级至 `m1-v0.3`（`services/elevation/core.py`）
1. **双线性插值采样（严格守住边界、nodata 与零/负海拔红线）**：
   - 将 `DEM.__call__()` 从最近邻采样升级为 **2×2 像元双线性插值**；
   - 严守红线：四个邻近像元中任一为 nodata/masked/非有限值或越界时，禁止用 0 填补（可仅对明确有效的邻近像元在安全规则下处理或按缺失处理，并在单测中覆盖零海拔、负海拔、跨瓦片接缝 `114°E` 与 nodata 边界）；
2. **修复不等距采样点偏权与陡崖锯齿平滑**：
   - 将 `smooth_window()` 改为**严格距离域加权平滑**（例如先在均匀距离网格上平滑/或按梯形积分权重与三角/高斯核在连续有效段内加权平滑），确保插入额外冗余 OSM 顶点时平滑曲线与 `steepest_100m` 不发生偏移（须编写**顶点加密不变性单测**！）；
   - 评估合理的平滑半径与离群阶跃抑制参数，固化为 `VERSION = "m1-v0.3"`；
3. **全量防过拟合回归校验**：
   - 在改动前后使用同一批深圳真实样本（包含 SZ-01 碧三路与石井→大梅沙坪马线、深圳湾平路等）并排对比 `m1-v0.2` vs `m1-v0.3`：
     - **不得拉直真实连续陡坡**：SZ-01 碧三路两段主坡的最陡 100 m 不得退化回均坡（如保持在合理真实区间而非被抹平）；
     - **显著消除坪马线伪锯齿**：核验石井→大梅沙 `d = 7400–7850 m` 伪 27.12% 跳变是否回落至合理地形范围，同时完整报告全量样本的最差值与变化量；
   - 更新 `docs/architecture/elevation-and-gpx-spec.md` 与 `docs/architecture/m0-implementation.md`，**严禁在无 M3 气压计实测前宣称爬升误差已达标**。

### C2. 扩充深圳固定回归测试集（6 组 → 15 组）与 GraphHopper `bike_less_climb` 调优
1. **建立 15 组深圳基准测试集（`data/samples/shenzhen-benchmark-od.json` + `scripts/run_routing_benchmark.py`）**：
   - 保留既有 6 组核心起终点（石井→大梅沙、深圳湾→莲花山、莲花山→梧桐山、碧三路→盐三路、市民中心→深圳湾、大沙河→莲花山），再增补 9 组代表性深圳公路车场景，总计 **15 组**，覆盖：
     - 滨海平路高程噪声（如深圳湾公园往返/沿海岸线）；
     - 福田/南山中心区红绿灯密集路段；
     - 坪山/石井 → 天文台 P1 停车场（固化防土路回归用例）；
     - 银湖山/梅林关周边连续爬坡；
     - 盐田沿海高架与隧道段；
     - 大鹏半岛长距离骑行走廊；
     - 历次踩坑点（如深南新洲立交高架排除回归）。
   - 每组明确标注划分标签（`tuning` vs `holdout`），遵循 `docs/plans/research-agenda.md` 防止只调参不验证。
2. **修复 GraphHopper `bike_less_climb` 城区平路误杀问题**：
   - 针对 M2 发现的“深圳湾→莲花山、市民中心→深圳湾少爬坡反而多爬升”现象，优化 `services/routing/custom_models/bike_less_climb.json` 的起罚门槛与分段速度/权重曲线（例如避免被 30 m DSM 城市噪声在 3% 边界过度触发，集中惩罚真正影响体力的中陡坡与持续爬升），并在 15 组测试集上用 `m1-v0.3` 统一验收前后对比（含最差样本）。

### C3. BRouter（`E110_N20.rd5`）vs GraphHopper 10.2 客观对照实验
> **定位**：只做受控、可复现的离线对照实验（`scripts/benchmark_brouter_vs_gh.py`），**不推翻现有生产 API 链路，不将 BRouter JAR / `.rd5` 大文件纳入 Git**（统一放入 gitignored `data/processed/brouter-exp/`）。

1. **搭建最小本地 BRouter 实验环境**：
   - 下载官方 BRouter 发行包与深圳所属网格 `E110_N20.rd5`（验证 SHA-256 与来源 URL 写入证据文档）；
   - 在独立本地回环端口（如 `17777`）启动 BRouter HTTP 服务，跑至少 2 套公路车配置：
     - 标准公路车配置（如官方 `fastbike` 或 `fastbike-lowtraffic`）；
     - 强化避坡公路车配置（在标准配置基础上提高 `uphillcost` / 明确排除非铺装路面）。
2. **用同一套 15 组深圳起终点 + 同一套 `m1-v0.3` 高程管线公平评测**：
   - 将 GraphHopper（M2-B+C2 调优后）与 BRouter 的全部返回轨迹送入同一个 `services/elevation/core.py`（`m1-v0.3`）分析，并核查以下 6 项硬指标（逐组记录，**必须列明最差样本与失败原因**）：
     1. 距离与已知估计爬升（尤其“多绕距离换少爬升”的真实取舍）；
     2. 是否误入深圳已知禁行道路/高架/台阶/明确非铺装土路（对照本地 `shenzhen.osm.pbf` 检查经过的 OSM way / 标签）；
     3. 城区平路是否稳定（不再出现少爬坡反增爬升）；
     4. 途径已知 `highway=traffic_signals` 红绿灯节点数量对比；
     5. 单次算路延迟与本地内存占用；
     6. 深圳本地法规规则注入难度（如何拦截深南新洲立交、金龟隧道、公园开放时段等本地特例）。
3. **产出明确架构决策报告（`docs/evidence/m2c-brouter-vs-graphhopper.md`）**：
   - 给出二选一或混合路线建议：
     - **方案 A**：继续以 GraphHopper 为主引擎，吸收 BRouter 的代价设计（如导入平滑高程 / 增加红绿灯节点成本）；
     - **方案 B**：将 `services/routing/` 抽象为可插拔引擎接口，把 BRouter 接入作为公路车避坡策略后端，并在应用层做本地黑名单/合规拦截校验。
   - **本轮只出实测报告与建议，由用户审阅后再决定是否切换生产引擎。**

### C4. 验证、文档回填、M3 实骑清单与 Git 交付
1. **输出 M3 实骑校准清单（写入 `docs/evidence/shenzhen-route-benchmarks.md`）**：
   - 从 15 组基准中精选 6–8 条最适合用户用 **小米 13 Ultra + iGPSPORT App + BSC300** 实骑的合法安全路线（涵盖坪马线、盐三路、深圳湾平路、梧桐山/马峦山、大鹏段），列出预期里程、预期爬升、桥隧/未知段检查点与实骑对照记录模板（支撑 R2–R8）。
2. **全量自动化测试通过**：
   - `pytest -q`、`npm run typecheck`、`npm run test`、`npm run build`、`npm run test:browser`、`scripts/check_m1b_http.py`、`scripts/check_m2_http.py`、`scripts/run_routing_benchmark.py`。
   - 所有生成 GPX 必须通过官方 GPX 1.1 XSD、WGS84 与不可变版本校验。
3. **文档同步与 Git 交付**：
   - 更新 `docs/architecture/elevation-and-gpx-spec.md`、`docs/evidence/m2c-elevation-v03-report.md`、`docs/evidence/m2c-brouter-vs-graphhopper.md`、`docs/evidence/research-tracker.md`、`docs/progress/status.md`、`docs/progress/handoff-log.md`；
   - 基于 M2-B 分支新建并切换到 `exp/m2c-elevation-and-brouter-benchmark`（或按用户授权分支名），确认无 `.rd5`/JAR/缓存/大图/隐私轨迹入库后提交并推送该工作分支（**绝不推 `main`**）。

---

## 3. 明确的非目标（防止范围蔓延）
- **不做**手机端实时语音导航、实时偏航重算、社交/排行榜或全城 Strava 抓取；
- **不在本轮**把 BRouter 强行替换进生产 API（先看对照证据）；
- **不在无实骑气压计真值前**宣称累计爬升误差已达到 `≤10%~15%` 目标。
