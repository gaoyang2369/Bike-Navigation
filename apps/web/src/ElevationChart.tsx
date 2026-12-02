import { useId } from "react";
import type { Route, Climb } from "./types";
import {
  curveIndex,
  km,
  messages,
  percent,
  readPoint,
  validRuns,
  roadAt,
} from "./model";

export default function ElevationChart({
  route,
  index,
  onIndex,
  climb,
}: {
  route: Route;
  index: number;
  onIndex: (i: number) => void;
  climb: Climb | null;
}) {
  const hatch = useId().replace(/:/g, "");
  const values = route.elevation_processed.filter(
    (z): z is number => z !== null,
  );
  const low = values.length ? Math.floor(Math.min(...values) / 10) * 10 : 0;
  const high = values.length
    ? Math.max(low + 10, Math.ceil(Math.max(...values) / 10) * 10)
    : 10;
  const x = (d: number) => 38 + (542 * d) / route.summary.distance_m;
  const y = (z: number) => 150 - (126 * (z - low)) / (high - low);
  const point = readPoint(route, index);
  const pick = (clientX: number, element: SVGSVGElement) => {
    const box = element.getBoundingClientRect();
    onIndex(
      curveIndex(route, (((clientX - box.left) / box.width) * 600 - 38) / 542),
    );
  };
  return (
    <section className="profile" aria-label="海拔与地图联动">
      <p className="road-readout" data-testid="road-readout">
        {roadAt(route, index)}
      </p>
      <div className="section-heading">
        <h3>沿途海拔</h3>
        <span>滑动曲线 · 查看沿线</span>
      </div>
      <div className="profile-readout" data-testid="profile-readout">
        <strong>
          {km(point.distance)} <small>km</small>
        </strong>
        {point.elevation === null ? (
          <span>{messages.unknown}</span>
        ) : (
          <span>
            海拔 {point.elevation.toFixed(0)} m · 100m 均坡{" "}
            {percent(point.grade)}
          </span>
        )}
      </div>
      <svg
        viewBox="0 0 600 182"
        className="elevation-svg"
        role="slider"
        tabIndex={0}
        aria-label="沿路线查看海拔"
        aria-valuemin={0}
        aria-valuemax={Math.round(route.summary.distance_m)}
        aria-valuenow={Math.round(point.distance)}
        aria-valuetext={`${km(point.distance)}公里，${point.elevation === null ? messages.unknown : `海拔${point.elevation.toFixed(0)}米，坡度${percent(point.grade)}`}`}
        onPointerDown={(e) => {
          e.currentTarget.setPointerCapture(e.pointerId);
          pick(e.clientX, e.currentTarget);
        }}
        onPointerMove={(e) => {
          if (e.pointerType === "mouse" || e.buttons)
            pick(e.clientX, e.currentTarget);
        }}
        onKeyDown={(e) => {
          if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
            e.preventDefault();
            onIndex(
              e.key === "Home"
                ? 0
                : e.key === "End"
                  ? route.cumulative_distance.length - 1
                  : Math.max(
                      0,
                      Math.min(
                        route.cumulative_distance.length - 1,
                        index + (e.key === "ArrowRight" ? 1 : -1),
                      ),
                    ),
            );
          }
        }}
      >
        <defs>
          <pattern
            id={hatch}
            width="6"
            height="6"
            patternUnits="userSpaceOnUse"
          >
            <path
              d="M-1 1L1-1M0 6L6 0M5 7L7 5"
              stroke="#b5bfc3"
              strokeWidth="1"
            />
          </pattern>
        </defs>
        {[low, (high + low) / 2, high].map((z) => (
          <g key={z}>
            <line
              x1="38"
              x2="580"
              y1={y(z)}
              y2={y(z)}
              stroke="#dfe5df"
              strokeDasharray="3 4"
            />
            <text x="30" y={y(z) + 4} textAnchor="end">
              {z.toFixed(0)}
            </text>
          </g>
        ))}
        {route.uncertain_segments.map((s, i) => (
          <rect
            key={i}
            data-testid="unknown-band"
            x={x(s.start_m)}
            width={Math.max(1, x(s.end_m) - x(s.start_m))}
            y="24"
            height="126"
            fill={`url(#${hatch})`}
            opacity=".65"
          />
        ))}
        {climb && (
          <rect
            x={x(climb.start_m)}
            width={x(climb.end_m) - x(climb.start_m)}
            y="20"
            height="134"
            fill="#f3b44b"
            opacity=".2"
          />
        )}
        {validRuns(route).map((run, n) => {
          const line = run
            .map(
              (i) =>
                `${x(route.cumulative_distance[i])},${y(route.elevation_processed[i]!)}`,
            )
            .join(" ");
          return (
            <g key={n} data-testid="elevation-run">
              <polygon
                points={`${x(route.cumulative_distance[run[0]])},150 ${line} ${x(route.cumulative_distance[run.at(-1)!])},150`}
                fill="#d9e9dd"
                opacity=".7"
              />
              <polyline
                points={line}
                stroke="#2c624f"
                strokeWidth="2.2"
                fill="none"
              />
            </g>
          );
        })}
        <line
          x1={x(point.distance)}
          x2={x(point.distance)}
          y1="18"
          y2="155"
          stroke="#163d31"
          strokeDasharray="3 3"
        />
        {point.elevation !== null && (
          <circle
            cx={x(point.distance)}
            cy={y(point.elevation)}
            r="4.5"
            fill="#f9a447"
            stroke="#163d31"
            strokeWidth="2"
          />
        )}
        <text x="38" y="176">
          0 km
        </text>
        <text x="580" y="176" textAnchor="end">
          {km(route.summary.distance_m)} km
        </text>
      </svg>
      <p className="fineprint">
        约 30 m 地表模型估计；斜纹留白为高程未知区间。
      </p>
    </section>
  );
}
