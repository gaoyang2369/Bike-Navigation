# M0 执行任务书（Minimal Verification Brief）

> 创建日期：2026-12-01  
> 适用里程碑：**M0 最小验证**（详见 [milestones.md](milestones.md)）  
> 约束基线：必须严格遵守根目录 [AGENTS.md](../../AGENTS.md) 及 [docs/architecture/](../architecture/system-blueprint.md) 中的全部硬性规则。

---

## 1. M0 唯一核心目标

用最小工程代价打通一条**真实、可追溯、合法可交付**的深圳骑行路线端到端链路，优先验证**“高程分析可信”与“GPX 1.1 文件在小米 13 Ultra + iGPSPORT App + BSC300 上可用”**：

```text
1 条真实深圳 WGS84 路线（可追溯来源）
  → services/elevation（Copernicus GLO-30 采样 + 平滑 + 桥隧/缺测处理 + 100 m 坡度 & 主要爬坡）
  → services/api（不可变 route_version_id + 同版本 GPX 1.1 导出 + 极简局域网下载/预览页）
  → 自动化测试 & GPX 1.1 校验
  → 输出待实机测试的 GPX 与步骤，交由项目所有者在小米 13 Ultra + BSC300 实测
```

---

## 2. 本机环境与技术栈约定

已探测本机（Windows / PowerShell）可用环境：
- **Python 3.13.13**（含 `pip`）
- **Node v24.11.0**（含 `npm`）
- **Java 25 LTS**
- **无 Docker、无 `osmium`**（M0 严禁强依赖 Docker）

M0 推荐技术选型（保持轻量、原生可运行）：
- **虚拟环境**：在仓库内或标准 Python venv（如 `.venv/`，已被 `.gitignore` 忽略）中安装依赖，提供清晰的 `pyproject.toml` 或 `requirements.txt`。
- **`services/elevation` & `services/api`**：Python 3.13 + FastAPI + Uvicorn + `rasterio` + `pyproj` / `numpy` / `scipy` + `lxml`（或标准 XML + XSD 校验）。
- **极简 M0 局域网下载页**：可由 `services/api` 直接提供单页轻量 HTML/SVG（或 `apps/web` 极简静态页），**严禁在 M0 花大量精力搭建复杂地图框架或完整 M1 规划 UI**。

---

## 3. 范围与交付清单（Deliverables）

### D1. 真实可追溯的深圳路线与真实 DEM 数据（关联 R1）
1. **数据获取脚本（`scripts/fetch_m0_data.py`）**：
   - 下载覆盖深圳区域的 **Copernicus DEM GLO-30** 切片（AWS Open Data 公开只读桶，如 `N22E113`、`N22E114`）至 `data/raw/`（gitignored），记录确切文件名、URL、下载日期、垂直基准（EGM2008）与署名要求。
   - 获取 **1 条真实、可骑行、来源可追溯的深圳路线**（WGS84 `EPSG:4326`，约 10–30 km，包含明显连续上坡为佳，如深圳真实公开骑行路段/基于 OSM 路网提取的连通路线，若包含至少 1 处真实桥梁或隧道标注更佳），保存为结构化样本夹具至 `data/samples/sz_01_m0.json`（含完整来源、方向、许可证与提取日期）。
   - **红线**：
     - 严禁伪造坐标或编造 DEM 高程数据；
     - 严禁使用高德/GCJ-02 偏移坐标写入 WGS84 或 GPX；
     - 若执行环境受网络限制无法直接下载外部切片/OSM 数据，必须在交接中明确列出阻塞 URL 与本机一键拉取命令，并用最小可核查测试夹具跑通全部自动化单元测试（绝不把模拟数据冒充真实实测结果）。

