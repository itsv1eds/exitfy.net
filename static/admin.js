import { api, esc, toast } from "./utils.js";
import { groups as renderGroups } from "./groups.js";
import { enhanceSelects, md3Confirm, md3Prompt } from "./md3.js";
import {
  Alert,
  BarChart,
  Bell,
  Calendar,
  Check,
  CheckDouble,
  ChevronLeft,
  ChevronRight,
  CloseCircle,
  Database,
  DeleteBin,
  Edit,
  External,
  Eye,
  FileCopy,
  Files,
  Image as ImageIcon,
  Megaphone,
  Plus,
  Prohibited,
  Puzzle,
  Search,
  SendPlane,
  Settings,
  Shield,
  ThumbDown,
  ThumbUp,
  Time,
  Update,
  UploadCloud,
  User,
  X,
} from "./remix.js";

const ic = ([u, p], s = 16) =>
  `<svg aria-hidden="true" fill="currentColor" width="${s}" height="${s}" viewBox="0 0 ${u} ${u}">${p}</svg>`;

const navGroups = [
  {
    title: "Модерация",
    items: [
      ["overview", "Обзор", BarChart],
      ["queue", "Заявки", Files],
      ["catalog", "Каталог", Puzzle],
    ],
  },
  {
    title: "Сообщество",
    items: [
      ["users", "Пользователи", User],
      ["blocklist", "Чёрный список", Prohibited],
    ],
  },
  {
    title: "Коммуникации",
    items: [
      ["poster", "Постинг", Calendar],
      ["broadcast", "Рассылки", Megaphone],
      ["groups", "Группы (Joinly)", Shield],
    ],
  },
  {
    title: "Система",
    items: [
      ["audit", "Журнал", Time],
      ["preferences", "Уведомления", Bell],
    ],
  },
];

const labels = {
  pending: "На проверке",
  error: "Ошибка",
  scheduled: "Запланировано",
  rejected: "Отклонено",
  approved: "Одобрено",
  published: "Опубликовано",
  rework: "На доработке",
  sent: "Отправлено",
  canceled: "Отменено",
  running: "В процессе",
  completed: "Завершено",
  interrupted: "Прервано",
  deleted: "Удалено",
  failed: "Ошибка",
  new: "Новый плагин",
  update: "Обновление",
  delete: "Удаление",
  unban_appeal: "Апелляция",
  1: "Заблокированы",
  0: "Без блокировки",
};
const statusMeta = {
  pending: ["warn", Time],
  rework: ["warn", Edit],
  approved: ["ok", Check],
  published: ["ok", CheckDouble],
  scheduled: ["accent", Calendar],
  rejected: ["bad", CloseCircle],
  error: ["bad", Alert],
  sent: ["ok", Check],
  completed: ["ok", CheckDouble],
  canceled: ["muted", CloseCircle],
  deleted: ["muted", DeleteBin],
  failed: ["bad", Alert],
  running: ["accent", Time],
};
const typeGlyph = {
  new: Plus,
  update: Update,
  delete: DeleteBin,
  unban_appeal: Alert,
};
const eventLabels = {
  plugin_open: "Открытия карточек",
  plugin_tg_click: "Переходы в Telegram",
  plugin_share: "Копирования ссылок",
  feed_switch: "Переключения ленты",
  tab_switch: "Переходы по разделам",
  search: "Поисковые запросы",
  lang_switch: "Смены языка",
};
const sourceLabels = {
  grid: "Сетка",
  list: "Список",
  feed: "Карусель",
  direct: "Прямая ссылка",
  latest: "Новые",
  updated: "Обновления",
};
const filters = {
  queue: [
    "pending",
    "error",
    "scheduled",
    "rework",
    "approved",
    "rejected",
    "published",
  ],
  users: ["1", "0"],
  poster: ["scheduled", "sent", "canceled", "failed", "deleted"],
};
const sortOptions = {
  catalog: [
    ["published", "По публикации"],
    ["updated", "По обновлению"],
    ["views", "По просмотрам"],
    ["name", "По названию (А–Я)"],
    ["old", "Сначала старые"],
  ],
  users: [
    ["active", "По активности"],
    ["banned_at", "По дате блокировки"],
    ["joined", "По дате регистрации"],
    ["name", "По имени (А–Я)"],
    ["id_desc", "ID ↓ (новые)"],
    ["id_asc", "ID ↑ (старые)"],
  ],
  poster: [
    ["run_at_desc", "По дате отправки ↓"],
    ["run_at_asc", "По дате отправки ↑"],
    ["created_desc", "По созданию ↓"],
  ],
};
const btnStyleLabels = {
  "": "Обычная",
  primary: "Синяя",
  success: "Зелёная",
  danger: "Красная",
};
const cats = {
  appearance: "Внешний вид",
  chats: "Чаты",
  media: "Медиа",
  privacy: "Приватность",
  tools: "Инструменты",
  integrations: "Интеграции",
  fun: "Развлечения",
  libraries: "Библиотеки",
};

const e = (x) => esc(String(x ?? ""));
const label = (x) => e(Object.hasOwn(labels, x) ? labels[x] : x);
const pill = (text, tone = "muted", glyph = null) =>
  `<span class="adm-pill ${tone}">${glyph ? ic(glyph, 12) : ""}${e(text)}</span>`;
const date = (value) =>
  value && !isNaN(Date.parse(value))
    ? new Date(value).toLocaleString("ru-RU")
    : "";
const note = (...xs) => "<small>" + xs.filter(Boolean).join(" · ") + "</small>";
const tgUser = (username, uid) => {
  const parts = [];
  if (username) {
    const clean = String(username).replace(/^@/, "");
    parts.push(
      `<a class="tg-user-link" href="https://t.me/${encodeURIComponent(clean)}" target="_blank" rel="noopener">@${e(clean)}</a>`,
    );
  }
  if (uid != null && String(uid).match(/^\d+$/)) {
    parts.push(
      `<a class="tg-user-link" href="tg://user?id=${e(uid)}">ID ${e(uid)}</a>`,
    );
  }
  return parts.join(" · ");
};
function formatTgHtml(raw) {
  if (raw == null || raw === "") return "";
  const str = String(raw);
  if (!/[<&]/.test(str)) return e(str).replace(/\r?\n/g, "<br>");
  const doc = new DOMParser().parseFromString(str, "text/html");
  const walk = (node) => {
    if (node.nodeType === 3) return e(node.nodeValue || "").replace(/\r?\n/g, "<br>");
    if (node.nodeType !== 1) return "";
    const tag = node.tagName.toLowerCase();
    const inner = [...node.childNodes].map(walk).join("");
    if (tag === "br") return "<br>";
    if (tag === "b" || tag === "strong") return `<b>${inner}</b>`;
    if (tag === "i" || tag === "em") return `<i>${inner}</i>`;
    if (tag === "u" || tag === "ins") return `<u>${inner}</u>`;
    if (tag === "s" || tag === "del" || tag === "strike") return `<s>${inner}</s>`;
    if (tag === "code") return `<code>${inner}</code>`;
    if (tag === "pre") return `<pre>${inner}</pre>`;
    if (tag === "blockquote") return `<blockquote>${inner}</blockquote>`;
    if (tag === "tg-spoiler" || (tag === "span" && node.classList.contains("tg-spoiler"))) {
      return `<span class="adm-spoiler">${inner}</span>`;
    }
    if (tag === "a") {
      const href = (node.getAttribute("href") || "").trim();
      if (/^tg:\/\/user\?id=\d+$/i.test(href)) {
        const uid = href.split("=")[1];
        const label = inner && inner !== uid ? inner : `ID ${e(uid)}`;
        return `<a class="tg-user-link" href="${e(href)}">${label}</a>`;
      }
      if (/^https?:\/\//i.test(href)) {
        return `<a class="tg-user-link" href="${e(href)}" target="_blank" rel="noopener noreferrer">${inner || e(href)}</a>`;
      }
      return inner;
    }
    return inner;
  };
  return [...doc.body.childNodes].map(walk).join("");
}
function plainTgText(raw) {
  if (raw == null || raw === "") return "";
  const str = String(raw);
  if (!/[<&]/.test(str)) return str;
  const doc = new DOMParser().parseFromString(str, "text/html");
  return (doc.body.textContent || "").replace(/\s+/g, " ").trim();
}
function formatActor(actor, actorId) {
  const raw = String(actor || "").trim();
  if (raw) {
    if (raw.includes("<")) return formatTgHtml(raw);
    if (/^\d+$/.test(raw)) return tgUser(null, raw);
    if (/^@?[A-Za-z0-9_]{4,32}$/.test(raw)) return tgUser(raw, null);
    return e(raw);
  }
  if (actorId != null && String(actorId).match(/^\d+$/)) {
    return tgUser(null, actorId);
  }
  return "";
}
function applyBars(container) {
  container.querySelectorAll("[data-w]").forEach((el) => {
    el.style.width = `${el.dataset.w}%`;
  });
  container.querySelectorAll("[data-flex]").forEach((el) => {
    el.style.flex = String(el.dataset.flex);
  });
}
const para = (x) => (x ? "<p>" + formatTgHtml(x) + "</p>" : "");
const reasonInput =
  '<input name="reason" placeholder="Причина блокировки" aria-label="Причина" maxlength="500" required>';
const messageInput =
  '<textarea name="text" placeholder="Текст без разметки" aria-label="Текст без разметки" maxlength="3500" required></textarea>';
const form = (action, fields, idx = "") =>
  `<form data-action="${action}" data-index="${idx}">${fields}</form>`;

function pluginThumb(item, size = "md", mutedBan = false) {
  const cover = item?.cover;
  const valid =
    typeof cover === "string" &&
    (/^\/static\/covers\/[0-9a-f]{64}\.webp$/.test(cover) ||
      /^\/api\/admin\/req-cover\/[^/]+$/.test(cover));
  const glyph = mutedBan ? Prohibited : typeGlyph[item?.type] || Puzzle;
  const fallbackSvg = ic(glyph, size === "lg" ? 24 : size === "sm" ? 17 : 20);
  return `<span class="adm-thumb ${size} ${valid ? "" : "fallback"} ${mutedBan ? "banned" : ""}" aria-hidden="true">${
    valid
      ? `<span class="adm-thumb-fb">${fallbackSvg}</span><img src="${esc(cover)}" alt="" loading="lazy" decoding="async">`
      : fallbackSvg
  }${mutedBan && valid ? `<span class="adm-ban-dot">${ic(Prohibited, 11)}</span>` : ""}</span>`;
}

function queuePreviewCard(x, i) {
  const isUnban = x.type === "unban_appeal";
  const yes = (x.votes || []).filter((v) => v.vote === "yes").length;
  const no = (x.votes || []).filter((v) => v.vote === "no").length;
  const totalVotes = yes + no;
  const yesPct = totalVotes ? Math.round((yes / totalVotes) * 100) : 0;
  const [tone, stIcon] = statusMeta[x.status] || ["muted", Files];
  const summary = plainTgText(
    x.appeal_text || x.description_ru || x.description || x.changelog || "",
  ).slice(0, 150);
  const titleText =
    x.name ||
    (isUnban
      ? x.username
        ? `Апелляция · @${String(x.username).replace(/^@/, "")}`
        : x.user_id
          ? `Апелляция · ID ${x.user_id}`
          : "Апелляция на разбан"
      : x.id);
  const avatarHtml = isUnban
    ? userAvatar(
        { id: x.user_id, username: x.username, banned: x.status === "pending" },
        "md",
      )
    : pluginThumb(x, "md");
  return `
    <article class="adm-req-card" data-open-req="${i}" data-req-id="${e(x.id)}" tabindex="0" role="button">
      <div class="adm-req-head">
        ${avatarHtml}
        <div class="adm-req-title">
          <div class="adm-req-top">
            <div class="adm-pills">
              ${pill(labels[x.type] || x.type, isUnban ? "warn" : "accent", typeGlyph[x.type] || Files)}
              ${pill(labels[x.status] || x.status, tone, stIcon)}
            </div>
          </div>
          <h3>${e(titleText)}${x.version ? ' <span class="adm-ver">v' + e(x.version) + "</span>" : ""}</h3>
          ${note(tgUser(x.username, x.user_id), date(x.submitted_at))}
        </div>
      </div>
      ${summary ? '<p class="adm-snippet">' + e(summary) + "</p>" : ""}
      <div class="adm-req-foot">
        <div class="adm-votes-bar">
          ${
            isUnban
              ? `<span class="adm-media-badge">${ic(Alert, 13)}Обращение пользователя</span>`
              : `<span class="adm-vote-yes">${ic(ThumbUp, 13)}${yes}</span>
                 <span class="adm-vote-no">${ic(ThumbDown, 13)}${no}</span>
                 ${totalVotes ? `<span class="adm-vtrack"><i data-w="${yesPct}"></i></span>` : ""}
                 ${(x.examples || []).length ? `<span class="adm-media-badge" title="Приложены примеры">${ic(ImageIcon, 13)}${x.examples.length}</span>` : ""}`
          }
        </div>
        <span class="adm-open-hint">Открыть ${ic(ChevronRight, 15)}</span>
      </div>
    </article>`;
}

function userAvatar(u, size = "md") {
  const uid = String(u?.id || "");
  const name = String(u?.full_name || u?.first_name || u?.username || uid);
  const initials = (name.replace(/^@/, "").trim().slice(0, 2) || "TG").toUpperCase();
  const valid = /^\d+$/.test(uid);
  return `<span class="adm-avatar ${size} ${u?.banned ? "banned" : ""}" aria-hidden="true"><span class="adm-avatar-fb">${e(initials)}</span>${valid ? `<img src="/api/admin/user-avatar/${e(uid)}" alt="" loading="lazy" decoding="async">` : ""}</span>`;
}

