import { useEffect, useId, useState } from "react";
import type { Place } from "./types";
import { geocode } from "./api";

const categories: Record<string, string> = {
  park: "公园 / 海滩",
  peak: "山峰",
  metro: "地铁站",
  parking: "停车场",
  bus_stop: "公交站",
  road: "道路",
  place: "地名",
  landmark: "地标",
};
export default function SearchBox({
  label,
  value,
  onSelect,
  onEdit,
}: {
  label: string;
  value: Place | null;
  onSelect: (p: Place) => void;
  onEdit: () => void;
}) {
  const [query, setQuery] = useState(value?.name ?? "");
  const [results, setResults] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [status, setStatus] = useState("");
  const [highlight, setHighlight] = useState(0);
  const listId = useId();
  useEffect(() => {
    if (value) setQuery(value.name);
  }, [value]);
  useEffect(() => {
    if (!open || !query.trim()) {
      setResults([]);
      setStatus("");
      return;
    }
    const controller = new AbortController();
    setResults([]);
    setStatus("搜索中…");
    const timer = window.setTimeout(async () => {
      try {
        const found = await geocode(query, controller.signal);
        if (!controller.signal.aborted) {
          setResults(found);
          setHighlight(0);
          setStatus(found.length ? "" : "没有找到，可在地图上选点");
        }
      } catch {
        if (!controller.signal.aborted)
          setStatus("搜索暂不可用，请在地图上选点");
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, open]);
  const select = (p: Place) => {
    setQuery(p.name);
    setOpen(false);
    onSelect(p);
  };
  return (
    <div
      className="search-box"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
    >
      <label className="search-label" htmlFor={listId + "-input"}>
        {label}
      </label>
      <input
        id={listId + "-input"}
        aria-label={label}
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={
          open && results[highlight] ? `${listId}-${highlight}` : undefined
        }
        autoComplete="off"
        placeholder={label === "起点" ? "从哪里出发？" : "想骑到哪里？"}
        value={query}
        onFocus={() => setOpen(true)}
        onChange={(e) => {
          setQuery(e.target.value);
          setOpen(true);
          onEdit();
        }}
        onKeyDown={(e) => {
          if (e.key === "Escape") setOpen(false);
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setHighlight((i) => Math.min(i + 1, results.length - 1));
          }
          if (e.key === "ArrowUp") {
            e.preventDefault();
            setHighlight((i) => Math.max(0, i - 1));
          }
          if (e.key === "Enter" && open && results[highlight]) {
            e.preventDefault();
            select(results[highlight]);
          }
        }}
      />
      {open && query.trim() && (
        <div
          className="search-results"
          id={listId}
          role="listbox"
          aria-label={`${label}搜索结果`}
        >
          {status && <p role="status">{status}</p>}
          {results.map((p, i) => (
            <button
              key={p.id ?? i}
              type="button"
              role="option"
              id={`${listId}-${i}`}
              aria-selected={i === highlight}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => select(p)}
            >
              <span>
                {p.name}
                {p.subtitle && (
                  <small className="search-subtitle">{p.subtitle}</small>
                )}
              </span>
              <small>{categories[p.kind ?? ""] ?? "地点"}</small>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
