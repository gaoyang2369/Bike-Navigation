# M2-B 执行任务书：公路车防土路、搜索重构、旧引擎防串味与合规骑行热力图层

> 创建日期：2026-12-02（2026-12-09 补充四档未知路面分层与结构化本地道路规则底座）

> 前置基线：M2（`feat/m2-multi-strategy-routing` / `363471c`）已完成本地 GLO-30 导图与 3 策略算路框架，但在桌面端结合真实路线（「石井地铁站 → 大梅沙」、「石井地铁站 → 天文台P1停车场」）审阅后，定位出 4 个直接影响实用性的核心问题。

---

## 1. 审阅定位的 4 个核心问题

1. **旧服务串味导致只看到 1 条路线**：用户常用端口 `8000` 仍连接着之前未关闭的 M1-C 单策略 GraphHopper（仅含 `bike`），而 M2 新引擎跑在另一实例（`8002`），`start_app.py` 静默复用了不匹配的旧引擎，导致用户以为多策略没生效。
2. **明确标记 `surface=dirt` 的泥土山路被漏罚，把公路车导进 2.83 km 非铺装野路**：
   - `shenzhen_bike.json` 仅对 `(TRACK || PATH || BRIDLEWAY) && surface == MISSING` 降权 `0.15`，当 `鲲鹏径` / `森林防火巡查道` 明确标为 `surface=dirt` 时反而完全跳过惩罚，权重保持 `1.0`！
   - 此外，需专项核查「石井/坪山 ↔ 葵涌/大鹏」走廊（除法律明确禁骑的无独立非机动车道金龟隧道外，是否存在被 OSM 误标 `motorroad=yes` 的合法老路或连接断点）。
3. **地点搜索严重失真且重复刷屏**：
   - `build_shenzhen_poi_index.py` 把 `highway=bus_stop` 统统归类为 `road`（导致「石井地铁站」「天文台P1停车场」显示为 `道路`，搜「大梅沙」出现 3 条完全一样的 `大梅沙 · Dameisha · 道路`）；
   - 未索引 `amenity=parking`，未按深圳 10 个行政区（盐田区/坪山区/大鹏新区…）生成可读副标题，未对近距离同名公交站/拆分路段做空间去重。
4. **合规热力与骑行走廊可视化需求**：
   - 严守红线**禁止抓取/嵌入 Strava 热力图**；改为落地**完全合规的两层本地能力**：(a) 从本地 `shenzhen.osm.pbf` 直接提取深圳绿道与骑行网络叠加层（零外网依赖）；(b) 支持用户导入自己的 `.gpx` 历史骑行记录（存入 gitignored `data/private/rides/`，可选裁剪起终点 500 m 隐私保护区）生成本地个人/小团队发光热力图层，并为后续热力加权算路预留清晰数据结构。

---

## 2. 本次交付清单（E1–E5）

### E1. 防止静默复用旧版 GraphHopper（`scripts/start_app.py`）
- 检查 `127.0.0.1:8989/info` 时，必须核验已运行实例是否包含当前 `config.yml` 声明的全部 profiles（`bike_balanced`、`bike_less_climb`、`bike_greenway` 等）；
- 若检测到旧版/不匹配引擎，**绝不静默复用**：默认明确报错提示端口 8989 正在运行旧版引擎并给出停止命令，同时提供 `--restart-routing` 参数（仅在用户显式指定时重启由本项目启动的本地 GraphHopper）。

### E2. 修复非铺装土路漏罚 + 公路车严避模式 + 未知路面风险分层 + 坪山↔葵涌走廊深审
1. **修复 `services/routing/custom_models/shenzhen_bike.json` 及策略模型**：
   - 对所有明确非铺装路面（`surface == DIRT || surface == GROUND || surface == GRAVEL || surface == UNPAVED || surface == SAND || surface == MUD || surface == GRASS || surface == COMPACTED || surface == FINE_GRAVEL || surface == PEBBLESTONE || surface == COBBLESTONE`）施加重罚（默认模型 `multiply_by: 0.05`）；
   - 对 `road_class == PATH || road_class == TRACK || road_class == BRIDLEWAY` 若非明确铺装（`!(surface == ASPHALT || surface == CONCRETE || surface == PAVED)`）统一施加重罚（`multiply_by: 0.08`），彻底杜绝把公路车导进 `鲲鹏径`、`森林防火巡查道` 等土路；
   - 区分“自行车友好 ≠ 公路车友好”：对 `paving_stones / sett / cobblestone` 等砖石/石板路面在公路车模式下适度降权，避免把细胎公路车带进颠簸石板/铺砖公园道；
   - 新增或集成 **「铺装优先（公路车）」切换开关**（`avoid_unpaved: true`，默认开启或作为前端顶部/抽屉一键切换，严禁 `surface` 为明确泥土/碎石/草地/沙地等非铺装路段，同时严格遵守红线：**绝不把 `surface == MISSING` 宣称为已铺装**！）。
