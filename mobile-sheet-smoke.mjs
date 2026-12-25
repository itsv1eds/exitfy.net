import { chromium } from "playwright";
import assert from "node:assert/strict";

const browser = await chromium.launch({ channel: "chrome" });
try {
  const page = await browser.newPage({
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  });
  const session = await page.context().newCDPSession(page);
  page.setDefaultTimeout(7500);

  async function swipe(selector, distance) {
    const box = await page.locator(selector).boundingBox();
    const x = box.x + box.width / 2;
    const start = box.y + box.height * (distance > 0 ? 0.2 : 0.8);
    for (let i = 0; i <= 10; i++) {
      await session.send("Input.dispatchTouchEvent", {
        type: i ? "touchMove" : "touchStart",
        touchPoints: [{ x, y: start + (distance * i) / 10 }],
      });
    }
    await session.send("Input.dispatchTouchEvent", {
      type: "touchEnd",
      touchPoints: [],
    });
    await page.waitForTimeout(330);
  }

  async function pinned(height) {
    await page.waitForFunction((target) => {
      const box = (s) => document.querySelector(s).getBoundingClientRect();
      const actions = box(".info-actions");
      return (
        Math.abs(actions.bottom - target) < 1 &&
        Math.abs(actions.top - box(".info-body").bottom) < 1 &&
        box(".info-actions .primary").bottom <= target &&
        document.querySelector("dialog").scrollTop === 0
      );
    }, height);
  }

  await page.goto("http://127.0.0.1:8174/");
  const card = page.locator(".card .open").first();
  await card.waitFor();
  await page.evaluate(() => document.fonts.ready);
  await card.evaluate((el) => el.scrollIntoView({ block: "center" }));
  const start = await page.evaluate(() => scrollY);
  await card.tap();
  await page.locator(".info-body").evaluate((el) => {
    el.insertAdjacentText("afterbegin", "Описание плагина. ".repeat(200));
  });
  await pinned(844);
  await swipe(".info-body", 140);
  await pinned(844);
  assert.equal(await page.evaluate(() => scrollY), start);
  await swipe(".info-body", -140);
  assert((await page.locator(".info-body").evaluate((el) => el.scrollTop)) > 0);
  for (const height of [780, 690, 732, 844, 890, 844]) {
    await page.setViewportSize({ width: 390, height });
    await pinned(height);
  }
  await page.evaluate(() => {
    document.documentElement.style.setProperty("--tg-viewport-height", "682px");
  });
  await pinned(682);
  await page.evaluate(() => {
    document.documentElement.style.removeProperty("--tg-viewport-height");
  });
  await pinned(844);
  await page.setViewportSize({ width: 844, height: 390 });
  await pinned(390);
  await page.setViewportSize({ width: 390, height: 844 });
  await pinned(844);
  await swipe(".info-art", 24);
  await pinned(844);
  await swipe(".info-art", 150);
  await page.locator("dialog").waitFor({ state: "hidden" });
  await page.waitForFunction((top) => scrollY === top, start);
  console.log(
    "Sheet scroll, dynamic viewport, rotation and swipe dismissal ok",
  );
} finally {
  await browser.close();
}
