# 当前进度与状态（Project Status）

> 最后更新：2026-12-01  
> 当前阶段：**项目初始化完成 → 准备进入 M0（最小验证）**

## 1. 里程碑看板

| 里程碑 | 状态 | 说明 |
| --- | :---: | --- |
| Project Init（目录、规范、文档体系） | 已完成 | 已初始化 Git 仓库、目录骨架、`AGENTS.md` 及 6 大类 `docs/` 基线文档 |
| M0 最小验证 | 待启动 | 目标：1 条深圳真实可追溯路线 + 海拔坡度分析 + 合法 GPX 1.1 + BSC300 实机导入 |
| M1 规划闭环 | 未开始 | 依赖 M0 通过 |
| M2 路线比较与修改 | 未开始 | 依赖 M1 通过 |
| M3 深圳设备试用 | 未开始 | 依赖 M2 通过 |

## 2. 进入 M0 开发前的待确认项（轻量决策）

在正式写第一行 M0 业务代码前，建议确认以下 3 件小事（不阻塞，几分钟即可定）：

1. **后端/分析语言栈偏好**：`services/api` 与 `services/elevation` 推荐采用 **Python (FastAPI + rasterio/pyproj/gpxpy)**（地理栅格与高程科学计算生态最顺手），前端 `apps/web` 采用 **Vite + TypeScript + React (或 Vue)**，算路 `services/routing` 运行 **GraphHopper (Java/Docker)**。需确认你对这套技术栈是否满意及本机环境（Python / Node / Docker or Java）是否就绪。
2. **M0 首条验证路线选定**：确定 1 条你熟悉且方便近期在小米 13 Ultra + BSC300 上验证的深圳路线（例如约 10–30 km，含明显坡段更佳），同步启动 `R1` / `R5` / `R6`。
3. **本机数据准备**：下载深圳及周边缓冲区的 OSM `.osm.pbf` 切片和对应经纬度范围的 Copernicus GLO-30 `.tif` 切片到 `data/raw/`。

## 3. 下一步行动清单（M0）

- [ ] 确认 M0 技术栈并初始化对应语言依赖（`services/elevation`、`services/api`、`services/routing`）
- [ ] 完成 `R1` 核查：确认深圳 OSM 切片与 Copernicus GLO-30 切片来源、许可、WGS84 坐标对齐
- [ ] 跑通单条深圳真实路线的高程重采样、平滑、100 m 坡度统计与 GPX 1.1 生成及 XSD 校验
- [ ] 在小米 13 Ultra + iGPSPORT App + BSC300 上完成 `M0-T01` 实机导入与导航验证，回填 `docs/evidence/bsc300-compatibility-log.md`
