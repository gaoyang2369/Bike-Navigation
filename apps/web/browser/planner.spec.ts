import { expect, test } from "@playwright/test";

// Browser regressions must not prefetch public tiles. Real one-tile cache timing
// is a separate, explicit on-demand check; these tests exercise UI with a fixture.
test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/tiles/**", (route) =>
    route.fulfill({
      contentType: "image/png",
      body: Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+j8ioAAAAASUVORK5CYII=",
        "base64",
      ),
    }),
  );
});

test("snapped route pins, road HUD, expandable audit and clear action", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const planned = page.waitForResponse(
    (r) => r.url().endsWith("/api/v1/plan") && r.request().method() === "POST",
  );
  await page.getByRole("button", { name: /从海风，骑向城市/ }).click();
  const route = (await (await planned).json()).candidates[0];
  await expect(page.locator(".route-heading")).toBeVisible();
  for (const i of [0, 1]) {
    expect(route.snapped_waypoints[0][i]).toBeCloseTo(
      route.geometry_wgs84[0][i],
      12,
    );
    expect(route.snapped_waypoints.at(-1)[i]).toBeCloseTo(
      route.geometry_wgs84.at(-1)[i],
      12,
    );
  }
  expect(route.road_segments.length).toBeGreaterThan(0);
  for (const [position, label] of [
    [0, "起"],
    [1, "终"],
  ] as const) {
    if (route.snap_distances_m[position] > 20)
      await expect(page.locator(".badges")).toContainText(
        `${label}点已吸附至可骑道路，约 ${Math.round(route.snap_distances_m[position])} m`,
      );
  }
  const pins = page.locator(".route-pin");
  await expect(pins).toHaveCount(2);
  for (const pin of await pins.all()) {
    await expect
      .poll(async () => {
        const box = (await pin.boundingBox())!;
        return await page.locator(".leaflet-overlay-pane canvas").evaluate(
          (canvas: HTMLCanvasElement, p: { x: number; y: number }) => {
            const b = canvas.getBoundingClientRect(),
              cx = Math.round(((p.x - b.left) * canvas.width) / b.width),
              cy = Math.round(((p.y - b.top) * canvas.height) / b.height);
            const data = canvas
              .getContext("2d")!
              .getImageData(cx - 8, cy - 8, 17, 17).data;
            return Array.from(data).some((v, i) => i % 4 === 3 && v > 150);
          },
          { x: box.x + 14, y: box.y + 32 },
        );
      })
      .toBe(true);
  }
  await page.getByRole("slider").press("End");
  await expect(page.getByTestId("road-hud")).toHaveCount(0);
  await expect(page.getByTestId("road-readout")).not.toBeEmpty();
  await page.locator(".drawer").evaluate((drawer) => {
    drawer.scrollTop = 0;
  });
  expect(await page.locator(".drawer").evaluate((drawer) => drawer.scrollTop)).toBe(0);
  await page.locator(".route-details summary").evaluate((summary: HTMLElement) => summary.click());
  await expect(page.locator(".audit-intro")).toBeInViewport();
  await expect(page.getByTestId("active-version")).toBeInViewport();
  await page.getByRole("button", { name: "改路线" }).click();
  await page.getByRole("button", { name: "清空重选" }).click();
  await expect(page.getByRole("combobox", { name: "起点" })).toHaveValue("");
  await expect(page.getByRole("combobox", { name: "终点" })).toHaveValue("");
  await expect(page.locator(".route-pin")).toHaveCount(0);
  await expect(page.getByRole("button", { name: /导出 GPX/ })).toHaveCount(0);
});

test("map-to-profile selection, waypoint edits and reversal create fresh real plans", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await page.getByRole("button", { name: /在山路里找点挑战/ }).click();
  await expect(page.locator(".route-heading")).toBeVisible({ timeout: 20000 });
  const oldVersion = await page.getByTestId("active-version").textContent();
  // Pick an actual visible green route pixel from Leaflet's vector-only canvas.
  const pixel = await page
    .locator(".leaflet-overlay-pane canvas")
    .evaluate((element: HTMLCanvasElement) => {
      const b = element.getBoundingClientRect(),
        ctx = element.getContext("2d")!;
      const pixels = ctx.getImageData(0, 0, element.width, element.height).data;
      for (let y = 400; y < 700; y++)
        for (let x = 500; x < 1250; x++) {
          const px = Math.round(((x - b.left) * element.width) / b.width),
            py = Math.round(((y - b.top) * element.height) / b.height);
          const offset = (py * element.width + px) * 4;
          if (
            pixels[offset] === 22 &&
            pixels[offset + 1] === 163 &&
            pixels[offset + 2] === 74
          )
            return { x, y };
        }
      throw new Error("No visible primary route pixel");
    });
  await page.mouse.click(pixel.x, pixel.y);
  await expect(page.getByRole("slider")).not.toHaveAttribute(
    "aria-valuenow",
    "0",
  );
  // Find nearby empty map space; a fixed offset can land on a parallel candidate.
  const background = await page.locator(".leaflet-overlay-pane canvas").evaluate((canvas: HTMLCanvasElement, origin) => {
    const box = canvas.getBoundingClientRect();
    const scale = canvas.width / box.width;
    const ctx = canvas.getContext("2d")!;
    for (const radius of [16, 24, 32]) {
      for (let angle = 0; angle < Math.PI * 2; angle += Math.PI / 4) {
        const x = Math.round(origin.x + radius * Math.cos(angle));
        const y = Math.round(origin.y + radius * Math.sin(angle));
        if (document.elementFromPoint(x, y) !== canvas) continue;
        const size = Math.ceil(18 * scale);
        const patch = ctx.getImageData((x - box.left - 9) * scale, (y - box.top - 9) * scale, size, size);
        if (patch.data.every((value, i) => i % 4 !== 3 || value === 0)) return { x, y };
      }
    }
    throw new Error("No empty map space near the planned route");
  }, pixel);
  await page.mouse.click(background.x, background.y);
  const viaPlan = page.waitForResponse((r) => r.url().endsWith("/api/v1/plan") && r.request().method() === "POST");
  await page.getByRole("button", { name: "加为途经点" }).click();
  await expect(page.locator(".route-heading")).toBeVisible({ timeout: 20000 });
  await expect(page.getByTestId("active-version")).not.toHaveText(oldVersion!);
  const via = await (await viaPlan).json();
  expect(via.routing_engine.strategies_requested).toEqual(["balanced", "less_climb", "greenway"]);
  expect(via.candidates.every((r: { snapped_waypoints: number[][] }) => r.snapped_waypoints.length === 3)).toBe(true);
  await expect(page.getByRole("tab")).toHaveCount(via.candidates.length);
  const viaVersion = await page.getByTestId("active-version").textContent();
  await page.getByRole("button", { name: "改路线" }).click();
  await page.getByRole("button", { name: "删除途经点1" }).click();
  await expect(page.locator(".route-heading")).toBeVisible({ timeout: 20000 });
  await expect(page.getByTestId("active-version")).not.toHaveText(viaVersion!);
  await page.getByRole("button", { name: "改路线" }).click();
  await page.getByRole("button", { name: "互换起终点" }).click();
  await expect(page.locator(".route-heading")).toBeVisible({ timeout: 20000 });
  await expect(page.locator(".trip-summary")).toContainText("盐三路 → 碧三路");
});

test("mobile real plan, candidate switch, curve-map sync, climb and versioned download", async ({
  page,
}) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "骑向深圳" })).toBeVisible();
  await page.screenshot({ path: "../../data/processed/m1b/mobile-empty.png" });
  await page.getByRole("button", { name: /在山路里找点挑战/ }).click();
  const alternativeTab = page.getByRole("tab").nth(1);
  await expect(alternativeTab).toBeVisible({
    timeout: 20000,
  });
  await expect
    .poll(() => page.locator(".leaflet-tile-loaded").count(), {
      timeout: 25000,
    })
    .toBeGreaterThan(3);
  await page.screenshot({
    path: "../../data/processed/m1b/mobile-planned.png",
  });
  const primary = await page.getByTestId("active-version").textContent();
  await alternativeTab.click();
  const alternative = await page.getByTestId("active-version").textContent();
  expect(primary).not.toBe(alternative);
  const slider = page.getByRole("slider");
  await slider.scrollIntoViewIfNeeded();
  const before = await page.getByTestId("map-position").textContent();
  await slider.press("End");
  expect(await page.getByTestId("map-position").textContent()).not.toBe(before);
  await slider.press("Home");
  const bounds = (await slider.boundingBox())!;
  await page.touchscreen.tap(
    bounds.x + bounds.width * 0.6,
    bounds.y + bounds.height / 2,
  );
  expect(await slider.getAttribute("aria-valuenow")).not.toBe("0");
  await page.screenshot({
    path: "../../data/processed/m1b/mobile-profile.png",
  });
  await page.locator(".climb-card").first().click();
  await expect(page.locator(".climb-card.selected")).toHaveCount(1);
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: /导出 GPX/ }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe(`${alternative}.gpx`);
  expect(errors).toEqual([]);
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("search, map selection, location fallback and edit invalidates export", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("combobox", { name: "起点" }).fill("深圳湾公园");
  await page
    .getByRole("option", { name: /^深圳湾公园.*公园 \/ 海滩$/ })
    .first()
    .click();
  await page.getByRole("combobox", { name: "终点" }).fill("莲花山公园");
  await page
    .getByRole("option", { name: /^莲花山公园.*公园 \/ 海滩$/ })
    .first()
    .click();
  await page.getByRole("button", { name: "规划骑行路线 →" }).click();
  await expect(page.locator(".route-heading")).toBeVisible({ timeout: 20000 });
  await page.getByRole("button", { name: "改路线" }).click();
  await page.getByRole("combobox", { name: "终点" }).fill("碧三路");
  await expect(page.getByRole("button", { name: /导出 GPX/ })).toHaveCount(0);
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "折叠路线面板" }).click();
  await page.locator(".map").click({ position: { x: 200, y: 400 } });
  await expect(page.getByRole("button", { name: "设为终点" })).toBeVisible();
  await page.getByRole("button", { name: "设为终点" }).click();
  await expect(page.getByRole("combobox", { name: "终点" })).toHaveValue(
    "地图终点",
  );
  // Explicit permission denial is a tested fallback, not a claimed device result.
  await page.evaluate(() => {
    navigator.geolocation.getCurrentPosition = (_success, error) =>
      error?.({ code: 1, message: "denied" } as GeolocationPositionError);
  });
  await page.getByRole("button", { name: "使用当前位置" }).click();
  await expect(page.getByRole("status")).toContainText("定位暂不可用");
});

test("desktop responsive layout, available tiles and hidden unconfigured Carto", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const selector = page.getByRole("combobox", { name: "切换底图" });
  await selector.selectOption("cycle");
  await selector.selectOption("osm");
  await expect(selector.locator('option[value="carto"]')).toHaveCount(0);
  await page.getByRole("button", { name: /从海风，骑向城市/ }).click();
  await expect(page.getByRole("tab", { name: /综合推荐/ })).toBeVisible({
    timeout: 20000,
  });
  await expect
    .poll(() => page.locator(".leaflet-tile-loaded").count(), {
      timeout: 25000,
    })
    .toBeGreaterThan(3);
  await page.screenshot({
    path: "../../data/processed/m1b/desktop-planned.png",
  });
  await expect(page.locator(".leaflet-control-attribution")).toContainText(
    "OpenStreetMap",
  );
  expect(
    await page.evaluate(
      () => document.documentElement.scrollWidth <= innerWidth,
    ),
  ).toBe(true);
});

test("Shijing to Dameisha shows all strategies and draws the 101 m destination snap above the route", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  await page.getByRole("combobox", { name: "起点" }).fill("石井地铁站");
  await page.getByRole("option", { name: /^石井.*坪山区.*地铁站/ }).first().click();
  await page.getByRole("combobox", { name: "终点" }).fill("大梅沙");
  await page.getByRole("option", { name: /^大梅沙.*盐田区.*地铁站/ }).first().click();
  const planned = page.waitForResponse((r) => r.url().endsWith("/api/v1/plan") && r.request().method() === "POST");
  await page.getByRole("button", { name: "规划骑行路线 →" }).click();
  const route = (await (await planned).json()).candidates[0];
  expect(Math.round(route.snap_distances_m.at(-1))).toBe(101);
  await expect(page.getByRole("tab")).toHaveCount(3);
  await expect(page.getByRole("tab", { name: /综合推荐/ })).toBeVisible();
  await expect(page.getByRole("tab", { name: /少爬坡优先/ })).toBeVisible();
  await expect(page.getByRole("tab", { name: /绿道休闲/ })).toBeVisible();
  await expect(page.locator(".access-warning")).toHaveCount(route.access_warnings.length);
  await expect(page.locator(".candidate-delta .metric-unit").first()).toHaveCSS("white-space", "nowrap");
  const line = page.locator(".snap-connector-destination");
  const dot = page.locator(".snap-original-destination");
  await expect(line).toBeVisible();
  await expect(dot).toBeVisible();
  await expect(line).toHaveAttribute("stroke-dasharray", "2 2");
  const marker = page.locator('.route-pin[title="终点"]');
  const box = (await marker.boundingBox())!;
  const endpoints = await line.evaluate((path: SVGPathElement) => {
    const point = (length: number) => path.getPointAtLength(length).matrixTransform(path.getScreenCTM()!);
    const pane = path.closest(".leaflet-pane")!;
    const markerPane = document.querySelector(".leaflet-marker-pane")!;
    const start = point(0), end = point(path.getTotalLength());
    return {
      length: path.getTotalLength(),
      abovePins: +getComputedStyle(pane).zIndex > +getComputedStyle(markerPane).zIndex,
      start: [start.x, start.y],
      end: [end.x, end.y],
    };
  });
  expect(endpoints.abovePins).toBe(true);
  // The strict detour fits at a wider zoom. Compare the connector with the two
  // rendered markers instead of assuming a fixed pixels-per-metre scale.
  expect(endpoints.length).toBeGreaterThan(0);
  expect(Math.hypot(endpoints.end[0] - box.x - 14, endpoints.end[1] - box.y - 32)).toBeLessThan(2);
  const original = (await dot.boundingBox())!;
  const separation = Math.hypot(box.x + 14 - original.x - original.width / 2,
    box.y + 32 - original.y - original.height / 2);
  expect(Math.abs(endpoints.length - separation)).toBeLessThan(1);
  expect(Math.hypot(endpoints.start[0] - original.x - original.width / 2, endpoints.start[1] - original.y - original.height / 2)).toBeLessThan(2);
});


test("local overlays, road bike recalculation and surface tiers", async ({ page }) => {
  await page.setViewportSize({width: 1440, height: 1000});
  await page.goto("/");
  await page.getByText("骑行图层", {exact:true}).click();
  const network = page.waitForResponse(r => r.url().endsWith("/overlays/cycling-network"));
  await page.getByLabel("深圳绿道/骑行网").check();
  expect((await (await network).json()).features.length).toBeGreaterThan(0);
  await expect(page.locator(".leaflet-cyclingNetwork-pane canvas")).toHaveCount(1);
  const heat = page.waitForResponse(r => r.url().endsWith("/overlays/personal-heatmap"));
  await page.getByLabel("我的热力图").check();
  expect((await (await heat).json()).type).toBe("FeatureCollection");
  await page.getByLabel("深圳绿道/骑行网").uncheck();
  await expect(page.locator(".leaflet-cyclingNetwork-pane canvas")).toHaveCount(0);
  await page.getByRole("button", {name:/在山路里找点挑战/}).click();
  await expect(page.locator(".surface-risk dt")).toHaveCount(4);
  const id = await page.getByTestId("active-version").textContent();
  const changed = page.waitForResponse(r => r.url().endsWith("/api/v1/plan"));
  await page.getByLabel("公路车（严避土路）").uncheck();
  expect((await changed).request().postDataJSON().avoid_unpaved).toBe(false);
  await expect(page.getByTestId("active-version")).not.toHaveText(id!);
});
