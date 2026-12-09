export type Coordinate = [number, number]; // WGS84 longitude, latitude
export type Strategy = "balanced" | "less_climb" | "greenway" | "alternative";
export interface Place {
  lon: number;
  lat: number;
  name: string;
  id?: string;
  kind?: string;
  subtitle?: string;
}
export interface Trip {
  avoid_unpaved?: boolean;
  origin: Place | null;
  destination: Place | null;
  waypoints: Place[];
}
export interface Climb {
  start_m: number;
  end_m: number;
  length_m: number;
  cumulative_ascent: number;
  net_elevation_gain: number;
  average_grade: number;
  steepest_100m: number | null;
}
export interface Route {
  route_version_id: string;
  analysis_params_version: string;
  name: string;
  strategy?: Strategy;
  strategy_label?: string;
  strategy_tags?: Strategy[];
  access_warnings?: string[];
  geometry_wgs84: Coordinate[];
  requested_points?: Place[];
  snapped_waypoints?: Coordinate[];
  snap_distances_m?: number[];
  road_segments?: {
    start_m: number;
    end_m: number;
    street_name: string | null;
    road_class: string | null;
    surface: string | null;
  }[];
  cumulative_distance: number[];
  elevation_processed: (number | null)[];
  elevation_validity: string[];
  grade_100m: (number | null)[];
  climbs: Climb[];
  uncertain_segments: { start_m: number; end_m: number; reason: string }[];
  summary: {
    distance_m: number;
    known_ascent_m: number;
    known_descent_m: number;
    steepest_100m: number | null;
    uncertain_distance_m: number;
    elevation_status: string;
  };
  delta_vs_primary: { distance_delta_m: number; ascent_delta_m: number };
  surface_summary: { unknown_fraction: number; risk_distance_m?: Record<"confirmed_paved" | "unknown_regular_road" | "unknown_high_risk" | "confirmed_unpaved_or_rough", number> };
  source: { attribution: string };
  gpx_url: string;
}
export interface Plan {
  candidates: Route[];
  attribution: string;
}
