# AGENTS.md

Operating rules for agents and contributors on **Bike-Navigation**.

## 1. Mission & V1 Boundaries
- **Target**: Shenzhen cycling route planner, elevation/slope analyzer, and GPX 1.1 delivery for **Xiaomi 13 Ultra (mobile web) -> iGPSPORT App -> BSC300**.
- **Core pillars**: (1) bike-legal, connected routing with key climbs; (2) credible, honest elevation/slope analysis; (3) physical BSC300 GPX delivery.
- **V1 Non-Goals**: in-ride phone voice nav, live barometer grade, off-route rerouting, multi-brand bike computers, WeChat browser, freehand route dragging, iGPSPORT OAuth cloud sync, paid APIs/cloud/hardware before budget approval.
- **Order of execution**: product-first `Phase 0 (Core Engine, done) -> M1 (Real Route Planning + Elevation/Slope Web App + GPX Exit) -> M2 (Comparison & Waypoints) -> M3 (BSC300 Delivery & Field Pilot)` (see `docs/plans/milestones.md`). GPX export is the **final delivery step** of a usable route-planning experience, not a standalone static file dumper.

## 2. Hard Engineering & Compliance Rules
- **WGS84 Only (`EPSG:4326`)**: Canonical route geometry and GPX lat/lon MUST be WGS84. Never write GCJ-02 or vendor-shifted coords into WGS84/GPX; transform only at explicit display/provider boundaries.
- **Required Route Metadata**: `route_version_id`, `source`, `direction`, `crs`, `cumulative_distance`, `elevation_validity`, `uncertain_segments`, `analysis_params_version`, `data_updated_at`, `export_rights`.
- **Licensing & Honesty**:
  - Never connect commercial routing (e.g., Amap/Gaode, Terms §4.12) to exportable GPX without explicit contract rights. Never scrape/embed Strava heatmaps.
  - Preserve OSM ODbL and Copernicus GLO-30 attributions. Local OSM research does not clear mainland China public mapping compliance.
  - Default profile is standard bicycle. Never claim unknown surfaces are paved/road-bike-safe, never claim "safest" or "least climb in the city", never apply general non-motorized bans blindly to bicycles, and mark push/dismount segments explicitly.
- **Elevation, Bridges/Tunnels & GPX**:
  - `0` and `< 0` elevations are valid — never treat them as missing.
  - Distinguish climb `cumulative_ascent` from `net_elevation_gain`.
  - On bridges/tunnels/missing DEM: break local grade (`null`, never `0%`), annotate known vs. estimated totals, keep horizontal track intact, and omit `<ele>` in GPX instead of inventing altitude.
  - Version all smoothing/climb parameters; evaluate all candidates with the same pipeline; re-run full tuning + holdout benchmarks after tuning.
- **Version Consistency & Honest UI**:
  - Every edit or route switch creates a new immutable `route_version_id`. Map, summary, chart, climb list, and downloaded GPX MUST match the exact same version.
  - Never display "Imported" or "Sent to bike computer" merely because a download or OS share sheet launched.
- **Evidence First**: In R1–R8, always report worst-case samples and failure causes alongside averages. Never extrapolate BSC300T docs to BSC300.

## 3. Repository & Docs Protocol
- `apps/web/` (mobile-first UI), `services/api/` (versioning & GPX 1.1), `services/elevation/` (independent DEM/slope), `services/routing/` (Shenzhen GraphHopper), `data/raw/` & `data/processed/` (gitignored), `data/samples/`, `scripts/`, `tests/`.
- `docs/` holds all durable knowledge: `intent/`, `product/`, `architecture/`, `plans/`, `evidence/`, `progress/`.
- Any change to behavior, schemas, thresholds, experiment findings, or milestone status MUST update the corresponding `docs/` files in the same unit of work.

## 4. Git Workflow & Safety
- **Branches**: `main` stays clean and verified. Use `feat/<topic>`, `fix/<topic>`, `exp/<r-id-topic>`, `docs/<topic>`, `chore/<topic>`.
- **Commits**: Conventional Commits in concise English (e.g., `feat(elevation): add O(n) distance smoothing`). Keep commits small and atomic.
- **Commit & Push Policy**:
  - Run `git status`, `git diff`, and relevant tests/GPX checks before committing.
  - Only commit or push when requested by the user or task prompt. When instructed to push, push only the working branch — never push directly to `main` or run destructive commands (`--force`, `reset --hard`, `clean -fd`) without explicit approval.
  - Never commit secrets (`.env`, keys), large geospatial files (`*.pbf`, `*.tif`, `*-gh/`), or unredacted personal GPS traces (`*.fit`, private home/work tracks).
