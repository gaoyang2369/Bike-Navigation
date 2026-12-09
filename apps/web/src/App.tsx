import { useEffect, useReducer, useRef, useState } from "react";
import type { Climb, Place, Strategy, Trip } from "./types";
import { geocode, plan } from "./api";
import {
  canPlan,
  deltaText,
  distanceIndex,
  exportUrl,
  initialState,
  inShenzhen,
  km,
  messages,
  percent,
  planningReducer,
  routePins,
} from "./model";
import SearchBox from "./SearchBox";
import MapView from "./MapView";
import ElevationChart from "./ElevationChart";
import ExportControls from "./ExportControls";

const strategyLabels: Record<Strategy, string> = {
  balanced: "综合推荐",
  less_climb: "少爬坡优先",
  greenway: "绿道休闲",
  alternative: "备选路线",
};

const examples = [
  {
    start: "深圳湾公园",
    end: "莲花山公园",
    title: "从海风，骑向城市",
    tag: "沿海 · 城区",
    number: "01",
  },
  {
    start: "莲花山公园",
    end: "梧桐山社区",
    title: "向东，遇见山野",
    tag: "城市 · 长坡",
    number: "02",
  },
  {
    start: "碧三路",
    end: "盐三路",
    title: "在山路里找点挑战",
    tag: "爬坡 · 桥梁",
    number: "03",
  },
];
export default function App() {
  const [trip, setTrip] = useState<Trip>({
    avoid_unpaved: true,
    origin: null,
    destination: null,
    waypoints: [],
  });
  const [state, dispatch] = useReducer(planningReducer, initialState);
  const [editing, setEditing] = useState(true);
  const [expanded, setExpanded] = useState(true);
  const [point, setPoint] = useState<Place | null>(null);
  const [notice, setNotice] = useState("");
  const [index, setIndex] = useState(0);
  const [climb, setClimb] = useState<Climb | null>(null);
  const [searchReset, setSearchReset] = useState(0);
  const request = useRef(0),
    controller = useRef<AbortController | null>(null);
  const tripRef = useRef(trip);
  tripRef.current = trip;
  const route = state.candidates[state.active];
  const routeKey = route?.route_version_id;
  useEffect(() => {
    setIndex(0);
    setClimb(null);
  }, [routeKey]);
  useEffect(() => () => controller.current?.abort(), []);
  const begin = () => {
    controller.current?.abort();
    controller.current = new AbortController();
    return { id: ++request.current, signal: controller.current.signal };
  };
  const run = async (next: Trip) => {
    if (!canPlan(next)) return;
    const { id, signal } = begin();
    dispatch({ type: "start", request: id });
    setNotice("");
    setPoint(null);
    try {
      const response = await plan(next, signal);
      if (!response.candidates.length)
        throw new Error("未找到可骑路线，请调整地点。");
      dispatch({ type: "success", request: id, routes: response.candidates });
      if (id === request.current) {
        setEditing(false);
        setExpanded(true);
      }
    } catch (error) {
      if (!signal.aborted)
        dispatch({
          type: "failure",
          request: id,
          error:
            error instanceof Error ? error.message : "暂时无法规划，请重试。",
        });
    }
  };
  const change = (next: Trip, recalculate = false) => {
    setTrip(next);
    tripRef.current = next;
    setPoint(null);
    controller.current?.abort();
    dispatch({ type: "edit", request: ++request.current });
    if (recalculate && canPlan(next)) void run(next);
  };
  const pick = (place: Place) => {
    if (!inShenzhen(place.lon, place.lat)) {
      setNotice("请在深圳及周边支持范围内选点。");
      return;
    }
    setPoint(place);
    setNotice("");
  };
  const addVia = (place: Place) => {
    const current = tripRef.current;
    if (current.waypoints.length >= 8) {
      setNotice("最多添加 8 个途经点。");
      return;
    }
    change({ ...current, waypoints: [...current.waypoints, place] }, true);
  };
  const tryExample = async (example: (typeof examples)[number]) => {
    const { id, signal } = begin();
    dispatch({ type: "start", request: id });
    setNotice("");
    try {
      const [starts, ends] = await Promise.all([
        geocode(example.start, signal),
        geocode(example.end, signal),
      ]);
      const origin = starts.find((p) => p.name === example.start),
        destination = ends.find((p) => p.name === example.end);
      if (!origin || !destination)
        throw new Error("暂未找到示例地点，请尝试中文搜索或地图选点。");
      if (request.current !== id) return;
      const next = { ...tripRef.current, origin, destination, waypoints: [] };
      setTrip(next);
      tripRef.current = next;
      const response = await plan(next, signal);
      if (!response.candidates.length) throw new Error("暂未找到示例路线。");
      dispatch({ type: "success", request: id, routes: response.candidates });
      if (request.current === id) {
        setEditing(false);
        setExpanded(true);
      }
    } catch (error) {
      if (!signal.aborted)
        dispatch({
          type: "failure",
          request: id,
          error: error instanceof Error ? error.message : "连接失败，请重试。",
        });
    }
  };
  const locate = () => {
    if (!window.isSecureContext || !navigator.geolocation) {
      setNotice(messages.location);
      return;
    }
    setNotice("正在获取当前位置…");
    const generation = request.current;
    navigator.geolocation.getCurrentPosition(
      (position) => {
        if (generation !== request.current) return;
        const { longitude: lon, latitude: lat } = position.coords;
        if (!inShenzhen(lon, lat)) {
          setNotice("当前位置不在深圳支持范围内，请搜索或地图选点。");
          return;
        }
        change({ ...tripRef.current, origin: { lon, lat, name: "当前位置" } });
        setNotice("已设为起点，可选择目的地。");
      },
      () => setNotice(messages.location),
      { timeout: 8000, maximumAge: 60000 },
    );
  };
  // Clamp immediately when a new candidate has fewer points (before effects run).
  const safeIndex = route
    ? Math.min(index, route.geometry_wgs84.length - 1)
    : 0;
  return (
    <main
      className={`app ${route ? "has-route" : ""} ${editing ? "is-editing" : ""} ${expanded ? "is-expanded" : "is-collapsed"}`}
    >
      <MapView
        routes={state.candidates}
        active={state.active}
        trip={trip}
        index={safeIndex}
        climb={climb}
        onIndex={setIndex}
        onSelect={(i) => {
          dispatch({ type: "select", index: i });
          setClimb(null);
          setIndex(0);
        }}
        onPick={pick}
      />
      <div className="sidebar">
        <header className="planner panel">
          <div className="brand-row">
            <div className="brand">
              <span className="brand-icon" aria-hidden="true">
                ↗
              </span>
              <div>
                <h1>骑向深圳</h1>
                <span>RIDE SHENZHEN</span>
              </div>
            </div>
            <button
              className="icon-button"
              aria-label="使用当前位置"
              title="使用当前位置"
              onClick={locate}
            >
              ⌖
            </button>
            {route && (
              <button
                className="text-button"
                aria-expanded={editing}
                onClick={() => setEditing(!editing)}
              >
                {editing ? "收起" : "改路线"}
              </button>
            )}
          </div>
          <label className="road-bike-option">
            <input type="checkbox" checked={!!trip.avoid_unpaved}
              onChange={(e) => change({ ...trip, avoid_unpaved: e.target.checked }, true)} />
            公路车（严避土路）
          </label>
          {editing ? (
            <>
              <div className="locations">
                <div className="location-fields">
                  <SearchBox
                    key={`origin-${searchReset}`}
                    label="起点"
                    value={trip.origin}
                    onSelect={(p) => change({ ...trip, origin: p })}
                    onEdit={() => change({ ...tripRef.current, origin: null })}
                  />
                  <SearchBox
                    key={`destination-${searchReset}`}
                    label="终点"
                    value={trip.destination}
                    onSelect={(p) => change({ ...trip, destination: p })}
                    onEdit={() =>
                      change({ ...tripRef.current, destination: null })
                    }
                  />
                </div>
                <button
                  className="swap-button"
                  aria-label="互换起终点"
                  disabled={!canPlan(trip)}
                  onClick={() =>
                    change(
                      {
                        ...trip,
                        origin: trip.destination,
                        destination: trip.origin,
                        waypoints: [...trip.waypoints].reverse(),
                      },
                      true,
                    )
                  }
                >
                  ⇅
                </button>
              </div>
              {trip.waypoints.length > 0 && (
                <ol className="waypoints" aria-label="途经点列表">
                  {trip.waypoints.map((p, i) => (
                    <li key={i}>
                      <span>{i + 1}</span>
                      <span>{p.name}</span>
                      <button
                        aria-label={`删除途经点${i + 1}`}
                        onClick={() =>
                          change(
                            {
                              ...trip,
                              waypoints: trip.waypoints.filter(
                                (_, n) => i !== n,
                              ),
                            },
                            true,
                          )
                        }
                      >
                        ×
                      </button>
                    </li>
                  ))}
                </ol>
              )}
              <div className="planner-actions">
                <button
                  className="clear-button"
                  onClick={() => {
                    change({ ...trip, origin: null, destination: null, waypoints: [] });
                    setSearchReset((n) => n + 1);
                    setNotice("");
                    setPoint(null);
                    setIndex(0);
                    setClimb(null);
                    setExpanded(true);
                  }}
                >
                  清空重选
                </button>
                <button
                  className="primary"
                  disabled={!canPlan(trip) || state.busy}
                  onClick={() => void run(trip)}
                >
                  {state.busy ? "正在规划…" : "规划骑行路线 →"}
                </button>
              </div>
              <p className="planner-hint">
                也可直接点地图设起终点或途经点
                {trip.waypoints.length ? " · 含途经点时返回一条路线" : ""}
              </p>
            </>
          ) : (
            <button className="trip-summary" onClick={() => setEditing(true)}>
              <span>
                {trip.origin?.name} <b>→</b> {trip.destination?.name}
              </span>
              {trip.waypoints.length > 0 && (
                <small>途经 {trip.waypoints.length} 处</small>
              )}
            </button>
          )}
        </header>
        {(notice || state.error) && (
          <div className="notice panel" role={state.error ? "alert" : "status"}>
            {state.error || notice}
            {!state.error && (
              <button aria-label="关闭提示" onClick={() => setNotice("")}>
                ×
              </button>
            )}
          </div>
        )}
        {point && (
          <section className="map-pick panel" aria-label="地图选点操作">
            <div>
              <strong>选中地图位置</strong>
              <small>
                {point.lon.toFixed(5)}, {point.lat.toFixed(5)}
              </small>
              <button aria-label="取消选点" onClick={() => setPoint(null)}>
                ×
              </button>
            </div>
            <nav>
              <button
                onClick={() =>
                  change({ ...trip, origin: { ...point, name: "地图起点" } })
                }
              >
                设为起点
              </button>
              <button
                onClick={() =>
                  change({
                    ...trip,
                    destination: { ...point, name: "地图终点" },
                  })
                }
              >
                设为终点
              </button>
              <button
                disabled={trip.waypoints.length >= 8}
                onClick={() =>
                  addVia({
                    ...point,
                    name: `途经点 ${trip.waypoints.length + 1}`,
                  })
                }
              >
                加为途经点
              </button>
            </nav>
          </section>
        )}
        <section
          className={`drawer panel ${expanded ? "" : "collapsed"}`}
          aria-label="路线分析"
          aria-busy={state.busy}
        >
          <button
            className="drawer-handle"
            aria-label={expanded ? "折叠路线面板" : "展开路线面板"}
            aria-expanded={expanded}
            onClick={() => setExpanded(!expanded)}
          >
            <i />
          </button>
          {state.busy ? (
            <div className="loading-state" role="status">
              <span className="spinner" />
              <h2>寻找你的骑行路线</h2>
              <p>正在分析路网、海拔与沿途爬坡…</p>
              <button disabled className="secondary">
                导出 GPX 1.1
              </button>
            </div>
          ) : route ? (
            <>
              <div className="route-heading">
                <div>
                  <p className="eyebrow">YOUR NEXT RIDE</p>
                  <h2>这一路，心里有数</h2>
                </div>
                <span className="route-count">
                  {state.candidates.length > 1
                    ? `${state.candidates.length} 条可选`
                    : "自行车路线"}
                </span>
              </div>
              <div className="collapsed-summary">
                {km(route.summary.distance_m)} km{" "}
                <span>
                  ↗ {route.summary.known_ascent_m.toFixed(0)} m 已知爬升
                </span>
              </div>
              <div className="drawer-body">
                <div className="candidate-tabs" role="tablist" aria-label="候选路线">
                  {state.candidates.map((candidate, i) => (
                    <button
                      key={candidate.route_version_id}
                      role="tab"
                      aria-selected={state.active === i}
                      onClick={() => {
                        dispatch({ type: "select", index: i });
                        setIndex(0);
                        setClimb(null);
                      }}
                    >
                      <span className="strategy-badges">
                        <span className="strategy-badge">
                          {candidate.strategy_label ??
                            (i === 0 ? "综合推荐" : "备选路线")}
                        </span>
                        {candidate.strategy_tags?.slice(1).map((tag) => (
                          <span className="strategy-badge" key={tag}>
                            {strategyLabels[tag]}
                          </span>
                        ))}
                      </span>
                      <b className="metric-unit">
                        {km(candidate.summary.distance_m)} <small>km</small>
                      </b>
                      <small>
                        已知爬升{" "}
                        <span className="metric-unit">
                          {candidate.summary.known_ascent_m.toFixed(0)} m
                        </span>
                      </small>
                      <small>
                        最陡 100 m {percent(candidate.summary.steepest_100m)}
                      </small>
                      {i > 0 && (
                        <small className="candidate-delta">
                          {deltaText(candidate).split(" · ").map((part) => (
                            <span className="metric-unit" key={part}>{part}</span>
                          ))}
                        </small>
                      )}
                    </button>
                  ))}
                </div>
                <p className="fineprint">
                  {state.candidates.length > 1
                    ? "未知区间可能不同，爬升差仅比较已知部分。"
                    : route.strategy_tags?.length === 3
                      ? "三种偏好在这组地点收敛为同一条候选。"
                      : "这组地点暂时只有一条可选路线。"}
                </p>
                <div className="stats">
                  <div>
                    <span>总距离</span>
                    <strong>
                      {km(route.summary.distance_m)}
                      <small> km</small>
                    </strong>
                  </div>
                  <div>
                    <span>已知估计爬升</span>
                    <strong>
                      {route.summary.known_ascent_m.toFixed(0)}
                      <small> m</small>
                    </strong>
                  </div>
                  <div>
                    <span>已知估计下降</span>
                    <strong>
                      {route.summary.known_descent_m.toFixed(0)}
                      <small> m</small>
                    </strong>
                  </div>
                  <div>
                    <span>最陡连续 100 m</span>
                    <strong>{percent(route.summary.steepest_100m)}</strong>
                  </div>
                </div>
                <div className="badges">
                  {route.access_warnings?.map((warning) => (
                    <span className="access-warning" key={warning}>{warning}</span>
                  ))}
                  {routePins(trip, route)
                    .filter((p) => p.distance > 20)
                    .map((p) => (
                      <span key={p.label}>
                        {p.label}点已吸附至可骑道路，约 {Math.round(p.distance)}{" "}
                        m
                      </span>
                    ))}
                  {route.summary.uncertain_distance_m > 0 && (
                    <span>
                      〰 {km(route.summary.uncertain_distance_m)} km
                      桥隧/高程未知
                    </span>
                  )}
                  <span>
                    未知路面{" "}
                    {(route.surface_summary.unknown_fraction * 100).toFixed(0)}%
                    · 不代表铺装
                  </span>
                </div>
                {route.surface_summary.risk_distance_m && (
                  <dl className="surface-risk" aria-label="路面标注">
                    {([
                      ["confirmed_paved", "已标沥青 / 水泥 / 铺装"],
                      ["unknown_regular_road", "常规公路 · 路面未标"],
                      ["unknown_high_risk", "山径等未确认路段 · 高风险"],
                      ["confirmed_unpaved_or_rough", "已标非铺装 / 颠簸路面"],
                    ] as const).map(([tier, label]) => (
                      <div key={tier} className={tier}>
                        <dt>{label}</dt><dd>{km(route.surface_summary.risk_distance_m![tier])} km</dd>
                      </div>
                    ))}
                  </dl>
                )}
                <ElevationChart
                  route={route}
                  index={safeIndex}
                  onIndex={setIndex}
                  climb={climb}
                />
                <section className="climbs">
                  <div className="section-heading">
                    <h3>主要爬坡</h3>
                    <span>{route.climbs.length} 处 · 点击查看</span>
                  </div>
                  {route.climbs.length ? (
                    route.climbs.map((c, i) => (
                      <button
                        key={i}
                        className={`climb-card ${climb === c ? "selected" : ""}`}
                        onClick={() => {
                          setClimb(c);
                          setIndex(
                            distanceIndex(route.cumulative_distance, c.start_m),
                          );
                        }}
                      >
                        <span className="climb-number">
                          {String(i + 1).padStart(2, "0")}
                        </span>
                        <div>
                          <strong>
                            从 {km(c.start_m)} km 开始{" "}
                            <small>· 坡长 {km(c.length_m)} km</small>
                          </strong>
                          <span>
                            累计爬升 {c.cumulative_ascent.toFixed(0)} m
                            {Math.abs(
                              c.cumulative_ascent - c.net_elevation_gain,
                            ) > 0.01
                              ? ` / 净高差 ${c.net_elevation_gain.toFixed(1)} m`
                              : ""}
                          </span>
                          <small>
                            均坡 {percent(c.average_grade)} · 最陡 100m{" "}
                            {percent(c.steepest_100m)}
                          </small>
                        </div>
                        <span className="climb-arrow">↗</span>
                      </button>
                    ))
                  ) : (
                    <p className="fineprint">
                      已知区间未识别到满足当前阈值的主要爬坡，不代表全程无坡。
                    </p>
                  )}
                </section>
                <ExportControls
                  key={route.route_version_id}
                  identity={route.route_version_id}
                  disabled={!exportUrl(route, state.busy, state.dirty)}
                />
                <details
                  className="route-details"
                  onToggle={(e) => {
                    const el = e.currentTarget;
                    if (el.open)
                      requestAnimationFrame(() => {
                        if (el.open)
                          el.querySelector(".audit-intro")?.scrollIntoView({ block: "center" });
                      });
                  }}
                >
                  <summary>数据来源、路线版本与导入说明</summary>
                  <p className="audit-intro">{route.source.attribution}</p>
                  <p>
                    高程为 GLO-30
                    地表模型估计，非实测道路坡度。请留意现场通行标志及开放时间。
                  </p>
                  <dl>
                    <dt>路线版本</dt>
                    <dd data-testid="active-version">
                      {route.route_version_id}
                    </dd>
                    <dt>分析版本</dt>
                    <dd>{route.analysis_params_version}</dd>
                  </dl>
                  <h4>桥隧与高程未知区间</h4>
                  <ul>
                    {route.uncertain_segments.map((s, i) => (
                      <li key={i}>
                        {km(s.start_m)}–{km(s.end_m)} km ·{" "}
                        {s.reason === "bridge"
                          ? "桥梁"
                          : s.reason === "tunnel"
                            ? "隧道"
                            : "高程缺测"}
                      </li>
                    ))}
                  </ul>
                  <p>
                    下载 GPX → 在 iGPSPORT App 手动导入或使用系统“打开方式” →
                    保存路书 → 蓝牙同步 BSC300。App
                    入口以实际版本为准；导入与码表导航待实机验证。
                  </p>
                </details>
              </div>
            </>
          ) : (
            <div className="welcome">
              <p className="eyebrow">A LITTLE FURTHER, BY BIKE</p>
              <h2>下一程，骑向哪里？</h2>
              <p>
                沿海吹风，或上山爬坡。
                <br />
                选一条开始，看看沿途的起伏。
              </p>
              <div className="examples">
                {examples.map((example) => (
                  <button
                    key={example.number}
                    onClick={() => void tryExample(example)}
                  >
                    <span className="example-number">{example.number}</span>
                    <span>
                      <strong>{example.title}</strong>
                      <small>
                        {example.start} → {example.end}
                      </small>
                    </span>
                    <span className="example-arrow">↗</span>
                  </button>
                ))}
              </div>
              <p className="fineprint">真实自动算路 · 海拔分析 · GPX 导出</p>
            </div>
          )}
        </section>
      </div>
    </main>
  );
}
