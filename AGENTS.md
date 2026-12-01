# AGENTS.md

Operating guide for coding agents and contributors working on **Bike-Navigation**.

---

## 1. Project Mission & V1 Target

**Mission**: Build a Shenzhen-first cycling route planning, elevation/slope analysis, and GPX 1.1 delivery system.

**V1 Target Environment**:
- **Region**: Shenzhen (and necessary boundary margins for edge connectivity).
- **Devices**: Xiaomi 13 Ultra (mobile web browser), iGPSPORT Android App, iGPSPORT BSC300 bike computer.
- **Users**: Project owner and a small pilot group of local cyclists.

**V1 Core Workflow**:
1. Enter origin and destination (current location or manual pin; must work even when location permission is denied).
2. Generate at least one bike-legal, connected route with total distance, estimated elevation gain/loss, interactive elevation profile, and major climb segments. Show alternative routes only when genuinely distinct and valid.
3. Sync map selection with elevation profile clicks (local estimated grade, nearby climb, distance from start).
4. Display major climbs (start distance, length, cumulative ascent, average grade, steepest continuous 100 m).
5. Support simple waypoint add/move edits (no arbitrary freehand route dragging).
6. Export a version-consistent GPX 1.1 file with WGS84 coordinates and valid elevation, accompanied by tested iGPSPORT App import instructions.
7. Import via iGPSPORT App, sync to BSC300, and navigate on the bike computer.

**Primary V1 Acceptance Pillars**:
1. Routing quality (bike-legal, connected, no obvious detours/pointless loops, key climbs surfaced).
2. Elevation & slope credibility (traceable, honest about uncertainty/bridges/tunnels).
3. Physical BSC300 GPX file delivery & consistency.

---

## 2. Hard Constraints & Non-Negotiable Rules

### 2.1 Explicit V1 Non-Goals
Do **not** expand V1 critical-path scope to include:
- In-ride phone voice navigation, real-time phone barometer grade, or off-route rerouting.
- Multi-brand bike computer compatibility (focus on BSC300 first; do not extrapolate BSC300T docs to BSC300).
- WeChat in-app browser or universal mobile browser compatibility.
- Freehand drag-to-reroute map interactions.
- Official iGPSPORT OAuth cloud auto-sync as a V1 dependency.
- Paid commercial map/routing subscriptions, cloud server purchases, or new hardware before cost breakdown and budget approval.

### 2.2 Coordinate System (CRS) & Export Integrity
- Canonical internal route geometry MUST use **WGS84 (`EPSG:4326`)**.
- Every internal route object MUST carry explicit metadata: `source`, `direction`, `crs`, `cumulative_distance`, `elevation_validity`, `uncertain_segments` (e.g., bridges/tunnels), `analysis_params_version`, `data_updated_at`, and `export_rights`.
- **NEVER** write GCJ-02 or any offset/vendor coordinate values into WGS84 or GPX lat/lon fields.
- Vendor coordinate transformations are permitted **only** at explicit display or provider adapter boundaries. Never leave coordinate shifts for the bike computer to "fix".

### 2.3 Licensing, Legal, & Data Compliance
- **Commercial routing providers (e.g., Amap/Gaode)**: NEVER connect to exportable GPX user flows unless written/contractual rights explicitly cover elevation processing, caching, and GPX redistribution (note Amap Terms §4.12 restrictions).
- **OSM & Copernicus GLO-30**: Preserve required attributions (OSM ODbL; Copernicus DEM license). Local OSM research does **not** automatically clear mainland China public internet mapping compliance; verify compliance before public/pilot web deployment.
- **No unauthorized data scraping**: NEVER scrape, proxy, or embed Strava heatmaps or violate third-party ToS.
- **No fabricated claims**:
  - Default V1 routing profile is standard bicycle; NEVER label unknown road surfaces as paved or road-bike-safe.
  - NEVER claim "safest", "smoothest", or "least climb in the city".
  - NEVER apply all general non-motorized bans blindly to bicycles, nor assume all greenways are open 24/7 (respect Shenzhen traffic notices and leisure greenway hours).
  - Mark mandatory push/dismount sections explicitly; never disguise them as rideable roads.

### 2.4 Elevation, Slope, & GPX Integrity
- Zero and negative elevations can be valid — NEVER treat `0` or `< 0` as missing data.
- Resampling a ~30 m DEM grid into denser points does not increase true terrain resolution.
- Do not confuse segment cumulative ascent with net endpoint elevation difference when internal descents exist.
- For bridges, tunnels, or missing DEM segments:
  - Break local grade display instead of filling `0%`.
  - Clearly annotate known vs. estimated totals rather than fabricating exact elevation.
  - Keep navigable horizontal geometry intact; omit unknown `<ele>` tags in GPX rather than inventing altitudes or breaking tracks.
- Version all elevation smoothing, hysteresis, and climb-merging parameters. After tuning, re-run the **entire** benchmark sample set (both tuning and holdout sets) to prevent overfitting to a single route.
- Evaluate all candidate routes through the exact same elevation pipeline.

### 2.5 Route Version Consistency & Honest UI State
- Every waypoint edit or route replacement MUST produce a new immutable `route_version_id`.
- The map, summary metrics, elevation chart, climb list, and downloaded GPX MUST all be generated from the exact same `route_version_id`. The download action must NEVER export a stale route.
- Only show "Imported" or "Sent to bike computer" after verified import or explicit user confirmation — NEVER upon merely launching an OS share sheet or Android Intent.

