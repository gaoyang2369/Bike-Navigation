# 进度与交接日志（Handoff Log）

按时间倒序记录每次重要工作会话的产出、关键决策、遗留问题与下一次接手建议。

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
