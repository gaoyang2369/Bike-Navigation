import { expect, test } from "@playwright/test";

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
      for (let y = 180; y < 700; y++)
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
  // Nearby background point stays within snap range but avoids the interactive route stroke.
  await page.mouse.click(pixel.x + 15, pixel.y);
  await page.getByRole("button", { name: "加为途经点" }).click();
  await expect(page.locator(".route-heading")).toBeVisible({ timeout: 20000 });
  await expect(page.getByTestId("active-version")).not.toHaveText(oldVersion!);
  await expect(page.getByRole("tab")).toHaveCount(0);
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
  await expect(page.getByRole("tab", { name: /备选 1/ })).toBeVisible({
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
  await page.getByRole("tab", { name: /备选 1/ }).click();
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
    .getByRole("option", { name: "深圳湾公园 公园", exact: true })
    .click();
  await page.getByRole("combobox", { name: "终点" }).fill("莲花山公园");
  await page
    .getByRole("option", { name: "莲花山公园 公园", exact: true })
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

test("desktop responsive layout, available tiles and disabled unconfigured Carto", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto("/");
  const selector = page.getByRole("combobox", { name: "切换底图" });
  await selector.selectOption("cycle");
  await selector.selectOption("osm");
  await expect(selector.locator('option[value="carto"]')).toBeDisabled();
  await page.getByRole("button", { name: /从海风，骑向城市/ }).click();
  await expect(page.getByRole("tab", { name: /备选 2/ })).toBeVisible({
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
