import { chromium } from "playwright";
import assert from "node:assert/strict";
const browser = await chromium.launch({ channel: "chrome" });
try {
  for (const width of [390, 1512]) {
    const p = await browser.newPage({ viewport: { width, height: 900 } });
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    p.setDefaultTimeout(4000);
    const fixture = {
      session: { user: 123, admin: true },
      profile: { id: 123, subscriptions: [], language: "ru", broadcast: true },
      author: {
        accepted: true,
        requests: [
          { name: "Пример", status: "pending", type: "new", editable: true },
        ],
        plugins: [],
        rules: [],
        categories: { tools: "Инструменты" },
      },
      groups: { ids: [] },
    };
    await p.route("**/api/**", (route) => {
      const name = new URL(route.request().url()).pathname.slice(5);
      if (name === "catalog") return route.continue();
      assert.equal(route.request().method(), "GET");
      const json =
        fixture[name] ??
        (name === "admin/preferences"
          ? [{ key: "test", label: "Новые заявки", enabled: true }]
          : {
              items:
                name === "admin/queue"
                  ? [
                      {
                        name: "Пример",
                        status: "pending",
                        id: "1",
                        votable: true,
                        votes: [],
                        decision: true,
                      },
                    ]
                  : [],
              limit: 16,
              total: 1,
              channels: [],
              writable: true,
            });
      return route.fulfill({ json });
    });
    await p.goto("http://127.0.0.1:8174/");
    await p.getByText("Мои заявки", { exact: true }).click();
    await p.getByText("Изменить заявку", { exact: true }).click();
    await p.locator("input[name=plugin]").waitFor();
    await p.locator(".add").click();
    await p.getByText("Новый плагин", { exact: true }).waitFor();
    await p.locator(".actions button").click();
    await p.locator("#joinly").click();
    await p.locator("#pick").waitFor();
    await p.locator('nav a[href="#admin"]').click();
    await p.getByText("Одобрить без публикации").waitFor();
    for (const name of [
      "users",
      "catalog",
      "poster",
      "broadcast",
      "audit",
      "preferences",
    ]) {
      await p.locator("[data-tab=" + name + "]").click();
      await p.locator(".ad-body form").first().waitFor();
      assert(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
    }
    fixture.session.moderator = true;
    await p.reload();
    await p.getByRole("heading", { name: "Модерация" }).waitFor();
    await p.getByRole("button", { name: "За", exact: true }).waitFor();
    assert.equal(await p.locator("[data-tab]").count(), 2);
    assert.deepEqual(errors, []);
    console.log(width, "private UI ok");
    await p.close();
  }
  const mini = await browser.newPage({ viewport: { width: 390, height: 844 } });
  mini.setDefaultTimeout(7500);
  await mini.addInitScript(() => {
    window.events = [];
    window.TelegramWebviewProxy = {
      postEvent(type, raw) {
        window.events.push([type, JSON.parse(raw)]);
      },
    };
  });
  await mini.route("**/api/mini", (route) =>
    route.fulfill({ json: { ok: true } }),
  );
  await mini.goto(
    "http://127.0.0.1:8174/#tgWebAppData=test&tgWebAppThemeParams=" +
      encodeURIComponent(
        JSON.stringify({
          bg_color: "#ffffff",
          secondary_bg_color: "#ececec",
          text_color: "#151515",
          link_color: "#2481cc",
          button_color: "#2481cc",
          button_text_color: "#ffffff",
        }),
      ),
  );
  await mini.locator(".current .open").click();
  await mini.locator("dialog[open]").waitFor();
  assert.equal(
    await mini.evaluate(() => document.documentElement.style.colorScheme),
    "light",
  );
  assert(
    await mini.evaluate(() =>
      window.events.some(
        ([t, d]) => t === "web_app_setup_back_button" && d.is_visible,
      ),
    ),
  );
  await mini.evaluate(() =>
    window.Telegram.WebView.receiveEvent("back_button_pressed"),
  );
  await mini.locator("dialog").waitFor({ state: "hidden" });
  await mini.evaluate(() =>
    window.Telegram.WebView.receiveEvent("theme_changed", {
      theme_params: { bg_color: "#222222" },
    }),
  );
  assert.equal(
    await mini.evaluate(() => document.documentElement.style.colorScheme),
    "dark",
  );
  await mini.close();
  console.log("Mini App theme and Back ok");
} finally {
  await browser.close();
}