function htmlToolbar(targetId) {
  return `<div class="adm-fmt-bar" data-fmt-for="${e(targetId)}">
    <button type="button" data-wrap="b" title="Жирный"><b>B</b></button>
    <button type="button" data-wrap="i" title="Курсив"><i>I</i></button>
    <button type="button" data-wrap="u" title="Подчёркнутый"><u>U</u></button>
    <button type="button" data-wrap="s" title="Зачёркнутый"><s>S</s></button>
    <button type="button" data-wrap="code" title="Код">&lt;/&gt;</button>
    <button type="button" data-wrap="blockquote" title="Цитата">❝</button>
    <button type="button" data-wrap="tg-spoiler" title="Спойлер">◐</button>
    <button type="button" data-wrap="link" title="Ссылка">🔗</button>
  </div>`;
}

function wireHtmlEditor(scope, textarea, previewEl) {
  const bar = scope.querySelector(`.adm-fmt-bar[data-fmt-for="${textarea.id}"]`);
  const updatePreview = () => {
    if (!previewEl) return;
    const val = textarea.value.trim();
    previewEl.innerHTML = val
      ? `<small>Предпросмотр:</small><div class="adm-pv-box">${formatTgHtml(val)}</div>`
      : "";
  };
  textarea.addEventListener("input", updatePreview);
  updatePreview();
  if (!bar) return updatePreview;
  bar.querySelectorAll("[data-wrap]").forEach((btn) => {
    btn.onclick = async () => {
      const tag = btn.dataset.wrap;
      const start = textarea.selectionStart ?? textarea.value.length;
      const end = textarea.selectionEnd ?? start;
      const sel = textarea.value.slice(start, end);
      let insert;
      if (tag === "link") {
        const url = await md3Prompt({
          title: "Вставить ссылку",
          placeholder: "https://… или tg://…",
          confirmText: "Вставить",
        });
        if (!url) return;
        insert = `<a href="${url.trim()}">${sel || url.trim()}</a>`;
      } else {
        insert = `<${tag}>${sel}</${tag}>`;
      }
      textarea.setRangeText(insert, start, end, "end");
      textarea.focus();
      updatePreview();
    };
  });
  return updatePreview;
}

function renderButtonsBuilder(host, initialRows = []) {
  let rows = Array.isArray(initialRows)
    ? initialRows.map((r) => (Array.isArray(r) ? r.map((b) => ({ ...b })) : []))
    : [];
  const draw = () => {
    host.innerHTML = `
      <div class="adm-bb-head">
        <small>Кнопки под постом (${rows.reduce((s, r) => s + r.length, 0)})</small>
        <button type="button" data-bb-add-row>${ic(Plus, 13)}Добавить ряд</button>
      </div>
      ${rows
        .map(
          (row, ri) => `
        <div class="adm-bb-row">
          ${row
            .map(
              (btn, bi) => `
            <div class="adm-bb-item">
              <input type="text" placeholder="Текст кнопки" value="${e(btn.text || "")}" data-bb-f="text" data-r="${ri}" data-c="${bi}">
              <input type="url" placeholder="https://…" value="${e(btn.url || "")}" data-bb-f="url" data-r="${ri}" data-c="${bi}">
              <select data-bb-f="style" data-r="${ri}" data-c="${bi}">
                ${Object.entries(btnStyleLabels)
                  .map(
                    ([k, lbl]) =>
                      `<option value="${k}" ${(btn.style || "") === k ? "selected" : ""}>${lbl}</option>`,
                  )
                  .join("")}
              </select>
              <button type="button" class="adm-icon-btn" data-bb-del="${ri}:${bi}" aria-label="Удалить кнопку">${ic(X, 13)}</button>
            </div>`,
            )
            .join("")}
          <button type="button" class="adm-bb-add-col" data-bb-add-col="${ri}">${ic(Plus, 12)}В этот ряд</button>
        </div>`,
        )
        .join("")}`;
    host.querySelector("[data-bb-add-row]").onclick = () => {
      rows.push([{ text: "", url: "", style: "" }]);
      draw();
    };
    host.querySelectorAll("[data-bb-add-col]").forEach((b) => {
      b.onclick = () => {
        rows[Number(b.dataset.bbAddCol)].push({ text: "", url: "", style: "" });
        draw();
      };
    });
    host.querySelectorAll("[data-bb-del]").forEach((b) => {
      b.onclick = () => {
        const [r, c] = b.dataset.bbDel.split(":").map(Number);
        rows[r].splice(c, 1);
        if (!rows[r].length) rows.splice(r, 1);
        draw();
      };
    });
    host.querySelectorAll("[data-bb-f]").forEach((inp) => {
      const sync = () => {
        rows[Number(inp.dataset.r)][Number(inp.dataset.c)][inp.dataset.bbF] = inp.value;
      };
      inp.addEventListener("input", sync);
      inp.addEventListener("change", sync);
    });
    enhanceSelects(host);
  };
  draw();
  return {
    get: () =>
      rows
        .map((r) =>
          r
            .filter((b) => (b.text || "").trim() && (b.url || "").trim())
            .map((b) => ({
              text: b.text.trim(),
              url: b.url.trim(),
              ...(b.style ? { style: b.style } : {}),
            })),
        )
        .filter((r) => r.length),
    set: (next) => {
      rows = Array.isArray(next)
        ? next.map((r) => (Array.isArray(r) ? r.map((b) => ({ ...b })) : []))
        : [];
      draw();
    },
  };
}

function card(section, x, i, data) {
  const write = data.writable;
  const heading = (title) => `<h3>${e(title)}</h3>`;
  switch (section) {
    case "catalog":
      return (
        `<div class="adm-req-head">${pluginThumb(x, "md")}<div class="adm-req-title">` +
        note(label(x.status), x.version ? "v" + e(x.version) : "", x.views ? e(x.views) + " просм." : "", date(x.updated_at || x.published_at)) +
        heading(x.name || x.id) +
        note(e(x.id), x.author ? e(x.author.split("|")[0].trim()) : "") +
        `</div></div>` +
        (x.description_ru ? `<p class="adm-snippet">${e(plainTgText(x.description_ru).slice(0, 140))}</p>` : "") +
        (write
          ? form(
              "category",
              '<div class="adm-cat-grid">' +
                data.categories
                  .map(
                    (k) =>
                      `<label class="adm-cat-chip"><input type="checkbox" name="categories" value="${e(k)}" ${x.categories.includes(k) ? "checked" : ""}><span>${e(cats[k])}</span></label>`,
                  )
                  .join("") +
                `</div><div class="adm-card-actions"><button type="submit">${ic(Check, 15)}Сохранить категории</button><button type="button" data-cat-edit="${i}">${ic(Edit, 15)}Редактировать</button>${x.link ? `<a class="adm-link-btn" href="${e(x.link)}" target="_blank" rel="noopener">${ic(External, 14)}Пост</a>` : ""}</div>`,
              i,
            )
          : para(x.categories.map((k) => cats[k]).join(", ")))
      );
    case "users": {
      const displayName = x.full_name || x.first_name || (x.username ? "@" + x.username : x.id);
      const extraEntries = Object.entries(x.extra || {});
      return (
        `<div class="adm-req-head">${userAvatar(x, "md")}<div class="adm-req-title">` +
        `<div class="adm-pills">${pill(x.banned ? "Заблокирован" : "Активен", x.banned ? "bad" : "ok", x.banned ? Prohibited : Check)}${pill(x.language || "ru", "muted")}${x.broadcast_enabled === false ? pill("Без рассылок", "warn") : ""}</div>` +
        `<h3>${e(displayName)}</h3>` +
        note(tgUser(x.username, x.id)) +
        `</div></div>` +
        `<div class="adm-user-meta">` +
        (x.banned && x.banned_at ? `<span>Заблокирован: <b>${date(x.banned_at)}</b></span>` : "") +
        (x.created_at ? `<span>Присоединился: <b>${date(x.created_at)}</b></span>` : "") +
        (x.last_seen_at ? `<span>Активность: <b>${date(x.last_seen_at)}</b></span>` : "") +
        (x.rules_read_at ? `<span>Правила: <b>${date(x.rules_read_at)}</b></span>` : "") +
        (x.quiz_passed_at ? `<span>Тест: <b>${date(x.quiz_passed_at)}</b></span>` : "") +
        `<span>Подписок: <b>${e(x.subscriptions_count || 0)}</b> · Заявок: <b>${e(x.requests_count || 0)}</b></span>` +
        `</div>` +
        (x.ban_reason ? `<div class="adm-bl-reason">${ic(Alert, 14)}<span>${formatTgHtml(x.ban_reason)}</span></div>` : "") +
        (extraEntries.length
          ? `<details class="adm-more"><summary>Доп. данные (${extraEntries.length})</summary><div class="adm-extra-kv">${extraEntries
              .map(([k, v]) => `<div><small>${e(k)}</small><span>${e(v)}</span></div>`)
              .join("")}</div></details>`
          : "") +
        (write
          ? form(
              "ban",
              x.banned
                ? `<div class="adm-card-actions"><button type="submit">${ic(Check, 15)}Разблокировать</button><button type="button" class="adm-btn-bad" data-user-del="${i}">${ic(DeleteBin, 14)}Удалить данные</button></div>`
                : reasonInput + `<div class="adm-card-actions"><button type="submit" class="adm-btn-bad">${ic(Prohibited, 15)}Заблокировать</button><button type="button" class="adm-btn-muted" data-user-del="${i}">${ic(DeleteBin, 14)}Удалить данные</button></div>`,
              i,
            )
          : "")
      );
    }
    case "poster": {
      const ch = data.channels.find((c) => c.chat_id === x.chat_id);
      const btns = Array.isArray(x.buttons) ? x.buttons.flat() : [];
      return (
        `<div class="adm-pills">${pill(labels[x.status] || x.status, (statusMeta[x.status] || ["muted"])[0], (statusMeta[x.status] || [null, Calendar])[1])}${x.repeat_days ? pill("Повтор: " + x.repeat_days + " дн.", "accent") : ""}${x.delete_after_minutes ? pill("Удаление: " + x.delete_after_minutes + " мин.", "warn") : ""}${x.media_count ? pill("Медиа: " + x.media_count, "muted") : ""}</div>` +
        note(date(x.run_at), ch?.username ? "@" + e(ch.username) : "") +
        heading(ch?.title || x.chat_id) +
        para(x.text) +
        (btns.length
          ? `<div class="adm-pv-btns">${btns.map((b) => `<span class="adm-pill ${b.style === "danger" ? "bad" : b.style === "success" ? "ok" : "accent"}">${e(b.text)}</span>`).join("")}</div>`
          : "") +
        (x.error ? `<div class="adm-bl-reason">${ic(Alert, 14)}<span>${e(x.error)}</span></div>` : "") +
        (write
          ? `<div class="adm-card-actions">
              ${["scheduled", "sent"].includes(x.status) ? `<button type="button" data-post-edit="${i}">${ic(Edit, 14)}Редактировать</button>` : ""}
              ${x.status === "scheduled" ? `<button type="button" class="adm-btn-ok" data-post-now="${i}">${ic(SendPlane, 14)}Отправить сейчас</button>` : ""}
              ${x.status === "scheduled" ? `<button type="button" class="adm-btn-bad" data-post-cancel="${i}">${ic(CloseCircle, 14)}Отменить</button>` : ""}
              ${x.status === "sent" ? `<button type="button" class="adm-btn-bad" data-post-del="${i}">${ic(DeleteBin, 14)}Удалить из канала</button>` : ""}
              <button type="button" class="adm-btn-muted" data-post-clone="${i}">${ic(FileCopy, 14)}Повторить</button>
            </div>`
          : "")
      );
    }
    case "broadcast": {
      const pct = x.total ? Math.min(100, Math.round(((x.sent || 0) / x.total) * 100)) : 0;
      return (
        `<div class="adm-pills">${pill(labels[x.status] || x.status, (statusMeta[x.status] || ["muted"])[0], Megaphone)}${pill(x.kind === "all" ? "Все пользователи" : "Модераторы", "muted")}</div>` +
        `<div class="adm-bc-meta">${note(date(x.created_at), formatActor(x.actor, x.actor_id))}</div>` +
        `<div class="adm-bc-stats">${note("Доставлено " + e(x.sent) + " из " + e(x.total) + " (" + pct + "%)", "Ошибок " + e(x.failed))}</div>` +
        `<div class="adm-bc-track"><i data-w="${pct}"></i></div>` +
        (x.text
          ? `<details class="adm-more"><summary>Показать сообщение рассылки</summary><div class="adm-pv-box">${formatTgHtml(x.text)}</div><button type="button" class="adm-bc-reuse" data-bc-reuse="${i}">${ic(FileCopy, 13)}Подставить в форму</button></details>`
          : "")
      );
    }
    case "audit": {
      const actorHtml = formatActor(x.actor, x.actor_id);
      const showId = x.actor_id && !String(x.actor || "").includes(String(x.actor_id));
      return (
        note(date(x.created_at)) +
        heading(x.event) +
        note(actorHtml, showId ? tgUser(null, x.actor_id) : "", e(x.request_id))
      );
    }
  }
}

