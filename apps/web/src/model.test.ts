import { describe, expect, it } from "vitest";
import {
  curveIndex,
  deltaText,
  exportUrl,
  gradeStyle,
  initialState,
  messages,
  planningReducer,
  readPoint,
  validRuns,
} from "./model";
import { fixture } from "./test-fixture";

describe("honest slope and elevation display", () => {
  it.each([
    [-5, "#16a34a"],
    [0, "#16a34a"],
    [2.99, "#16a34a"],
    [3, "#eab308"],
    [6, "#f97316"],
    [9, "#dc2626"],
  ])("classifies %s", (g, color) => {
    expect(gradeStyle(Number(g), "valid")).toEqual({ color, dashed: false });
  });
  it.each(["bridge", "tunnel", "nodata"])("never paints %s as flat", (flag) => {
    expect(gradeStyle(0, flag)).toEqual({ color: "#64748b", dashed: true });
  });
  it("shows null grade as unknown and retains zero/negative valid elevation", () => {
    expect(gradeStyle(null, "valid").dashed).toBe(true);
    expect(validRuns(fixture())).toEqual([
      [0, 1],
      [3, 4],
    ]);
    expect(readPoint(fixture(), 0).elevation).toBe(-3);
    expect(readPoint(fixture(), 1).elevation).toBe(0);
    expect(readPoint(fixture(), 2)).toMatchObject({
      elevation: null,
      grade: null,
    });
  });
  it("maps chart distance to the exact same WGS84 map point", () => {
    const r = fixture();
    expect(curveIndex(r, 0.49)).toBe(2);
    expect(readPoint(r, curveIndex(r, 0.49)).coordinate).toEqual([
      114.002, 22.5,
    ]);
    expect(curveIndex(r, -1)).toBe(0);
    expect(curveIndex(r, 2)).toBe(4);
  });
  it("keeps uncertainty and handoff claims explicit", () => {
    expect(messages.unknown).toContain("坡度中断");
    expect(messages.surface).toContain("不代表铺装");
    expect(messages.share).toBe("已唤起系统分享，不代表已导入或发送到码表。");
    expect(messages.download).not.toMatch(/已导入|已发送/);
    expect(deltaText(fixture())).toBe("多骑 1.20 km · 少爬 30 m");
  });
});
describe("immutable active route lifecycle", () => {
  it("rejects late results, disables stale export and binds selected version", () => {
    let state = planningReducer(initialState, { type: "start", request: 1 });
    state = planningReducer(state, {
      type: "success",
      request: 1,
      routes: [fixture("v1-a"), fixture("v1-b")],
    });
    expect(
      exportUrl(state.candidates[state.active], state.busy, state.dirty),
    ).toBe("/api/v1/routes/v1-a/gpx");
    state = planningReducer(state, { type: "select", index: 1 });
    expect(
      exportUrl(state.candidates[state.active], state.busy, state.dirty),
    ).toBe("/api/v1/routes/v1-b/gpx");
    state = planningReducer(state, { type: "start", request: 2 });
    expect(exportUrl(fixture("v1-b"), state.busy, state.dirty)).toBeNull();
    expect(
      planningReducer(state, {
        type: "success",
        request: 1,
        routes: [fixture("v1-old")],
      }),
    ).toBe(state);
    state = planningReducer(state, { type: "edit", request: 3 });
    expect(
      planningReducer(state, {
        type: "success",
        request: 2,
        routes: [fixture("v1-old")],
      }),
    ).toBe(state);
    expect(exportUrl(fixture(), state.busy, state.dirty)).toBeNull();
  });
});