2. **未知路面按道路等级风险分层（诚实展示，避免“一刀切恐慌”）**：
   - 在 `surface_summary` 中保留原有按 `surface` 聚合与 `unknown_fraction` 兼容字段，同时新增**四档风险分类统计**（基于 `road_class` × `surface`）：
     1. `confirmed_paved`：已明确标记沥青/水泥/铺装（`asphalt / concrete / paved`）；
     2. `unknown_regular_road`：常规城市/公路（`primary / secondary / tertiary / residential / unclassified / service / living_street / cycleway`）但 `surface` 未标（前端诚实提示“常规公路·路面未标”，绝不宣称为已铺装）；
     3. `unknown_high_risk`：山径/林道/小路（`track / path / bridleway`）且 `surface` 未标（前端醒目提示“山路/小径未标·高风险”）；
     4. `confirmed_unpaved_or_rough`：已明确非铺装或颠簸砖石（`dirt / gravel / unpaved / cobblestone` 等）。
3. **结构化本地道路白/黑名单规则底座（`services/routing/road_rules.json`）**：
   - 将现有逐 way 本地审核规则（如 `sz-bike-access-v4` 的深南新洲立交 13 条高架匝道排除、马峦山公园开放时段路段）抽离至可审计的结构化规则文件（含 `way_ids`、`action`、`reason`、`evidence_url`、`updated_at`），为后续低成本积累深圳公路车黑/白名单与骑友纠错闭环奠定数据底座。
4. **专项审计「石井/坪山 ↔ 葵涌/大鹏」合规连通（`docs/evidence/m2b-pingshan-dapeng-audit.md`）**：
   - 核查 `坪山/石井 → 金龟村/老坪葵路/葵坝路/东纵路 → 葵涌` 之间是否存在**非隧道、不违反深圳交警通告**的真实公路却因 OSM 误标 `motorroad=yes` 或局部断开而被阻断；
   - 严格遵守法规红线：**无独立非机动车道的金龟隧道与快速路主道绝不放开**；如核实确无合法铺装近路、客观只能经坪马线或更远合法铺装道路绕行，必须在文档和前端如实呈现原因与可骑铺装方案，**同时验证「石井地铁站 → 天文台P1停车场」在修复土路漏罚后不再走 2.83 km 泥土山路**！

### E3. 深圳地点搜索重构（`scripts/build_shenzhen_poi_index.py` & `services/api/geocode.py`）
升级本地 POI 索引至 `index_version = "4"`：
1. **修正分类体系（`kind`）**：
   - `metro`（`地铁站`：`railway=station/subway_entrance` 且含地铁/station）
   - `park`（`公园/海滩`：`leisure=park/nature_reserve/garden`、`natural=beach`）
   - `peak`（`山峰`：`natural=peak`）
   - `parking`（`停车场`：`amenity=parking`）
   - `landmark`（`地标/景区`：`tourism=*`、`historic=*`、高校/场馆/市政等）
   - `place`（`片区/地名`：`place=*`、`boundary=administrative`）
   - `road`（`道路`：仅真实道路 `highway` in `primary/secondary/tertiary/residential/unclassified/cycleway/living_street/service`，**严禁把 `highway=bus_stop` 或 `public_transport=platform` 归入 `road`！**）
   - `bus_stop`（`公交站`：单独归类且排序优先级放在最后）
2. **深圳 10 区归属副标题**：
   - 利用 `shenzhen.osm.pbf` 内已有的深圳行政区边界（或准确边界多边形/区划中心兜底）为每条 POI 标注所属区（福田区/南山区/罗湖区/盐田区/宝安区/龙岗区/龙华区/坪山区/光明区/大鹏新区），副标题优先显示 **`<行政区> · <街道/英文名>`**（例如 `盐田区 · 公园`、`坪山区 · 地铁站`、`大鹏新区 · 停车场`），告别无意义的纯英文重复项；
