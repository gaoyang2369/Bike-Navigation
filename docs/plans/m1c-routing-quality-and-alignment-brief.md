# M1-C 执行任务书：路线贴合度、算路质量与桌面体验优化

> 创建日期：2026-12-02\
> 背景：M1-B（`feat/m1b-web-planner-ui`）工程测试与真机/桌面渲染已通过审阅；但实测桌面端浏览与缩放后，定位出 4 处导致“路线看起来偏离真实道路/不合理绕行”的根因。本阶段优先在**电脑端把导航路线质量与贴合度打磨扎实**，再转入手机与 BSC300 实机测试。

---

## 1. 审阅定位的 4 项根因

1. **起终点图钉与真实上路点脱节**：`MapView.tsx` 将 `起`/`终`/`途经` 图钉画在未吸附的 POI 中心点，而路线从 GraphHopper `snapped_waypoints` 起止，产生 100–450 m 悬空间隙。
2. **算路模型切入陡峭无名小径 + 过度封路绕大弯**：
   - `shenzhen_bike.json` 对未知路面 `track`/`path` 仅乘 `0.6`，导致碧三路等路线离开铺装主路抄近道钻进 22.9% 狭窄山间土径；
   - `setup_shenzhen_routing.py` 的 `sz-bike-access-v2` 封禁了 82,953 条 way（含 `bicycle=use_sidepath` 等中国 OSM 常见缺失辅道的标签），导致 `深圳湾公园 → 莲花山公园` 绕行至 23.15 km；
   - 深圳湾公园等大型 `relation/way` 在 POI 索引中取了边缘节点，导致起点落到蛇口西端。
3. **高缩放层级外网瓦片卡顿造成视觉模糊错位**：z16–17 时 `CyclOSM` / `OSM` 瓦片频繁超时，Leaflet 拉伸低层级瓦片垫在清晰 Canvas 轨迹下，视觉上看似偏离道路。
4. **桌面端缺少逐段核查信息**：搜索结果缺少消歧副标题，悬停路线/海拔曲线看不到当前路段名与道路类型（难以快速判断算路是否合理）。

---

## 2. 本次交付清单（C1–C4）

### C1. 地图吸附点对齐与视觉引导（`apps/web/src/MapView.tsx`）
- 当路线规划成功后，`起`、`1..N`、`终` 主图钉渲染在 `route.snapped_waypoints`（路线真实起止点），确保图钉与彩色轨迹首尾严丝合缝；
- 若用户原始选点（`trip.origin` / `waypoints` / `destination`）与对应 `snapped_waypoints` 距离 `> 20 m`，用细灰虚线连接“原始选点小圆点”与“真实上路图钉”，并在摘要/提示中简洁标注（例如 `起点已吸附至最近可骑道路，约 120 m`）；
- 确保地图点击/缩放体验流畅，配置 Leaflet `updateWhenZooming: false`、`keepBuffer: 4`。

### C2. 深圳算路质量升级（`sz-bike-access-v3`）与路段明细透出
1. **优化 `services/routing/custom_models/shenzhen_bike.json`**：
   - 严惩未确认铺装的野路/小径：将 `(road_class == TRACK || road_class == PATH || road_class == BRIDLEWAY) && surface == MISSING` 权重降至 `0.15`（明确铺装 `asphalt/concrete/paved` 的绿道/小路不受此重罚）；
   - 适度提升城市常规铺装可骑道路与明确 `cycleway` 的连续性优先级，减少无意义的锯齿切小巷或钻山径行为；
   - 严守红线：继续彻底禁止 `motorway`、`trunk`、`steps`、`ferry` 及明确 `bicycle=no/private/dismount`、逆行单行道；严禁宣称未知路面为铺装。
2. **精细化 `scripts/setup_shenzhen_routing.py` 过滤策略（`sz-bike-access-v3`）**：
   - 排查 `sz-bike-access-v2` 中导致主城区不合理绕行的阻断原因（重点核查 `bicycle=use_sidepath` 在周边无独立 `cycleway` 时是否被误断路、`access=destination` 对公园入口连接的影响），在严格遵守自行车禁行红线的前提下修正误断路并重建 `shenzhen-bike.osm.pbf` 与图缓存（更新 `POLICY_VERSION = 'sz-bike-access-v3'`）；
   - 保留前后对比证据：不得为了缩短里程而放行禁行快速路、台阶或逆行。
