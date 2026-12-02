# M1-A 实测交接（2026-12-02）

范围：仅 A1–A4。未开发 `apps/web/`；M1-B 待审阅后继续。以下为本机真实执行结果，手机/BSC300 和实骑海拔精度不在本次通过范围。

## 运行环境、数据与构图

Windows PowerShell；Python 3.13.13 / Java 25.0.4.1；无 Docker。GraphHopper **10.2**，官方 [Maven Central JAR](https://repo.maven.apache.org/maven2/com/graphhopper/graphhopper-web/10.2/graphhopper-web-10.2.jar)；JAR SHA-256 `ead763749c395ea0cc45b3fd10092d6de84d62fb5cbaf7d416ba6cc142c5716c`。

广东源：[Geofabrik latest](https://download.geofabrik.de/asia/china/guangdong-latest.osm.pbf)，本次重定向至 [2026-12-01 日期文件](https://download.geofabrik.de/asia/china/guangdong/guangdong-261201.osm.pbf)。官方 MD5 校验通过；OSM 数据时间 `2026-12-01T20:58:13Z`，SHA-256 `388cf8cb35caf6bc6135dcaafa1d48953b5ef793b7ba16f4b5b3813df4c64956`。

- 广东源：176,504,387 字节；深圳 bbox `[113.70,22.40,114.68,22.90]`，原始裁剪 **33,082,924 字节**（33.08 MB）；3,936,807 节点 / 448,685 ways / 9,165 relations。
- 首轮裁剪和准备 231.885 s；最终保守自行车副本 33,111,640 字节，82,953 ways 标为 bicycle=no；该过滤重建 30.218 s。
- 保留触及 bbox 的完整 ways 及全部引用 nodes；关系保留区内成员，restriction 仅保留完整关系。完整道路可能延伸出 bbox，因此图的整体边界更大；API 仍拒绝范围外输入和输出，不伪造裁剪点或连线。
- 自行车过滤策略 `sz-bike-access-v2`：排除明确禁骑、推行、私人、未核实 conditional/opening_hours、motorway/trunk/steps/ferry；无明确自行车许可的 footway/pedestrian 也排除。单独副本不改动原始提取供 POI 使用。
- 模型启用 bike_access/priority/network、road_environment/class、surface、smoothness、max_speed 等；无 CH，LM 为 6 个子网准备地标，`prepare.lm.min_network_size=200`。最终图 283,016 nodes / 372,355 edges。
- 冷启动（无图，含读取构图、LM 和 HTTP 就绪）**12.268 s**；原生日志 OSM pass1+pass2 约 5 s，LM 约 4 s；就绪 JVM RSS **1,196,814,336 字节**（1.197 GB），采样峰值 1,196,814,336 字节。
- 热启动（已有图）**1.844 s**；就绪/采样峰值 **279,773,184 字节**（279.8 MB）。JVM `-Xms256m -Xmx2g`；RSS 含 JVM/native 开销，不能等同已用 heap。250 ms 轮询为观测峰值而非严格最大值。
- 本地 SQLite **70,523 条**；首建 102.856 s。包含 node/way/relation 的名称和别名，公园、山峰、地铁站、地标、道路、行政地名等，坐标均取真实 OSM 节点/成员代表点。代表点不承诺入口。
- 数据、JAR、图、SQLite、GPX 和 `.venv` 全在 Git 忽略路径；机器可读实测摘要见 [m1a-real-report.json](m1a-real-report.json)。

## A1：SZ-01 同几何、同 DEM 对照

`m1-v0.2` 保留 O(N) 距离平滑曲线；3 m 滞回仅用于累计爬升/下降。严格超过阈值才确认趋势或反转，缺测重置；末端未确认回撤不计。固定几何、五桥段、真实 DEM 与采样参数未更换。

| 指标 | m0-v0.1 | m1-v0.2 |
| --- | ---: | ---: |
| 距离 m | 4367.141209 | 4367.141209 |
| 已知估计爬升 m | 149.999733 | 152.498387 |
| 已知估计下降 m | 12.651708 | 15.245335 |
| 全线最陡连续 100 m % | 10.137196 | 15.571403 |
| 第 1 坡平均坡度 % | 5.925491 | 5.925491 |
| 第 1 坡最陡 100 m % | 5.925491 | 10.325118 |
| 第 1 坡累计爬升 / 净高差 m | 32.645218 / 32.645218 | 32.815580 / 32.645218 |
| 第 2 坡平均坡度 % | 6.107138 | 6.107138 |
| 第 2 坡最陡 100 m % | 6.107138 | 9.922595 |
| 第 2 坡累计爬升 / 净高差 m | 36.642828 / 36.642828 | 36.642828 / 36.642828 |

新 SZ-01 版本 `v1-0f5b8c8216a973b4533f74c8`；379 点、26,650 字节，单 trkseg，5 桥段共 685.390 m 不确定，59 点省略 ele，XSD 与真实 HTTP 自检通过。旧 `m0-*` 快照保持可读。

已重跑当前唯一固定样本 SZ-01 与下列全部三组自动规划候选；原规划 SZ-02–SZ-10 尚无实骑/完整参考数据，未声称完成约十组调参集和独立 Holdout。

## A4：真实 geocode → plan → gpx

固定 O/D 规格：[m1a_cases.json](../../data/samples/m1a_cases.json)。每个端点都经真实本地 HTTP 搜索得到，未硬造坐标、未使用 GCJ-02；Photon 未启用。规划和导出走实际 HTTP，不是 TestClient。全部候选均执行同一版 `m1-v0.2` + 两片真实 GLO-30。

| 组别 | 起终点（搜索选择的 OSM ID） | 起终点 WGS84 lon,lat | 搜索 HTTP ms | 规划 HTTP ms / 引擎 ms |
| --- | --- | --- | --- | --- |
| M1A-01 | 深圳湾公园 `relation/8133384` → 莲花山公园 `way/41281446` | (113.9390097,22.4850546) → (114.0579596,22.5620244) | 32.14 / 32.33 | 1270.00 / 96.43 |
| M1A-02 | 莲花山公园 `way/41281446` → 梧桐山社区 `node/7090396472` | (114.0579596,22.5620244) → (114.1880499,22.5938264) | 34.94 / 30.98 | 1330.62 / 63.14 |
| M1A-03 | 碧三路 `way/1034098626` → 盐三路 `way/1255188632` | (114.275178,22.6624235) → (114.2785927,22.632244) | 31.64 / 30.48 | 306.93 / 20.27 |

M1A-01 为沿海/城区低地对照（含莲花山附近缓坡，并非整条零坡）；M1A-02 含约 1.00–1.23 km 连续爬坡；M1A-03 覆盖碧三路长坡及桥段。

| 组别/候选 | km | 已知爬升 m | 最陡 100 m % | 相对主线 Δm / Δ爬升m | 桥/隧段 | 高程未知 m | 未知路面 | GPX 点/字节 | XSD |
| --- | ---: | ---: | ---: | ---: | --- | ---: | ---: | --- | --- |
| M1A-01/主线 | 23.150 | 229.41 | 19.421 | +0.00 / +0.00 | 5/6 | 823.87 | 47.0% | 1739 / 120903 | PASS |
| M1A-01/备选1 | 20.228 | 160.39 | 12.025 | -2922.25 / -69.02 | 7/0 | 1010.15 | 49.1% | 1436 / 99206 | PASS |
| M1A-01/备选2 | 20.015 | 162.37 | 11.750 | -3135.22 / -67.04 | 6/0 | 882.23 | 48.9% | 1417 / 97978 | PASS |
| M1A-02/主线 | 23.444 | 376.63 | 15.100 | +0.00 / +0.00 | 4/1 | 2370.00 | 86.1% | 1711 / 118015 | PASS |
| M1A-02/备选1 | 22.314 | 374.19 | 17.618 | -1129.65 / -2.44 | 4/8 | 471.14 | 71.8% | 1534 / 108407 | PASS |
| M1A-02/备选2 | 24.659 | 446.05 | 20.013 | +1214.95 / +69.42 | 4/2 | 904.50 | 80.1% | 1815 / 127606 | PASS |
| M1A-03/主线 | 6.339 | 269.49 | 22.938 | +0.00 / +0.00 | 5/0 | 286.43 | 100.0% | 517 / 36917 | PASS |
| M1A-03/备选1 | 5.934 | 234.17 | 14.138 | -405.22 / -35.32 | 7/0 | 750.01 | 100.0% | 499 / 34875 | PASS |

全部 8 个 GPX 验证：官方 XSD、单连续 trkseg、全部坐标与快照逐点一致（序列化误差 < 1e-8°）、ele 与处理曲线一致（0.001 m 输出精度）、未知点无 ele 且 grade=null、响应版本头正确、下载字节等于该快照的导出。404、重规划生成新版本、历史版本不变另由离线测试覆盖。

候选顺序沿用 GraphHopper 自行车综合权重；主线并不承诺距离最短或爬升最少。备选采用共享边长度过滤，不凑足三条。有途经点时用普通 LM 查询经过全部途经点，仅返回一条，响应明确标示备选不支持。

## 最差样本、失败记录与待验证范围

- M1A-03 主线估计最陡 100 m 为 **22.94%**；M1A-01 城区对照达 **19.42%**。DSM 可能混入树冠/建筑物，当前不能把这些数值当作实测道路坡度，也不能据此宣称修复提高了海拔精度。R3/R4 仍需重复实骑与独立高程参考。
- M1A-02 主线未知高程最长 **2,370.00 m**；M1A-03 备选未知占比约 **12.64%**，所有候选状态均为 partial_estimate。候选未知覆盖率不同，“少爬多少”只比较已知区间估计，不能视作准确总爬升差。
- M1A-03 两候选路面 **100% unknown**；API 如实输出，未标为铺装或公路车安全。
- 原 `guangdong-latest.osm.pbf.md5` URL 出现 502/503/超时；改为先跟随 PBF 重定向到日期文件再取同日期 MD5。旧半截文件不可信，实际完整重下 176,504,387 字节并通过官方 MD5；脚本支持摘要失败后重新完整下载。
- 首次 GraphHopper 默认 LM 最小子网阈值未生成地标；已设 200 并重新构图，最终 6 个子网有地标。初次 Windows Oracle javapath 代理仅约 10 MB，其 RSS 不代表 JVM；已改用 java.home 下真实 JVM，初次无效测量未作为上表证据。
- 新增图/PBF 一致性检查时发现 Windows 反斜杠键与规范路径不一致，首次新检查返回 503；已规范化路径键、加入回归并重跑全部三组通过。
- 完整 way 提取让图 bbox 比输入 bbox 大；适配层拒绝范围外候选。裁剪 PBF 没保留复制序列头，GraphHopper `/info.data_date` 显示 1970，**不作为数据日期**；路线 `data_updated_at.osm` 使用可审计的原始 Geofabrik 头 `2026-12-01T20:58:13Z`。
- 引擎日志报告 144 个 junction barrier 被原生解析器忽略；本次未逐一现场核验。模型基于已有 OSM 标签，临时管制、门禁及绿道时段不能据此宣称已逐路实地合法验收。搜索无“梧桐山村/北门”的精确条目时，不造结果；使用索引中真实“梧桐山社区”。
- Java 25 运行存在 protobuf sun.misc.Unsafe 弃用警告，但构图、LM、自动算路实测成功。pytest 存在 Starlette/httpx TestClient 弃用警告，不是测试失败。
- 小米 13 Ultra / iGPSPORT / BSC300 导入、同步和导航：**待实机测试**。M1-B 手机交互页面未开发，按用户拆分在下轮实施。

## 复现命令和真实输出

仓库根目录 PowerShell（Python 3.13；已有 `.venv` 可跳过创建）：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe scripts/setup_shenzhen_routing.py
.\.venv\Scripts\python.exe scripts/build_shenzhen_poi_index.py
.\.venv\Scripts\python.exe scripts/start_routing.py
```

保持算路终端运行，第二个终端：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/run_m0_pipeline.py
.\.venv\Scripts\python.exe scripts/check_m0_http.py
.\.venv\Scripts\python.exe scripts/check_m1a_http.py
.\.venv\Scripts\python.exe -m uvicorn services.api.app:app --host 0.0.0.0 --port 8000
```

首次依赖增量安装 `psutil==7.2.2` 成功；`pip check`: `No broken requirements found.`。初始化与 POI 构建重复执行返回 `cached`。启动脚本 `--measure-only` 就绪后退出；普通启动 Ctrl+C 关闭。更换数据/模型时先停止服务，将旧图移入另一个忽略目录再构图；签名不同禁止复用旧图。

```text
53 passed, 1 warning in 1.03s
check_m0_http: HTTP PASS, 26650 bytes, application/gpx+xml; charset=utf-8
M1A-01: PASS, candidates=3, plan_ms=1270.004
M1A-02: PASS, candidates=3, plan_ms=1330.620
M1A-03: PASS, candidates=2, plan_ms=306.931
check_m1a_http: PASS, cases=3, gpx_files=8
```

本次最终进程清理后不常驻服务；上面两终端命令可重新启动。M1-B 对接字段、错误响应、同源/CORS 和途经点限制见 [系统蓝图](../architecture/system-blueprint.md)。

## Git 交付

按用户授权在 `feat/m1a-routing-and-search` 提交并推送，包含用户本轮已更新的 AGENTS/里程碑/产品/任务书。提交前检查测试和真实链路通过，未跟踪 `.jar` / `.pbf` / `.tif` / `*-gh/` / `.sqlite` / `.venv`；未直接推送 main。最终 commit hash 以交接回复与 `git log -1` 为准。
