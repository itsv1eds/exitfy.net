import { chromium } from "playwright";
import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
await mkdir("preview", { recursive: true });
const browser = await chromium.launch({
  channel: "chrome",
});
async function swipe(page, x, y, dx, dy) {
  const session = await page.context().newCDPSession(page);
  try {
    for (let i = 0; i <= 10; i++) {
      await session.send("Input.dispatchTouchEvent", {
        type: i ? "touchMove" : "touchStart",
        touchPoints: [{ x: x + (dx * i) / 10, y: y + (dy * i) / 10 }],
      });
    }
    await session.send("Input.dispatchTouchEvent", {
      type: "touchEnd",
      touchPoints: [],
    });
  } finally {
    await session.detach();
  }
}
async function mockClipboard(page) {
  await page.addInitScript(() =>
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async (url) => {
          window.lastCopy = url;
        },
      },
    }),
  );
}
try {
  for (const [width, height] of [
    [1512, 945],
    [390, 844],
    [360, 780],
    [1024, 768],
    [768, 1024],
    [1280, 800],
  ]) {
    const p = await browser.newPage({
      viewport: { width, height },
      hasTouch: width < 760,
      locale: "ru-RU",
    });
    await mockClipboard(p);
    if (width === 1280)
      await p.route("**/api/catalog?*feed=latest", async (req) => {
        await p.waitForTimeout(330);
        await req.continue();
      });
    p.setDefaultTimeout(9000);
    p.on("pageerror", (err) => console.log(err.message));
    p.on("console", (m) => {
      if (m.type() === "error") console.log(m.text().slice(0, 200));
    });
    if (width === 768) await p.emulateMedia({ reducedMotion: "reduce" });
    await p.goto("http://127.0.0.1:8174/");
    await p.waitForSelector(".card");
    await p.waitForSelector(".ready");
    await p.waitForSelector(".current [data-id='0']");
    await p.locator("#items.grid").waitFor();
    assert.equal(await p.locator(".slide").count(), 12);
    assert.equal(
      await p.locator(".current strong").textContent(),
      await p.locator(".card strong").first().textContent(),
    );
    await p.waitForFunction(() =>
      [...document.images].every((i) => i.complete && i.naturalWidth),
    );
    await p.evaluate(() => document.fonts.ready);
    await p.waitForTimeout(650);
    if (width > 1400 || width === 390)
      await p.screenshot({ path: "preview/" + width + ".png" });
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert(await p.locator(".mascot canvas").count());
    if (width === 390) {
      await p.locator(".nav-search").tap();
      assert(
        await p
          .locator("input")
          .evaluate((el) => el === document.activeElement),
      );
      await swipe(p, width / 2, 435, -82, 0);
      await p.locator(".current [data-id='1']").waitFor();
    }
    await p.locator("[data-feed=updated]").click();
    await p.locator("[data-feed=updated][aria-pressed=true]").waitFor();
    const updateDates = await p
      .locator(".slide time")
      .evaluateAll((els) => els.map((el) => Date.parse(el.dateTime)));
    assert.equal(updateDates.length, 12);
    assert.deepEqual(
      updateDates,
      [...updateDates].sort((a, b) => b - a),
    );
    if (width === 390 || width === 1512) {
      await p.waitForTimeout(500);
      await p.screenshot({ path: "preview/updated-" + width + ".png" });
      await p.locator(".current .open").click();
      await p.locator("dialog .dates span").last().waitFor();
      assert.equal(await p.locator("dialog .dates time").count(), 2);
      await p.waitForTimeout(330);
      await p.screenshot({ path: "preview/detail-" + width + ".png" });
      assert(!(await p.locator("dialog .dates").getByText("Файл").count()));
      await p.locator(".gift-pattern").waitFor();
      await p.locator(".copy-link").click();
      await p.locator(".link-note").waitFor();
      assert.match(
        await p.evaluate(() => window.lastCopy),
        /^http:\/\/127\.0\.0\.1:8174\/plugin\/[^/]+$/,
      );
      if (width === 390) {
        const art = await p.locator(".info-art").boundingBox();
        await swipe(p, width / 2, art.y + 28, 0, 145);
      } else await p.keyboard.press("Escape");
      await p.locator("dialog").waitFor({ state: "hidden" });
    }
    await p.locator("[data-feed=latest]").click();
    await p.locator("[data-feed=latest][aria-pressed=true]").waitFor();
    await p.keyboard.press("ArrowRight");
    await p.locator(".current [data-id='1']").waitFor();
    await p.locator(".turns button").first().click();
    await p.locator(".current [data-id='0']").waitFor();
    if (width === 390 || width === 1512) {
      await p.waitForTimeout(650);
      const r = await p.locator(".current").boundingBox();
      await p.mouse.move(r.x + r.width / 2, r.y + 80);
      await p.mouse.down();
      await p.mouse.move(r.x + 5, r.y + 80, { steps: 10 });
      await p.mouse.up();
      await p.locator(".current [data-id='1']").waitFor();
      await p.keyboard.press("ArrowLeft");
      await p.locator(".current [data-id='0']").waitFor();
    }
    if (width === 390 || width === 1512) {
      await p.locator("nav a").first().click();
      await p.waitForTimeout(850);
    }
    if (await p.locator("#options").isVisible())
      await p.locator("#options").click();
    await p.locator("[data-view=grid]").click();
    await p.locator("#items.grid").waitFor();
    await p.keyboard.press("Control+k");
    assert(
      await p.locator("input").evaluate((el) => document.activeElement === el),
    );
    await p.locator(".switch button").last().click();
    await p.locator("#items.list").waitFor();
    if (width === 390 || width === 1512) {
      await p.locator(".tools").evaluate((el) => el.scrollIntoView());
      await p.screenshot({ path: "preview/list-" + width + ".png" });
    }
    assert(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    await p.locator(".switch button").first().click();
    if (width === 390 || width === 1512) {
      if (await p.locator("#options").isVisible())
        await p.locator("#options").click();
      await p.locator(".tools").evaluate((e) => e.scrollIntoView());
      await p.screenshot({ path: "preview/grid-" + width + ".png" });
      if (await p.locator("#options").isVisible())
        await p.locator("#options").click();
    }
    await p.locator("#guide").click();
    await p.locator("dialog details").first().click();
    await p.keyboard.press("Escape");
    await p.locator("dialog").waitFor({ state: "hidden" });
    await p.locator(".current .open").click();
    await p.locator("dialog[open] a").waitFor();
    await p.keyboard.press("Escape");
    await p.locator("dialog").waitFor({ state: "hidden" });
    await p.locator(".choice .notify").click();
    await p.getByText("Вход через Telegram", { exact: true }).waitFor();
    await p.keyboard.press("Escape");
    await p.locator("dialog").waitFor({ state: "hidden" });
    await p.locator("[data-type=icon]").click();
    await p.locator(".pack .open").first().waitFor();
    await p.locator(".pack .orbit img").first().waitFor();
    if (width === 390 || width === 1512) {
      const ph = p.locator(".pack .open").filter({ hasText: "Phosphor Icons" });
      if (await ph.count()) {
        await ph.click();
        await p.locator("dialog .orbit img").first().waitFor();
        await p.waitForTimeout(380);
        await p.screenshot({ path: "preview/icons-" + width + ".png" });
        assert(
          (await p.locator("dialog .dates").textContent()).includes("853"),
        );
        await p.keyboard.press("Escape");
        await p.locator("dialog").waitFor({ state: "hidden" });
      }
    }
    await p.locator("[data-type=plugin]").click();
    await p.locator("#category").waitFor();
    await p.locator("#sort").selectOption("popular");
    await p.locator(".view-count").first().waitFor();
    const counts = await p
      .locator(".view-count")
      .evaluateAll((els) =>
        els.map((el) => Number(el.textContent.replace(/\D/g, ""))),
      );
    assert.deepEqual(
      counts,
      [...counts].sort((a, b) => b - a),
    );
    await p.locator("#sort").selectOption("updated");
    await p.waitForFunction(
      () =>
        document.querySelectorAll(".card .release-date span:not(.view-count)")
          .length === 24,
    );
    await p.locator("#category").selectOption("tools");
    await p.locator("#sort").selectOption("name");
    await p.waitForFunction(
      () =>
        document.querySelector("#sort").value === "name" &&
        document.querySelector("#category").value === "tools",
    );
    await p.locator("input").fill("faceit cs2 live tracker");
    await p.waitForFunction(
      () => document.querySelectorAll(".card").length === 1,
    );
    await p.locator(".showcase").waitFor({ state: "hidden" });
    await p.locator("input").fill("");
    await p.locator(".showcase").waitFor({ state: "visible" });
    await p.locator("#amount").selectOption("12");
    await p.waitForFunction(
      () => document.querySelectorAll(".card").length === 12,
    );
    await p.locator("#more").click();
    await p.waitForFunction(
      () => document.querySelectorAll(".card").length === 24,
    );
    await p.locator("#pages button").last().click();
    await p.waitForFunction(() =>
      document.querySelector("#pages").textContent.includes("3 из"),
    );
    if (width === 1512) {
      await p.locator(".lang-switch").click();
      await p.waitForFunction(
        () =>
          document.documentElement.lang === "en" &&
          document.querySelector(".intro p").textContent.includes("Plugins"),
      );
      await p.screenshot({ path: "preview/en-1512.png" });
      await p.locator(".lang-switch").click();
      await p.waitForFunction(() => document.documentElement.lang === "ru");
    }
    console.log(width, "ok");
    await p.close();
  }
  const p = await browser.newPage({
    viewport: { width: 1512, height: 946 },
    recordVideo: { dir: "preview", size: { width: 1512, height: 946 } },
  });
  await mockClipboard(p);
  await p.goto("http://127.0.0.1:8174/demo");
  const f = p.frameLocator("iframe");
  await f.locator(".ready").waitFor({ timeout: 8000 });
  await p.waitForTimeout(800);
  await f.locator(".mascot").click();
  await p.waitForTimeout(1000);
  for (let i = 0; i < 2; i++) {
    await f.locator(".turns button").last().click();
    await p.waitForTimeout(680);
  }
  await p.mouse.move(890, 300);
  await p.mouse.move(1200, 200, { steps: 36 });
  await p.mouse.move(920, 350, { steps: 36 });
  await f.locator("[data-feed=updated]").click();
  await f.locator("[data-feed=updated][aria-pressed=true]").waitFor();
  await p.waitForTimeout(950);
  await f.locator(".current .open").click();
  await f.locator("dialog[open] a").waitFor();
  await p.waitForTimeout(780);
  await f.locator(".copy-link").click();
  await p.waitForTimeout(1100);
  await p.keyboard.press("Escape");
  await f.locator("dialog").waitFor({ state: "hidden" });
  await f.locator("nav a").first().click();
  await p.waitForTimeout(1000);
  await f.locator("[data-type=icon]").click();
  await p.waitForTimeout(1100);
  await f.locator("[data-type=plugin]").click();
  await p.waitForTimeout(800);
  await f.locator("[data-view=grid]").click();
  await p.waitForTimeout(1200);
  const video = p.video();
  await p.close();
  await video.saveAs("preview/catalog.webm");
  await video.delete();
} finally {
  await browser.close();
}
