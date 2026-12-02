import { useEffect, useRef, useState } from "react";
import L from "leaflet";
import type { Climb, Place, Route, Trip } from "./types";
import { gradeStyle, readPoint, roadAt, routePins } from "./model";

const credit =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors';
const cartoKey = import.meta.env.VITE_CARTO_BASEMAP_KEY?.trim();
const layers = {
  carto: {
    label: cartoKey ? "Carto 简洁" : "Carto 简洁（未启用）",
    url: `https://{s}.basemaps.cartocdn.com/rastertiles/light_all/{z}/{x}/{y}{r}.png?key=${encodeURIComponent(cartoKey ?? "")}`,
    attribution: `${credit} &copy; <a href="https://carto.com/attributions">CARTO</a>`,
  },
  cycle: {
    label: "CyclOSM 骑行",
    url: "/api/v1/tiles/cycle/{z}/{x}/{y}.png",
    attribution: `${credit} · <a href="https://www.cyclosm.org/">CyclOSM</a> / OSM France`,
  },
  osm: {
    label: "OSM 标准",
    url: "/api/v1/tiles/osm/{z}/{x}/{y}.png",
    attribution: credit,
  },
};
export default function MapView({
  routes,
  active,
  trip,
  index,
  climb,
  onIndex,
  onSelect,
  onPick,
}: {
  routes: Route[];
  active: number;
  trip: Trip;
  index: number;
  climb: Climb | null;
  onIndex: (i: number) => void;
  onSelect: (i: number) => void;
  onPick: (p: Place) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const snapRenderer = useRef<L.SVG | null>(null);
  const highlight = useRef<L.CircleMarker | null>(null);
  const events = useRef({ onIndex, onSelect, onPick });
  events.current = { onIndex, onSelect, onPick };
  const [basemap, setBasemap] = useState<keyof typeof layers>("cycle");
  const [tileError, setTileError] = useState(false);
  const route = routes[active];
  useEffect(() => {
    const m = L.map(container.current!, {
      preferCanvas: true,
      zoomControl: false,
      minZoom: 10,
      maxZoom: 18,
    }).setView([22.5431, 114.0579], 12);
    map.current = m;
    const snapPane = m.createPane("snapPane");
    snapPane.style.zIndex = "610";
    snapPane.style.pointerEvents = "none";
    snapRenderer.current = L.svg({ pane: "snapPane" }).addTo(m);
    L.control.zoom({ position: "topright" }).addTo(m);
    m.on("click", (e) =>
      events.current.onPick({
        lon: e.latlng.lng,
        lat: e.latlng.lat,
        name: "地图选点",
      }),
    );
    const observer = new ResizeObserver(() => m.invalidateSize());
    observer.observe(container.current!);
    return () => {
      observer.disconnect();
      m.remove();
      map.current = null;
      snapRenderer.current = null;
    };
  }, []);
  useEffect(() => {
    const m = map.current!;
    setTileError(false);
    const layer = L.tileLayer(layers[basemap].url, {
      minZoom: 10,
      maxZoom: 18,
      bounds: [
        [22.4, 113.7],
        [22.9, 114.68],
      ],
      updateWhenZooming: false,
      keepBuffer: 4,
      attribution: layers[basemap].attribution,
    }).addTo(m);
    layer.on("tileerror", () => setTileError(true));
    const timer = window.setTimeout(() => {
      if (layer.isLoading()) setTileError(true);
    }, 8000);
    layer.on("load", () => {
      window.clearTimeout(timer);
    });
    return () => {
      window.clearTimeout(timer);
      layer.remove();
    };
  }, [basemap]);
  useEffect(() => {
    const m = map.current!,
      group = L.layerGroup().addTo(m);
    const marker = (p: Place, text: string, kind: string) =>
      L.marker([p.lat, p.lon], {
        icon: L.divIcon({
          html: `<span class="pin ${kind}">${text}</span>`,
          className: "route-pin",
          iconSize: [28, 32],
          iconAnchor: [14, 32],
        }),
        title:
          text === "起" ? "起点" : text === "终" ? "终点" : `途经点${text}`,
      }).addTo(group);
    for (const pin of routePins(trip, route)) {
      const [lon, lat] = pin.coordinate;
      marker({ lon, lat, name: pin.label }, pin.label, pin.kind).bindTooltip(
        `${pin.label}点${pin.distance > 20 ? ` · 已吸附约 ${Math.round(pin.distance)} m` : ""}`,
      );
      if (pin.distance > 20) {
        const original = L.latLng(pin.original[1], pin.original[0]);
        const line = [original, L.latLng(lat, lon)];
        const style = {
          renderer: snapRenderer.current!,
          interactive: false,
        };
        L.polyline(line, { ...style, color: "#fff", weight: 4 }).addTo(group);
        L.polyline(line, {
          ...style,
          className: `snap-connector snap-connector-${pin.kind}`,
          color: "#536174",
          weight: 2,
          dashArray: "2 2",
        }).addTo(group);
        L.circleMarker(original, {
          ...style,
          className: `snap-original snap-original-${pin.kind}`,
          radius: 2.5,
          color: "#fff",
          fillColor: "#536174",
          weight: 1,
          fillOpacity: 1,
        }).addTo(group);
      }
    }
    return () => {
      group.remove();
    };
  }, [trip, route]);
  useEffect(() => {
    const m = map.current!,
      group = L.layerGroup().addTo(m);
    routes.forEach((r, n) => {
      if (n !== active)
        L.polyline(
          r.geometry_wgs84.map(([lon, lat]) => L.latLng(lat, lon)),
          {
            color: "#73909e",
            weight: 6,
            opacity: 0.55,
            bubblingMouseEvents: false,
          },
        )
          .on("click", () => events.current.onSelect(n))
          .addTo(group);
    });
    if (route) {
      const coords = route.geometry_wgs84.map(([lon, lat]) =>
        L.latLng(lat, lon),
      );
      const sync = (event: L.LeafletMouseEvent) => {
        const point = m.latLngToLayerPoint(event.latlng);
        let best = 0,
          distance = Infinity;
        coords.forEach((coordinate, i) => {
          const d = m.latLngToLayerPoint(coordinate).distanceTo(point);
          if (d < distance) {
            distance = d;
            best = i;
          }
        });
        events.current.onIndex(best);
      };
      let section: L.LatLng[] = [],
        previous = "";
      let style = gradeStyle(null, "unknown");
      const draw = () => {
        if (section.length > 1)
          L.polyline(section, {
            color: style.color,
            weight: 5,
            opacity: 1,
            dashArray: style.dashed ? "6 7" : undefined,
            lineCap: "round",
            bubblingMouseEvents: false,
          })
            .on({ mousemove: sync, click: sync })
            .addTo(group);
      };
      for (let i = 1; i < coords.length; i++) {
        const invalid =
          route.elevation_validity[i] !== "valid" ||
          route.elevation_validity[i - 1] !== "valid";
        const next = gradeStyle(
          route.grade_100m[i],
          invalid ? "unknown" : "valid",
        );
        const key = next.color + next.dashed;
        if (key !== previous) {
          draw();
          section = [coords[i - 1], coords[i]];
          style = next;
          previous = key;
        } else section.push(coords[i]);
      }
      draw();
      const desktop = window.innerWidth >= 900;
      const bounds = L.latLngBounds(coords);
      for (const pin of routePins(trip, route)) {
        if (pin.distance > 20) bounds.extend([pin.original[1], pin.original[0]]);
      }
      m.fitBounds(bounds, {
        paddingTopLeft: desktop ? [430, 75] : [35, 165],
        paddingBottomRight: desktop
          ? [65, 65]
          : [35, window.innerHeight * 0.54],
        maxZoom: 16,
        animate: false,
      });
    }
    return () => {
      group.remove();
    };
  }, [routes, active, route, trip]);
  useEffect(() => {
    const m = map.current!;
    if (!route) {
      highlight.current?.remove();
      highlight.current = null;
      return;
    }
    const [lon, lat] = readPoint(route, index).coordinate;
    if (!highlight.current)
      highlight.current = L.circleMarker([lat, lon], {
        radius: 8,
        color: "#153f32",
        weight: 3,
        fillColor: "#fff",
        fillOpacity: 1,
        interactive: false,
      }).addTo(m);
    else highlight.current.setLatLng([lat, lon]);
    highlight.current.bringToFront();
  }, [route, index]);
  useEffect(() => {
    if (!climb || !route) return;
    const m = map.current!;
    const points = route.geometry_wgs84
      .filter(
        (_, i) =>
          route.cumulative_distance[i] >= climb.start_m &&
          route.cumulative_distance[i] <= climb.end_m,
      )
      .map(([lon, lat]) => L.latLng(lat, lon));
    const focus = L.polyline(points, {
      color: "#143d31",
      weight: 11,
      opacity: 0.35,
      interactive: false,
    }).addTo(m);
    if (points.length > 1)
      m.fitBounds(L.latLngBounds(points), {
        paddingTopLeft: window.innerWidth >= 900 ? [430, 80] : [40, 165],
        paddingBottomRight: [
          40,
          window.innerWidth >= 900 ? 65 : window.innerHeight * 0.54,
        ],
        maxZoom: 17,
      });
    return () => {
      focus.remove();
    };
  }, [route, climb]);
  return (
    <>
      {route && (
        <div className="route-hud" data-testid="road-hud">
          {roadAt(route, index)}
          {route.elevation_validity[index] !== "valid" && (
            <small>桥隧/高程未知 · 坡度中断</small>
          )}
        </div>
      )}
      <div ref={container} className="map" aria-label="深圳 WGS84 骑行地图" />
      <div className="map-tools">
        <label>
          底图{" "}
          <select
            aria-label="切换底图"
            value={basemap}
            onChange={(e) => setBasemap(e.target.value as keyof typeof layers)}
          >
            {Object.entries(layers).map(([key, value]) => (
              <option
                key={key}
                value={key}
                disabled={key === "carto" && !cartoKey}
              >
                {value.label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {tileError && (
        <div className="tile-warning" role="status">
          底图加载不完整，可切换底图；搜索与路线规划仍可使用。
        </div>
      )}
      <div className="grade-legend" aria-label="坡度图例">
        <span>
          <i style={{ background: "#16a34a" }} />
          &lt;3%
        </span>
        <span>
          <i style={{ background: "#eab308" }} />
          3–6%
        </span>
        <span>
          <i style={{ background: "#f97316" }} />
          6–9%
        </span>
        <span>
          <i style={{ background: "#dc2626" }} />
          ≥9%
        </span>
        <span>
          <i className="unknown-key" />
          未知
        </span>
      </div>
      {route && (
        <output className="sr-only" data-testid="map-position">
          {readPoint(route, index).coordinate.join(",")}
        </output>
      )}
    </>
  );
}
