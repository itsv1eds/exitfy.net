import { dismiss } from "./motion.js";
const origin = "https://web.telegram.org";
const root = document.documentElement;
const tokens = {
  bg_color: "panel",
  secondary_bg_color: "base",
  text_color: "ink",
  hint_color: "muted",
  button_color: "button",
  button_text_color: "button-ink",
  link_color: "accent",
};
function theme(values) {
  if (!values || typeof values !== "object") return;
  for (const [key, css] of Object.entries(tokens)) {
    const value = values[key];
    if (typeof value === "string" && /^#[a-f0-9]{6}$/i.test(value))
      root.style.setProperty("--" + css, value);
  }
  const bg = root.style.getPropertyValue("--panel");
  if (bg) {
    const [r, g, b] = bg
      .slice(1)
      .match(/../g)
      .map((c) => parseInt(c, 16));
    root.style.colorScheme =
      r * 0.299 + g * 0.587 + b * 0.114 > 150 ? "light" : "dark";
    document.querySelector('meta[name="theme-color"]').content = bg;
  }
}
function send(eventType, eventData = {}) {
  const payload = JSON.stringify({ eventType, eventData });
  if (window.TelegramWebviewProxy?.postEvent)
    window.TelegramWebviewProxy.postEvent(eventType, JSON.stringify(eventData));
  else if (window.parent !== window) window.parent.postMessage(payload, origin);
  else window.external?.notify?.(payload);
}
function decode(value) {
  if (typeof value !== "string") return value;
  try {
    return JSON.parse(value);
  } catch {
    return null;
  }
}
export function attachTelegram(params, dialog, search) {
  theme(decode(params.get("tgWebAppThemeParams")));
  let active;
  function showBack() {
    const visible = !!(
      dialog.open ||
      search.value ||
      (location.hash && location.hash !== "#catalog")
    );
    if (active !== visible) {
      active = visible;
      send("web_app_setup_back_button", { is_visible: visible });
    }
  }
  function receiveEvent(type, data) {
    if (type === "theme_changed") theme(decode(data)?.theme_params);
    if (type === "viewport_changed") {
      const info = decode(data);
      if (info && typeof info.height === "number" && info.height > 0) {
        root.style.setProperty("--tg-viewport-height", info.height + "px");
        window.dispatchEvent(new Event("resize"));
      }
    }
    if (type === "back_button_pressed") {
      if (dialog.open) dismiss();
      else if (search.value) {
        search.value = "";
        search.dispatchEvent(new Event("input", { bubbles: true }));
      } else if (location.hash !== "#catalog") location.hash = "catalog";
    }
  }
  if (window.parent !== window) {
    window.addEventListener("message", (e) => {
      if (e.origin !== origin || e.source !== window.parent) return;
      const event = decode(e.data);
      if (event) receiveEvent(event.eventType, event.eventData);
    });
  } else {
    window.TelegramGameProxy = { receiveEvent };
    window.TelegramGameProxy_receiveEvent = receiveEvent;
    window.Telegram ??= {};
    window.Telegram.WebView = { receiveEvent };
  }
  window.addEventListener("hashchange", showBack);
  search.addEventListener("input", showBack);
  new MutationObserver(showBack).observe(dialog, {
    attributes: true,
    attributeFilter: ["open"],
  });
  send("web_app_ready");
  showBack();
}
