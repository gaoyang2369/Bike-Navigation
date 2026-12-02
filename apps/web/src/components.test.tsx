import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StrictMode } from "react";
import ElevationChart from "./ElevationChart";
import ExportControls from "./ExportControls";
import SearchBox from "./SearchBox";
import { fixture } from "./test-fixture";

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});
describe("profile component", () => {
  it("renders separated runs and passes keyboard selection to shared map index", () => {
    const onIndex = vi.fn();
    render(
      <ElevationChart
        route={fixture()}
        index={1}
        onIndex={onIndex}
        climb={null}
      />,
    );
    expect(screen.getAllByTestId("elevation-run")).toHaveLength(2);
    expect(screen.getAllByTestId("unknown-band")).toHaveLength(1);
    expect(screen.getByTestId("profile-readout").textContent).toContain(
      "海拔 0 m",
    );
    fireEvent.keyDown(screen.getByRole("slider"), { key: "ArrowRight" });
    expect(onIndex).toHaveBeenCalledWith(2);
  });
  it("shows unknown point without invented height", () => {
    render(
      <ElevationChart
        route={fixture()}
        index={2}
        onIndex={() => {}}
        climb={null}
      />,
    );
    expect(screen.getByTestId("profile-readout").textContent).toContain(
      "高程未知",
    );
    expect(screen.getByTestId("profile-readout").textContent).not.toContain(
      "海拔 0",
    );
  });
});
describe("verified GPX download", () => {
  it("only exposes supported file sharing and never claims a device import", async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal("navigator", { canShare: vi.fn(() => true), share });
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response("<gpx/>", {
            headers: { "X-Route-Version": "v1-current" },
          }),
        ),
    );
    render(<ExportControls identity="v1-current" disabled={false} />);
    fireEvent.click(await screen.findByRole("button", { name: "分享 GPX" }));
    await waitFor(() => expect(share).toHaveBeenCalledOnce());
    expect((share.mock.calls[0][0] as ShareData).files?.[0].name).toBe(
      "v1-current.gpx",
    );
    expect(
      await screen.findByText("已唤起系统分享，不代表已导入或发送到码表。"),
    ).toBeTruthy();
  });
  it("hides unsupported file sharing while keeping download available", async () => {
    vi.stubGlobal("navigator", { canShare: () => false, share: vi.fn() });
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response("<gpx/>", {
            headers: { "X-Route-Version": "v1-current" },
          }),
        ),
    );
    render(<ExportControls identity="v1-current" disabled={false} />);
    await act(async () => {});
    expect(screen.queryByRole("button", { name: "分享 GPX" })).toBeNull();
    expect(
      (screen.getByRole("button", { name: /导出 GPX/ }) as HTMLButtonElement)
        .disabled,
    ).toBe(false);
  });
  it("rejects a mismatched response version", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response("<gpx/>", {
            headers: { "X-Route-Version": "v1-other" },
          }),
        ),
    );
    render(
      <StrictMode>
        <ExportControls identity="v1-current" disabled={false} />
      </StrictMode>,
    );
    fireEvent.click(screen.getByRole("button", { name: /导出 GPX/ }));
    await screen.findByText(/文件版本校验失败/);
  });
  it("never downloads a response after candidate replacement", async () => {
    let resolve!: (response: Response) => void;
    vi.stubGlobal(
      "fetch",
      vi.fn(
        () =>
          new Promise<Response>((r) => {
            resolve = r;
          }),
      ),
    );
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});
    const { rerender } = render(
      <ExportControls identity="v1-old" disabled={false} />,
    );
    fireEvent.click(screen.getByRole("button", { name: /导出 GPX/ }));
    rerender(<ExportControls identity="v1-new" disabled={true} />);
    await act(async () => {
      resolve(
        new Response("<gpx/>", { headers: { "X-Route-Version": "v1-old" } }),
      );
    });
    expect(click).not.toHaveBeenCalled();
    expect(
      (screen.getByRole("button", { name: /导出 GPX/ }) as HTMLButtonElement)
        .disabled,
    ).toBe(true);
  });
  it("downloads the verified version in StrictMode", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response("<gpx/>", {
            headers: { "X-Route-Version": "v1-current" },
          }),
        ),
    );
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, "click")
      .mockImplementation(() => {});
    vi.stubGlobal(
      "URL",
      Object.assign(URL, {
        createObjectURL: vi.fn(() => "blob:test"),
        revokeObjectURL: vi.fn(),
      }),
    );
    render(
      <StrictMode>
        <ExportControls identity="v1-current" disabled={false} />
      </StrictMode>,
    );
    fireEvent.click(screen.getByRole("button", { name: /导出 GPX/ }));
    await waitFor(() => expect(click).toHaveBeenCalledOnce());
    expect(screen.getByRole("status").textContent).toContain("手动导入");
  });
});
it("debounces search and cancels stale queries", async () => {
  vi.useFakeTimers();
  const fetch = vi
    .fn()
    .mockResolvedValue(new Response(JSON.stringify({ results: [] })));
  vi.stubGlobal("fetch", fetch);
  render(
    <SearchBox
      label="起点"
      value={null}
      onSelect={() => {}}
      onEdit={() => {}}
    />,
  );
  fireEvent.change(screen.getByRole("combobox"), { target: { value: "深圳" } });
  await act(async () => {
    vi.advanceTimersByTime(249);
  });
  expect(fetch).not.toHaveBeenCalled();
  fireEvent.change(screen.getByRole("combobox"), {
    target: { value: "深圳湾" },
  });
  await act(async () => {
    vi.advanceTimersByTime(250);
  });
  expect(fetch).toHaveBeenCalledOnce();
  expect(fetch.mock.calls[0][0]).toContain(encodeURIComponent("深圳湾"));
});
