# M2 执行任务书：坡度感知多策略备选算路（综合 / 少爬坡 / 绿道休闲）

> 创建日期：2026-12-02
>
> 前置基线：**M1-C 已审阅通过**（`feat/m1c-routing-quality-and-alignment`，76 项后端 + 23 项前端 + 5 项浏览器测试全绿；吸附图钉、隧道贴合、路段名 HUD 与按需瓦片缓存运行良好）。
>
> 触发需求：用户在桌面端实测 **「石井地铁站 → 大梅沙」**（22.16 km / 爬升 510 m，直翻坪马线）时，系统仅返回 **1 条路线**；而骑行者在不同体力与目标下，天然需要多条有本质差异的路线方案——例如**坡度较缓、人少车少的绿道爬坡线（红箭头：马峦山绿道方向）**，以及**赶时间/不想爬大坡的沿海绕山少爬坡线（蓝箭头：坪葵路 → 葵涌 → S360 深葵路 → 小梅沙 → 大梅沙）**。

---

## 1. 根因分析（为何当前只给出 1 条路线）

1. **GraphHopper 算路图尚未接入高程**：`services/routing/config.yml` 未配置高程提供器，算路引擎完全不知道“翻马峦山要爬 510 m”，只把绕山沿海路当成“多绕 8–12 km 的冤枉路”而淘汰。
2. **仅配置了单一 `bike` 策略**：依赖单一平坦权重下的 `alternative_route`（默认 `max_weight_factor=1.4`），无法同时产出“少爬坡绕山平路”与“绿道/缓坡休闲”两种截然不同的骑行偏好路线。
3. **关键走廊 OSM 标签可能被一刀切拦截（必须先审计再决策）**：
   - 例如沿海常见省道/公路（如 `S360` 深葵路 / `坪葵路`）在 OSM 中可能标为 `highway=trunk` 或存在特定标签，而被 `import.osm.ignored_highways` 全局移除；
   - 马峦山绿道等休闲骑行道在 OSM 中可能带有 `opening_hours`、`footway` 或 `track` 标签而被 `blocked()` 封禁。
   - **原则**：必须先对「石井地铁站 → 大梅沙」的红/蓝两条真实走廊做 OSM 逐 way 审计，**严禁为了出线而盲目放行深圳交警通告明确禁骑的快速路/高速/台阶**；对带开放时段的合法休闲绿道，需核查合规边界并显式标注时段提示。

---

## 2. 本次交付清单（D1–D5）

### D1. 走廊先审计（`scripts/audit_m2_corridors.py`）
在改动任何算路规则前，先基于本地 `data/processed/shenzhen.osm.pbf` 与 `shenzhen-bike.osm.pbf` 审计以下两条真实走廊的 OSM 标签分布（记录 way ID、`name`、`highway`、`bicycle`、`access`、`surface`、`opening_hours`、`conditional` 以及当前是否被拦截）：
1. **红箭头走廊**：坪山石井 / 马峦山郊野公园 / 马峦山绿道 / 碧岭方向通往大梅沙的可骑绿道与山道；
2. **蓝箭头走廊**：石井 → 坪葵路 → 葵涌 → `S360`（深葵路 / 盐梅路沿海线）→ 小梅沙 → 大梅沙。

将客观审计发现写入 `docs/evidence/m2-corridor-audit.md`。如确有合法可骑的省道/绿道因过宽的静态规则被误阻断，仅针对**有深圳交警通告或明确 OSM 自行车标签佐证**的情形做最小、可追溯的规则修正（升级策略至 `sz-bike-access-v4`），严禁全局放开禁骑快速路或台阶；若某绿道存在开放时段限制，应在路线元数据和界面中显式输出 `access_warnings`（例如“含绿道/时段管理路段，请核对开放时间”）。

### D2. 为 GraphHopper 10.2 接入本地 Copernicus GLO-30 高程（零外网依赖）
1. 在 `scripts/setup_shenzhen_routing.py` 中增加确定性离线高程准备步骤：
   - 直接读取本机已验证的 `data/raw/Copernicus_DSM_COG_10_N22_00_E113_00_DEM.tif` 与 `N22_00_E114_00_DEM.tif`（复用现有数据源与署名，**禁止联网另下未知高程源**）；
   - 按 GraphHopper 10.2 原生本地高程提供器要求的格式（如 `srtm` 1-arcsecond / 3-arcsecond `.hgt` 或 `multi`/`geotiff`——须在 GraphHopper 10.2 上实测确认构图时零外网请求且图中边坡度非零）导出至 gitignored `data/processed/gh-elevation/`，并纳入图输入签名校验；
2. 在 `services/routing/config.yml` 开启高程与坡度编码值：
   - 配置 `graph.elevation.provider`、`graph.elevation.cache_dir`；
   - 在 `graph.encoded_values` 中加入 `average_slope,max_slope`；
   - 重建图缓存并记录冷/热启动耗时、内存与随机实测边的 `average_slope` 非零验证。
3. **严格分层红线**：GraphHopper 内部高程**仅用于算路权重决策**；所有返回候选的最终海拔曲线、累计爬升、100 m 坡度、桥隧缺测中断与 GPX `<ele>` 仍 100% 统一由 `services/elevation/core.py`（`m1-v0.2` + 真实 GLO-30 原始 GeoTIFF）计算！

