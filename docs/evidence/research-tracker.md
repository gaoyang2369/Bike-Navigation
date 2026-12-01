# 可查证事项与研究实证追踪表（Research Tracker）

> 更新日期：2026-12-01

## 1. 可查证事项核查清单（Verifiable Items）

由实施方查证官方文档、样例与本地数据并留痕，不转交用户做技术选型：

| 事项 | 已有依据与参考链接 | 待核查具体内容 | 状态 | 结论 / 证据链接 |
| --- | --- | --- | :---: | --- |
| 开源算路与坡度偏好 | GraphHopper 支持路由、高程与自定义坡度代价 ([Elevation](https://github.com/graphhopper/graphhopper/blob/master/docs/core/elevation.md), [Custom Models](https://github.com/graphhopper/graphhopper/blob/master/docs/core/custom-models.md)) | 锁定版本号、深圳路网裁剪范围、备选路线能力、本地内存/耗时 | 待查证 | — |
| 高程数据 | Copernicus GLO-30 (~30 m DSM) ([COP-DEM](https://dataspace.copernicus.eu/explore-data/data-collections/copernicus-contributing-missions/collections-description/COP-DEM)) | 深圳切片列表、缺失数据掩码（FDM/WBM）、署名与商用条款确认 | 待查证 | — |
| GPX 结构 | GPX 1.1 规范支持轨迹点与可选高程 ([GPX 1.1](https://www.topografix.com/GPX/1/1/)) | XSD 校验脚本、MIME 类型、下载文件名编码、目标 App 公开限制 | 待查证 | — |
| iGPSPORT 导入依据 | 品牌其他设备手册描述 App 导入 GPX/TCX 发送流程 ([BSC300T 手册 P9–10](https://igp-zh.oss-cn-hangzhou.aliyuncs.com/7dbe2adb-788b-45ab-ad2c-e32101a26331)) | 查核 BSC300 当前版本说明、Android App 实际入口与导航可见字段 | 待查证 | 注意：不得将 BSC300T 直接等同于 BSC300 |
| 深圳通行规则 | [深圳交警非机动车通告](https://szjj.sz.gov.cn/ZWGK/ZCFG/ZCFKS/content/post_12991724.html)（至 2027-09-30）、[深圳休闲骑行道管理规定](https://cgj.sz.gov.cn/ydmh/zcg/content/post_12977503.html) | 规则附件、道路方向、主辅道区分、绿道开放时段及后续修订 | 待查证 | — |
| 应用间传文件 | [W3C Web Share](https://www.w3.org/TR/web-share/)、[Android 文件共享](https://developer.android.com/training/secure-file-sharing/share-file) | 小米系统版本、浏览器、MIME/后缀与 iGPSPORT App 实际接受组合 | 待查证 | — |

## 2. R1–R8 研究议程状态追踪

| 编号 | 研究主题 | 关联里程碑 | 状态 | 最差样本 / 关键发现 | 证据记录 |
| :---: | --- | :---: | :---: | --- | --- |
| R1 | 路线来源、WGS84 坐标链、高程加工与 GPX 导出权限 | M0 | 本地来源链已核验 | 真实碧三路 13 ways + GLO-30 已贯通；5 个桥段保留未知，不宣称高程精度通过 | [M0 实跑证据](m0-runbook.md) |
| R2 | 深圳 ~10 组起终点算路质量与通行规则复核 | M1 | 未开始 | — | — |
| R3 | 路线累计爬升与重复实骑参考记录误差对照 | M1 / M3 | 未开始 | — | — |
| R4 | 100 m 均坡精度与桥隧穿模处理验证 | M1 / M3 | 未开始 | — | — |
| R5 | 10 / 50 / 100 km GPX 在 BSC300 上的导入与导航 | M0 / M3 | 未开始 | — | [bsc300-compatibility-log.md](bsc300-compatibility-log.md) |
| R6 | 原始 GPX vs iGPSPORT App vs BSC300 字段变化比对 | M0 / M3 | 未开始 | — | [bsc300-compatibility-log.md](bsc300-compatibility-log.md) |
| R7 | 小米 13 Ultra 浏览器下载、Web Share 与系统打开测试 | M0 / M1 | 未开始 | — | [bsc300-compatibility-log.md](bsc300-compatibility-log.md) |
| R8 | 本人及少数骑友任务可用性验证 | M3 | 未开始 | — | — |

## 2026-12-01 M0 技术验证补充

官方 GPX 1.1 XSD 已下载并用于离线测试与每次导出校验；实际 HTTP 下载 MIME/ASCII 文件名与快照字节一致性已通过。GLO-30 来源、许可、署名与下载清单见 [运行记录](m0-runbook.md)。R5/R6/R7 仅完成代码侧准备，目标手机及 BSC300 仍待实机测试；高程准确度没有实骑对照，不宣称通过。最差样本 SZ-01 因 OSM 连接失败/406/超时无输出。


## 2026-12-02 M0-B

真实碧三路已获取，32 项测试、真实流水线与 HTTP 自检通过。完整来源、way 版本/时间戳、指标和最差局限见 [M0-B 验证](m0b-verification.md)。实机仍待测。
