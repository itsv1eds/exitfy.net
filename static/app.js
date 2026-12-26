import { rich } from "./format.js";
import GIFT_BACKDROPS from "./gift-backdrops.json";
import {
  detectLang,
  fmtDateParts,
  fmtIcons,
  fmtNum,
  getLang,
  setLang,
  tr,
} from "./i18n.js";
import { dismiss, reveal, changeCaption, flipMotion } from "./motion.js";
import { attachTelegram } from "./telegram.js";
import { arrange, selectIndex } from "./deck.js";
import {
  Telegram,
  Filled,
  Eye,
  Link,
  Recent,
  Update,
  External,
  Next,
  Jump,
  LayoutGrid,
  Bell,
  BellRing,
  Files,
  Plus,
  Search,
  Puzzle,
  Shapes,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ArrowDownWideNarrow,
  SlidersHorizontal,
  Palette,
  Wrench,
  Gamepad2,
  Library,
  X,
  User,
  LogOut,
  Shield,
  List,
  MessageCircle,
  Moon,
  Globe,
  Image,
  Sun,
} from "./remix.js";
import { api, esc, toast } from "./utils.js";
import { enhanceSelects } from "./md3.js";
import { groups } from "./groups.js";
import { author } from "./author.js";
import { admin } from "./admin.js";
import { profilePage } from "./profile.js";
const $ = (s) => document.querySelector(s);
function track(event, slug = "", name = "", source = "") {
  try {
    fetch("/api/metrics", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Extera": "1" },
      body: JSON.stringify({ event, slug, name, source }),
      keepalive: true,
    }).catch(() => {});
  } catch {}
}
const icon = ([unit, paths], size = 19) =>
  '<svg aria-hidden="true" fill="currentColor" width="' +
  size +
  '" height="' +
  size +
  '" viewBox="0 0 ' +
  unit +
  " " +
  unit +
  '">' +
  paths +
  "</svg>";
const plane = icon(Telegram, 21);
document
  .querySelectorAll("footer a[href^='https:']")
  .forEach((el) => el.insertAdjacentHTML("beforeend", icon(External, 15)));
$("#options").innerHTML = icon(SlidersHorizontal, 21);
$("#options").onclick = () =>
  $("#options").setAttribute(
    "aria-expanded",
    String($("#options").getAttribute("aria-expanded") !== "true"),
  );
let bot = "https://t.me/exteraPluginsRobot";
const dlg = $("dialog"),
  root = $("#private"),
  search = $("input[type=search]");
const catIcons = {
  appearance: Palette,
  tools: Wrench,
  fun: Gamepad2,
  libraries: Library,
  chats: MessageCircle,
  privacy: Shield,
  media: Image,
  integrations: Globe,
};
const catName = (id) => tr("cat_" + id);
const catEntry = (id) => (catIcons[id] ? [catName(id), catIcons[id]] : null);
let state = {
    type: "plugin",
    sort: "new",
    category: "",
    lang: "ru",
    page: 1,
    limit: 24,
    q: "",
  },
  user = {},
  profile = {},
  items = [],
  seq = 0,
  view = "grid",
  debounce;
const subscribed = (slug) => profile.subscriptions?.includes(slug);
function giftHash(slug) {
  let h = 2166136261;
  const s = "gift-v3:" + String(slug || "");
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619) >>> 0;
  }
  h ^= h >>> 16;
  h = Math.imul(h, 0x85ebca6b) >>> 0;
  h ^= h >>> 13;
  h = Math.imul(h, 0xc2b2ae35) >>> 0;
  h ^= h >>> 16;
  return h >>> 0;
}
function giftClass(item) {
  if (item.type === "icon" || !GIFT_BACKDROPS.length) return "";
  return " gift-themed gb-" + (giftHash(item.slug || item.key) % GIFT_BACKDROPS.length);
}
function shade(item) {
  return [...item.slug].reduce((a, c) => a + c.charCodeAt(0), 0) % 7;
}
function symbols(n) {
  return fmtIcons(n);
}
function packPreview(item, large) {
  const valid = (path) => /^\/api\/packs\/[0-9a-f]{64}\.png$/.test(path);
  const two = large && valid(item.cover_alt);
  if (!valid(item.cover) && !item.empty_pack) return "";
  return (
    '<span class="cover orbit' +
    (two ? " alternating" : "") +
    '" aria-hidden="true">' +
    (item.empty_pack
      ? ""
      : '<img draggable="false" decoding="async" alt="" src="' +
        item.cover +
        '">' +
        (two
          ? '<img draggable="false" decoding="async" alt="" src="' +
            item.cover_alt +
            '">'
          : "")) +
    "</span>"
  );
}
function emblem(item, large = false) {
  if (item.type === "icon") {
    const preview = packPreview(item, large);
    if (preview) return preview;
  }
  const valid = /^\/static\/covers\/[0-9a-f]{64}\.webp$/.test(item.cover);
  return (
    '<span aria-hidden="true" class="cover c' +
    shade(item) +
    (valid ? " sticker" : " placeholder") +
    '">' +
    (valid
      ? '<img draggable="false" decoding="async" class="original" src="' +
        item.cover +
        '" alt="">'
      : icon(item.type === "icon" ? Shapes : Filled, 58)) +
    "</span>"
  );
}
function giftPattern(p) {
  let seed = 0;
  for (const c of p.slug) seed = (Math.imul(seed, 31) + c.codePointAt(0)) >>> 0;
  const symbol = catIcons[p.categories[0]] || Puzzle;
  const motifs = [
    symbol,
    Filled,
    BellRing,
    Telegram,
    Palette,
    Gamepad2,
    Wrench,
    Image,
    MessageCircle,
    Globe,
  ];
  const motif = seed % 3 ? symbol : motifs[seed % motifs.length];
  const stamps = [];
  for (let row = 0; row < 5; row++) {
    for (let col = -4; col <= 4; col++) {
      const dx = (col + (row % 2) * 0.5) * 59;
      const dy = row * 48 + 11;
      const dist = Math.hypot(dx, dy - 90);
      if (dist < 75 || dist > 253) continue;
      const size = 14 + ((seed + row * 5 + col * 3 + 54) % 12);
      const angle = ((seed + row * 23 + col * 47 + 257) % 64) - 32;
      stamps.push(
        '<g transform="translate(' +
          dx +
          " " +
          dy +
          ") rotate(" +
          angle +
          ") scale(" +
          size / motif[0] +
          ") translate(" +
          -motif[0] / 2 +
          " " +
          -motif[0] / 2 +
          ')">' +
          motif[1] +
          "</g>",
      );
    }
  }
  return (
    '<svg class="gift-pattern" aria-hidden="true" viewBox="-234 0 468 224" preserveAspectRatio="xMidYMid slice" fill="currentColor">' +
    stamps.join("") +
    "</svg>"
  );
}
function shortVersion(value) {
  return value
    .split(/[\r\n]/)[0]
    .replace(/^plugin version:\s*/i, "")
    .replace(/^v(?=\d)/i, "");
}
function dateLabel(date, full = false) {
  if (!date) return "";
  const parts = fmtDateParts(date);
  return (
    '<time datetime="' +
    esc(date) +
    '" title="' +
    esc(parts.full) +
    '">' +
    esc(full ? parts.full : parts.short) +
    "</time>"
  );
}
let feed = "latest",
  feedSeq = 0;