function composer(section, data) {
  if (!data.writable) return "";
  if (section === "poster") {
    const chList = data.channels || [];
    return `
      <details class="adm-composer adm-ch-manager">
        <summary>${ic(Settings, 16)} Каналы (${chList.length}) — добавить или отключить</summary>
        <div class="adm-ch-body">
          ${form(
            "poster_channel_add",
            `<input name="channel" placeholder="@channel или -1001234567890" required><button type="submit">${ic(Plus, 14)}Подключить</button>`,
          )}
          <div class="adm-ch-list">
            ${chList
              .map(
                (c) =>
                  `<div class="adm-ch-row"><div><strong>${e(c.title)}</strong><small>${c.username ? "@" + e(c.username) + " · " : ""}ID ${e(c.chat_id)}</small></div><button type="button" class="adm-btn-bad" data-ch-del="${e(c.chat_id)}">${ic(DeleteBin, 13)}</button></div>`,
              )
              .join("") || "<small>Нет подключённых каналов</small>"}
          </div>
        </div>
      </details>
      ${
        chList.length
          ? `<article class="adm-composer">
              <h3>${ic(Calendar, 18)} Новый пост</h3>
              <form data-action="schedule" data-index="" id="adm-poster-form">
                <select name="channel" aria-label="Канал">
                  ${chList.map((c) => `<option value="${e(c.chat_id)}">${e(c.title)}</option>`).join("")}
                </select>
                <div class="adm-row-grid">
                  <label>Местное время <input type="datetime-local" name="run_at"></label>
                  <label>Повтор (дней) <input name="repeat_days" type="number" min="0" max="365" value="0"></label>
                  <label>Автоудаление (мин) <input name="delete_after_minutes" type="number" min="0" max="2879" value="0"></label>
                </div>
                ${htmlToolbar("adm-poster-text")}
                <textarea id="adm-poster-text" name="text" placeholder="Текст поста (поддерживается Telegram HTML)" maxlength="4096" rows="5" required></textarea>
                <div id="adm-poster-preview" class="adm-pv-wrap"></div>
                <div id="adm-poster-bb" class="adm-bb-wrap"></div>
                <div class="adm-card-actions">
                  <button type="submit" name="mode" value="schedule">${ic(Calendar, 15)}Запланировать</button>
                  <button type="submit" name="mode" value="now" class="adm-btn-ok">${ic(SendPlane, 15)}Отправить сейчас</button>
                </div>
              </form>
            </article>`
          : ""
      }`;
  }
  if (section === "broadcast")
    return `
      <article class="adm-composer">
        <h3>${ic(Megaphone, 18)} Новая рассылка</h3>
        <form data-action="broadcast" data-index="" id="adm-bc-form">
          <select name="kind" aria-label="Получатели">
            <option value="moderation">Модераторы</option>
            <option value="all">Все подписавшиеся на рассылку</option>
          </select>
          ${htmlToolbar("adm-bc-text")}
          <textarea id="adm-bc-text" name="text" placeholder="Текст рассылки (поддерживается Telegram HTML)" maxlength="4096" rows="5" required></textarea>
          <div id="adm-bc-preview" class="adm-pv-wrap"></div>
          <button type="submit">${ic(SendPlane, 15)}Начать рассылку</button>
        </form>
      </article>`;
  return "";
}

