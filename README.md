# Bike-Navigation (深圳骑行路线规划与坡度分析)

A Shenzhen-first cycling route planner, elevation/slope analyzer, and GPX 1.1 delivery toolkit targeting mobile web (Xiaomi 13 Ultra) and the iGPSPORT App + BSC300 bike computer.

## V1 Goal

1. Enter origin and destination (GPS or manual pin) to generate a bike-legal, connected route in Shenzhen.
2. Inspect total distance, estimated elevation gain/loss, interactive elevation profile, and major climb segments (100 m average grade & steepest continuous 100 m) before riding.
3. Compare meaningful alternative routes when available and adjust routes via simple waypoints.
4. Export a version-consistent WGS84 GPX 1.1 file with valid elevation, import via iGPSPORT App, and navigate on BSC300.

> **Out of V1 critical path**: in-ride phone voice navigation, real-time barometer grade, off-route rerouting, multi-brand bike computer support, and official cloud OAuth sync.

## Repository Structure

```text
Bike-Navigation/
├── AGENTS.md                  # Agent & contributor operating rules, constraints, and Git workflow
├── README.md                  # Project overview
├── apps/
│   └── web/                   # Mobile-first web planning UI (also desktop-usable)
├── services/
│   ├── api/                   # Application API: route versioning, orchestration, GPX 1.1 export
│   ├── elevation/             # Independent DEM sampling, smoothing, bridge/tunnel handling, climb analysis
│   └── routing/               # Routing adapter & Shenzhen GraphHopper custom models/configs
├── data/
│   ├── raw/                   # Local unversioned OSM PBF & Copernicus GLO-30 tiles (gitignored)
│   ├── processed/             # Generated GraphHopper caches & processed rasters (gitignored)
│   └── samples/               # Shenzhen ~10 benchmark O/D specs & sanitized test fixtures
├── scripts/                   # Local data prep, M0 verification scripts, R1–R8 evaluation tooling
├── tests/                     # Cross-service contract & GPX validation tests
└── docs/
    ├── intent/                # 理解文档 — problem framing, context, four-category breakdown
    ├── product/               # 产品决策 — V1 flow, scope, confirmed vs open choices
    ├── architecture/          # 架构蓝图 — service boundaries, CRS/WGS84, routing/elevation/GPX specs
    ├── plans/                 # 任务计划 — M0–M3 milestones, R1–R8 research agenda, budget gates
    ├── evidence/              # 验证证据 — R1–R8 logs, Shenzhen route benchmarks, BSC300 test matrix
    └── progress/              # 进度与交接 — current status & session handoff log
```

## Getting Started (M2 Web Planner)

1. Read [AGENTS.md](AGENTS.md) for non-negotiable engineering, licensing, CRS, and Git rules.
2. Review the [current status](docs/progress/status.md) and [M2 routing results](docs/evidence/m2-multi-strategy-routing.md). Run the [M1-A data setup](docs/evidence/m1a-verification.md) in order, starting with both verified GLO-30 GeoTIFFs.
3. Once the OSM extract, POI index and DEM are available, prepare the M2 bicycle extract, build the web app and launch from the repository root. The launcher verifies the offline elevation cache and builds the M2 graph on first start.

```powershell
.\.venv\Scripts\python.exe scripts/setup_shenzhen_routing.py
npm.cmd --prefix apps/web ci
npm.cmd --prefix apps/web run build
.\.venv\Scripts\python.exe scripts/start_app.py
```

Open the printed WLAN URL on the same Wi-Fi. Choose locations, compare the available routing strategies and slopes, then export the active candidate's GPX. Device import and field accuracy remain subject to physical testing. See the [Web app instructions](apps/web/README.md) for development, optional Carto configuration and checks.
