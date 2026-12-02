import type { Place, Plan, Trip } from "./types";

export async function getJson<T>(
  url: string,
  options: RequestInit = {},
): Promise<T> {
  const response = await fetch(url, options);
  if (!response.ok) {
    if (response.status === 503)
      throw new Error("算路或高程服务尚未就绪，请稍后重试。");
    if (response.status === 422)
      throw new Error("这些地点之间暂未找到可骑路线，请调整至附近道路或入口。");
    throw new Error("请求未完成，请检查本机服务后重试。");
  }
  return response.json();
}
export const geocode = async (query: string, signal?: AbortSignal) =>
  (
    await getJson<{ results: Place[] }>(
      `/api/v1/geocode?q=${encodeURIComponent(query)}&limit=8`,
      { signal },
    )
  ).results;
export const plan = (trip: Trip, signal?: AbortSignal) =>
  getJson<Plan>("/api/v1/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    signal,
    body: JSON.stringify({ ...trip, alternatives: true }),
  });
export async function gpxFile(id: string, signal?: AbortSignal): Promise<File> {
  const response = await fetch(`/api/v1/routes/${id}/gpx`, { signal });
  if (!response.ok || response.headers.get("X-Route-Version") !== id)
    throw new Error("文件版本校验失败，请重新规划后重试。");
  return new File([await response.blob()], `${id}.gpx`, {
    type: "application/gpx+xml",
  });
}
