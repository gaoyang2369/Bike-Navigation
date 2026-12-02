# 当前进度与状态（Project Status）

> 最后更新：2026-12-02  
> 当前阶段：**M1-A 已审阅通过；M1-B Web 规划闭环实现与自动化验证通过，待审阅及小米 / BSC300 实机核验**

## 1. 里程碑看板

| 里程碑 | 状态 | 说明 |
| --- | :---: | --- |
| Project Init（目录、规范、文档体系） | 已完成 | 已初始化 Git、精简 `AGENTS.md`（39 行）及 6 大类 `docs/` |
| M0 核心底座（DEM + 高程 + GPX 1.1） | 底座就绪 | 真实 GLO-30 切片、不可变版本存储、官方 XSD GPX 导出已验证；单调爬坡拉直 Bug 已在 M1-A 修复，历史快照保留 |
| **M1-A 自动算路与搜索后端** | **已审阅通过** | `m1-v0.2`、原生 GraphHopper 10.2 + LM、70,523 条本地地点、搜索/规划 API；[证据](../evidence/m1a-verification.md) |
| **M1-B 手机端规划导航页面** | **实现与验证通过，待审阅** | React / Leaflet、真实搜索与选点、坡度分色、双向联动曲线、候选/途经点与同版本 GPX；21 前端单测 + 4 浏览器场景 + 56 pytest + 3 组真实 HTTP / 8 GPX；[证据](../evidence/m1b-verification.md) |
| M2 备选对比与途经点微调 | 待开始 | 依赖 M1 |
| M3 BSC300 交付与深圳实骑校准 | 待开始 | 用 M1 真实规划路线统一测试 BSC300 导入（R5–R7）与 ~10 组样本校准（R2–R4、R8） |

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
- [ ] **M3 实机**：在小米 13 Ultra 上直接规划真实深圳路线，核验体验后导出 GPX 测试 BSC300

日常一键启动：`.\.venv\Scripts\python.exe scripts/start_app.py`。首次先执行 `npm.cmd --prefix apps/web ci` 与 `npm.cmd --prefix apps/web run build`。手机同 Wi-Fi 打开终端打印的 WLAN URL；HTTP 定位/分享不可用时继续搜索、选点与下载。物理导入、同步、导航、约十组样本 / holdout 和实骑高程准确性仍待验证。
