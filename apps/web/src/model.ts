import type { Route, Trip } from "./types";

export const messages = {
  share: "已唤起系统分享，不代表已导入或发送到码表。",
  download: "GPX 文件已准备下载；请在 iGPSPORT App 中手动导入。",
  location: "定位暂不可用，可搜索地点或直接在地图上选点。",
  unknown: "桥隧/高程未知 · 坡度中断",
  surface: "未知路面不代表铺装",
};
export const km = (v: number) => (v / 1000).toFixed(2);
export const percent = (v: number | null) =>
  v === null ? "未知" : `${v.toFixed(1)}%`;
export function gradeStyle(grade: number | null, validity: string) {
  if (validity !== "valid" || grade === null || !Number.isFinite(grade))
    return { color: "#64748b", dashed: true };
  return {
    color:
      grade < 3
        ? "#16a34a"
        : grade < 6
          ? "#eab308"
          : grade < 9
            ? "#f97316"
            : "#dc2626",
    dashed: false,
  };
}
export function validRuns(route: Route): number[][] {
  const runs: number[][] = [];
  let run: number[] = [];
  route.elevation_processed.forEach((z, i) => {
    if (
      z !== null &&
      Number.isFinite(z) &&
      route.elevation_validity[i] === "valid"
    )
      run.push(i);
    else if (run.length) {
      runs.push(run);
      run = [];
    }
  });
  if (run.length) runs.push(run);
  return runs;
}
export function distanceIndex(distances: number[], distance: number): number {
  let lo = 0,
    hi = distances.length - 1;
  while (lo < hi) {
    const mid = (lo + hi) >>> 1;
    if (distances[mid] < distance) lo = mid + 1;
    else hi = mid;
  }
  return lo &&
    Math.abs(distances[lo - 1] - distance) < Math.abs(distances[lo] - distance)
    ? lo - 1
    : lo;
}
export function curveIndex(route: Route, fraction: number): number {
  return distanceIndex(
    route.cumulative_distance,
    Math.max(0, Math.min(1, fraction)) * route.summary.distance_m,
  );
}
export function readPoint(route: Route, index: number) {
  const valid = route.elevation_validity[index] === "valid";
  return {
    coordinate: route.geometry_wgs84[index],
    distance: route.cumulative_distance[index],
    elevation: valid ? route.elevation_processed[index] : null,
    grade: valid ? route.grade_100m[index] : null,
  };
}
export function exportUrl(
  route: Route | undefined,
  busy: boolean,
  dirty: boolean,
): string | null {
  return !route || busy || dirty
    ? null
    : `/api/v1/routes/${route.route_version_id}/gpx`;
}
export function inShenzhen(lon: number, lat: number) {
  return lon >= 113.7 && lon <= 114.68 && lat >= 22.4 && lat <= 22.9;
}
export function deltaText(route: Route) {
  const d = route.delta_vs_primary;
  return `${d.distance_delta_m >= 0 ? "多骑" : "少骑"} ${km(Math.abs(d.distance_delta_m))} km · ${d.ascent_delta_m >= 0 ? "多爬" : "少爬"} ${Math.abs(d.ascent_delta_m).toFixed(0)} m`;
}
export interface PlanningState {
  candidates: Route[];
  active: number;
  busy: boolean;
  dirty: boolean;
  request: number;
  error: string;
}
export const initialState: PlanningState = {
  candidates: [],
  active: 0,
  busy: false,
  dirty: true,
  request: 0,
  error: "",
};
export type PlanningAction =
  | { type: "edit"; request: number }
  | { type: "start"; request: number }
  | { type: "success"; request: number; routes: Route[] }
  | { type: "failure"; request: number; error: string }
  | { type: "select"; index: number };
export function planningReducer(
  state: PlanningState,
  action: PlanningAction,
): PlanningState {
  if (action.type === "edit" || action.type === "start")
    return {
      ...state,
      request: action.request,
      busy: action.type === "start",
      dirty: true,
      candidates: [],
      active: 0,
      error: "",
    };
  if (action.type === "select")
    return state.busy || state.dirty || !state.candidates[action.index]
      ? state
      : { ...state, active: action.index };
  if (action.request !== state.request) return state; // Late network response cannot resurrect a stale route.
  if (action.type === "success")
    return {
      ...state,
      candidates: action.routes,
      active: 0,
      busy: false,
      dirty: false,
    };
  return { ...state, busy: false, dirty: true, error: action.error };
}
export const canPlan = (trip: Trip) => !!trip.origin && !!trip.destination;
