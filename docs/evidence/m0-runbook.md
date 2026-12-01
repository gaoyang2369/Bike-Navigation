# M0 运行与阻塞记录（2026-12-01）

历史结论（已由 2026-12-02 [M0-B 验证](m0b-verification.md) 更新）：D2/D3/D4 的离线技术验证通过；D1 的真实 DEM 已下载，真实深圳路线受 OSM 网络访问阻塞；D5 已回填。M0 未验收，不进入 M1。

## Windows / PowerShell 复现

在仓库根目录执行。此机 `python` 是 Python 3.13.13；`py -3.13` 未登记运行时，不适用。

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe scripts/fetch_m0_data.py
.\.venv\Scripts\python.exe scripts/run_m0_pipeline.py
.\.venv\Scripts\python.exe -m uvicorn services.api.app:app --host 0.0.0.0 --port 8000
```

无需激活虚拟环境。获取脚本依赖 Windows 自带 curl.exe；下载具有超时、失败非零退出、临时文件与完整下载后替换。`--refresh` 明确重新获取。DEM 的 URL、HTTP Last-Modified、下载 UTC 时间、字节数、SHA256、许可证、EGM2008 均写入忽略目录 `data/raw/m0-manifest.json`。流水线重新验证 DEM SHA256。

`requirements.txt` 固定直接依赖版本；`requirements-lock.txt` 记录本次完整环境。如需完全匹配本次依赖，安装时使用 `-r requirements-lock.txt`。

同一 Wi-Fi 下小米浏览器访问 `http://电脑局域网IPv4:8000/`（用 `ipconfig` 查看）。若 Windows 防火墙提示，只为可信私人网络放行该服务；勿暴露到公网。没有真实快照时页面显示尚无真实路线，不会替换为测试数据。

网络不可用时的独立离线验证：

```powershell
.\.venv\Scripts\python.exe scripts/run_m0_pipeline.py --synthetic-test
.\.venv\Scripts\python.exe scripts/check_m0_http.py
```

第二条命令临时启动真实 Uvicorn HTTP 服务，核验首页、健康检查、GPX 下载内容与磁盘文件完全一致及 MIME/文件名，然后停止服务。它使用独立合成数据目录，不是手机或 BSC300 实测。

## 实跑结果

- Python 3.13.13；pip 安装成功；`pip check`：`No broken requirements found.`
- `pytest`：18 passed（0.72 s）；1 条 Starlette 对 httpx 测试客户端的弃用提示，不影响通过。覆盖 XSD 正反例、零负海拔、桥隧缺测、狭窄不确定区间、连续轨迹、100 m 窗口、爬升与净高差、版本校验和、404、DEM mask/NaN/越界、弯点保留以及 OSM 单向/禁行/推行标签排除。
- 初次失败已修复：numpy 插值不能消费包含 None 的全数组，改为仅插值已确认有效子区间；Windows 默认 TEMP 权限错误，pytest 临时目录固定到 gitignored `.tmp/pytest`。
- `run_m0_pipeline.py` 默认真实模式：退出码 1，`BLOCKED: real Shenzhen sample missing`。没有生成 `sz_01_m0.json` 或真实 M0 GPX，避免填入伪造数据。
- `--synthetic-test`：XSD PASS、单 trkseg、45 点、3660 字节、1.028592 km、已知区间估计上升 45.893205 m、下降 0 m；401–409 m 为人工桥梁缺测区间。版本 `m0-450a8129f3e24b4fc600d0a2`。这些指标全部属于合成测试，不是深圳基准或实机证据。
- `check_m0_http.py`：HTTP PASS、3660 bytes、`application/gpx+xml; charset=utf-8`、ASCII attachment 文件名，字节一致。手机局域网访问仍待测。

## 外部源与失败原因

真实 DEM：

- [N22E113 GeoTIFF](https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N22_00_E113_00_DEM/Copernicus_DSM_COG_10_N22_00_E113_00_DEM.tif)：36,641,041 字节。
- [N22E114 GeoTIFF](https://copernicus-dem-30m.s3.amazonaws.com/Copernicus_DSM_COG_10_N22_00_E114_00_DEM/Copernicus_DSM_COG_10_N22_00_E114_00_DEM.tif)：25,030,462 字节。
- 两块 rasterio 实读均为 3600×3600、EPSG:4326。两个独立读取探针 `(113.95,22.55)` / `(114.1,22.6)` 分别返回 21.094769 / 82.037277 m；仅证明数据可读，不是路线样本或道路高程真值。下载清单已另存 [可审阅证据](m0-data-manifest.json)。
- 官方 XSD SHA256：`9e4d1988b862edbe556305b130f8f6f1b29864fefd0dc02d5dab04ccdd1f34d6`。
- [AWS 数据说明](https://registry.opendata.aws/copernicus-dem/)：2021 release，免费许可，DSM；[许可证](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/DEM/resources/license/License-COPDEM-30.pdf) 第 4/6 条允许分发、加工并要求署名/免责说明。代码在 GPX、页面和来源清单保留相关通知。OSM 另遵循 [ODbL/署名义务](https://www.openstreetmap.org/copyright)。这些数据许可不代表中国大陆公网地图合规已完成。

路线获取受阻 URL：

- `https://overpass-api.de/api/interpreter`：首次连接超时，重试 HTTP 406。
- `https://overpass.kumi.systems/api/interpreter`：连接后无响应，超时。
- `https://overpass.private.coffee/api/interpreter`：GET 备用尝试 60 秒无响应，超时。

请求内容在 `scripts/fetch_m0_data.py` 的 QUERY 常量中完整保留。恢复网络后运行上面 fetch 命令即可重试；如果公开 cycleway 图不存在 10–30 km 连通路径，脚本也会明确失败，届时须增加经审查的真实来源，不能拼凑连接。最差失败是 SZ-01 路线整体不可得，不以成功 DEM 下载或离线测试掩盖。

## 人工实机核验

1. 获取真实路线后复核方向、路段通行、开放时间、桥隧、现场告示；不把未知路面称为公路车适用。
2. 运行真实流水线，登记 route_version_id、文件 hash、公里数、点数、字节数、高程缺失位置与剖面。
3. 记录小米 HyperOS/浏览器、iGPSPORT App 版本及账号地区、BSC300 固件。
4. 手机局域网下载，与网页版本核对；经 App 文件入口或系统打开导入，记录实际菜单路径与失败现象。
5. 保存路书、蓝牙同步 BSC300、启动导航；逐项确认后才登记成功。
6. 对照原始 GPX/App/BSC300 的距离、爬升、缺失高程处理和关键转弯；检查是否重算或覆盖海拔。重复实骑的高程准确性独立验收。
