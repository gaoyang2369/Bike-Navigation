# 可查证事项与研究实证追踪表（Research Tracker）

> 更新日期：2026-12-02

## 1. 可查证事项核查清单（Verifiable Items）

由实施方查证官方文档、样例与本地数据并留痕，不转交用户做技术选型：

| 事项 | 已有依据与参考链接 | 待核查具体内容 | 状态 | 结论 / 证据链接 |
| --- | --- | --- | :---: | --- |
| 开源算路与坡度偏好 | GraphHopper [10.2 官方配置](https://github.com/graphhopper/graphhopper/blob/10.2/config-example.yml) | 本地高程、LM、多策略与去重 | M2 已实测 | 原生 HGT 使用本地 GLO-30，三种坡度权重，六组深圳锚点共 17 候选。[详细证据](m2-multi-strategy-routing.md) |
| 高程数据 | Copernicus GLO-30 (~30 m DSM) ([COP-DEM](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)) | 深圳切片列表、缺失数据掩码（FDM/WBM）、署名与商用条款确认 | 待查证 | — |
| GPX 结构 | GPX 1.1 规范支持轨迹点与可选高程 ([GPX 1.1](https://www.topografix.com/GPX/1/1/)) | XSD 校验脚本、MIME 类型、下载文件名编码、目标 App 公开限制 | 待查证 | — |
| iGPSPORT 导入依据 | 品牌其他设备手册描述 App 导入 GPX/TCX 发送流程 ([BSC300T 手册 P9–10](https://igp-zh.oss-cn-hangzhou.aliyuncs.com/7dbe2adb-788b-45ab-ad2c-e32101a26331)) | 查核 BSC300 当前版本说明、Android App 实际入口与导航可见字段 | 待查证 | 注意：不得将 BSC300T 直接等同于 BSC300 |
| 深圳通行规则 | [深圳交警非机动车通告](https://szjj.sz.gov.cn/ZWGK/ZCFG/ZCFKS/content/post_12991724.html)（至 2027-09-30）、[深圳休闲骑行道管理规定](https://cgj.sz.gov.cn/ydmh/zcg/content/post_12977503.html) | 规则附件、道路方向、主辅道区分、绿道开放时段及后续修订 | 待查证 | — |
| 应用间传文件 | [W3C Web Share](https://www.w3.org/TR/web-share/)、[Android 文件共享](https://developer.android.com/training/secure-file-sharing/share-file) | 小米系统版本、浏览器、MIME/后缀与 iGPSPORT App 实际接受组合 | 待查证 | — |

## 2. R1–R8 研究议程状态追踪

| 编号 | 研究主题 | 关联里程碑 | 状态 | 最差样本 / 关键发现 | 证据记录 |
| :---: | --- | :---: | :---: | --- | --- |
| R1 | 路线来源、WGS84 坐标链、高程加工与 GPX 导出权限 | M0 | 本地来源链已核验 | 真实碧三路 13 ways + GLO-30 已贯通；5 个桥段保留未知，不宣称高程精度通过 | [M0 实跑证据](m0-runbook.md) |
| R2 | 深圳 ~10 组起终点算路质量与通行规则复核 | M1 / M2 | M2-C 15 组工程回归通过 | 原生 GH 30 条无明确土路，BR 两配置在市民中心样本都命中 275 m 本地排除桥面。路面与现场通行仍待核验 | [M2-C 对照](m2c-brouter-vs-graphhopper.md) |
| R3 | 路线累计爬升与重复实骑参考记录误差对照 | M1 / M3 | 算法回归完成；实骑未开始 | SZ-01 已知估计爬升 152.5 → 128.9 m。七条历史几何与十五组基准均已回放，实测误差待定 | [同几何报告](m2c-elevation-v03-report.md) |
| R4 | 100 m 均坡精度与桥隧穿模处理验证 | M1 / M3 | 桥隧自动处理通过，精度待测 | 坪马线 27.12% → 18.95%，缺测时 GPX 保留水平轨迹并省略 ele。剩余最大估计峰值 20.33%，须同方向实骑对齐验证 | [高程回归](m2c-elevation-v03-report.md) |
| R5 | 10 / 50 / 100 km GPX 在 BSC300 上的导入与导航 | M0 / M3 | 未开始 | — | [bsc300-compatibility-log.md](bsc300-compatibility-log.md) |
| R6 | 原始 GPX vs iGPSPORT App vs BSC300 字段变化比对 | M0 / M3 | 未开始 | — | [bsc300-compatibility-log.md](bsc300-compatibility-log.md) |
| R7 | 小米 13 Ultra 浏览器下载、Web Share 与系统打开测试 | M0 / M1 | 未开始 | — | [bsc300-compatibility-log.md](bsc300-compatibility-log.md) |
| R8 | 本人及少数骑友任务可用性验证 | M3 | 未开始 | — | — |

## 2026-12-01 M0 技术验证补充

官方 GPX 1.1 XSD 已下载并用于离线测试与每次导出校验；实际 HTTP 下载 MIME/ASCII 文件名与快照字节一致性已通过。GLO-30 来源、许可、署名与下载清单见 [运行记录](m0-runbook.md)。R5/R6/R7 仅完成代码侧准备，目标手机及 BSC300 仍待实机测试；高程准确度没有实骑对照，不宣称通过。最差样本 SZ-01 因 OSM 连接失败/406/超时无输出。


## 2026-12-02 M0-B

真实碧三路已获取，32 项测试、真实流水线与 HTTP 自检通过。完整来源、way 版本/时间戳、指标和最差局限见 [M0-B 验证](m0b-verification.md)。实机仍待测。

## 2026-12-02 M1-A

A1–A4 完成工程验证：53 项测试、3 组本地地点搜索 → 自动规划 → 8 个官方 XSD GPX。`m1-v0.2` 重跑唯一已固化 SZ-01 及全部新增 3 组自动规划样本；其余原定样本与 Holdout 没有可运行参考，未宣称全套约 10 组通过。最差未知路面比例为 100%（碧三路走廊两候选），最差未知高程长度为 2.370 km（M1A-02 主路线）。获取失败、LM 默认阈值、Windows Java 代理与路径分隔符修复均记录于 [完整证据](m1a-verification.md)。BSC300 实机和高程精度验证属于后续 M3。

## 2026-12-09 M2-C

R2–R4 已有 7 组调参、8 组保留集与独立 PBF 复核。R5–R8 已准备八条公共起终点、结构检查点和同版 GPX 对照表，实体导入、骑行与可用性观察均待执行。[实骑记录模板](shenzhen-route-benchmarks.md)
