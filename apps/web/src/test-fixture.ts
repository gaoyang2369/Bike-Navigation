import type { Route } from "./types";

export const fixture = (id = "v1-fixture"): Route => ({
  route_version_id: id,
  analysis_params_version: "test",
  name: "Synthetic test only",
  geometry_wgs84: [
    [114, 22.5],
    [114.001, 22.5],
    [114.002, 22.5],
    [114.003, 22.5],
    [114.004, 22.5],
  ],
  cumulative_distance: [0, 100, 200, 300, 400],
  elevation_processed: [-3, 0, null, 15, 25],
  elevation_validity: ["valid", "valid", "bridge", "valid", "valid"],
  grade_100m: [3, 6, null, 9, 10],
  climbs: [],
  uncertain_segments: [{ start_m: 150, end_m: 250, reason: "bridge" }],
  summary: {
    distance_m: 400,
    known_ascent_m: 13,
    known_descent_m: 0,
    steepest_100m: 10,
    uncertain_distance_m: 100,
    elevation_status: "partial_estimate",
  },
  delta_vs_primary: { distance_delta_m: 1200, ascent_delta_m: -30 },
  surface_summary: { unknown_fraction: 0.47 },
  source: { attribution: "Synthetic test fixture" },
  gpx_url: "/unused-provider-url",
});