3. **透出路段名与道路等级（`services/routing/client.py` & `services/routing/config.yml`）**：
   - 在 GraphHopper `/route` 请求增加 `details=street_name`（同时保留 `road_environment`、`road_class`、`surface`、`smoothness`）；
   - 在 `POST /api/v1/plan` 返回体中将每采样点对应的简明路段属性（`street_name`、`road_class`、`surface`）或紧凑分段表提供给前端，不破坏已有 GPX 导出与版本哈希校验。

### C3. 按需本地瓦片缓存代理 + 深圳 POI 质量与桌面交互升级
1. **按需单张瓦片本地缓存代理（`services/api/tiles.py` & `services/api/app.py`）**：
   - 新增 `GET /api/v1/tiles/{style}/{z}/{x}/{y}.png`（仅支持 `cycle` / `osm`，校验 `z` ∈ `[10, 18]` 与深圳合理瓦片范围，严禁开放任意 URL 代理 SSRF，**严禁任何批量预下载/预抓取**）；
   - 按需首次请求上游瓦片时带明确 `User-Agent: Bike-Navigation/0.1 (local Shenzhen research)` 与合理超时，命中后缓存至 gitignored `data/processed/tile-cache/{style}/{z}/{x}/{y}.png` 并返回 `Cache-Control: public, max-age=604800`，二次访问毫秒级返回；
   - 前端 `MapView.tsx` 默认通过同源 `/api/v1/tiles/{style}/{z}/{x}/{y}.png` 加载瓦片，大幅改善电脑与手机端放大到 z16–17 的清晰度与响应速度。
2. **深圳 POI 代表点与消歧优化（`scripts/build_shenzhen_poi_index.py` & `services/api/geocode.py`）**：
   - 对多节点 `way` / `relation`（如 `深圳湾公园`、`莲花山公园`），优先采用几何边界盒中心附近的真实节点（或成员中位数坐标），而非随缘取第一条边的边缘点；
   - 索引记录简短消歧信息（如 `addr:district` / `addr:street` / 近似片区或英文/中文别名），供前端下拉框展示副标题。
3. **桌面端路线审阅体验打磨（`apps/web/`）**：
   - 悬停/点击海拔曲线或地图轨迹时，HUD 实时显示当前路段名与道路类型（如 `莲花路 · 自行车道`、`碧三路 · 二级道路`、`未知道路 · 桥段高程未知`）；
   - 底部折叠面板 `<details>` 展开时自动平滑滚入视野；编辑态提供“清空重选”按钮方便连续测试多组路线。

### C4. 前后对比验证与 Git 交付
- 选取 **5 组真实深圳起终点**（原 3 组：`深圳湾公园 → 莲花山公园`、`莲花山公园 → 梧桐山社区`、`碧三路 → 盐三路`，外加 2 组城区/河滨常用骑行：`市民中心 → 深圳湾公园`、`大沙河生态长廊 → 莲花山公园`），实测对比 `sz-bike-access-v2` vs `sz-bike-access-v3` 的：
  - 总距离、已知爬升、最陡 100 m、`track/path` 占比、吸附距离、桥隧段数及 GPX XSD 校验；
  - 诚实列出最差样本与仍需实地核验的路段，写入 `docs/evidence/m1c-routing-quality.md`；
- 全部测试通过：`pytest -q`、`npm run typecheck`、`npm run test`、`npm run build`、`npm run test:browser`、`scripts/check_m1b_http.py`；
- 更新 `docs/progress/status.md` 与 `docs/progress/handoff-log.md`；
- 基于 `feat/m1b-web-planner-ui` 新建并切换到 `feat/m1c-routing-quality-and-alignment`，按 Conventional Commits 提交并推送至 `origin`（严禁推送 `main`，严禁跟踪 `data/processed/tile-cache/`、`node_modules/`、`dist/` 或任何大文件）。
