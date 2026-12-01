# M0 阶段二：解除真实路线阻塞与审阅修复任务书（M0-B）

> 创建日期：2026-12-01  
> 背景：M0 离线代码、18 项单测与真实 Copernicus GLO-30 切片（`N22E113` / `N22E114`）已通过审阅；但真实深圳路线获取受 Overpass 406/超时阻塞，尚无真实 GPX 供 BSC300 实机测试。

---

## 1. 本次目标（解锁 M0 实机测试）

1. 修复 `scripts/fetch_m0_data.py` 的真实深圳 OSM 路线获取阻塞，产出**真实、可追溯、WGS84** 的 `data/samples/sz_01_m0.json`；
2. 使用已下载的真实 Copernicus GLO-30 切片跑通 `python scripts/run_m0_pipeline.py`（非 `--synthetic-test`），在 `data/processed/m0/` 生成**真实可测试的 GPX 1.1 文件**；
3. 修复首轮代码审阅发现的 3 处工程小问题，并补充 Web Share 探测按钮以支持在小米 13 Ultra 上一次同步测完 R5 + R7。

---

## 2. 具体任务清单

### T1. 解决真实深圳路线获取（`scripts/fetch_m0_data.py`）
根因诊断：
- 原请求缺少 `User-Agent` / `Accept` 头，触发 `overpass-api.de` 返回 HTTP 406；
- 原查询覆盖深圳全市大 bbox 且仅查 `highway=cycleway`，既容易在公共 Overpass 超时，也容易在路口断裂或只得到纯平路绿道。

改进要求：
1. 给 `curl.exe` 请求补充明确 `User-Agent: Bike-Navigation-M0/0.1 (local research)` 和 `Accept: application/json` 请求头。
2. 优先采用**小范围、高成功率的真实深圳骑行走廊查询**（例如含明显爬升的深圳经典骑行廊道小 bbox，允许自行车合法通行道路且严格过滤 `bicycle=no/private/dismount`、`motorway/trunk`、`steps`、未核实开放时段的 conditional 路段），生成 1 条约 10–30 km（或若局部廊道较短但真实连通、含明显坡段亦可，明确记录长度与路段 ID）的真实连通 WGS84 路线至 `data/samples/sz_01_m0.json`。
3. 如公共 Overpass 仍因当前网络不可达，增加备选获取通道（任选其一且保持来源完全可追溯）：
   - 通道 A：直接通过 OSM 官方只读 API 或小型走廊查询拉取真实 way/relation；
   - 通道 B：下载 Geofabrik 广东 `.osm.pbf` 至 `data/raw/`（gitignored）并在本地裁剪提取深圳真实路段（该数据也可直接复用于 M1 GraphHopper）。
4. 保留严格红线：绝不编造坐标、绝不使用 GCJ-02/高德坐标、绝不人工拼接不存在的道路连接。

### T2. 跑通真实 M0 流水线与 HTTP 自检
- 执行 `.\.venv\Scripts\python.exe scripts/run_m0_pipeline.py`（不带 `--synthetic-test`），在 `data/processed/m0/` 输出真实 `route_version_id` 的 `.json`、`.gpx` 与 `report.json`；
- 验证真实 GPX 通过官方 `tests/gpx-1.1.xsd`、单 `<trkseg>`、WGS84 坐标在深圳合理范围内、高程来自真实 GLO-30（非合成函数），并记录是否存在真实桥隧/缺测不确定段；
- 扩展 `scripts/check_m0_http.py`，支持默认校验真实 `data/processed/m0/`（并保留 `--synthetic-test` 参数），确保真实路线可通过局域网 HTTP 正确展示并下载同版本 GPX。

### T3. 首轮代码审阅修复（3 项）
1. **`services/elevation/core.py`**：
   - 将 `process()` 中 `smooth` 的 $O(N^2)$ 列表推导改为 $O(N)$ 双指针滑动窗口，确保后续 50–100 km（R5）大路线分析保持毫秒级，且数值结果与现有测试等价；
   - 将 `validate_sample()` 经度校验修正为 `-180 <= lon <= 180`；检查 DEM 瓦片拼接边界（`114.0°E` 交界处）确保跨 `N22E113` / `N22E114` 边界采样不会误判为缺测，并补 1 个跨瓦片边界单元测试。
2. **`services/api/gpx.py`**：
   - 缓存编译后的 `ET.XMLSchema` 对象，避免每次 `export_gpx()` 重复从磁盘解析 `tests/gpx-1.1.xsd`。
3. **`services/api/app.py`**：
   - 在 `GET /` 极简手机页面中补充渐进增强的 **Web Share 文件分享探测按钮**（仅在浏览器支持 `navigator.canShare({ files })` 时显示；点击拉起分享后仅提示客观文案“已唤起系统分享，不代表已导入或发送到码表；如未出现 iGPSPORT 请改用上方下载按钮手动导入”），方便小米 13 Ultra 同次联测 R5 与 R7。

### T4. 回填真实证据与进度文档
- 更新 [docs/evidence/research-tracker.md](../evidence/research-tracker.md)：回填 R1 真实路线来源、OSM way 版本/时间戳与验证结论；
- 更新 [docs/evidence/shenzhen-route-benchmarks.md](../evidence/shenzhen-route-benchmarks.md)：用真实 `SZ-01` 数据替换“待获取”状态，记录真实距离、估算爬升、主要爬坡与不确定段；
- 更新 [docs/evidence/bsc300-compatibility-log.md](../evidence/bsc300-compatibility-log.md)：填入真实 `M0-T01` GPX 文件指标（公里数、KB、点数、单段状态），实机导入与导航列保持 `待实机测试`；
- 更新 [docs/progress/status.md](../progress/status.md) 与 [docs/progress/handoff-log.md](../progress/handoff-log.md)，附带项目所有者在小米 13 Ultra 上访问局域网下载页及导入 BSC300 的最简操作步骤。