### D2. 独立高程与坡度分析服务（`services/elevation/`）
严格按 [elevation-and-gpx-spec.md](../architecture/elevation-and-gpx-spec.md) 与 [system-blueprint.md](../architecture/system-blueprint.md) 实现：
1. **标准内部路线对象契约（Canonical Route Schema）**：
   - 必须显式包含字段：`route_version_id`、`source`、`direction`、`crs`（固定 `EPSG:4326`）、`cumulative_distance`、`elevation_raw`、`elevation_processed`、`elevation_validity`、`uncertain_segments`、`analysis_params_version`、`data_updated_at`、`export_rights`。
2. **沿线重采样与 GLO-30 查询**：
   - 按水平沿线里程重采样（如 25–30 m 步长，参数可配置且写入 `analysis_params_version`），从本地 `data/raw/` GLO-30 GeoTIFF 读取高程（明确标注插值方式，理解 ~30 m 网格分辨率边界）。
   - **零与负海拔保护**：`0.0` 和 `< 0` 视为有效海拔，仅将栅格 nodata / NaN / 越界或显式标记的无效区视作缺失。
3. **桥隧与缺测区间处理**：
   - 对标记为桥梁/隧道或高程缺失的区间写入 `uncertain_segments`；
   - 局部坡度在缺测/不可靠区间**中断输出（`null`/`None`）**，严禁补 `0%`；
   - 整程统计同时给出“已知可靠区间的累计爬升/下降”与“含不确定区间的说明/状态”，不把缺失段伪装为精确总值；
   - 保留完整连续的水平 WGS84 坐标序列。
4. **平滑、100 m 坡度与爬坡分段**：
   - 实现版本化的平滑滤波 + 垂直滞回阈值（`analysis_params_version = "m0-v0.1"`）；
   - 计算总距离、累计爬升、累计下降、沿线连续 **100 m 预计均坡**、**最陡连续 100 m**；
   - 识别主要爬坡分段，输出每段的：起点里程、坡长、**分段累计爬升**、**起终点净高差**（明确区分，不混用）、平均坡度、最陡连续 100 m。

### D3. 应用 API、版本一致的 GPX 1.1 导出与极简下载页（`services/api/`）
1. **接口**：
   - `GET /health`：返回服务状态、当前数据/参数版本。
   - `GET /api/v1/routes/{route_version_id}`：返回完整标准路线对象、摘要指标、海拔剖面点集、主要爬坡列表与不确定段标注。
   - `GET /api/v1/routes/{route_version_id}/gpx`：严格依据同一 `route_version_id` 动态生成或返回对应 **GPX 1.1** 文件。
2. **GPX 1.1 硬性要求**：
   - 命名空间严格遵循 `http://www.topografix.com/GPX/1/1`（version=`1.1`），通过 GPX 1.1 XSD 校验；
   - WGS84 `lat`/`lon`，单条连续 `<trk>` / `<trkseg>` 优先；
   - 有效点输出 `<ele>`，未知/桥隧缺测点**省略 `<ele>` 标签**（既不编造海拔，也不截断轨迹）；
   - 包含清晰的路线 `<name>`、必要 `<metadata>`（含数据源署名与 `route_version_id`）；
   - 下载响应头包含 `Content-Type: application/gpx+xml; charset=utf-8` 与规范 `Content-Disposition` 英文/ASCII 安全文件名（兼容 Android 手机浏览器下载）。
3. **极简 M0 局域网下载与核对页（`GET /`）**：
   - 仅用于本机与同局域网小米 13 Ultra 浏览器访问验证；
   - 展示：路线名称、`route_version_id`、来源与署名、总距离、累计爬升/下降（及不确定段提示）、轻量 SVG 海拔曲线、主要爬坡表、**下载 GPX 1.1** 按钮、可选的 **Web Share 测试按钮**（仅在浏览器支持文件分享时显示，且点击后**绝不**显示“已导入”或“已发送到码表”，只显示客观操作说明）。
   - 支持监听 `0.0.0.0`（通过 CLI 参数配置）以便同局域网手机访问。