async function showFeed(mode) {
  const id = ++feedSeq;
  const container = $(".showcase");
  container.setAttribute("aria-busy", "true");
  try {
    const data = await api(
      "/api/catalog?type=plugin&lang=" + state.lang + "&limit=12&feed=" + mode,
    );
    if (id !== feedSeq) return;
    if (!data.items.length) {
      if (mode === "updated") toast(tr("noUpdates"));
      return;
    }
    feed = mode;
    for (const b of document.querySelectorAll("[data-feed]"))
      b.setAttribute("aria-pressed", String(b.dataset.feed === mode));
    container.setAttribute(
      "aria-label",
      mode === "latest" ? tr("feedNewAria") : tr("feedUpdatedAria"),
    );
    container.hidden = !!(state.subscribed || state.q);
    featured(data.items);
    document.body.classList.toggle("compact", container.hidden);
  } catch (e) {
    if (id === feedSeq) toast(e.message);
  } finally {
    if (id === feedSeq) container.removeAttribute("aria-busy");
  }
}
function syncFeedButtons() {
  for (const button of document.querySelectorAll("[data-feed]")) {
    const isLatest = button.dataset.feed === "latest";
    button.innerHTML =
      icon(isLatest ? Recent : Update, 18) +
      esc(isLatest ? tr("feedNew") : tr("feedUpdated"));
  }
}
for (const button of document.querySelectorAll("[data-feed]")) {
  button.onclick = () => {
    if (
      button.dataset.feed !== feed ||
      $(".showcase").hasAttribute("aria-busy")
    ) {
      track("feed_switch", "", "", button.dataset.feed);
      showFeed(button.dataset.feed);
    }
  };
}
syncFeedButtons();
let latest = [];
function featured(data) {
  latest = data;
  $("#latest").innerHTML = data
    .map(
      (p, i) =>
        '<article class="slide' +
        giftClass(p) +
        '"><button data-id="' +
        i +
        '" class="open" aria-label="' +
        esc(p.name) +
        '">' +
        emblem(p) +
        '<span class="release">' +
        dateLabel(feed === "updated" ? p.updated_at : p.published_at) +
        "</span>" +
        "<strong>" +
        esc(p.name) +
        "</strong></button></article>",
    )
    .join("");
  arrange(0, (index, direction) => {
    const p = latest[index];
    $(".choice").innerHTML =
      '<span class="byline"><span>' +
      esc(p.author.split(/\|| - /)[0]) +
      (p.version ? " · v" + esc(shortVersion(p.version)) : "") +
      "</span><small>· " +
      (index + 1) +
      " / " +
      latest.length +
      '</small></span><span class="sr">' +
      esc(p.name) +
      " " +
      (index + 1) +
      tr("ofWord") +
      latest.length +
      "</span><p>" +
      rich(p.description_nodes, p.description) +
      '</p><div class="row"><button class="plain inspect">' +
      esc(tr("details")) +
      icon(Next, 18) +
      '</button><button class="notify" aria-label="' +
      esc(subscribed(p.slug) ? tr("unsubscribe") : tr("subscribe")) +
      '">' +
      icon(subscribed(p.slug) ? BellRing : Bell, 20) +
      "</button></div>";
    changeCaption(direction);
    $(".choice .inspect").onclick = () =>
      details(index, latest, $(".current .open"));
    $(".choice .notify").onclick = () => follow(p.slug);
  });
}
$("#latest").onclick = (e) => {
  const b = e.target.closest("[data-id]");
  if (b) details(Number(b.dataset.id), latest, b);
};
$(".turns button").innerHTML = icon(ChevronLeft, 22);
$(".turns button:last-child").innerHTML = icon(ChevronRight, 22);
let feedSheetIndex = -1;
function modal(html, source = null, isPlugin = false, isFeed = false) {
  const sheet = !!(source || isPlugin);
  const wasOpen = dlg.open;
  dlg.classList.toggle("plugin-info", sheet);
  dlg.classList.toggle("feed-sheet", !!(sheet && isFeed));
  dlg.innerHTML =
    '<button class="close" aria-label="' +
    esc(tr("close")) +
    '">' +
    icon(X) +
    "</button>" +
    html;
  dlg.querySelector(".close").onclick = dismiss;
  const heading = dlg.querySelector("h2");
  if (heading) {
    heading.id = "dialog-title";
    dlg.setAttribute("aria-labelledby", "dialog-title");
  } else dlg.removeAttribute("aria-labelledby");
  if (!wasOpen) dlg.showModal();
  dlg.scrollTop = 0;
  if (sheet && !wasOpen) reveal(source);
}
dlg.addEventListener("close", () => {
  feedSheetIndex = -1;
  dlg.classList.remove("feed-sheet");
  if (/^\/(plugin|icon)\/[^/]+$/.test(location.pathname)) {
    history.replaceState(null, "", "/" + location.hash);
  }
});
dlg.onclick = (e) => {
  if (e.target === dlg) {
    const r = dlg.getBoundingClientRect();
    if (
      e.clientX < r.left ||
      e.clientX > r.right ||
      e.clientY < r.top ||
      e.clientY > r.bottom
    )
      dismiss();
  }
};
function login() {
  if (user.staging && user.user) return account();
  modal(
    '<img src="/static/logo.svg" width="54" alt=""><h2>' +
      esc(tr("loginTitle")) +
      "</h2>" +
      (user.login ? "<p>" + esc(tr("loginPrompt")) + "</p>" : "") +
      (user.login
        ? '<button class="primary" id="auth">' +
          plane +
          " " +
          esc(tr("loginContinue")) +
          "</button>"
        : "<p>" +
          esc(user.staging ? tr("loginStaging") : tr("loginLocal")) +
          '</p><a class="primary" href="' +
          bot +
          '" target="_blank" rel="noopener">' +
          plane +
          " " +
          esc(tr("openBot")) +
          "</a>"),
  );
  if ($("#auth"))
    $("#auth").onclick = async () => {
      try {
        window.top.location.href = (await api("/api/login", {})).url;
      } catch (e) {
        toast(e.message);
      }
    };
}
function account() {
  if (user.staging) {
    modal(
      "<h2>" +
        esc(tr("profileTitle")) +
        "</h2><p>Telegram ID " +
        esc(user.user) +
        "</p><p>" +
        esc(tr("profileStagingNote")) +
        '</p><button class="plain" id="logout">' +
        icon(LogOut) +
        " " +
        esc(tr("logout")) +
        "</button>",
    );
    $("#logout").onclick = async () => {
      await api("/api/logout", {});
      location.replace("/");
    };
    return;
  }
  location.hash = "profile";
}
async function follow(slug) {
  if (!user.user || user.staging) return login();
  try {
    profile = await api("/api/subscriptions", {
      slug,
      enabled: !subscribed(slug),
    });
    toast(subscribed(slug) ? tr("subAdded") : tr("subRemoved"));
    await load(1);
    $("#latest").dispatchEvent(new Event("refresh"));
  } catch (e) {
    toast(e.message);
    if (slug === "all") account();
  }
}
$("#guide").onclick = async () => {
  try {
    const rules = await api("/api/rules");
    modal(
      '<img src="/static/logo.svg" width="56" alt=""><h2>' +
        esc(tr("rulesTitle")) +
        "</h2>" +
        rules
          .map(
            (x) =>
              "<details><summary>" +
              esc(x.title) +
              "</summary><p>" +
              esc(x.body) +
              "</p></details>",
          )
          .join(""),
    );
  } catch (e) {
    toast(e.message);
  }
};
let selected = 0;
function shareUrl(p) {
  return (
    location.origin +
    "/" +
    encodeURIComponent(p.type) +
    "/" +
    encodeURIComponent(p.key || p.slug)
  );
}
function renderDetailModal(p, source = null, feedIdx = -1, flipDir = 0) {
  const isFeed = feedIdx >= 0 && latest.length > 1;
  feedSheetIndex = isFeed ? feedIdx : -1;
  const notice = subscribed(p.slug);
  const info = [
    [tr("published"), dateLabel(p.published_at, true)],
    [tr("updated"), dateLabel(p.updated_at, true)],
    ["exteraGram", p.min_version ? esc(p.min_version) + "+" : ""],
    [
      tr("views"),
      Number.isSafeInteger(p.views) ? fmtNum(p.views) : "",
    ],
    [tr("inPack"), p.icon_count ? symbols(p.icon_count) : ""],
    [
      state.lang === "en" ? "Settings UI" : "Настройки",
      p.has_settings ? (state.lang === "en" ? "Built-in" : "Есть") : "",
    ],
  ].filter(([, value]) => value);
  const pack = p.type === "icon";
  const caption = [
    p.version && tr("versionPrefix") + esc(shortVersion(p.version)),
    esc(p.author),
  ]
    .filter(Boolean)
    .join(" · ");
  const share = shareUrl(p);
  if (location.pathname !== "/" + p.type + "/" + encodeURIComponent(p.key || p.slug)) {
    history.replaceState(
      null,
      "",
      "/" + p.type + "/" + encodeURIComponent(p.key || p.slug) + location.hash,
    );
  }
  const updates = (p.updates || []).filter((u) => u.changelog || u.version);
  const changelogHtml = updates.length
    ? `<details class="changelog-card">
        <summary>
          <span class="cl-head">${icon(Update, 16)}<strong>${esc(tr("changelogTitle"))}</strong>${updates[0].version ? '<span class="cl-ver">v' + esc(shortVersion(updates[0].version)) + "</span>" : ""}</span>
          <span class="cl-meta">${updates.length > 1 ? '<span class="cl-count">' + updates.length + "</span>" : ""}${icon(ChevronDown, 16)}</span>
        </summary>
        <div class="cl-list">
          ${updates
            .map(
              (u) => `<div class="cl-item">
                <div class="cl-item-head">
                  ${u.version ? '<span class="cl-ver">v' + esc(shortVersion(u.version)) + "</span>" : ""}
                  ${u.date ? dateLabel(u.date, true) : ""}
                </div>
                ${u.changelog ? '<div class="post-text cl-text">' + rich(u.changelog_nodes, u.changelog, true) + "</div>" : ""}
              </div>`,
            )
            .join("")}
        </div>
      </details>`
    : "";
  modal(
    `
    <div class="info-art c${shade(p)} ${pack ? "pack-art" : "gift-art" + giftClass(p)}">
      ${pack ? "" : giftPattern(p)}
      ${isFeed ? '<span class="sheet-counter">' + (feedIdx + 1) + " / " + latest.length + "</span>" : ""}
      ${isFeed ? '<button type="button" class="sheet-nav prev" aria-label="' + esc(tr("prev")) + '">' + icon(ChevronLeft, 20) + '</button><button type="button" class="sheet-nav next" aria-label="' + esc(tr("next")) + '">' + icon(ChevronRight, 20) + "</button>" : ""}
      <div class="gift-model">${emblem(p, true)}${pack || !p.cover ? "" : '<span class="piece">' + icon(Filled, 18) + "</span>"}</div>
      <div class="info-title"><h2>${esc(p.name)}</h2></div>
      ${caption ? "<small>" + caption + "</small>" : ""}
      <button class="copy-link" aria-label="${esc(tr("copyLink"))}" title="${esc(tr("copyLink"))}">${icon(Link, 22)}</button>
    </div>
    <div class="info-body" tabindex="0" role="region" aria-label="${esc(tr("descriptionAria"))}">
      ${p.empty_pack ? "<p>" + esc(tr("transparentIcons")) + "</p>" : ""}
      ${p.description ? '<div class="post-text">' + rich(p.description_nodes, p.description, true) + "</div>" : ""}
      ${p.usage ? "<h3>" + esc(tr("howToUse")) + '</h3><div class="post-text">' + rich(p.usage_nodes, p.usage, true) + "</div>" : ""}
      ${changelogHtml}
      <div class="dates">${info.map(([label, value]) => "<span>" + esc(label) + "<b>" + value + "</b></span>").join("")}</div>
    </div>
    <div class="info-actions">
      ${p.link ? '<a class="primary" target="_blank" rel="noopener" href="' + esc(p.link) + '">' + plane + esc(tr("openInTelegram")) + "</a>" : ""}
      ${p.type === "plugin" ? '<button class="plain" id="follow" aria-label="' + esc(notice ? tr("unsubscribe") : tr("subscribe")) + '">' + icon(notice ? BellRing : Bell, 21) + "<span>" + esc(notice ? tr("unsubscribe") : tr("subscribe")) + "</span></button>" : ""}
    </div>
    <div role="status" class="link-note" hidden>${icon(Link, 21)}<span></span></div>
  `,
    source,
    true,
    isFeed,
  );
  if (flipDir) flipMotion(flipDir);
  if (isFeed) {
    $(".sheet-nav.prev").onclick = () => flipFeed(-1);
    $(".sheet-nav.next").onclick = () => flipFeed(1);
  }
  if ($("#follow"))
    $("#follow").onclick = () => {
      dlg.close();
      follow(p.slug);
    };
  for (const spoiler of dlg.querySelectorAll("button.spoiler"))
    spoiler.onclick = () => {
      const open = spoiler.classList.toggle("revealed");
      spoiler.setAttribute(
        "aria-label",
        open ? tr("hideSpoiler") : tr("showSpoiler"),
      );
    };
  const tgLink = dlg.querySelector(".info-actions a.primary");
  if (tgLink) {
    tgLink.onclick = () => track("plugin_tg_click", p.slug || p.key || "", p.name || "", isFeed ? "feed" : view);
  }
  const copy = $(".copy-link");
  if (copy) {
    const note = $(".link-note");
    let timer;
    copy.onclick = async () => {
      track("plugin_share", p.slug || p.key || "", p.name || "", isFeed ? "feed" : view);
      try {
        await navigator.clipboard.writeText(share);
        note.querySelector("span").textContent = tr("linkCopied");
      } catch {
        const input = document.createElement("input");
        input.readOnly = true;
        input.value = share;
        input.setAttribute("aria-label", tr("linkForCopy"));
        note.querySelector("span").replaceChildren(input);
      }
      note.hidden = false;
      const field = note.querySelector("input");
      if (field) {
        field.focus();
        field.select();
      }
      clearTimeout(timer);
      if (!field) timer = setTimeout(() => (note.hidden = true), 2300);
    };
  }
}
async function openDirect(type, key) {
  const n = ++selected;
  try {
    const p = await api(
      "/api/catalog/" +
        type +
        "/" +
        encodeURIComponent(key) +
        "?lang=" +
        state.lang,
    );
    if (n !== selected || dlg.open) return;
    track("plugin_open", p.slug || p.key || "", p.name || "", "direct");
    renderDetailModal(p, null);
  } catch {
    history.replaceState(null, "", "/" + location.hash);
    toast(tr("pluginNotFound"));
  }
}
async function flipFeed(dir) {
  if (feedSheetIndex < 0 || latest.length <= 1 || !dlg.open) return;
  const nextIndex = (feedSheetIndex + dir + latest.length) % latest.length;
  const item = latest[nextIndex];
  const n = ++selected;
  selectIndex(nextIndex);
  try {
    const p = await api(
      "/api/catalog/" +
        item.type +
        "/" +
        encodeURIComponent(item.key) +
        "?lang=" +
        state.lang,
    );
    if (n !== selected || !dlg.open) return;
    track("plugin_open", p.slug || p.key || "", p.name || "", "feed");
    renderDetailModal(p, null, nextIndex, dir);
  } catch (e) {
    toast(e.message);
  }
}
dlg.addEventListener("sheetflip", (e) => {
  if (e.detail?.dir) flipFeed(e.detail.dir);
});
document.addEventListener("keydown", (e) => {
  if (
    dlg.open &&
    feedSheetIndex >= 0 &&
    ["ArrowLeft", "ArrowRight"].includes(e.key) &&
    !e.altKey &&
    !e.ctrlKey &&
    !e.metaKey
  ) {
    e.preventDefault();
    flipFeed(e.key === "ArrowLeft" ? -1 : 1);
  }
});
async function details(i, collection, source) {
  const item = collection[i],
    n = ++selected;
  let p;
  try {
    p = await api(
      "/api/catalog/" +
        item.type +
        "/" +
        encodeURIComponent(item.key) +
        "?lang=" +
        state.lang,
    );
  } catch (e) {
    toast(e.message);
    return;
  }
  if (
    n !== selected ||
    collection[i] !== item ||
    !source.isConnected ||
    !source.getClientRects().length ||
    dlg.open
  )
    return;
  if (
    collection !== items &&
    (collection !== latest || !source.closest(".current"))
  )
    return;
  track("plugin_open", p.slug || p.key || "", p.name || "", collection === latest ? "feed" : view);
  renderDetailModal(p, source, collection === latest ? Number(i) : -1);
}
function drawCards(from = 0) {
  const html =
    items
      .slice(from)
      .map((p, index) => {
        const i = from + index;
        const categoryList =
          p.type === "icon"
            ? [[tr("iconPack"), Shapes]]
            : p.categories.map((k) => catEntry(k)).filter(Boolean);
        const date = p.updated_at || p.published_at;
        const age = Date.now() - Date.parse(p.published_at);
        return (
          '<article class="card c' +
          shade(p) +
          (p.type === "icon" ? " pack" : giftClass(p)) +
          '"><button class="open" data-id="' +
          i +
          '">' +
          emblem(p) +
          '<span class="meta"><strong>' +
          esc(p.name) +
          "</strong>" +
          (p.version
            ? '<span class="version">' +
              esc(shortVersion(p.version)) +
              "</span>"
            : "") +
          (age >= 0 && age < 86400000
            ? '<span class="version new">' + esc(tr("newBadge")) + "</span>"
            : "") +
          '</span><span class="desc">' +
          (p.description_nodes
            ? rich(p.description_nodes, p.description)
            : esc(
                p.type === "icon" && p.icon_count
                  ? symbols(p.icon_count) +
                      (p.empty_pack ? " · " + tr("transparentShort") : "")
                  : p.description ||
                      (p.type === "icon" ? tr("defaultPackDesc") : ""),
              )) +
          "</span>" +
          '<small class="author-name">' +
          esc(p.author.split(/\|| - /)[0]) +
          "</small>" +
          '<span class="foot"><span class="tags">' +
          categoryList
            .map(
              ([name, g]) =>
                '<span class="chip">' + icon(g, 14) + esc(name) + "</span>",
            )
            .join("") +
          "</span>" +
          '<span class="release-date">' +
          (state.sort === "popular" && Number.isSafeInteger(p.views)
            ? '<span class="view-count" title="' +
              esc(tr("views")) +
              '">' +
              icon(Eye, 15) +
              fmtNum(p.views) +
              "</span>"
            : (p.updated_at ? "<span>" + esc(tr("updatedPrefix")) + "</span>" : "") +
              dateLabel(date)) +
          "</span></span></button>" +
          (p.type === "plugin"
            ? '<button class="notify ' +
              (subscribed(p.slug) ? "on" : "") +
              '" data-sub="' +
              i +
              '" aria-label="' +
              esc(
                (subscribed(p.slug) ? tr("unsubscribeFrom") : tr("subscribeTo")) +
                  p.name,
              ) +
              '">' +
              icon(subscribed(p.slug) ? BellRing : Bell, 19) +
              "</button>"
            : "") +
          "</article>"
        );
      })
      .join("") ||
    '<div class="empty">' +
      icon(Search, 32) +
      "<h2>" +
      esc(state.subscribed && !state.q ? tr("emptySubs") : tr("emptySearch")) +
      '</h2><button class="plain" id="clear">' +
      esc(tr("backToCatalog")) +
      "</button></div>";
  if (from) $("#items").insertAdjacentHTML("beforeend", html);
  else $("#items").innerHTML = html;
  $("#items").className = view;
  if ($("#clear"))
    $("#clear").onclick = () => {
      if (state.subscribed) location.hash = "catalog";
      else {
        state.page = 1;
        search.value = state.q = state.category = "";
        search.dispatchEvent(new Event("input"));
      }
    };
}
$("#items").onclick = (e) => {
  const b = e.target.closest("button");
  if (b?.dataset.id != null) details(b.dataset.id, items, b);
  if (b?.dataset.sub != null) follow(items[b.dataset.sub].slug);
};
let firstPage = 1;
function pager(data) {
  const pages = Math.ceil(data.total / data.limit);
  $("#pages").innerHTML =
    data.total <= 12
      ? ""
      : `
     ${state.page < pages ? '<button id="more" class="plain">' + esc(tr("showMore")) + Math.min(data.limit, data.total - state.page * data.limit) + "</button>" : ""}
     <div class="paging">
       <label><select aria-label="${esc(tr("perPageAria"))}" id="amount">${[12, 24, 48, 96].map((n) => '<option value="' + n + '" ' + (n === state.limit ? "selected" : "") + ">" + esc(tr("perPagePrefix")) + n + "</option>").join("")}</select></label>
       ${pages > 1 ? '<button aria-label="' + esc(tr("prev")) + '" ' + (firstPage === 1 ? "disabled" : "") + ">" + icon(ChevronLeft) + '</button><span aria-live="polite">' + (firstPage === state.page ? state.page : firstPage + "–" + state.page) + esc(tr("ofWord")) + pages + '</span><button aria-label="' + esc(tr("next")) + '" ' + (state.page === pages ? "disabled" : "") + ">" + icon(ChevronRight) + "</button>" : ""}
     </div>`;
  if ($("#more")) $("#more").onclick = () => load(state.page + 1, true);
  enhanceSelects($("#pages"));
  if ($("#amount"))
    $("#amount").onchange = (e) => {
      state.limit = Number(e.target.value);
      load(1);
      $(".tools").scrollIntoView();
    };
  document.querySelectorAll(".paging button").forEach(
    (el, i) =>
      (el.onclick = () => {
        load(i ? state.page + 1 : firstPage - 1);
        $(".tools").scrollIntoView();
      }),
  );
}
async function load(page = state.page, append = false) {
  const n = ++seq;
  try {
    $("#pages").inert = true;
    const data = await api(
      "/api/catalog?" + new URLSearchParams({ ...state, page }),
    );
    if (n !== seq) return;
    state.page = page;
    if (append) {
      const from = items.length;
      const seen = new Set(items.map((item) => item.key));
      items.push(...data.items.filter((item) => !seen.has(item.key)));
      if (items.length > from) drawCards(from);
      pager(data);
      return;
    }
    firstPage = page;
    items = data.items;
    $(".showcase").hidden = !!(state.subscribed || state.q || !latest.length);
    document.body.classList.toggle("compact", $(".showcase").hidden);
    $("#options").classList.toggle(
      "applied",
      !!state.category || state.sort !== "new",
    );
    const previousFocus = document.activeElement.closest(
      "#types button,#filters select",
    );
    $("#types").innerHTML = state.subscribed
      ? '<div class="subs-head"><h2>' +
        esc(tr("subsHeading")) +
        data.total +
        '</h2><label class="subs-all-toggle"><input type="checkbox" id="subs-all-chk" ' +
        (subscribed("all") ? "checked" : "") +
        "><span>" +
        esc(tr("followAllLabel")) +
        "</span></label></div>"
      : [
          ["plugin", Puzzle, tr("pluginsTab")],
          ["icon", Shapes, tr("iconsTab")],
        ]
          .map(
            ([key, g, label]) =>
              '<button aria-pressed="' +
              (state.type === key) +
              '" data-type="' +
              key +
              '">' +
              icon(g, 21) +
              esc(label) +
              " <span>" +
              data.counts[key] +
              "</span></button>",
          )
          .join("");
    if ($("#subs-all-chk"))
      $("#subs-all-chk").onchange = () => follow("all");
    $("#filters").innerHTML =
      (state.type === "plugin"
        ? "<label>" +
          icon(SlidersHorizontal, 17) +
          '<select id="category" aria-label="' +
          esc(tr("categoryAria")) +
          '"><option value="">' +
          esc(tr("allCategories")) +
          "</option>" +
          Object.keys(catIcons)
            .filter(
              (id) =>
                state.category === id ||
                data.categories.some((c) => c.id === id),
            )
            .map(
              (id) =>
                '<option value="' + id + '">' + esc(catName(id)) + "</option>",
            )
            .join("") +
          "</select>" +
          icon(ChevronDown, 15) +
          "</label>"
        : "") +
      "<label>" +
      icon(ArrowDownWideNarrow, 18) +
      '<select id="sort" aria-label="' +
      esc(tr("sortAria")) +
      '"><option value="new">' +
      esc(tr("sortNew")) +
      '</option><option value="popular">' +
      esc(tr("sortPopular")) +
      "</option>" +
      (state.type === "plugin"
        ? '<option value="updated">' + esc(tr("sortUpdated")) + "</option>"
        : "") +
      '<option value="old">' +
      esc(tr("sortOld")) +
      '</option><option value="name">' +
      esc(tr("sortName")) +
      "</option></select>" +
      icon(ChevronDown, 15) +
      '</label><div class="switch">' +
      [
        ["grid", tr("viewGrid"), LayoutGrid],
        ["list", tr("viewList"), List],
      ]
        .map(
          ([key, title, g]) =>
            '<button data-view="' +
            key +
            '" title="' +
            title +
            '" aria-label="' +
            title +
            '" aria-pressed="' +
            (view === key) +
            '">' +
            icon(g, 18) +
            "</button>",
        )
        .join("") +
      "</div>";
    for (const el of document.querySelectorAll("#filters select")) {
      el.value = state[el.id];
      el.onchange = () => {
        state[el.id] = el.value;
        state.page = 1;
        load();
      };
    }
    enhanceSelects($("#filters"));
    document.querySelectorAll(".switch button").forEach(
      (el, i) =>
        (el.onclick = () => {
          view = el.dataset.view;
          $("#items").className = view;
          document
            .querySelectorAll(".switch button")
            .forEach((b) => b.setAttribute("aria-pressed", String(b === el)));
        }),
    );
    drawCards();
    if (previousFocus) {
      const target = previousFocus.id
        ? document.getElementById(previousFocus.id)
        : document.querySelector("#types [aria-pressed=true]");
      target?.focus({ preventScroll: true });
    }
    pager(data);
  } catch (e) {
    if (n === seq) toast(e.message);
  } finally {
    if (n === seq) $("#pages").inert = false;
  }
}
$("#types").onclick = (e) => {
  const type = e.target.closest("button")?.dataset.type;
  if (type) {
    if (type === "icon" && state.sort === "updated") state.sort = "new";
    Object.assign(state, { type, page: 1, category: "" });
    load();
  }
};
$(".search").insertAdjacentHTML("afterbegin", icon(Search, 22));
search.oninput = () => {
  ++seq;
  $("#pages").inert = true;
  state.q = search.value;
  if (window.scrollY > search.getBoundingClientRect().height)
    window.scrollTo(0, 0);
  state.page = 1;
  clearTimeout(debounce);
  debounce = setTimeout(() => {
    if (state.q.trim()) track("search", "", state.q.trim().slice(0, 80), state.type);
    load(1);
  }, 220);
};
document.addEventListener("keydown", (e) => {
  if (
    (e.key === "/" || ((e.ctrlKey || e.metaKey) && e.code === "KeyK")) &&
    !dlg.open &&
    !$("#home").hidden &&
    document.activeElement !== search
  ) {
    e.preventDefault();
    search.focus();
    window.scrollTo(0, 0);
  }
});
function syncStaticTexts() {
  search.placeholder = tr("searchPlaceholder");
  search.setAttribute("aria-label", tr("searchAria"));
  syncFeedButtons();
  const guide = $("#guide");
  if (guide) guide.textContent = tr("rulesTitle");
  const legal = $("#legal-link");
  if (legal) legal.textContent = tr("legalFooter");
  const owner = $("#owner-link");
  if (owner) owner.innerHTML = esc(tr("ownerFooter")) + icon(External, 15);
  const src = $("#source-link");
  if (src) src.innerHTML = esc(tr("sourceFooter")) + icon(External, 15);
  const notice = $('footer a[href="/static/NOTICE.txt"]');
  if (notice) notice.textContent = tr("licenses");
  const botLink = $("footer .bot-link");
  if (botLink) botLink.innerHTML = esc(tr("botFooter")) + icon(External, 15);
  const chanLink = $('footer a[href="https://t.me/exteraPluginsSup"]');
  if (chanLink) chanLink.innerHTML = esc(tr("channelFooter")) + icon(External, 15);
}
let inTelegram = false;
function applyBrowserTheme(mode) {
  const rootEl = document.documentElement;
  rootEl.dataset.theme = mode;
  rootEl.style.colorScheme = mode;
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.content = mode === "light" ? "#f2eef6" : "#0e0d14";
  try {
    localStorage.setItem("extera-theme", mode);
  } catch {}
}
function renderChrome() {
  $("nav").innerHTML = [
    ["catalog", LayoutGrid, tr("navCatalog")],
    ["subscriptions", Bell, tr("navSubs")],
    ["author", Files, tr("navAuthor")],
    ...(user.admin
      ? [["admin", Shield, user.moderator ? tr("navMod") : tr("navAdmin")]]
      : []),
  ]
    .map(
      ([id, g, name]) =>
        '<a href="#' + id + '">' + icon(g, 17) + esc(name) + "</a>",
    )
    .join("");
  $("nav a").insertAdjacentHTML("beforeend", icon(Jump, 15));
  $("nav").insertAdjacentHTML(
    "beforeend",
    '<button class="nav-search">' +
      icon(Search, 21) +
      esc(tr("navSearch")) +
      "</button>",
  );
  $(".nav-search").onclick = async () => {
    if ($("#home").hidden) {
      history.pushState(null, "", "#catalog");
      const loaded = route();
      search.focus({ preventScroll: true });
      await loaded;
    }
    window.scrollTo(0, 0);
    search.focus({ preventScroll: true });
  };
  const nextLang = getLang() === "ru" ? "EN" : "RU";
  const curTheme = document.documentElement.dataset.theme === "light" ? "light" : "dark";
  const themeBtn = inTelegram
    ? ""
    : `<button type="button" class="theme-switch" aria-label="${curTheme === "light" ? "Тёмная тема" : "Светлая тема"}" title="${curTheme === "light" ? "Тёмная тема" : "Светлая тема"}">${icon(curTheme === "light" ? Moon : Sun, 17)}</button>`;
  $(".actions").innerHTML =
    '<a href="#new" class="add" aria-label="' +
    esc(tr("addPlugin")) +
    '">' +
    icon(Plus, 19) +
    "<span>" +
    esc(tr("addPlugin")) +
    '</span></a>' +
    themeBtn +
    '<button type="button" class="lang-switch" aria-label="' +
    esc(tr("langSwitchAria")) +
    '" title="' +
    esc(tr("langSwitchAria")) +
    '">' +
    icon(Globe, 15) +
    "<span>" +
    nextLang +
    '</span></button><button class="primary">' +
    (user.user
      ? icon(User) + esc(tr("profileBtn"))
      : plane +
        esc(tr("loginBtn")) +
        "<span>" +
        esc(tr("loginViaTg")) +
        "</span>") +
    "</button>";
  const themeToggle = $(".actions .theme-switch");
  if (themeToggle) {
    themeToggle.onclick = () => {
      const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
      const run = () => {
        applyBrowserTheme(next);
        renderChrome();
        const page = location.hash.slice(1) || "catalog";
        document.querySelectorAll("nav a").forEach((a) => {
          const current = a.hash === "#" + page;
          a.classList.toggle("active", current);
          if (current) a.setAttribute("aria-current", "page");
          else a.removeAttribute("aria-current");
        });
      };
      if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
        document.startViewTransition(run);
      } else {
        run();
      }
    };
  }
  $(".actions .lang-switch").onclick = async () => {
    const target = getLang() === "ru" ? "en" : "ru";
    track("lang_switch", "", "", target);
    setLang(target);
    state.lang = target;
    syncStaticTexts();
    renderChrome();
    const page = location.hash.slice(1) || "catalog";
    document.querySelectorAll("nav a").forEach((a) => {
      const current = a.hash === "#" + page;
      a.classList.toggle("active", current);
      if (current) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    if (!$("#home").hidden) {
      $(".intro h1").textContent = state.subscribed
        ? tr("subsTitle")
        : "exteraGram Utilities";
      $(".intro p").textContent = state.subscribed
        ? tr("subsSubtitle")
        : tr("subtitle");
      await Promise.all([load(state.page), !state.subscribed && showFeed(feed)]);
    }
  };
  $(".actions .primary").onclick = user.user ? account : login;
  $("nav a").onclick = (e) => {
    if ($("#home").hidden || state.subscribed) return;
    e.preventDefault();
    const tools = $(".tools");
    const header = $(".top").getBoundingClientRect();
    const jump =
      tools.getBoundingClientRect().top <= header.bottom + 2
        ? document.documentElement
        : tools;
    jump.scrollIntoView({
      behavior: matchMedia("(prefers-reduced-motion: reduce)").matches
        ? "auto"
        : "smooth",
    });
  };
}
async function route() {
  const page = location.hash.slice(1) || "catalog";
  track("tab_switch", "", "", page);
  if (page !== "catalog" && (!user.user || user.staging)) {
    history.replaceState(null, "", "/");
    login();
    return route();
  }
  document.querySelectorAll("nav a").forEach((a) => {
    const current = a.hash === "#" + page;
    a.classList.toggle("active", current);
    if (current) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  root.hidden = ["catalog", "subscriptions"].includes(page);
  $("#home").hidden = !root.hidden;
  document.body.classList.toggle("private", !root.hidden);
  root.replaceChildren();
  if (!root.hidden) window.scrollTo(0, 0);
  try {
    if (root.hidden) {
      state.subscribed = page === "subscriptions" ? "1" : "";
      state.page = 1;
      state.sort = "new";
      state.category = state.q = search.value = "";
      state.type = "plugin";
      $(".intro h1").textContent = state.subscribed
        ? tr("subsTitle")
        : "exteraGram Utilities";
      $(".intro p").textContent = state.subscribed
        ? tr("subsSubtitle")
        : tr("subtitle");
      await Promise.all([load(), !state.subscribed && showFeed(feed)]);
      window.scrollTo(0, 0);
    } else if (page === "profile")
      await profilePage(root, user, profile, (updated) => {
        profile = updated;
      });
    else if (page === "groups") await groups(root);
    else if (page === "admin" && user.admin) await admin(root, user.moderator);
    else if (["author", "new"].includes(page))
      await author(root, page === "new" ? "new" : "list");
    else location.hash = "catalog";
  } catch (e) {
    toast(e.message);
    location.hash = "catalog";
  }
}
async function start() {
  const params = new URLSearchParams(location.hash.slice(1));
  const searchParams = new URLSearchParams(location.search);
  const init = params.get("tgWebAppData");
  let startParam = searchParams.get("tgWebAppStartParam") || "";
  if (!startParam && init) {
    startParam = new URLSearchParams(init).get("start_param") || "";
  }
  state.lang = detectLang(init || "");
  syncStaticTexts();
  if (init) {
    inTelegram = true;
    history.replaceState(
      null,
      "",
      startParam === "admin" ? "/#admin" : "/",
    );
    attachTelegram(params, dlg, search);
    try {
      await api("/api/mini", { data: init });
    } catch {
      toast(tr("miniAuthFailed"));
    }
  } else if (startParam === "admin") {
    history.replaceState(null, "", "/#admin");
  }
  if (location.search.includes("login=failed"))
    toast(tr("loginFailed"));
  user = await api("/api/session");
  if (/^[A-Za-z0-9_]{5,32}$/.test(user.bot || "")) {
    bot = "https://t.me/" + user.bot;
    $("footer .bot-link").href = bot;
  }
  if (user.user && !user.staging) profile = await api("/api/profile");
  renderChrome();
  window.onhashchange = route;
  await route();
  const direct = location.pathname.match(/^\/(plugin|icon)\/([^/]+)$/);
  if (direct) {
    try {
      await openDirect(direct[1], decodeURIComponent(direct[2]));
    } catch {
      history.replaceState(null, "", "/" + location.hash);
    }
  }
}
start().catch((e) => toast(e.message));

import("./scene.js").catch(() => $(".sky").classList.add("ready"));
if (!/Mac/.test(navigator.platform)) $("kbd").textContent = "Ctrl K";
