# 当前进度与状态（Project Status）

> 最后更新：2026-12-02
> 当前阶段：**M0-B 真实路线、GPX 与工程验证通过；BSC300 实机待测，M0 尚未最终验收**

## 1. 里程碑看板

| 里程碑 | 状态 | 说明 |
| --- | :---: | --- |
| Project Init（目录、规范、文档体系） | 已完成 | 已初始化 Git 仓库、目录骨架、`AGENTS.md` 及 6 大类 `docs/` 基线文档 |
| M0 最小验证 | 待实机验收 | 真实 SZ-01、GPX、32 项测试与 HTTP 通过；BSC300 待测 |
| M1 规划闭环 | 未开始 | 依赖 M0 通过 |
| M2 路线比较与修改 | 未开始 | 依赖 M1 通过 |
| M3 深圳设备试用 | 未开始 | 依赖 M2 通过 |

## 2. 开发前上下文（历史记录；语言栈现已按任务确认）

在正式写第一行 M0 业务代码前，建议确认以下 3 件小事（不阻塞，几分钟即可定）：

1. **后端/分析语言栈偏好**：`services/api` 与 `services/elevation` 推荐采用 **Python (FastAPI + rasterio/pyproj/gpxpy)**（地理栅格与高程科学计算生态最顺手），前端 `apps/web` 采用 **Vite + TypeScript + React (或 Vue)**，算路 `services/routing` 运行 **GraphHopper (Java/Docker)**。需确认你对这套技术栈是否满意及本机环境（Python / Node / Docker or Java）是否就绪。
2. **M0 首条验证路线选定**：确定 1 条你熟悉且方便近期在小米 13 Ultra + BSC300 上验证的深圳路线（例如约 10–30 km，含明显坡段更佳），同步启动 `R1` / `R5` / `R6`。
3. **本机数据准备**：下载深圳及周边缓冲区的 OSM `.osm.pbf` 切片和对应经纬度范围的 Copernicus GLO-30 `.tif` 切片到 `data/raw/`。

## 3. 下一步行动清单（M0）

详细执行规范见 [docs/plans/m0-execution-brief.md](../plans/m0-execution-brief.md)。

- [x] 搭建本地 Python 3.13 环境并实现 `services/elevation`、`services/api` 与 `scripts/fetch_m0_data.py`；32 项测试通过
- [x] 完成 `R1` 核查：确认深圳真实路线来源与 Copernicus GLO-30 切片来源、许可、WGS84 坐标对齐
- [x] 跑通单条深圳真实路线的高程重采样、平滑、100 m 坡度统计、桥隧/缺测处理与 GPX 1.1 生成及 XSD 校验
- [ ] 通过自动化测试与审阅后，在小米 13 Ultra + iGPSPORT App + BSC300 上完成 `M0-T01` 实机导入与导航验证，回填 `docs/evidence/bsc300-compatibility-log.md`

首轮保留的改动已纳入本次用户授权的 feat/m0-minimal-verification 分支交付。完整安装、测试、数据恢复、局域网启动命令及真实输出见 [M0 运行记录](../evidence/m0-runbook.md)，实现约定见 [M0 架构补充](../architecture/m0-implementation.md)。合成数据与真实输出隔离，默认流水线缺真实路线时明确失败，默认页面不提供合成路线下载。


当前报告与手机步骤见 [M0-B 验证](../evidence/m0b-verification.md)。