### D4. 一键运行脚本与自动化测试（`scripts/` & `tests/`）
1. **`scripts/run_m0_pipeline.py`**：
   - 端到端运行 M0 深圳路线分析并导出 GPX 至 `data/processed/m0/`（gitignored）；
   - 在终端打印结构化自检报告（路线来源、点数、距离、已知/估算爬升、主要爬坡、不确定段、GPX 文件字节数与点数、XSD 校验结果）。
2. **`tests/` 自动化测试（`pytest` 全通过）**：
   - **GPX 1.1 Schema 校验测试**：使用官方 GPX 1.1 XSD（可内嵌校验或本地保存只读 XSD 规范文件）严格校验导出的 XML；验证单 `<trkseg>`、WGS84 深圳经纬度边界、`route_version_id` 一致性。
   - **零与负海拔测试**：输入含 `0.0` 与 `-3.5` m 的剖面，断言不被当作缺测，且 GPX 保留 `<ele>`。
   - **桥隧与缺测测试**：输入含 bridge/tunnel/nodata 的区间，断言局部坡度中断为 `None`（非 `0.0`）、水平坐标完整保留、导出 GPX 对应点省略 `<ele>`、汇总清晰标注不确定区间。
   - **累计爬升 vs 净高差测试**：构造含中间短下坡的爬坡段，断言 `cumulative_ascent > net_elevation_gain` 且二者独立正确。
   - **API 契约与版本一致性测试**：断言 `GET /api/v1/routes/{id}` 与 `GET /api/v1/routes/{id}/gpx` 指向同一版本，不存在的 `route_version_id` 返回 404，绝不静默返回旧路线。

### D5. 证据与进度文档回填（`docs/`）
执行完成后，必须同步更新以下文档：
- [docs/evidence/research-tracker.md](../evidence/research-tracker.md)：更新可查证事项（GLO-30 切片与许可、GPX 1.1 XSD/MIME 核查）及 R1 状态。
- [docs/evidence/shenzhen-route-benchmarks.md](../evidence/shenzhen-route-benchmarks.md)：登记 `SZ-01` M0 路线元数据与 `m0-v0.1` 算法输出（含不确定段与限制说明）。
- [docs/evidence/bsc300-compatibility-log.md](../evidence/bsc300-compatibility-log.md)：填入 `M0-T01` 生成的 GPX 实测前指标（公里数、KB、点数、单段状态），实机结果列保持 `待实机测试`（严禁虚构实机结果）。
- [docs/progress/status.md](../progress/status.md) 与 [docs/progress/handoff-log.md](../progress/handoff-log.md)：记录 M0 代码交付状态、运行与测试命令、实测前检查项及任何发现的问题/局限。

---

## 4. 明确禁止事项（Out of Scope for M0）

- **不要**在 M0 开发完整的 M1 自动算路 UI、复杂地图交互、起终点搜索框、途经点拖拽或路线对比功能；
- **不要**接入高德/商业地图算路或 Strava 热力图；
- **不要**把真实 `.tif` / `.osm.pbf` 等大文件或个人隐私轨迹放到 Git 跟踪目录；
- **不要**执行 `git commit` 或 `git push`（保留工作区干净变更，等待审阅后再统一决定提交）。

---

## 5. 审阅验收标准（Review Gate）

Codex 交付后，审阅方将按以下清单逐项核查：
1. `pytest` 全部通过，覆盖全部边界条件与 GPX 1.1 XSD 校验；
2. `python scripts/run_m0_pipeline.py` 可复现运行并输出合法 GPX 1.1 文件；
3. 启动 `services/api` 后，局域网手机浏览器可打开极简页面、查看剖面与主要爬坡、下载与页面同一 `route_version_id` 的 GPX；
4. 所有代码严格遵守 `AGENTS.md` 中的 CRS/许可/高程/版本一致性约束；
5. `docs/evidence/` 与 `docs/progress/` 已真实、完整更新，无编造数据或夸大结论。