export async function admin(root, limited = false) {
  root.innerHTML = `
    <section class="adm-shell">
      <aside class="adm-sidebar">
        <div class="adm-brand">
          <span class="adm-brand-ico">${ic(Shield, 18)}</span>
          <div>
            <h1>${limited ? "Модерация" : "Управление"}</h1>
            <span class="adm-mode">…</span>
          </div>
        </div>
        <div class="adm-nav" role="navigation" aria-label="Разделы админки"></div>
      </aside>
      <div class="adm-main">
        <div class="adm-body"></div>
      </div>
      <div class="adm-modal-host"></div>
    </section>
  `;
  const nav = root.querySelector(".adm-nav"),
    body = root.querySelector(".adm-body"),
    modalHost = root.querySelector(".adm-modal-host"),
    modeBadge = root.querySelector(".adm-mode");
  let section = "overview",
    q = "",
    filter = "",
    sort = "",
    page = 0,
    seq = 0,
    blQuery = "",
    blSort = "blocked_desc",
    pendingCount = 0,
    tplCache = null,
    lastOpenedId = null,
    activeQueueData = null,
    activeQueueIdx = -1,
    activeReload = null;

  const ac = new AbortController();
  root.addEventListener(
    "error",
    (ev) => {
      const img = ev.target;
      if (img?.tagName === "IMG") {
        const thumb = img.closest(".adm-thumb");
        if (thumb) {
          thumb.classList.add("fallback");
          img.remove();
          return;
        }
        const av = img.closest(".adm-avatar");
        if (av) {
          img.remove();
        }
      }
    },
    { capture: true, signal: ac.signal },
  );
  root.addEventListener(
    "click",
    (ev) => {
      if (ev.target.closest("a.tg-user-link")) ev.stopPropagation();
    },
    { signal: ac.signal },
  );
  window.addEventListener(
    "hashchange",
    () => {
      if (location.hash !== "#admin") ac.abort();
    },
    { signal: ac.signal },
  );

  function armButton(btn, fn) {
    if (btn.dataset.armed === "1") {
      clearTimeout(Number(btn.dataset.armTimer || 0));
      btn.dataset.armed = "";
      btn.classList.remove("armed");
      fn();
      return;
    }
    const orig = btn.innerHTML;
    btn.dataset.armed = "1";
    btn.classList.add("armed");
    btn.textContent = "Точно?";
    btn.dataset.armTimer = String(
      setTimeout(() => {
        if (!btn.isConnected) return;
        btn.dataset.armed = "";
        btn.classList.remove("armed");
        btn.innerHTML = orig;
      }, 3000),
    );
  }

  function renderSkeleton(sec) {
    if (sec === "overview") {
      return `
        <div class="adm-kpis">
          ${Array(4).fill('<div class="adm-skel-card"><span class="adm-skel adm-skel-ico"></span><span class="adm-skel adm-skel-num"></span><span class="adm-skel adm-skel-lbl"></span></div>').join("")}
        </div>
        <div class="adm-analytics-grid">
          <div class="adm-skel-card adm-skel-tall"><span class="adm-skel adm-skel-ttl"></span><span class="adm-skel adm-skel-chart"></span></div>
          <div class="adm-skel-card adm-skel-tall"><span class="adm-skel adm-skel-ttl"></span><span class="adm-skel adm-skel-chart"></span></div>
        </div>`;
    }
    return `<div class="adm-list">${Array(6)
      .fill(
        '<div class="adm-skel-card"><div class="adm-skel-row"><span class="adm-skel adm-skel-av"></span><div class="adm-skel-col"><span class="adm-skel adm-skel-w60"></span><span class="adm-skel adm-skel-w40"></span></div></div><span class="adm-skel adm-skel-w92"></span><span class="adm-skel adm-skel-w72"></span></div>',
      )
      .join("")}</div>`;
  }

  function renderDailyChart(daily) {
    const days = Array.isArray(daily) ? daily : [];
    const maxVal = Math.max(
      1,
      ...days.map((d) => Math.max(d.opens || 0, d.tg_clicks || 0)),
    );
    const totalSum = days.reduce((s, d) => s + (d.total || 0), 0);
    if (!days.length || totalSum === 0) {
      return '<div class="adm-chart-empty"><small>Нет событий за последние 7 дней</small></div>';
    }
    const W = 560,
      H = 152,
      padL = 34,
      padR = 12,
      padT = 12,
      baseY = 124;
    const plotW = W - padL - padR;
    const plotH = baseY - padT;
    const slotW = plotW / days.length;
    const midVal = Math.round(maxVal / 2);
    const bars = days
      .map((d, i) => {
        const cx = padL + slotW * (i + 0.5);
        const hOpen = Math.max(
          d.opens ? 4 : 0,
          Math.round(((d.opens || 0) / maxVal) * plotH),
        );
        const hTg = Math.max(
          d.tg_clicks ? 4 : 0,
          Math.round(((d.tg_clicks || 0) / maxVal) * plotH),
        );
        const dt = new Date(d.day + "T00:00:00Z");
        const lbl = isNaN(dt)
          ? d.day.slice(5)
          : dt.toLocaleDateString("ru-RU", {
              weekday: "short",
              day: "numeric",
              timeZone: "UTC",
            });
        const isToday = i === days.length - 1;
        return `
          <g class="adm-chart-col" data-day="${e(lbl)}" data-opens="${e(d.opens)}" data-tg="${e(d.tg_clicks)}" data-total="${e(d.total)}" tabindex="0">
            <rect class="adm-chart-hit" x="${(padL + slotW * i).toFixed(1)}" y="${padT}" width="${slotW.toFixed(1)}" height="${plotH + 24}" rx="8" />
            <rect class="adm-bar-open" x="${(cx - 15).toFixed(1)}" y="${baseY - hOpen}" width="13" height="${hOpen}" rx="4" />
            <rect class="adm-bar-tg" x="${(cx + 2).toFixed(1)}" y="${baseY - hTg}" width="13" height="${hTg}" rx="4" />
            <text x="${cx.toFixed(1)}" y="${H - 6}" text-anchor="middle" class="adm-chart-lbl ${isToday ? "today" : ""}">${e(lbl)}</text>
          </g>`;
      })
      .join("");
    return `
      <div class="adm-chart-wrap">
        <div class="adm-chart-legend">
          <span><i class="adm-dot accent"></i>Открытия</span>
          <span><i class="adm-dot ok"></i>Переходы в TG</span>
        </div>
        <svg class="adm-chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Активность за 7 дней">
          <line x1="${padL}" y1="${padT}" x2="${W - padR}" y2="${padT}" class="adm-chart-grid" />
          <line x1="${padL}" y1="${padT + plotH / 2}" x2="${W - padR}" y2="${padT + plotH / 2}" class="adm-chart-grid" />
          <line x1="${padL}" y1="${baseY}" x2="${W - padR}" y2="${baseY}" class="adm-chart-base" />
          <text x="${padL - 6}" y="${padT + 4}" text-anchor="end" class="adm-chart-y">${maxVal}</text>
          <text x="${padL - 6}" y="${padT + plotH / 2 + 4}" text-anchor="end" class="adm-chart-y">${midVal}</text>
          <text x="${padL - 6}" y="${baseY + 4}" text-anchor="end" class="adm-chart-y">0</text>
          ${bars}
        </svg>
        <div class="adm-chart-tip" hidden></div>
      </div>`;
  }

  async function getTemplates() {
    if (tplCache) return tplCache;
    try {
      tplCache = await api("/api/admin/templates");
    } catch {
      tplCache = {
        reject: [],
        approve: [],
        update_reject: [],
        update_approve: [],
      };
    }
    return tplCache;
  }

  function closeLightbox() {
    const lb = modalHost.querySelector(".adm-lightbox");
    if (lb) {
      lb.querySelectorAll("video").forEach((v) => {
        v.pause();
        v.removeAttribute("src");
      });
      lb.remove();
      return true;
    }
    return false;
  }

  function openLightbox(item, startIdx) {
    const examples = item.examples || [];
    if (!examples.length) return;
    closeLightbox();
    let cur = Math.max(0, Math.min(startIdx, examples.length - 1));
    const lb = document.createElement("div");
    lb.className = "adm-lightbox";
    lb.setAttribute("role", "dialog");
    lb.setAttribute("aria-modal", "true");
    lb.setAttribute("aria-label", "Просмотр примера");
    const draw = () => {
      const ex = examples[cur];
      const url = `/api/admin/media/${encodeURIComponent(item.id)}/${ex.idx}`;
      lb.innerHTML = `
        <div class="adm-lb-bar">
          <span class="adm-lb-cnt">${cur + 1} / ${examples.length}</span>
          <div class="adm-lb-tools">
            <a class="adm-icon-btn" href="${url}" target="_blank" rel="noopener" aria-label="Открыть оригинал" title="Открыть оригинал">${ic(External, 16)}</a>
            <button type="button" class="adm-close" id="adm-lb-close" aria-label="Закрыть просмотр">${ic(X, 18)}</button>
          </div>
        </div>
        <div class="adm-lb-stage">
          ${examples.length > 1 ? `<button type="button" class="adm-lb-nav prev" id="adm-lb-prev" aria-label="Предыдущий">${ic(ChevronLeft, 20)}</button>` : ""}
          ${
            ex.type === "video"
              ? `<video class="adm-lb-media" src="${url}" controls autoplay playsinline></video>`
              : `<img class="adm-lb-media" src="${url}" alt="Пример работы" id="adm-lb-img" />`
          }
          ${examples.length > 1 ? `<button type="button" class="adm-lb-nav next" id="adm-lb-next" aria-label="Следующий">${ic(ChevronRight, 20)}</button>` : ""}
        </div>`;
      lb.querySelector("#adm-lb-close").onclick = closeLightbox;
      const img = lb.querySelector("#adm-lb-img");
      if (img) img.onclick = () => img.classList.toggle("zoomed");
      const prev = lb.querySelector("#adm-lb-prev");
      const next = lb.querySelector("#adm-lb-next");
      if (prev)
        prev.onclick = () => {
          cur = (cur - 1 + examples.length) % examples.length;
          draw();
        };
      if (next)
        next.onclick = () => {
          cur = (cur + 1) % examples.length;
          draw();
        };
    };
    lb.onclick = (ev) => {
      if (ev.target === lb || ev.target.classList.contains("adm-lb-stage"))
        closeLightbox();
    };
    modalHost.appendChild(lb);
    draw();
  }

  function openCatalogEditor(item, categoriesList, reload) {
    document.body.classList.add("adm-modal-open");
    modalHost.innerHTML = `
      <div class="adm-backdrop" data-close>
        <div class="adm-drawer adm-sheet-modal" role="dialog" aria-modal="true" aria-label="${e(item.name || item.id)}">
          <div class="md3-handle adm-sheet-handle"></div>
          <div class="adm-modal-head">
            <div class="adm-drawer-id">
              ${pluginThumb(item, "lg")}
              <div class="adm-modal-title">
                <div class="adm-pills">${pill(label(item.status), "ok")}${pill(item.id, "muted")}</div>
                <h2>${e(item.name || item.id)}</h2>
              </div>
            </div>
            <button type="button" class="adm-icon-btn adm-close" data-close aria-label="Закрыть">${ic(X, 18)}</button>
          </div>
          <div class="adm-seg-tabs" role="tablist" aria-label="Разделы редактора">
            <button type="button" role="tab" data-ed-tab="main" aria-selected="true">Основное</button>
            <button type="button" role="tab" data-ed-tab="ru" aria-selected="false">RU</button>
            <button type="button" role="tab" data-ed-tab="en" aria-selected="false">EN</button>
            <button type="button" role="tab" data-ed-tab="danger" aria-selected="false">Удаление</button>
          </div>
          <div class="adm-modal-body adm-sheet-body">
            <form id="adm-cat-edit-form" class="adm-edit-form">
              <div class="adm-ed-panel" data-ed-panel="main">
                <div class="adm-row-grid">
                  <label>Название (RU) <input name="name" value="${e(item.name || "")}" required maxlength="120"></label>
                  <label>Название (EN) <input name="name_en" value="${e(item.name_en || "")}" maxlength="120"></label>
                </div>
                <div class="adm-row-grid">
                  <label>Автор <input name="author" value="${e(item.author || "")}" maxlength="200"></label>
                  <label>Версия <input name="version" value="${e(item.version || "")}" maxlength="60"></label>
                  <label>Мин. exteraGram <input name="min_version" value="${e(item.min_version || "")}" maxlength="40"></label>
                </div>
                <label class="adm-pref-row"><span>Есть настройки UI</span><input type="checkbox" name="has_ui_settings" ${item.has_ui_settings ? "checked" : ""}></label>
                <div class="adm-ed-group">
                  <small>Категории (1–3)</small>
                  <div class="adm-cat-grid">
                    ${categoriesList
                      .map(
                        (k) =>
                          `<label class="adm-cat-chip"><input type="checkbox" name="categories" value="${e(k)}" ${(item.categories || []).includes(k) ? "checked" : ""}><span>${e(cats[k])}</span></label>`,
                      )
                      .join("")}
                  </div>
                </div>
                ${item.has_channel_post ? `<label class="adm-pref-row"><span>Обновить текст поста в канале</span><input type="checkbox" name="sync_channel"></label>` : ""}
              </div>
              <div class="adm-ed-panel" data-ed-panel="ru" hidden>
                <label>Описание (RU) <textarea name="description_ru" rows="6" maxlength="3500">${e(item.description_ru || "")}</textarea></label>
                <label>Использование (RU) <textarea name="usage_ru" rows="6" maxlength="3500">${e(item.usage_ru || "")}</textarea></label>
              </div>
              <div class="adm-ed-panel" data-ed-panel="en" hidden>
                <label>Описание (EN) <textarea name="description_en" rows="6" maxlength="3500">${e(item.description_en || "")}</textarea></label>
                <label>Использование (EN) <textarea name="usage_en" rows="6" maxlength="3500">${e(item.usage_en || "")}</textarea></label>
              </div>
            </form>
            <div class="adm-ed-panel" data-ed-panel="danger" hidden>
              <div class="adm-block warn adm-danger-zone">
                <h4>Удаление плагина из каталога</h4>
                <small>Пост будет удалён из канала и каталога, автор получит уведомление с указанной причиной.</small>
                <form id="adm-cat-del-form">
                  <input name="reason" placeholder="Причина удаления (уведомит автора)" maxlength="500" required>
                  <button type="submit" class="adm-btn-bad">${ic(DeleteBin, 15)}Удалить из каталога</button>
                </form>
              </div>
            </div>
          </div>
          <div class="adm-modal-foot">
            <button type="button" class="adm-btn-muted" data-close>Отмена</button>
            <button type="submit" form="adm-cat-edit-form" class="adm-btn-primary">${ic(Check, 15)}Сохранить изменения</button>
          </div>
        </div>
      </div>`;
    modalHost.querySelectorAll("[data-close]").forEach((el) => {
      el.onclick = (ev) => {
        if (ev.target === el || el.tagName === "BUTTON") closeModal();
      };
    });
    const footEl = modalHost.querySelector(".adm-modal-foot");
    modalHost.querySelectorAll("[data-ed-tab]").forEach((tabBtn) => {
      tabBtn.onclick = () => {
        const key = tabBtn.dataset.edTab;
        modalHost.querySelectorAll("[data-ed-tab]").forEach((b) =>
          b.setAttribute("aria-selected", String(b === tabBtn)),
        );
        modalHost.querySelectorAll("[data-ed-panel]").forEach((p) => {
          p.hidden = p.dataset.edPanel !== key;
        });
        if (footEl) footEl.hidden = key === "danger";
      };
    });
    const ef = modalHost.querySelector("#adm-cat-edit-form");
    ef.onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ef);
      const selectedCats = fd.getAll("categories");
      if (!selectedCats.length || selectedCats.length > 3)
        return toast("Выберите от одной до трёх категорий");
      const btn = modalHost.querySelector('button[form="adm-cat-edit-form"]');
      if (btn) btn.disabled = true;
      try {
        const res = await api("/api/admin/catalog_edit", {
          id: item.id,
          rev: item.rev,
          name: fd.get("name"),
          name_en: fd.get("name_en"),
          author: fd.get("author"),
          version: fd.get("version"),
          min_version: fd.get("min_version"),
          has_ui_settings: ef.elements.has_ui_settings.checked,
          description_ru: fd.get("description_ru"),
          description_en: fd.get("description_en"),
          usage_ru: fd.get("usage_ru"),
          usage_en: fd.get("usage_en"),
          categories: selectedCats,
          sync_channel: Boolean(ef.elements.sync_channel?.checked),
        });
        toast(res.message);
        closeModal();
        await reload();
      } catch (err) {
        toast(err.message);
        if (btn) btn.disabled = false;
      }
    };
    const df = modalHost.querySelector("#adm-cat-del-form");
    const dbBtn = df.querySelector('button[type="submit"]');
    df.onsubmit = (ev) => {
      ev.preventDefault();
      const reason = new FormData(df).get("reason");
      if (!String(reason || "").trim()) return toast("Укажите причину удаления");
      armButton(dbBtn, async () => {
        dbBtn.disabled = true;
        try {
          const res = await api("/api/admin/catalog_delete", {
            id: item.id,
            reason,
            confirm: item.id,
          });
          toast(res.message);
          closeModal();
          await reload();
        } catch (err) {
          toast(err.message);
          dbBtn.disabled = false;
        }
      });
    };
  }

  function openPostEditor(post, reload) {
    document.body.classList.add("adm-modal-open");
    const dtLocal =
      post.status === "scheduled" && post.run_at && !isNaN(Date.parse(post.run_at))
        ? new Date(Date.parse(post.run_at) - new Date().getTimezoneOffset() * 60000)
            .toISOString()
            .slice(0, 16)
        : "";
    modalHost.innerHTML = `
      <div class="adm-backdrop" data-close>
        <div class="adm-drawer adm-sheet-modal" role="dialog" aria-modal="true" aria-label="Редактор поста">
          <div class="md3-handle adm-sheet-handle"></div>
          <div class="adm-modal-head">
            <div class="adm-modal-title">
              <div class="adm-pills">${pill(labels[post.status] || post.status, "accent")}</div>
              <h2>Редактировать пост</h2>
            </div>
            <button type="button" class="adm-icon-btn adm-close" data-close aria-label="Закрыть">${ic(X, 18)}</button>
          </div>
          <div class="adm-modal-body adm-sheet-body">
            <form id="adm-post-edit-form" class="adm-edit-form">
              ${
                post.status === "scheduled"
                  ? `<div class="adm-row-grid">
                      <label>Местное время <input type="datetime-local" name="run_at" value="${e(dtLocal)}"></label>
                      <label>Повтор (дней) <input type="number" name="repeat_days" min="0" max="365" value="${e(post.repeat_days || 0)}"></label>
                      <label>Автоудаление (мин) <input type="number" name="delete_after_minutes" min="0" max="2879" value="${e(post.delete_after_minutes || 0)}"></label>
                    </div>`
                  : ""
              }
              ${htmlToolbar("adm-post-edit-text")}
              <textarea id="adm-post-edit-text" name="text" rows="6" maxlength="4096" required>${e(post.text || "")}</textarea>
              <div id="adm-post-edit-preview" class="adm-pv-wrap"></div>
              <div id="adm-post-edit-bb" class="adm-bb-wrap"></div>
            </form>
          </div>
          <div class="adm-modal-foot">
            <button type="button" class="adm-btn-muted" data-close>Отмена</button>
            <button type="submit" form="adm-post-edit-form" class="adm-btn-primary">${ic(Check, 15)}Сохранить пост</button>
          </div>
        </div>
      </div>`;
    modalHost.querySelectorAll("[data-close]").forEach((el) => {
      el.onclick = (ev) => {
        if (ev.target === el || el.tagName === "BUTTON") closeModal();
      };
    });
    const ef = modalHost.querySelector("#adm-post-edit-form");
    wireHtmlEditor(
      ef,
      ef.querySelector("#adm-post-edit-text"),
      ef.querySelector("#adm-post-edit-preview"),
    );
    const bb = renderButtonsBuilder(
      ef.querySelector("#adm-post-edit-bb"),
      post.buttons || [],
    );
    ef.onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ef);
      const btn = modalHost.querySelector('button[form="adm-post-edit-form"]');
      if (btn) btn.disabled = true;
      try {
        const body = {
          id: post.id,
          rev: post.rev,
          text: fd.get("text"),
          buttons: bb.get(),
        };
        if (post.status === "scheduled" && fd.get("run_at")) {
          body.run_at = new Date(fd.get("run_at")).toISOString();
          body.repeat_days = Number(fd.get("repeat_days") || 0);
          body.delete_after_minutes = Number(fd.get("delete_after_minutes") || 0);
        }
        const res = await api("/api/admin/poster_edit", body);
        toast(res.message);
        closeModal();
        await reload();
      } catch (err) {
        toast(err.message);
        if (btn) btn.disabled = false;
      }
    };
  }

  function openBlocklistEditor(obj, reload) {
    document.body.classList.add("adm-modal-open");
    modalHost.innerHTML = `
      <div class="adm-backdrop" data-close>
        <div class="adm-drawer adm-sheet-modal" role="dialog" aria-modal="true" aria-label="${e(obj.name || obj.slug)}">
          <div class="md3-handle adm-sheet-handle"></div>
          <div class="adm-modal-head">
            <div class="adm-drawer-id">
              ${pluginThumb(obj, "md", true)}
              <div class="adm-modal-title">
                <h2>${e(obj.name || obj.slug)}</h2>
                <small>${e(obj.slug)}</small>
              </div>
            </div>
            <button type="button" class="adm-icon-btn adm-close" data-close aria-label="Закрыть">${ic(X, 18)}</button>
          </div>
          <div class="adm-modal-body adm-sheet-body">
            <form id="adm-bl-edit-form" class="adm-edit-form">
              <label>Описание <textarea name="description" rows="4" maxlength="300">${e(obj.description || "")}</textarea></label>
              <label>Причина блокировки <textarea name="reason" rows="4" maxlength="300">${e(obj.reason || "")}</textarea></label>
            </form>
          </div>
          <div class="adm-modal-foot">
            <button type="button" class="adm-btn-muted" data-close>Отмена</button>
            <button type="submit" form="adm-bl-edit-form" class="adm-btn-primary">${ic(Check, 15)}Сохранить</button>
          </div>
        </div>
      </div>`;
    modalHost.querySelectorAll("[data-close]").forEach((el) => {
      el.onclick = (ev) => {
        if (ev.target === el || el.tagName === "BUTTON") closeModal();
      };
    });
    const ef = modalHost.querySelector("#adm-bl-edit-form");
    ef.onsubmit = async (ev) => {
      ev.preventDefault();
      const fd = new FormData(ef);
      try {
        await api("/api/admin/blocklist", {
          slug: obj.slug,
          description: fd.get("description") || "",
          reason: fd.get("reason") || "",
          action: "edit",
        });
        toast("Запись обновлена");
        closeModal();
        await reload();
      } catch (err) {
        toast(err.message);
      }
    };
  }

  function closeModal() {
    closeLightbox();
    modalHost.replaceChildren();
    document.body.classList.remove("adm-modal-open");
    activeQueueData = null;
    activeQueueIdx = -1;
    if (lastOpenedId) {
      body
        .querySelector(`[data-req-id="${CSS.escape(lastOpenedId)}"]`)
        ?.focus();
    }
    lastOpenedId = null;
  }

  const onKeyDown = (ev) => {
    if (!modalHost.childElementCount) return;
    if (ev.key === "Escape") {
      if (closeLightbox()) return;
      closeModal();
      return;
    }
    if (
      activeQueueData &&
      !modalHost.querySelector(".adm-lightbox") &&
      !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)
    ) {
      if (ev.key === "ArrowLeft" && activeQueueIdx > 0) {
        ev.preventDefault();
        openRequestModal(
          activeQueueData.items[activeQueueIdx - 1],
          activeQueueIdx - 1,
          activeQueueData,
          activeReload,
        );
      } else if (
        ev.key === "ArrowRight" &&
        activeQueueIdx < activeQueueData.items.length - 1
      ) {
        ev.preventDefault();
        openRequestModal(
          activeQueueData.items[activeQueueIdx + 1],
          activeQueueIdx + 1,
          activeQueueData,
          activeReload,
        );
      }
    }
  };
  document.addEventListener("keydown", onKeyDown, { signal: ac.signal });

  async function openRequestModal(item, idx, data, reload) {
    lastOpenedId = item.id;
    activeQueueData = data;
    activeQueueIdx = idx;
    activeReload = reload;
    const tpls = await getTemplates();
    const isUpdate = item.type === "update";
    const rejTpls = isUpdate ? tpls.update_reject || [] : tpls.reject || [];
    const appTpls = isUpdate ? tpls.update_approve || [] : tpls.approve || [];
    const write = data.writable;
    const [tone, stIcon] = statusMeta[item.status] || ["muted", Files];
    const votesHtml = (item.votes || []).length
      ? '<ul class="adm-votes-list">' +
        item.votes
          .map(
            (v) =>
              `<li>${pill(v.vote === "yes" ? "За" : "Против", v.vote === "yes" ? "ok" : "bad", v.vote === "yes" ? ThumbUp : ThumbDown)} <strong>${v.mine ? "Вы" : "Модератор"}</strong> — ${e(v.reason)}</li>`,
          )
          .join("") +
        "</ul>"
      : "<small>Пока нет голосов</small>";

    const isUnban = item.type === "unban_appeal";
    const canDecide =
      write &&
      !data.limited &&
      item.decision &&
      ["pending", "error", "rework", "approved", "scheduled"].includes(
        item.status,
      );
    const canAppealDecide =
      write && !data.limited && isUnban && item.appeal_decision;
    const modalTitle =
      item.name ||
      (isUnban
        ? item.username
          ? `Апелляция · @${String(item.username).replace(/^@/, "")}`
          : item.user_id
            ? `Апелляция · ID ${item.user_id}`
            : "Апелляция на разбан"
        : item.id);
    const headerAvatar = isUnban
      ? userAvatar(
          {
            id: item.user_id,
            username: item.username,
            banned: item.status === "pending",
          },
          "lg",
        )
      : pluginThumb(item, "lg");

    modalHost.innerHTML = `
      <div class="adm-backdrop" id="adm-backdrop">
        <div class="adm-drawer" role="dialog" aria-modal="true" aria-label="${e(modalTitle)}">
          <div class="adm-modal-head">
            <div class="adm-drawer-id">
              ${headerAvatar}
              <div>
                <div class="adm-pills">
                  ${pill(labels[item.type] || item.type, isUnban ? "warn" : "accent", typeGlyph[item.type] || Files)}
                  ${pill(labels[item.status] || item.status, tone, stIcon)}
                </div>
                <h2>${e(modalTitle)}${item.version ? ' <span class="adm-ver">v' + e(item.version) + "</span>" : ""}</h2>
                <div class="adm-meta-row">
                  ${note(tgUser(item.username, item.user_id), date(item.submitted_at))}
                  <button type="button" class="adm-icon-btn" data-copy="${e(item.id)}" aria-label="Скопировать ID заявки" title="Скопировать ID: ${e(item.id)}">${ic(FileCopy, 14)}</button>
                </div>
              </div>
            </div>
            <div class="adm-drawer-tools">
              ${
                data.items?.length > 1
                  ? `<div class="adm-step-nav">
                      <button type="button" class="adm-icon-btn" id="adm-req-prev" aria-label="Предыдущая заявка" ${idx <= 0 ? "disabled" : ""}>${ic(ChevronLeft, 16)}</button>
                      <span class="adm-step-cnt">${idx + 1}/${data.items.length}</span>
                      <button type="button" class="adm-icon-btn" id="adm-req-next" aria-label="Следующая заявка" ${idx >= data.items.length - 1 ? "disabled" : ""}>${ic(ChevronRight, 16)}</button>
                    </div>`
                  : ""
              }
              <button type="button" class="adm-close" id="adm-close" aria-label="Закрыть">${ic(X, 18)}</button>
            </div>
          </div>
          <div class="adm-modal-body adm-split">
            <div class="adm-col-main">
              ${
                (item.examples || []).length
                  ? `<div class="adm-block"><h4>Примеры работы (${item.examples.length})</h4><div class="adm-media-grid">${item.examples
                      .map((ex, k) => {
                        const url = `/api/admin/media/${encodeURIComponent(item.id)}/${ex.idx}`;
                        return ex.type === "video"
                          ? `<video class="adm-media-item" src="${url}" controls playsinline muted preload="metadata"></video>`
                          : `<button type="button" class="adm-media-link" data-lb-idx="${k}" aria-label="Увеличить пример ${k + 1}"><img class="adm-media-item" src="${url}" alt="Пример работы" loading="lazy" /></button>`;
                      })
                      .join("")}</div></div>`
                  : ""
              }
              ${item.appeal_text ? '<div class="adm-block accent"><h4>Текст апелляции</h4><p>' + formatTgHtml(item.appeal_text) + "</p></div>" : ""}
              ${item.description_ru || item.description ? '<div class="adm-block"><h4>Описание</h4><p>' + formatTgHtml(item.description_ru || item.description) + "</p></div>" : ""}
              ${item.usage_ru ? '<div class="adm-block"><h4>Использование</h4><p>' + formatTgHtml(item.usage_ru) + "</p></div>" : ""}
              ${item.changelog ? '<div class="adm-block"><h4>Список изменений</h4><p>' + formatTgHtml(item.changelog) + "</p></div>" : ""}
              ${item.admin_comment ? '<div class="adm-block warn"><h4>Комментарий модерации</h4><p>' + formatTgHtml(item.admin_comment) + "</p></div>" : ""}
              ${item.appeal_comment ? '<div class="adm-block accent"><h4>Апелляция</h4><p>' + formatTgHtml(item.appeal_comment) + "</p></div>" : ""}
              ${item.sha256 ? `<div class="adm-block"><div class="adm-block-head"><h4>SHA-256</h4><button type="button" class="adm-icon-btn" data-copy="${e(item.sha256)}" aria-label="Скопировать SHA-256">${ic(FileCopy, 14)}</button></div><code class="adm-hash">${e(item.sha256)}</code></div>` : ""}
              ${!isUnban || (item.votes || []).length ? `<div class="adm-block"><h4>Голоса (${(item.votes || []).length})</h4>${votesHtml}</div>` : ""}
            </div>
            <div class="adm-col-side">
            ${
              (write && item.votable) || canDecide || canAppealDecide
                ? `
            <div class="adm-block adm-actions-box">
              <h4>Действия модерации</h4>
              ${
                canAppealDecide
                  ? `<div class="adm-action-group">
                      <small>Решение по апелляции</small>
                      <div class="adm-btn-row adm-decision-row">
                        <button type="button" class="adm-btn-ok" data-appeal="approve">${ic(Check, 15)}Одобрить и разбанить</button>
                        <button type="button" class="adm-btn-warn" data-appeal="deny">${ic(CloseCircle, 15)}Отклонить</button>
                        <button type="button" class="adm-btn-bad" data-appeal="banfinal">${ic(Prohibited, 15)}Бан навсегда</button>
                      </div>
                    </div>`
                  : ""
              }
              ${
                write && item.votable
                  ? `<div class="adm-action-group">
                      <small>Голосование</small>
                      <div class="adm-btn-row">
                        <button type="button" class="adm-btn-ok" data-pick="vote:yes">${ic(ThumbUp, 15)}За</button>
                        <button type="button" class="adm-btn-bad" data-pick="vote:no">${ic(ThumbDown, 15)}Против</button>
                      </div>
                    </div>`
                  : ""
              }
              ${
                canDecide
                  ? `<div class="adm-action-group">
                      <small>Решение</small>
                      <div class="adm-btn-row adm-decision-row">
                        ${
                          ["approved", "scheduled"].includes(item.status)
                            ? `<button type="button" class="adm-btn-primary" data-instant="publish">${ic(SendPlane, 15)}Опубликовать</button>` +
                              (item.type === "new"
                                ? `<button type="button" data-pick="decision:schedule">${ic(Calendar, 15)}Запланировать</button>`
                                : "")
                            : `<button type="button" class="adm-btn-primary" data-instant="approve">${ic(Check, 15)}Одобрить</button>`
                        }
                        <button type="button" class="adm-btn-warn" data-pick="decision:rework">${ic(Edit, 15)}На доработку</button>
                        <button type="button" class="adm-btn-bad" data-pick="decision:reject">${ic(CloseCircle, 15)}${item.appeal ? "Отклонить и бан" : "Отклонить"}</button>
                      </div>
                    </div>`
                  : ""
              }
              <div class="adm-quote-host" id="adm-quote-host" hidden></div>
            </div>`
                : '<div class="adm-block"><small>Действия недоступны для текущего статуса заявки.</small></div>'
            }
            </div>
          </div>
        </div>
      </div>
    `;
    document.body.classList.add("adm-modal-open");
    modalHost.querySelector("#adm-close").onclick = closeModal;
    const prevReq = modalHost.querySelector("#adm-req-prev");
    const nextReq = modalHost.querySelector("#adm-req-next");
    if (prevReq && idx > 0)
      prevReq.onclick = () =>
        openRequestModal(data.items[idx - 1], idx - 1, data, reload);
    if (nextReq && idx < data.items.length - 1)
      nextReq.onclick = () =>
        openRequestModal(data.items[idx + 1], idx + 1, data, reload);
    modalHost.querySelectorAll("[data-lb-idx]").forEach((b) => {
      b.onclick = () => openLightbox(item, Number(b.dataset.lbIdx));
    });
    modalHost.querySelector("#adm-backdrop").onclick = (ev) => {
      if (ev.target.id === "adm-backdrop") closeModal();
    };
    modalHost.querySelectorAll("[data-copy]").forEach((b) => {
      b.onclick = async () => {
        try {
          await navigator.clipboard.writeText(b.dataset.copy);
          toast("Скопировано");
        } catch {}
      };
    });

    const quoteHost = modalHost.querySelector("#adm-quote-host");
    let activePick = "";

    const pickConfigs = {
      "vote:yes": {
        tone: "ok",
        title: "Голос «За»",
        action: "vote",
        value: "yes",
        btnLabel: "Подтвердить голос «За»",
        btnClass: "adm-btn-ok",
        btnIcon: ThumbUp,
        tpls: appTpls,
        mode: "reason",
      },
      "vote:no": {
        tone: "bad",
        title: "Голос «Против»",
        action: "vote",
        value: "no",
        btnLabel: "Подтвердить голос «Против»",
        btnClass: "adm-btn-bad",
        btnIcon: ThumbDown,
        tpls: rejTpls,
        mode: "reason",
      },
      "decision:rework": {
        tone: "warn",
        title: "Отправить на доработку",
        action: "decision",
        value: "rework",
        btnLabel: "Отправить на доработку",
        btnClass: "adm-btn-warn",
        btnIcon: Edit,
        tpls: rejTpls,
        mode: "reason",
      },
      "decision:reject": {
        tone: "bad",
        title: item.appeal ? "Отклонить апелляцию и заблокировать" : "Отклонить заявку",
        action: "decision",
        value: "reject",
        btnLabel: item.appeal ? "Отклонить и заблокировать" : "Отклонить заявку",
        btnClass: "adm-btn-bad",
        btnIcon: CloseCircle,
        tpls: rejTpls,
        mode: "reason",
      },
      "decision:schedule": {
        tone: "accent",
        title: "Запланировать публикацию",
        action: "decision",
        value: "schedule",
        btnLabel: "Запланировать",
        btnClass: "adm-btn-primary",
        btnIcon: Calendar,
        tpls: [],
        mode: "schedule",
      },
    };

    function renderQuoteComposer(key) {
      if (!quoteHost) return;
      if (!key || activePick === key) {
        activePick = "";
        quoteHost.hidden = true;
        quoteHost.replaceChildren();
        modalHost
          .querySelectorAll("[data-pick]")
          .forEach((b) => b.setAttribute("aria-pressed", "false"));
        return;
      }
      const cfg = pickConfigs[key];
      if (!cfg) return;
      activePick = key;
      modalHost
        .querySelectorAll("[data-pick]")
        .forEach((b) =>
          b.setAttribute("aria-pressed", String(b.dataset.pick === key)),
        );
      quoteHost.hidden = false;
      quoteHost.innerHTML = `
        <div class="adm-quote-card ${cfg.tone}">
          <div class="adm-block-head">
            <strong>${e(cfg.title)}</strong>
            <button type="button" class="adm-link-btn" id="adm-quote-close">Свернуть</button>
          </div>
          ${
            cfg.mode === "reason" && cfg.tpls.length
              ? `<div class="adm-tpl-chips">${cfg.tpls
                  .map(
                    (t) =>
                      `<button type="button" class="adm-tpl-chip ${cfg.tone === "ok" ? "ok" : ""}" title="${e(t)}" data-tpl="${e(t)}">${e(t.length > 60 ? t.slice(0, 60) + "…" : t)}</button>`,
                  )
                  .join("")}</div>`
              : ""
          }
          <form class="adm-modal-form" data-maction="${cfg.action}">
            ${
              cfg.mode === "schedule"
                ? `<label>Местное время публикации<input type="datetime-local" name="run_at" required></label>`
                : `<textarea name="reason" rows="2" maxlength="500" placeholder="Выберите шаблон выше или напишите причину…" required></textarea>`
            }
            <div class="adm-btn-row">
              <button type="submit" value="${cfg.value}" class="${cfg.btnClass}">${ic(cfg.btnIcon, 15)}${e(cfg.btnLabel)}</button>
            </div>
          </form>
        </div>
      `;
      quoteHost.querySelector("#adm-quote-close").onclick = () =>
        renderQuoteComposer("");
      quoteHost.querySelectorAll("[data-tpl]").forEach((chip) => {
        chip.onclick = () => {
          const text = chip.dataset.tpl;
          const field = quoteHost.querySelector('textarea[name="reason"]');
          if (field) {
            field.value = field.value ? field.value + "\n" + text : text;
            field.focus();
          }
          chip.classList.add("picked");
        };
      });
      const formEl = quoteHost.querySelector("form");
      const ta = formEl.querySelector("textarea");
      if (ta) {
        ta.addEventListener("keydown", (ev) => {
          if ((ev.metaKey || ev.ctrlKey) && ev.key === "Enter") {
            ev.preventDefault();
            formEl.requestSubmit();
          }
        });
      }
      formEl.onsubmit = async (ev) => {
        ev.preventDefault();
        const payload = Object.fromEntries(new FormData(formEl));
        Object.assign(payload, { id: item.id, rev: item.rev });
        if (cfg.action === "vote") payload.vote = cfg.value;
        if (cfg.action === "decision") {
          payload.decision = payload.confirm = cfg.value;
          if (payload.run_at)
            payload.run_at = new Date(payload.run_at).toISOString();
        }
        const btns = formEl.querySelectorAll("button");
        btns.forEach((b) => (b.disabled = true));
        try {
          const res = await api("/api/admin/" + cfg.action, payload);
          toast(res.message);
          closeModal();
          await reload();
        } catch (err) {
          toast(err.message);
          btns.forEach((b) => (b.disabled = false));
        }
      };
      quoteHost.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    modalHost.querySelectorAll("[data-pick]").forEach((b) => {
      b.onclick = () => renderQuoteComposer(b.dataset.pick);
    });
    modalHost.querySelectorAll("[data-instant]").forEach((b) => {
      b.onclick = () => {
        armButton(b, async () => {
          const val = b.dataset.instant;
          b.disabled = true;
          try {
            const res = await api("/api/admin/decision", {
              id: item.id,
              rev: item.rev,
              decision: val,
              confirm: val,
            });
            toast(res.message);
            closeModal();
            await reload();
          } catch (err) {
            toast(err.message);
            b.disabled = false;
          }
        });
      };
    });
    modalHost.querySelectorAll("[data-appeal]").forEach((b) => {
      b.onclick = () => {
        armButton(b, async () => {
          const val = b.dataset.appeal;
          b.disabled = true;
          try {
            const res = await api("/api/admin/appeal_decision", {
              id: item.id,
              rev: item.rev,
              decision: val,
              confirm: val,
            });
            toast(res.message);
            closeModal();
            await reload();
          } catch (err) {
            toast(err.message);
            b.disabled = false;
          }
        });
      };
    });
  }

  function renderNav() {
    const allowedSet = limited
      ? new Set(["overview", "queue", "preferences"])
      : null;
    nav.innerHTML = navGroups
      .map((g) => {
        const visible = g.items.filter(([k]) => !allowedSet || allowedSet.has(k));
        if (!visible.length) return "";
        return `
          <div class="adm-nav-group">
            <span class="adm-nav-label">${g.title}</span>
            ${visible
              .map(([k, title, glyph]) => {
                const badge =
                  k === "queue" && pendingCount > 0
                    ? `<span class="adm-badge">${pendingCount}</span>`
                    : "";
                return `<button type="button" data-tab="${k}" aria-pressed="${section === k}">${ic(glyph, 17)}<span>${title}</span>${badge}</button>`;
              })
              .join("")}
          </div>`;
      })
      .join("");
  }

  async function load() {
    const n = ++seq;
    closeModal();
    renderNav();
    const skelTimer = setTimeout(() => {
      if (n === seq) body.innerHTML = renderSkeleton(section);
    }, 110);
    try {
      if (section === "overview") {
        const ov = await api("/api/admin/overview");
        clearTimeout(skelTimer);
        if (n !== seq) return;
        pendingCount = ov.queue.pending || 0;
        renderNav();
        modeBadge.textContent = ov.writable ? "Активно" : "Только чтение";
        modeBadge.className = "adm-mode " + (ov.writable ? "live" : "ro");
        body.onchange = null;
        body.onsubmit = null;

        const m = ov.metrics || {
          total: 0,
          last_24h: 0,
          by_event: {},
          by_source: {},
          top_plugins: [],
        };
        const maxPluginOpens = Math.max(
          1,
          ...(m.top_plugins || []).map((p) => p.opens || 0),
        );
        const qTotal = Math.max(1, ov.queue.total || 0);
        const funnel = [
          ["published", "Опубликовано", ov.queue.published || 0, "ok"],
          ["approved", "Одобрено", ov.queue.approved || 0, "ok"],
          ["scheduled", "Запланировано", ov.queue.scheduled || 0, "accent"],
          ["pending", "На проверке", ov.queue.pending || 0, "warn"],
          ["rework", "На доработке", ov.queue.rework || 0, "warn"],
          ["rejected", "Отклонено", ov.queue.rejected || 0, "bad"],
          ["error", "Ошибки", ov.queue.error || 0, "bad"],
        ].filter(([, , cnt]) => cnt > 0);

        body.innerHTML = `
          <div class="adm-kpis">
            <button type="button" class="adm-kpi ${ov.queue.pending ? "accent" : ""}" data-go="queue" data-filter="${ov.queue.pending ? "pending" : ""}">
              <span class="adm-kpi-ico ${ov.queue.pending ? "warn" : "accent"}">${ic(Time, 18)}</span>
              <strong>${e(ov.queue.pending)}</strong>
              <span>На проверке</span>
              <small>Всего заявок: ${e(ov.queue.total)}</small>
            </button>
            <button type="button" class="adm-kpi" data-go="queue" data-filter="rework">
              <span class="adm-kpi-ico accent">${ic(Calendar, 18)}</span>
              <strong>${e((ov.queue.scheduled || 0) + (ov.queue.rework || 0))}</strong>
              <span>Отложено и доработка</span>
              <small>Заплан.: ${e(ov.queue.scheduled)} · Дораб.: ${e(ov.queue.rework)}</small>
            </button>
            <button type="button" class="adm-kpi" data-go="${limited ? "overview" : "catalog"}">
              <span class="adm-kpi-ico ok">${ic(Puzzle, 18)}</span>
              <strong>${e(ov.catalog.plugins)}</strong>
              <span>Плагины в каталоге</span>
              <small>Иконпаков: ${e(ov.catalog.icons)}</small>
            </button>
            <button type="button" class="adm-kpi" data-go="${limited ? "overview" : "users"}">
              <span class="adm-kpi-ico accent">${ic(User, 18)}</span>
              <strong>${e(ov.users.total)}</strong>
              <span>Пользователи</span>
              <small>Банов: ${e(ov.users.banned)} · Подписок: ${e(ov.users.subscriptions)}</small>
            </button>
          </div>

          <div class="adm-analytics-grid">
            <article class="adm-card-box">
              <div class="adm-box-head">
                <h2>${ic(BarChart, 18)} Метрики сайта (7 дней)</h2>
                <div class="adm-pills">
                  ${pill("24ч: " + (m.last_24h || 0), "accent")}
                  ${pill("7д: " + (m.total || 0), "muted")}
                </div>
              </div>
              ${renderDailyChart(m.daily)}
              <div class="adm-metric-chips">
                ${
                  Object.entries(m.by_event || {}).length
                    ? Object.entries(m.by_event)
                        .map(
                          ([k, v]) =>
                            `<div class="adm-metric-stat"><strong>${e(v)}</strong><span>${e(eventLabels[k] || k)}</span></div>`,
                        )
                        .join("")
                    : "<small>События появятся, когда пользователи начнут открывать плагины и нажимать кнопки.</small>"
                }
              </div>
              ${
                Object.entries(m.by_source || {}).length
                  ? `<div class="adm-source-row"><small>Источники кликов:</small><div class="adm-pills">${Object.entries(
                      m.by_source,
                    )
                      .map(([k, v]) =>
                        pill((sourceLabels[k] || k) + ": " + v, "muted"),
                      )
                      .join("")}</div></div>`
                  : ""
              }
            </article>

            <article class="adm-card-box">
              <div class="adm-box-head">
                <h2>${ic(Files, 18)} Воронка заявок</h2>
                <small>Всего: ${e(ov.queue.total)}</small>
              </div>
              <div class="adm-funnel-bar">
                ${funnel
                  .map(
                    ([st, title, cnt, tone]) =>
                      `<span class="adm-fseg ${tone}" data-flex="${cnt}" title="${e(title)}: ${cnt}"></span>`,
                  )
                  .join("")}
              </div>
              <div class="adm-funnel-legend">
                ${funnel
                  .map(
                    ([st, title, cnt, tone]) =>
                      `<button type="button" class="adm-fleg" data-go="queue" data-filter="${e(st)}"><i class="adm-dot ${tone}"></i><span>${e(title)}</span><strong>${cnt}</strong><small>${Math.round((cnt / qTotal) * 100)}%</small></button>`,
                  )
                  .join("")}
              </div>
            </article>
          </div>

          <article class="adm-card-box adm-top-plugins">
            <div class="adm-box-head">
              <h2>${ic(Puzzle, 18)} Популярные плагины (выбор пользователей)</h2>
              <small>Открытия карточки · клики в Telegram · ссылки</small>
            </div>
            ${
              (m.top_plugins || []).length
                ? `<div class="adm-top-list">${m.top_plugins
                    .map(
                      (p, idx) => `
                    <a class="adm-top-row" href="/plugin/${encodeURIComponent(p.slug)}" target="_blank" rel="noopener">
                      <span class="adm-rank">${idx + 1}</span>
                      ${pluginThumb(p, "sm")}
                      <div class="adm-top-info">
                        <strong>${e(p.name || p.slug)}</strong>
                        <span class="adm-bar-track"><i data-w="${Math.max(6, Math.round(((p.opens || 0) / maxPluginOpens) * 100))}"></i></span>
                      </div>
                      <div class="adm-top-nums">
                        <span title="Открытия">${ic(BarChart, 13)}${e(p.opens)}</span>
                        <span title="Переходы в Telegram">${ic(External, 13)}${e(p.tg_clicks)}</span>
                        <span title="Ссылки">${ic(FileCopy, 13)}${e(p.shares)}</span>
                      </div>
                    </a>`,
                    )
                    .join("")}</div>`
                : "<small>Пока недостаточно кликов за последние 7 дней. Откройте пару плагинов в каталоге — статистика сразу обновится.</small>"
            }
          </article>

          ${
            !limited
              ? `
          <div class="adm-actions-bar">
            <article class="adm-action-card">
              <span class="adm-kpi-ico accent">${ic(Database, 18)}</span>
              <h3>Резервное копирование</h3>
              <small>${ov.backup.auto_enabled ? "Автобэкап каждые " + e(ov.backup.interval_hours) + " ч" : "Автобэкап выключен"}${ov.backup.last_run ? " · " + date(ov.backup.last_run) : ""}</small>
              <button type="button" id="adm-backup-now" ${ov.writable ? "" : "disabled"}>${ic(UploadCloud, 15)}Отправить бэкап</button>
            </article>
            <article class="adm-action-card">
              <span class="adm-kpi-ico ${ov.maintenance.enabled ? "warn" : "ok"}">${ic(Settings, 18)}</span>
              <h3>Режим обслуживания</h3>
              <small>${ov.maintenance.enabled ? "Бот сейчас на обслуживании" : "Штатный режим работы"}</small>
              <button type="button" id="adm-maint-toggle" class="${ov.maintenance.enabled ? "adm-btn-ok" : "adm-btn-warn"}" ${ov.writable ? "" : "disabled"}>${ic(Settings, 15)}${ov.maintenance.enabled ? "Выключить" : "Включить"}</button>
            </article>
            <article class="adm-action-card">
              <span class="adm-kpi-ico bad">${ic(Prohibited, 18)}</span>
              <h3>Чёрный список</h3>
              <small>Заблокировано плагинов: ${e(ov.blocklist_count)}</small>
              <button type="button" data-go="blocklist">${ic(Prohibited, 15)}Открыть список</button>
            </article>
          </div>`
              : ""
          }

          <article class="adm-card-box adm-apikey-box">
            <div class="adm-box-head">
              <h2>${ic(Shield, 18)} Ваш личный API-ключ статистики</h2>
              <code class="adm-endpoint">GET /api/admin/stats</code>
            </div>
            <small>Персональный ключ привязан к вашему аккаунту (<code>pending_new</code>, <code>pending_update</code>, всего заявок). При снятии прав ключ автоматически отключается.</small>
            <div class="adm-apikey-row">
              <input type="password" id="adm-api-key" readonly value="" placeholder="Нажмите «Показать» чтобы получить ваш ключ" aria-label="Личный API-ключ" />
              <button type="button" id="adm-key-toggle">${ic(Eye, 15)}Показать</button>
              <button type="button" id="adm-key-copy">${ic(FileCopy, 15)}Ключ</button>
              <button type="button" id="adm-key-url">${ic(External, 15)}URL</button>
              <button type="button" id="adm-key-pill">${ic(Puzzle, 15)}Скачать .pill</button>
              <button type="button" id="adm-key-rotate" class="adm-btn-warn">${ic(Update, 15)}Сменить</button>
            </div>
            ${
              !limited
                ? `<details class="adm-keys-details" id="adm-keys-details">
                    <summary>Выданные ключи админов и проверка слива</summary>
                    <div class="adm-keys-body">
                      <form id="adm-key-identify" class="adm-apikey-row">
                        <input name="key" placeholder="Вставьте слитый ключ (exf_…), чтобы узнать владельца" required />
                        <button type="submit">${ic(Search, 15)}Проверить</button>
                      </form>
                      <div id="adm-key-id-result"></div>
                      <div id="adm-keys-list" class="adm-audit-list"><small>Нажмите, чтобы загрузить список…</small></div>
                    </div>
                  </details>`
                : ""
            }
          </article>

          ${
            ov.recent_audit?.length
              ? `
          <div class="adm-recent">
            <div class="adm-recent-head">
              <h2>${ic(Time, 18)} Последние события</h2>
              <button type="button" data-go="audit">Весь журнал ${ic(ChevronRight, 15)}</button>
            </div>
            <div class="adm-audit-list">
              ${ov.recent_audit
                .map(
                  (ev) => `
                <div class="adm-audit-row">
                  <strong>${e(ev.event)}</strong>
                  <span>${formatActor(ev.actor, ev.actor_id)}${ev.request_id ? " · " + e(ev.request_id) : ""}</span>
                  <small>${date(ev.created_at)}</small>
                </div>`,
                )
                .join("")}
            </div>
          </div>`
              : ""
          }
        `;
        applyBars(body);
        const tipEl = body.querySelector(".adm-chart-tip");
        if (tipEl) {
          body.querySelectorAll(".adm-chart-col").forEach((col) => {
            const show = () => {
              tipEl.textContent = `${col.dataset.day}: всего ${col.dataset.total} · открытий ${col.dataset.opens} · TG ${col.dataset.tg}`;
              tipEl.hidden = false;
            };
            col.addEventListener("pointerenter", show);
            col.addEventListener("focus", show);
            col.addEventListener("click", show);
          });
          body
            .querySelector(".adm-chart")
            ?.addEventListener("pointerleave", () => {
              tipEl.hidden = true;
            });
        }
        body.querySelectorAll("[data-go]").forEach((b) => {
          b.onclick = () => {
            const target = b.dataset.go;
            if (target === "overview") return;
            section = target;
            q = "";
            page = 0;
            filter = b.dataset.filter ?? "";
            load();
          };
        });
        const backupBtn = body.querySelector("#adm-backup-now");
        if (backupBtn) {
          backupBtn.onclick = async () => {
            backupBtn.disabled = true;
            backupBtn.textContent = "Собираем бэкап…";
            try {
              const res = await api("/api/admin/backup", {});
              toast(res.message);
            } catch (err) {
              toast(err.message);
            } finally {
              backupBtn.disabled = false;
              backupBtn.innerHTML = ic(UploadCloud, 15) + "Отправить бэкап";
            }
          };
        }
        const maintBtn = body.querySelector("#adm-maint-toggle");
        if (maintBtn) {
          maintBtn.onclick = async () => {
            const next = !ov.maintenance.enabled;
            const ok = await md3Confirm({
              title: next ? "Режим обслуживания" : "Завершить обслуживание",
              message: next
                ? "Включить режим обслуживания? Пользователи временно увидят заглушку."
                : "Выключить режим обслуживания и вернуть каталог в работу?",
              confirmText: next ? "Включить" : "Выключить",
              tone: next ? "danger" : "primary",
            });
            if (!ok) return;
            maintBtn.disabled = true;
            try {
              const res = await api("/api/admin/maintenance", {
                enabled: next,
              });
              toast(res.message);
              await load();
            } catch (err) {
              toast(err.message);
              maintBtn.disabled = false;
            }
          };
        }
        const keyInput = body.querySelector("#adm-api-key");
        if (keyInput) {
          let cachedKey = "";
          const ensureKey = async () => {
            if (cachedKey) return cachedKey;
            const res = await api("/api/admin/api-key");
            cachedKey = res.key || "";
            keyInput.value = cachedKey;
            return cachedKey;
          };
          body.querySelector("#adm-key-toggle").onclick = async (ev) => {
            const btn = ev.currentTarget;
            try {
              await ensureKey();
              const showing = keyInput.type === "text";
              keyInput.type = showing ? "password" : "text";
              btn.innerHTML = ic(Eye, 15) + (showing ? "Показать" : "Скрыть");
            } catch (err) {
              toast(err.message);
            }
          };
          body.querySelector("#adm-key-copy").onclick = async () => {
            try {
              const k = await ensureKey();
              await navigator.clipboard.writeText(k);
              toast("API-ключ скопирован");
            } catch (err) {
              toast(err.message);
            }
          };
          body.querySelector("#adm-key-url").onclick = async () => {
            try {
              const k = await ensureKey();
              const url = `${location.origin}/api/admin/stats?key=${encodeURIComponent(k)}`;
              await navigator.clipboard.writeText(url);
              toast("Ссылка с ключом скопирована");
            } catch (err) {
              toast(err.message);
            }
          };
          body.querySelector("#adm-key-pill").onclick = () => {
            const spec = {
              v: 1,
              name: "exteraPlugins",
              icon: { type: "res", value: "msg_plugins" },
              color: "PURPLE",
              request: {
                method: "GET",
                url: `${location.origin}/api/admin/stats`,
                headers: { Authorization: "Bearer {secret.api_key}" },
              },
              refresh: 300,
              secrets: ["api_key"],
              text: "+{requests.pending_new} · ↑{requests.pending_update}",
              rules: [
                { if: ["requests.pending", "=", "0"], then: { color: "GREEN", text: "0" } },
                { if: ["requests.pending", ">", "0"], then: { color: "ORANGE_BRIGHT" } },
                { if: ["requests.pending", ">", "10"], then: { color: "RED" } },
              ],
              tap: { open: "https://t.me/exteraPluginsRobot?startapp=admin" },
            };
            const blob = new Blob([JSON.stringify(spec, null, 2)], {
              type: "application/json",
            });
            const a = document.createElement("a");
            a.href = URL.createObjectURL(blob);
            a.download = "exitfy-admin.pill";
            a.click();
            setTimeout(() => URL.revokeObjectURL(a.href), 2000);
            toast("Файл exitfy-admin.pill скачан");
          };
          body.querySelector("#adm-key-rotate").onclick = async (ev) => {
            const ok = await md3Confirm({
              title: "Перевыпустить API-ключ",
              message: "Старый личный ключ сразу перестанет работать.",
              confirmText: "Перевыпустить",
              tone: "danger",
            });
            if (!ok) return;
            const btn = ev.currentTarget;
            btn.disabled = true;
            try {
              const res = await api("/api/admin/api-key", { action: "rotate" });
              cachedKey = res.key || "";
              keyInput.value = cachedKey;
              keyInput.type = "text";
              body.querySelector("#adm-key-toggle").innerHTML = ic(Eye, 15) + "Скрыть";
              toast(res.message || "API-ключ обновлён");
            } catch (err) {
              toast(err.message);
            } finally {
              btn.disabled = false;
            }
          };
          const keysDetails = body.querySelector("#adm-keys-details");
          if (keysDetails) {
            const listEl = body.querySelector("#adm-keys-list");
            const resEl = body.querySelector("#adm-key-id-result");
            const loadRegistry = async () => {
              try {
                const reg = await api("/api/admin/api-keys");
                listEl.innerHTML =
                  (reg.items || [])
                    .map(
                      (k) => `
                  <div class="adm-audit-row">
                    <div>
                      <strong>${tgUser(k.username, k.user_id)}</strong>
                      ${pill(k.role === "super" ? "Суперадмин" : "Админ", k.role === "super" ? "accent" : "muted")}
                      <code class="adm-hash">${e(k.prefix)}</code>
                    </div>
                    <small>Запросов: ${e(k.uses)}${k.last_used_at ? " · Посл.: " + date(k.last_used_at) : ""}${k.last_ip ? " · IP " + e(k.last_ip) : ""}</small>
                    <button type="button" class="adm-btn-bad" data-revoke-uid="${e(k.user_id)}">${ic(DeleteBin, 14)}Отозвать</button>
                  </div>`,
                    )
                    .join("") || "<small>Ключи ещё не выдавались.</small>";
                listEl.querySelectorAll("[data-revoke-uid]").forEach((b) => {
                  b.onclick = async () => {
                    const ok = await md3Confirm({
                      title: "Отозвать ключ",
                      message: "Отозвать API-ключ у ID " + b.dataset.revokeUid + "?",
                      confirmText: "Отозвать",
                      tone: "danger",
                    });
                    if (!ok) return;
                    try {
                      const r = await api("/api/admin/api-keys", {
                        action: "revoke",
                        user_id: b.dataset.revokeUid,
                      });
                      toast(r.message);
                      await loadRegistry();
                    } catch (err) {
                      toast(err.message);
                    }
                  };
                });
              } catch (err) {
                listEl.innerHTML = `<small>${e(err.message)}</small>`;
              }
            };
            keysDetails.addEventListener("toggle", () => {
              if (keysDetails.open) loadRegistry();
            });
            body.querySelector("#adm-key-identify").onsubmit = async (ev) => {
              ev.preventDefault();
              const probe = new FormData(ev.target).get("key");
              try {
                const r = await api("/api/admin/api-keys", {
                  action: "identify",
                  key: probe,
                });
                resEl.innerHTML = r.found
                  ? `<div class="adm-bl-reason">Ключ принадлежит: ${tgUser(r.owner.username, r.owner.user_id)} (${e(r.owner.role)})</div>`
                  : `<small>${e(r.message)}</small>`;
              } catch (err) {
                toast(err.message);
              }
            };
          }
        }
        return;
      }

      if (section === "groups") {
        clearTimeout(skelTimer);
        if (n !== seq) return;
        body.onsubmit = null;
        body.onchange = null;
        await renderGroups(body);
        return;
      }

      if (section === "blocklist") {
        const bl = await api("/api/admin/blocklist");
        clearTimeout(skelTimer);
        if (n !== seq) return;
        body.onchange = null;
        const normalized = bl.items.map((item) =>
          typeof item === "string"
            ? { slug: item, name: item, description: "", reason: "", cover: "", blocked_at: "" }
            : item,
        );
        const renderBlList = () => {
          const fq = blQuery.trim().toLowerCase();
          let list = fq
            ? normalized.filter(
                (o) =>
                  (o.slug || "").toLowerCase().includes(fq) ||
                  (o.name || "").toLowerCase().includes(fq) ||
                  (o.description || "").toLowerCase().includes(fq) ||
                  (o.reason || "").toLowerCase().includes(fq),
              )
            : [...normalized];
          if (blSort === "blocked_desc") {
            list.sort((a, b) => String(b.blocked_at || "").localeCompare(String(a.blocked_at || "")));
          } else if (blSort === "blocked_asc") {
            list.sort((a, b) => String(a.blocked_at || "9999").localeCompare(String(b.blocked_at || "9999")));
          } else if (blSort === "name") {
            list.sort((a, b) => String(a.name || a.slug).localeCompare(String(b.name || b.slug), "ru"));
          } else {
            list.sort((a, b) => String(a.slug).localeCompare(String(b.slug)));
          }
          const listEl = body.querySelector("#adm-bl-list");
          const countEl = body.querySelector("#adm-bl-count");
          if (countEl) countEl.textContent = "Записей: " + list.length;
          if (!listEl) return;
          listEl.innerHTML =
            list
              .map(
                (obj) => `
              <article class="adm-bl-card">
                <div class="adm-req-head">
                  ${pluginThumb(obj, "md", true)}
                  <div class="adm-req-title">
                    <h3>${e(obj.name || obj.slug)}</h3>
                    ${note(e(obj.slug), obj.blocked_at ? "Блок: " + date(obj.blocked_at) : "")}
                  </div>
                </div>
                ${obj.description ? '<p class="adm-snippet">' + e(plainTgText(obj.description)) + "</p>" : ""}
                ${obj.reason ? `<div class="adm-bl-reason">${ic(Alert, 14)}<span>${formatTgHtml(obj.reason)}</span></div>` : ""}
                <div class="adm-bl-foot">
                  <button type="button" class="adm-icon-btn" data-copy="${e(obj.slug)}" aria-label="Скопировать slug">${ic(FileCopy, 14)}</button>
                  ${bl.writable ? `<button type="button" data-bl-edit="${e(obj.slug)}">${ic(Edit, 14)}Изменить</button>` : ""}
                  ${bl.writable ? `<button type="button" class="adm-btn-bad" data-bl-remove="${e(obj.slug)}">${ic(DeleteBin, 14)}Удалить</button>` : ""}
                </div>
              </article>`,
              )
              .join("") || "<article><p>Чёрный список пуст</p></article>";
          listEl.querySelectorAll("[data-copy]").forEach((b) => {
            b.onclick = async () => {
              try {
                await navigator.clipboard.writeText(b.dataset.copy);
                toast("Slug скопирован");
              } catch {}
            };
          });
          listEl.querySelectorAll("[data-bl-edit]").forEach((b) => {
            b.onclick = () => {
              const target = normalized.find((x) => x.slug === b.dataset.blEdit);
              if (target) openBlocklistEditor(target, load);
            };
          });
          listEl.querySelectorAll("[data-bl-remove]").forEach((b) => {
            b.onclick = () => {
              armButton(b, async () => {
                try {
                  await api("/api/admin/blocklist", {
                    slug: b.dataset.blRemove,
                    action: "remove",
                  });
                  toast("Удалено из чёрного списка");
                  await load();
                } catch (err) {
                  toast(err.message);
                }
              });
            };
          });
        };
        body.innerHTML = `
          <div class="adm-section-head">
            <h2>${ic(Prohibited, 20)} Чёрный список плагинов</h2>
            <span class="adm-pill bad" id="adm-bl-count">Записей: ${normalized.length}</span>
          </div>
          <div class="adm-toolbar">
            <input id="adm-bl-search" type="search" placeholder="Поиск по названию, slug или причине" value="${e(blQuery)}">
            <select id="adm-bl-sort" aria-label="Сортировка">
              <option value="blocked_desc">По дате блокировки (новые)</option>
              <option value="blocked_asc">По дате блокировки (старые)</option>
              <option value="name">По названию (А–Я)</option>
              <option value="slug">По slug</option>
            </select>
          </div>
          ${
            bl.writable
              ? `<article class="adm-composer">${form(
                  "bl-add",
                  `<input name="slug" placeholder="Slug или название плагина" maxlength="120" required>
                   <input name="description" placeholder="Описание плагина (необязательно)" maxlength="300">
                   <input name="reason" placeholder="Причина блокировки (необязательно)" maxlength="300">
                   <button>${ic(Plus, 15)}Добавить</button>`,
                )}</article>`
              : ""
          }
          <div class="adm-list" id="adm-bl-list"></div>`;
        const sortSel = body.querySelector("#adm-bl-sort");
        sortSel.value = blSort;
        sortSel.onchange = () => {
          blSort = sortSel.value;
          renderBlList();
        };
        const searchEl = body.querySelector("#adm-bl-search");
        searchEl.oninput = () => {
          blQuery = searchEl.value;
          renderBlList();
        };
        body.onsubmit = async (ev) => {
          ev.preventDefault();
          const fd = new FormData(ev.target);
          try {
            await api("/api/admin/blocklist", {
              slug: fd.get("slug"),
              description: fd.get("description") || "",
              reason: fd.get("reason") || "",
              action: "add",
            });
            toast("Добавлено в чёрный список");
            await load();
          } catch (err) {
            toast(err.message);
          }
        };
        renderBlList();
        enhanceSelects(body);
        return;
      }

      const data = await api(
        "/api/admin/" +
          section +
          "?" +
          new URLSearchParams({ page, q, filter, sort }),
      );
      clearTimeout(skelTimer);
      if (n !== seq) return;
      if (section === "preferences") {
        body.onsubmit = null;
        body.innerHTML =
          `<div class="adm-section-head"><h2>${ic(Bell, 20)} Мои уведомления в Telegram</h2></div><div class="adm-pref-list">` +
          data
            .map(
              (x, i) =>
                '<label class="adm-pref-row"><span>' +
                e(x.label) +
                '</span><input data-row="' +
                i +
                '" type="checkbox" ' +
                (x.enabled ? "checked" : "") +
                "></label>",
            )
            .join("") +
          "</div>";
        body.onchange = async (ev) => {
          const el = ev.target,
            item = data[el.dataset.row];
          if (!item) return;
          el.disabled = true;
          try {
            await api("/api/admin/preferences", {
              key: item.key,
              enabled: el.checked,
            });
            toast("Настройки сохранены");
          } catch (err) {
            el.checked = !el.checked;
            toast(err.message);
          } finally {
            el.disabled = false;
          }
        };
        return;
      }
      data.limited = limited;
      body.onchange = null;
      const choices = limited
        ? ["pending", "scheduled", "error"]
        : filters[section];
      const sorts = sortOptions[section];
      const sortHtml = sorts
        ? `<select id="adm-sort" aria-label="Сортировка">${sorts
            .map(
              ([k, lbl]) =>
                `<option value="${e(k)}" ${(sort || sorts[0][0]) === k ? "selected" : ""}>${e(lbl)}</option>`,
            )
            .join("")}</select>`
        : "";
      const searchHtml =
        '<input aria-label="Поиск" placeholder="Поиск…" name="q" value="' +
        e(q) +
        '">';
      const chipsHtml = choices
        ? `<div class="adm-chip-row" role="tablist" aria-label="Фильтр">${["", ...choices]
            .map((k) => {
              const txt = k === "" ? "Все" : label(k);
              const cnt =
                section === "queue" && k === "pending" && pendingCount > 0
                  ? `<span class="adm-chip-cnt">${pendingCount}</span>`
                  : "";
              return `<button type="button" role="tab" class="adm-chip ${k === "pending" ? "warn" : k === "error" || k === "rejected" || k === "failed" ? "bad" : ""}" data-chip="${e(k)}" aria-selected="${filter === k}">${txt}${cnt}</button>`;
            })
            .join("")}</div>`
        : "";
      const listHtml =
        section === "queue"
          ? data.items.map((x, i) => queuePreviewCard(x, i)).join("")
          : data.items
              .map(
                (x, i) =>
                  "<article>" + card(section, x, i, data) + "</article>",
              )
              .join("");

      body.innerHTML =
        `<div class="adm-toolbar">${form(
          "search",
          searchHtml +
            `<button>${ic(Search, 15)}Найти</button>`,
        )}${sortHtml}<span class="adm-count">Записей: ${e(data.total)}</span></div>` +
        chipsHtml +
        composer(section, data) +
        '<div class="adm-list">' +
        (listHtml || "<article><p>Нет записей</p></article>") +
        "</div>" +
        `<div class="adm-pager"><button type="button" data-step="-1" ${page ? "" : "disabled"}>${ic(ChevronLeft, 16)}Назад</button><span>Стр. ${page + 1}</span><button type="button" data-step="1" ${(page + 1) * data.limit >= data.total ? "disabled" : ""}>Далее${ic(ChevronRight, 16)}</button></div>`;
      applyBars(body);
      enhanceSelects(body);

      const sortSel = body.querySelector("#adm-sort");
      if (sortSel) {
        sortSel.onchange = () => {
          sort = sortSel.value;
          page = 0;
          load();
        };
      }

      let posterBb = null;
      if (section === "poster" && data.writable) {
        const pt = body.querySelector("#adm-poster-text");
        if (pt) {
          wireHtmlEditor(body, pt, body.querySelector("#adm-poster-preview"));
          posterBb = renderButtonsBuilder(body.querySelector("#adm-poster-bb"), []);
        }
        body.querySelectorAll("[data-ch-del]").forEach((b) => {
          b.onclick = () => {
            armButton(b, async () => {
              try {
                const res = await api("/api/admin/poster_channel_remove", {
                  channel: b.dataset.chDel,
                });
                toast(res.message);
                await load();
              } catch (err) {
                toast(err.message);
              }
            });
          };
        });
        body.querySelectorAll("[data-post-edit]").forEach((b) => {
          b.onclick = () => {
            const item = data.items[Number(b.dataset.postEdit)];
            if (item) openPostEditor(item, load);
          };
        });
        body.querySelectorAll("[data-post-now]").forEach((b) => {
          b.onclick = () => {
            armButton(b, async () => {
              const item = data.items[Number(b.dataset.postNow)];
              try {
                const res = await api("/api/admin/poster_send_now", { id: item.id });
                toast(res.message);
                await load();
              } catch (err) {
                toast(err.message);
              }
            });
          };
        });
        body.querySelectorAll("[data-post-cancel]").forEach((b) => {
          b.onclick = () => {
            armButton(b, async () => {
              const item = data.items[Number(b.dataset.postCancel)];
              try {
                const res = await api("/api/admin/cancel", { id: item.id, rev: item.rev });
                toast(res.message);
                await load();
              } catch (err) {
                toast(err.message);
              }
            });
          };
        });
        body.querySelectorAll("[data-post-del]").forEach((b) => {
          b.onclick = () => {
            armButton(b, async () => {
              const item = data.items[Number(b.dataset.postDel)];
              try {
                const res = await api("/api/admin/poster_delete_sent", {
                  id: item.id,
                  confirm: item.id,
                });
                toast(res.message);
                await load();
              } catch (err) {
                toast(err.message);
              }
            });
          };
        });
        body.querySelectorAll("[data-post-clone]").forEach((b) => {
          b.onclick = () => {
            const item = data.items[Number(b.dataset.postClone)];
            const pf = body.querySelector("#adm-poster-form");
            if (!item || !pf) return;
            pf.elements.text.value = item.text || "";
            pf.elements.repeat_days.value = item.repeat_days || 0;
            pf.elements.delete_after_minutes.value = item.delete_after_minutes || 0;
            if (item.chat_id) pf.elements.channel.value = String(item.chat_id);
            pf.elements.text.dispatchEvent(new Event("input"));
            if (posterBb) posterBb.set(item.buttons || []);
            pf.scrollIntoView({ behavior: "smooth", block: "center" });
            toast("Пост скопирован в форму");
          };
        });
      }

      if (section === "broadcast" && data.writable) {
        const bt = body.querySelector("#adm-bc-text");
        if (bt) {
          wireHtmlEditor(body, bt, body.querySelector("#adm-bc-preview"));
        }
        body.querySelectorAll("[data-bc-reuse]").forEach((b) => {
          b.onclick = () => {
            const item = data.items[Number(b.dataset.bcReuse)];
            const bf = body.querySelector("#adm-bc-form");
            if (!item || !bf) return;
            bf.elements.text.value = item.text || "";
            bf.elements.kind.value = item.kind === "all" ? "all" : "moderation";
            bf.elements.text.dispatchEvent(new Event("input"));
            bf.scrollIntoView({ behavior: "smooth", block: "center" });
            toast("Сообщение подставлено в форму");
          };
        });
      }

      if (section === "catalog") {
        body.querySelectorAll("[data-cat-edit]").forEach((b) => {
          b.onclick = () => {
            const item = data.items[Number(b.dataset.catEdit)];
            if (item) openCatalogEditor(item, data.categories, load);
          };
        });
      }

      if (section === "users") {
        body.querySelectorAll("[data-user-del]").forEach((b) => {
          b.onclick = () => {
            armButton(b, async () => {
              const item = data.items[Number(b.dataset.userDel)];
              try {
                const res = await api("/api/admin/user_delete", {
                  id: item.id,
                  confirm: item.id,
                });
                toast(res.message);
                await load();
              } catch (err) {
                toast(err.message);
              }
            });
          };
        });
      }

      body.querySelectorAll("[data-chip]").forEach((ch) => {
        ch.onclick = () => {
          filter = ch.dataset.chip;
          if (section === "users") {
            if (filter === "1") sort = "banned_at";
            else if (sort === "banned_at") sort = "active";
          }
          page = 0;
          load();
        };
      });

      if (section === "queue") {
        body.querySelectorAll("[data-open-req]").forEach((el) => {
          const open = () => {
            const idx = Number(el.dataset.openReq);
            if (data.items[idx])
              openRequestModal(data.items[idx], idx, data, load, el);
          };
          el.onclick = open;
          el.onkeydown = (ev) => {
            if (ev.key === "Enter" || ev.key === " ") {
              ev.preventDefault();
              open();
            }
          };
        });
      }

      body.onsubmit = async (ev) => {
        ev.preventDefault();
        const f = ev.target,
          action = f.dataset.action,
          fields = new FormData(f);
        const payload = Object.fromEntries(fields);
        if (action === "search") {
          q = payload.q || "";
          page = 0;
          return load();
        }
        if (f.dataset.index !== "") {
          const item = data.items[f.dataset.index];
          Object.assign(payload, { id: item.id, rev: item.rev });
          if (action === "ban") payload.banned = !item.banned;
          if (action === "category") {
            payload.categories = fields.getAll("categories");
            if (!payload.categories.length || payload.categories.length > 3)
              return toast("Выберите от одной до трёх категорий");
          }
        }
        if (action === "broadcast") {
          const ok = await md3Confirm({
            title: "Запустить рассылку",
            message:
              "Отправить сообщение группе «" +
              f.elements.kind.selectedOptions[0].text +
              "»?",
            confirmText: "Отправить",
          });
          if (!ok) return;
          payload.confirm = payload.kind;
        } else if (action === "schedule") {
          const sendNow = ev.submitter?.value === "now";
          payload.send_now = sendNow;
          payload.buttons = posterBb ? posterBb.get() : [];
          if (!sendNow) {
            if (!payload.run_at) return toast("Укажите дату и время публикации");
            payload.run_at = new Date(payload.run_at).toISOString();
          }
          const ok = await md3Confirm({
            title: sendNow ? "Отправить пост сейчас" : "Запланировать пост",
            message:
              "Канал: «" + f.elements.channel.selectedOptions[0].text + "».",
            confirmText: sendNow ? "Отправить" : "Запланировать",
          });
          if (!ok) return;
        } else if (action === "cancel") {
          const ok = await md3Confirm({
            title: "Отменить публикацию",
            message: "Отменить отложенную публикацию?",
            confirmText: "Отменить пост",
            tone: "danger",
          });
          if (!ok) return;
        }
        const btns = f.querySelectorAll("button");
        btns.forEach((b) => (b.disabled = true));
        try {
          const res = await api("/api/admin/" + action, payload);
          toast(res.message);
          await load();
        } catch (err) {
          toast(err.message);
          btns.forEach((b) => (b.disabled = false));
        }
      };

      body.querySelectorAll("[data-step]").forEach((b) => {
        b.onclick = () => {
          page = Math.max(0, page + Number(b.dataset.step));
          load();
        };
      });
    } catch (err) {
      clearTimeout(skelTimer);
      if (n !== seq) return;
      body.innerHTML = `<article><p>${e(err.message)}</p></article>`;
    }
  }

  nav.onclick = (ev) => {
    const btn = ev.target.closest("[data-tab]");
    if (!btn) return;
    section = btn.dataset.tab;
    q = "";
    filter = section === "queue" ? "pending" : "";
    sort =
      section === "catalog"
        ? "published"
        : section === "users"
          ? "active"
          : section === "poster"
            ? "run_at_desc"
            : "";
    page = 0;
    load();
  };

  await load();
}