### 2.6 Evidence-First Verification
- For experiments `R1`–`R8`, always record **worst-case samples and failure causes**, never averages alone.
- Device import success and elevation accuracy are independent acceptance criteria — do not let one mask failure in the other.
- Engineering recommendations (e.g., web stack, GraphHopper, independent elevation service, initial error thresholds) are testable proposals, not rigid user mandates. If evidence favors another approach, document the rationale before switching.

---

## 3. Repository Layout & Service Boundaries

Keep routing, elevation analysis, route persistence/versioning, and GPX export cleanly decoupled:

```text
apps/web/             # Mobile-first web planning UI (also desktop-usable)
services/api/         # Orchestration API, route versioning/storage, GPX 1.1 export
services/elevation/   # Independent DEM resampling, smoothing, bridge/tunnel handling, climbs
services/routing/     # Routing adapter & Shenzhen GraphHopper config / custom models
data/raw/             # Gitignored local OSM PBF & Copernicus GLO-30 tiles
data/processed/       # Gitignored local GraphHopper graphs & derived rasters
data/samples/         # ~10 Shenzhen benchmark O/D specs & sanitized test fixtures
scripts/              # Data prep, M0 verification, R1–R8 evaluation scripts
tests/                # Cross-service integration, contract, and GPX XML validation tests
docs/                 # Structured project documentation (see Section 4)
```

---

## 4. Documentation Protocol (`docs/`)

All durable project knowledge lives under `docs/`:

| Directory | Purpose | When to Update |
| --- | --- | --- |
| `docs/intent/` | Problem framing, user context, four-category breakdown, source links | Major scope or context shifts |
| `docs/product/` | V1 user flow, scope boundaries, confirmed decisions & open choices | Any UX flow or product decision change |
| `docs/architecture/` | Service boundaries, route schema, CRS rules, routing/elevation/GPX specs | Before/with any interface, schema, or algorithm change |
| `docs/plans/` | M0–M3 milestones, R1–R8 research agenda, budget & go/no-go gates | Milestone transitions or schedule/threshold revisions |
| `docs/evidence/` | R1–R8 experiment logs, Shenzhen sample benchmarks, BSC300 compatibility tests, cost breakdown | Every time a test, field ride, vendor inquiry, or verification runs |
| `docs/progress/` | Current milestone status (`status.md`) and session handoff log (`handoff-log.md`) | At the end of every meaningful work session or milestone step |

**Rule**: If a code or research change alters behavior, thresholds, compatibility findings, or milestone status, update the corresponding file under `docs/` in the same unit of work.

---

## 5. Milestone Execution Order

Execute strictly in order:
1. **M0 (Minimal Verification)**: One traceable real Shenzhen route -> elevation analysis -> valid GPX 1.1 -> physical BSC300 import test. Do **not** overbuild UI before proving file delivery works.
2. **M1 (Planning Closed Loop)**: O/D input -> automatic routing -> synced map & elevation chart -> climb list -> versioned GPX download -> ~10 Shenzhen sample verification. (Fixed M0 demo routes do NOT satisfy M1.)
3. **M2 (Comparison & Waypoint Editing)**: Meaningful multi-route comparison (distance vs. climb delta) and simple waypoint edits with strict version consistency.
4. **M3 (Shenzhen Field Pilot)**: Full Xiaomi 13 Ultra + BSC300 workflow, repeated field-ride elevation cross-checks, compatibility guide, and actual cost breakdown.

---

## 6. Git Operations & Workflow

### 6.1 Branches
- `main`: Protected integration branch; keep clean and verifiable.
- Working branches:
  - `feat/<short-topic>` — new features or milestone deliverables
  - `fix/<short-topic>` — bug fixes
  - `exp/<r-id-short-topic>` — research & benchmark experiments (e.g., `exp/r3-glo30-smoothing`)
  - `docs/<short-topic>` — documentation-only updates
  - `chore/<short-topic>` — tooling, config, repo maintenance

### 6.2 Commit Conventions
Use **Conventional Commits** with concise, imperative English subjects:
- `feat(elevation): add 100m sliding window grade calculation`
- `fix(gpx): omit ele tag on unknown tunnel segments`
- `exp(r5): record BSC300 50km GPX import test results`
- `docs(progress): update M0 handoff status`
- `test(gpx): validate GPX 1.1 schema and WGS84 bounds`
- `chore(init): scaffold project layout and documentation`

Keep commits small, atomic, and logically grouped.

### 6.3 Safety & Hygiene Rules for Agents
- **Never commit or push** without explicit user request or task instruction.
- **Never** run destructive Git commands (`git push --force`, `git reset --hard`, `git clean -fd`, history rewrites) without explicit user approval.
- **Never commit**:
  - Secrets, credentials, API keys, `.env` files.
  - Large geospatial files (`*.osm.pbf`, `*.tif`, `*.geotiff`, `graph-cache/`, `*-gh/`).
  - Unredacted personal GPS traces (`*.fit`, private `*.gpx` revealing home/work locations).
- **Pre-commit verification**:
  - Run `git status` and review `git diff` to ensure no unintended files or stray artifacts are staged.
  - Run relevant automated tests, linters, and GPX XML schema checks before committing code changes.
  - Update `docs/progress/status.md` or `docs/evidence/` when completing a milestone task or experiment.
