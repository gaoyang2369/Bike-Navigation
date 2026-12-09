# 当前进度与状态（Project Status）

> 最后更新：2026-12-09
> 当前阶段：**M2-D 已完成 15 组回归。盐田港西沿海短线仍缺合规连接，M3 气压实测待开展。**

## 1. 里程碑看板

| 里程碑 | 状态 | 说明 |
| --- | :---: | --- |
| Project Init（目录、规范、文档体系） | 已完成 | 已初始化 Git、精简 `AGENTS.md`（39 行）及 6 大类 `docs/` |
| M0 核心底座（DEM + 高程 + GPX 1.1） | 底座就绪 | 真实 GLO-30 切片、不可变版本存储、官方 XSD GPX 导出已验证 |
| **M1-A 自动算路与搜索后端** | **已审阅通过** | `m1-v0.2`、原生 GraphHopper 10.2 + LM、70,523 条本地地点、搜索/规划 API；[证据](../evidence/m1a-verification.md) |
| **M1-B 手机端规划导航页面** | **已审阅通过** | React / Leaflet、真实搜索与选点、坡度分色、双向联动曲线、候选/途经点与同版本 GPX；[证据](../evidence/m1b-verification.md) |
| **M1-C 算路质量与贴合度优化** | **已审阅通过** | 吸附图钉/连线、`sz-bike-access-v3`、路段 HUD、按需瓦片缓存、POI 代表点；[证据](../evidence/m1c-routing-quality.md) |
| **M2 坡度感知多策略备选算路** | **底座通过，发现 4 项关键体验缺口** | 本地 GLO-30 导图与 3 策略（`bike_balanced`/`bike_less_climb`/`bike_greenway`）已在 8002 验证跑通；但审阅抓出旧引擎复用串味、`surface=dirt` 漏罚导进 2.83 km 土路、公交站误标“道路”刷屏与热力层缺口；[实测](../evidence/m2-multi-strategy-routing.md) |
| **M2-B 公路车防土路、搜索重构与合规热力层** | **本机验收通过** | 防旧引擎串味、重罚明确非铺装路面 + 公路车模式 + 四档路面风险分层 + 结构化本地黑白名单、深圳 10 区 POI 重构去重、本地骑行绿道/个人 GPX 热力图叠加；[实测与最差样本](../evidence/m2b-verification.md) · [任务书](../plans/m2b-road-bike-search-and-heatmap-brief.md) |
| **M2-C 高程去伪陡坡与 BRouter 引擎对照** | **本机验收通过，待审阅** | 坪马线 27.12% → 18.95%；15 组、60 条对照轨迹，建议方案 A。见[高程报告](../evidence/m2c-elevation-v03-report.md)、[引擎与最差样本](../evidence/m2c-brouter-vs-graphhopper.md)、[八条实骑清单](../evidence/shenzhen-route-benchmarks.md)及[任务书](../plans/m2c-elevation-truth-and-brouter-benchmark-brief.md) |
| **M2-D 公路车走廊与少坡调优** | **工程回归通过，盐田沿海短线待补证** | 梧桐山少坡线较同版综合少爬 54.6 m。盐田两条旧短线命中通行限制，新综合需绕行 48.24 km。15 组完整回归与石井两条非铺装 way 见[走廊证据](../evidence/m2d-corridor-and-climb-tuning.md)。 |
| M3 BSC300 交付与深圳实骑校准 | 待开始（Step 3） | 在小米 13 Ultra + iGPSPORT App + BSC300 上完成导入（R5–R7）与深圳实骑气压对照校准（R2–R4、R8）。盐田港西沿海旧线已撤出实骑推荐。 |

## 2. 2026-12-02 方向校准要点

用户真机打开 M0 局域网验证页后，明确指出方向偏差：
- 当前页面仅展示单条固定路线的原始 JSON 审计信息与 GPX 下载链接，没有地图、没有输入目的地、不能自动规划路线，偏离了“先做好骑行规划导航体验，再在最后一步导出 GPX”的初衷。
- **调整方案**：保留 M0 已验证的高程/版本/GPX 底座，立即跳过静态单路线演示，优先交付 **M1 完整骑行规划体验**（先 M1-A 后端自动算路与搜索，再 M1-B 手机端现代交互规划界面），随后直接用规划出的真实路线完成 BSC300 导入和实骑验证。

## 3. 下一步行动清单

详细技术方案与验收标准见 [docs/plans/m1-routing-and-ui-brief.md](../plans/m1-routing-and-ui-brief.md)。

- [x] **M1-A**：修复 `services/elevation/core.py` 单调爬坡拉直 Bug（`m1-v0.2`）；SZ-01 两坡最陡 100 m 为 10.325% / 9.923%
- [x] **M1-A**：广东 PBF 校验与深圳裁剪、Java 25 原生 GraphHopper 10.2、6 个 LM 子网；自动桥隧标记与实质备选过滤
- [x] **M1-A**：70,523 条本地 WGS84 地点、可选 Photon 降级、geocode/plan/health、不可变 `v1-*` 快照与历史 `m0-*` 兼容
- [x] **M1-B**：手机优先 Web 规划页面与同源挂载、统一启动脚本；默认 CyclOSM / OSM 可切换，Carto 需本人配置官方 key 后启用，带 key 显示待验
- [x] **M1-B**：触控模拟、真实途经点/反向重算、选版下载、XSD、启动复用及 Ctrl+C 回收验证；大数据和构建产物均不入库
- [x] **M1-C**：吸附主图钉与原选点提示、按距离查路段属性、消歧副标题、清空与详情滚动
- [x] **M1-C**：v3 路网/图重建，许可优先级修正；保留 use_sidepath 限制，未知路面小径惩罚 0.15；固定点四组缩短、碧三路组未改善，完整记录最差样本
- [x] **M1-C**：两张指定 z16/17 瓦片实测 MISS 1498/2116 ms → HIT 1.46/1.54 ms；严格按需，没有批量预抓取
- [x] **M1-C**：用户已完成桌面审阅
- [x] **M2**：本地 GLO-30 图、三策略 LM、红蓝走廊与六组真实规划校验
- [x] **M2-B 落地**：公路车防土路、四档路面分层、本地道路规则底座、深圳 10 区搜索去重、旧引擎防串味与合规本地热力层
- [x] **M2-C 实验**：高程 `m1-v0.3`（双线性插值 + 距离加权平滑）、15 组深圳基准集、城区少爬坡防噪声误杀与 BRouter 对照评测
- [x] **M2-D** 已按有向 OSM way 复核两条争议走廊、定位 489.18 m 非铺装，验证 30 个不可变基准快照。本地新图为 `shenzhen-m2d-gh`，规则为 `sz-bike-access-v6.1`。
- [ ] **M3 实机**：在小米 13 Ultra 上直接规划真实深圳路线，核验体验后导出 GPX 测试 BSC300 并做气压计实骑校准

日常一键启动：`.\.venv\Scripts\python.exe scripts/start_app.py`。首次先执行 `npm.cmd --prefix apps/web ci` 与 `npm.cmd --prefix apps/web run build`。手机同 Wi-Fi 打开终端打印的 WLAN URL；HTTP 定位/分享不可用时继续搜索、选点与下载。15 组工程回归已完成。实体导入、同步、导航与实骑高程准确性待验证。
