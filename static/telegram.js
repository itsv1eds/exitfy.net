import { dismiss } from "./motion.js";
const origin = "https://web.telegram.org";
const root = document.documentElement;

const hex = (v) =>
  typeof v === "string" && /^#[0-9a-f]{6}$/i.test(v) ? v : null;

function relLum(h) {
  const [r, g, b] = h
    .slice(1)
    .match(/../g)
    .map((x) => {
      const c = parseInt(x, 16) / 255;
      return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
    });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function theme(values) {
  if (!values || typeof values !== "object") return;
  const bg = hex(values.bg_color);
  const sec = hex(values.secondary_bg_color);
  const sect = hex(values.section_bg_color);
  const hdr = hex(values.header_bg_color);
  const bottom = hex(values.bottom_bar_bg_color);
  const text = hex(values.text_color);
  const subtitle = hex(values.subtitle_text_color);
  const hint = hex(values.hint_color);
  const link = hex(values.link_color);
  const accent = hex(values.accent_text_color);
  const sectionHdr = hex(values.section_header_text_color);
  const btn = hex(values.button_color);
  const btnInk = hex(values.button_text_color);
  const destructive = hex(values.destructive_text_color);
  const sep = hex(values.section_separator_color);

  const probe = bg || sec || sect;
  const isLight = probe ? relLum(probe) > 0.45 : false;
  root.dataset.theme = isLight ? "light" : "dark";
  root.style.colorScheme = root.dataset.theme;

  const canvas = sec || bg;
  const surface =
    sect && sect !== canvas ? sect : bg && bg !== canvas ? bg : null;

  if (canvas) root.style.setProperty("--base", canvas);
  if (surface) {
    root.style.setProperty("--panel", surface);
  } else if (canvas) {
    root.style.setProperty(
      "--panel",
      isLight
        ? `color-mix(in srgb, ${canvas} 26%, #ffffff)`
        : `color-mix(in srgb, ${canvas} 92%, #ffffff)`,
    );
  }

  if (text) root.style.setProperty("--ink", text);
  if (subtitle) root.style.setProperty("--ink-secondary", subtitle);
  if (hint) {
    root.style.setProperty(
      "--muted",
      isLight ? `color-mix(in srgb, ${hint} 74%, var(--ink))` : hint,
    );
  }
  if (accent) root.style.setProperty("--accent", accent);
  else if (link) root.style.setProperty("--accent", link);
  if (link) root.style.setProperty("--link", link);
  if (sectionHdr) root.style.setProperty("--section-header", sectionHdr);
  if (btn) root.style.setProperty("--button", btn);
  if (btnInk) root.style.setProperty("--button-ink", btnInk);
  if (hdr)
    root.style.setProperty(
      "--header-bg",
      `color-mix(in srgb, ${hdr} 88%, transparent)`,
    );
  if (bottom) root.style.setProperty("--bottom-bar-bg", bottom);
  if (sep) root.style.setProperty("--border", sep);
  if (destructive) {
    root.style.setProperty("--danger", destructive);
    root.style.setProperty(
      "--danger-ink",
      isLight
        ? `color-mix(in srgb, ${destructive} 76%, #000000)`
        : destructive,
    );
  }

  root.style.setProperty(
    "--panel-elevated",
    isLight ? "#ffffff" : "color-mix(in srgb, var(--panel) 94%, #ffffff)",
  );
  root.style.setProperty(
    "--panel-sunken",
    "color-mix(in srgb, var(--base) 88%, var(--ink) 4%)",
  );

  const radius = Number(values.extera_section_radius);
  if (Number.isFinite(radius) && radius >= 8 && radius <= 28) {
    root.style.setProperty("--radius-card", radius + "px");
  }

  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = hdr || canvas || bg || (isLight ? "#f2eef6" : "#0e0d14");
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
  const tgTheme = decode(params.get("tgWebAppThemeParams"));
  if (tgTheme) {
    theme(tgTheme);
  } else if (
    window.matchMedia &&
    window.matchMedia("(prefers-color-scheme: light)").matches &&
    !root.dataset.theme
  ) {
    root.dataset.theme = "dark";
  }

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