### D3. 三策略骑行 Custom Models 与多候选编排（`services/routing/` & `services/api/planning.py`）
在 `services/routing/config.yml` 与 `services/routing/custom_models/` 定义 3 套差异鲜明的骑行策略（全部启用 `profiles_lm` 保证毫秒级响应）：
1. **`bike_balanced`（综合推荐）**：均衡距离、自行车友好道路与适度陡坡惩罚（保留现行基础通行红线，对 `average_slope >= 8` / `max_slope >= 12` 轻度降权）。
2. **`bike_less_climb`（少爬坡 / 平路优先）**：显著降低 `distance_influence`（允许为避山多绕行合理距离），强力惩罚持续上坡（例如 `average_slope >= 3`、`>= 5`、`>= 8` 逐级重罚，并调低爬坡等效速度），优先绕山走河谷、沿海或缓坡道路。
3. **`bike_greenway`（绿道 / 缓坡休闲）**：强烈提升 `road_class == CYCLEWAY`、`bike_network != MISSING` 与低车流道路优先级，惩罚高限速/主干车流与极陡坡（`average_slope >= 7` / `max_slope >= 12`），优先呈现人少、坡缓、骑行体验友好的绿道与休闲线路。

**多策略编排与去重规则（`services/routing/client.py` & `services/api/planning.py`）**：
- `POST /api/v1/plan` 支持同时并行查询 3 个策略（可在请求中支持可选 `strategies`，默认 `["balanced", "less_climb", "greenway"]`；当只有起终点且去重后候选不足 3 条时，可补充 `bike_balanced` 的 `alternative_route` 兜底；**即使带途经点也支持 3 策略并行比较！**）；
- 候选去重（沿用共享边长度判据）：若两个策略给出实质相同的路线，**合并它们的策略标签**（如 `strategy_tags: ["balanced", "less_climb"]`，界面展示 `综合推荐 · 兼少爬坡`），**绝不展示重复凑数的路线**；
- 每条候选附带清晰字段：
  - `strategy`（主策略键：`balanced` / `less_climb` / `greenway` / `alternative`）
  - `strategy_label`（如 `综合推荐`、`少爬坡优先`、`绿道休闲`）
  - `strategy_tags`（命中的全部策略列表）
  - `access_warnings`（如路线包含需注意开放时段的绿道或局部特征，诚实列明；无则为空数组）
  - `delta_vs_primary`（相对首条候选的距离与已知爬升差值，方便一眼看出“多骑 X km，少爬 Y m”）。
- **排序逻辑**：首条为 `balanced`（综合推荐），其余有效差异候选按清晰顺序排列（`less_climb`、`greenway`、其他有效备选），全部由同一 `m1-v0.2` 流水线分析并持久化为独立不可变 `v1-*` 快照。

### D4. 前端多策略对比展示 + M1-C 浏览器审阅 3 项小修（`apps/web/`）
1. **清晰的多策略备选卡片**：
   - 在候选切换栏直接突出每条路线的**策略徽章**（如 `综合推荐` / `少爬坡优先` / `绿道休闲`）、总距离、已知估计爬升、最陡 100 m，以及直观权衡文案（例如 `多骑 8.40 km · 少爬 280 m`）；
   - 当只有 1 条有效路线时如实展示单条，并可给出温和说明（如“三种偏好在此起终点均收敛为同一条可骑路线”）；
   - 若候选存在 `access_warnings`，在摘要标签区以紧凑提示展示（不堆砌 JSON）。
2. **修复 M1-C 浏览器审阅发现的 3 处 UX 小瑕疵**：
   - 修复候选差值标签中单位 `m` / `km` 孤立换行（如 `"68\nm"`）问题（为数值+单位添加 `white-space: nowrap`）；
   - 修复左侧栏 `scrollTop = 0` 时点击展开底部 `<details>` 未可靠滚动到展开内容可见的问题（在 `onToggle` 后等待一帧或使用 `scrollIntoView({ block: "end" })` 并在 Playwright 中实测断言）；
   - 排查并修复 `"石井地铁站 -> 大梅沙"` 中 `"终"` 吸附 101 m 时灰虚线未在地图清晰可见的问题（确认起终点吸附虚线与原选点圆点在 `zIndex`/层级与两端均正确渲染，补 1 条针对终点吸附连线的自动化测试）。

### D5. 实测验证、文档回填与 Git 交付
1. **重点实测 6 组真实深圳起终点**（将用户的 **`石井地铁站 → 大梅沙`** 列为头号验收用例，外加 M1-C 原 5 组）：
   - 核验 **`石井地铁站 → 大梅沙`** 是否成功产出多条有实质差异的路线（对比综合直翻坪马线 vs 少爬坡沿海/绕山线 vs 绿道/缓坡线，如某条走廊因合法禁骑或 OSM 断路客观无法联通，必须如实报告具体 way ID 与原因，绝不造假）；
   - 全部导出 GPX 通过官方 XSD、逐点坐标与版本一致性校验；
   - 产出完整证据报告 `docs/evidence/m2-multi-strategy-routing.md`（含 6 组各策略对比表、最差样本、冷/热启动耗时与内存）。
2. **全量自动化测试通过**：`pytest -q`、`npm run typecheck`、`npm run test`、`npm run build`、`npm run test:browser`、`scripts/check_m1b_http.py`。
3. **更新文档与 Git 推送**：
   - 更新 `docs/architecture/system-blueprint.md`、`docs/evidence/research-tracker.md`、`docs/progress/status.md`、`docs/progress/handoff-log.md`；
   - 基于 `feat/m1c-routing-quality-and-alignment` 新建并切换到 `feat/m2-multi-strategy-routing`，确认无大文件/`gh-elevation/`/`tile-cache/`/`node_modules/`/`dist/` 入库后提交并 `git push -u origin feat/m2-multi-strategy-routing`（严禁直推 `main`）。