3. **同名近邻去重与排序优化**：
   - 在 `geocode.search()`（或建库时）对**同名 + 同类 + 空间距离 < 500 m** 的重复对象合并去重（例如把 3 个相距几十米的 `大梅沙` 公交站台合并为 1 条，并把 `大梅沙海滨公园`、`大梅沙地铁站` 排在公交站前！）；
   - 实测回归查询：`大梅沙`、`石井地铁站`、`天文台P1停车场`、`莲花山`、`深圳湾公园`、`梧桐山`，断言无重复刷屏、分类准确（无公交站冒充道路）。

### E4. 合规本地「深圳骑行走廊 + 个人 GPX 热力图」图层与前端细节修复（`apps/web/` & `services/api/`）
1. **本地零外网骑行走廊叠加层**：
   - 新增 `scripts/build_cycling_overlay.py`：从本地 `data/processed/shenzhen.osm.pbf` 提取深圳 `route=bicycle` 骑行线路与 `highway=cycleway` 绿道，简化输出紧凑 GeoJSON 至 gitignored `data/processed/shenzhen-cycling-overlay.geojson`；
   - 新增 `GET /api/v1/overlays/cycling-network` 与 `GET /api/v1/overlays/personal-heatmap`（若本地存在用户导入的个人热力图则返回，否则返回空 FeatureCollection 与提示）；
2. **100% 合规的个人 GPX 历史轨迹热力聚合工具（`scripts/import_personal_heatmap.py`）**：
   - 读取 gitignored `data/private/rides/*.gpx`（用户自己或骑友授权的 GPX 文件，绝不抓取 Strava）；
   - 默认支持 `--privacy-trim-m 500` 自动裁掉每条轨迹起终点 500 m 保护住址隐私，聚合为按骑行频次分级（`count`）的网格/折线热力 GeoJSON 存入 gitignored `data/processed/personal-heatmap.geojson`；
   - 提供离线合成单测验证隐私裁剪与频次聚合逻辑。
3. **前端界面升级与审阅 UI 瑕疵修复（`apps/web/`）**：
   - 地图右上角增加简洁的 **图层叠加开关**（`深圳绿道/骑行网`、`我的热力图`），叠在底图与规划路线之间，支持骑友像看热力图一样直观参考热门骑行绿道后再点选途经点；
   - 增加 **「公路车（严避土路）」切换开关**（联动 `/api/v1/plan`），让用户自由切换是否严格规避明确非铺装路面，并在路线摘要展示四档路面可信度分层（明确区分常规公路未标 vs 山径未标高风险）；
   - 修复 M2 浏览器审阅发现的 3 处 UI 细节：
     1. 去掉右上角与左侧栏重复出现的路段名胶囊（只保留一处清晰展示）；
     2. 隐藏不可用的 `Carto 简洁（未启用）` 禁用项（未配置 key 时不出现在下拉框中）；
     3. 修复搜索下拉展开时遮挡下方操作按钮的交互与视觉层级问题。

### E5. 验证、文档与 Git 交付
- 必测回归案例：
  1. `石井地铁站 → 大梅沙`（确认 3 策略候选正常返回且不再走未铺装泥土野路）；
  2. `石井地铁站 → 天文台P1停车场`（对比修复前后的距离、爬升与 **明确非铺装泥土里程降为 0**）；
  3. 搜索 `大梅沙`、`石井地铁站`、`天文台P1停车场`、`莲花山` 的精准分类与去重结果；
  4. 其余原 5 组深圳路线回归 + 全部导出 GPX 官方 XSD 通过。
- 全量测试通过：`pytest -q`、`npm run typecheck`、`npm run test`、`npm run build`、`npm run test:browser`、`scripts/check_m2_http.py`；
- 回填 `docs/evidence/m2b-verification.md`、`docs/evidence/m2b-pingshan-dapeng-audit.md`、`docs/progress/status.md`、`docs/progress/handoff-log.md`；
- 基于 `feat/m2-multi-strategy-routing` 新建并切换到 `feat/m2b-road-bike-search-heatmap`，确认无大文件/私有轨迹/缓存/构建产物入库后提交并 `git push -u origin feat/m2b-road-bike-search-heatmap`（不要推 `main`）。
