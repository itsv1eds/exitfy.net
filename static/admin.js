import { api, esc, toast } from "./utils.js";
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
      `<a class="tg-user-link" href="https://t.me/${encodeURIComponent(clean)}" target="_blank" rel="noopener" onclick="event.stopPropagation()">@${e(clean)}</a>`,
    );
  }
  if (uid != null && String(uid).match(/^\d+$/)) {
    parts.push(
      `<a class="tg-user-link" href="tg://user?id=${e(uid)}" onclick="event.stopPropagation()">ID ${e(uid)}</a>`,
    );
  }
  return parts.join(" · ");
};
const para = (x) => (x ? "<p>" + e(x) + "</p>" : "");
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
      ? `<span class="adm-thumb-fb">${fallbackSvg}</span><img src="${esc(cover)}" alt="" loading="lazy" decoding="async" onload="this.classList.add('loaded')" onerror="this.parentElement.classList.add('fallback');this.remove()">`
      : fallbackSvg
  }${mutedBan && valid ? `<span class="adm-ban-dot">${ic(Prohibited, 11)}</span>` : ""}</span>`;
}

function queuePreviewCard(x, i) {
  const yes = (x.votes || []).filter((v) => v.vote === "yes").length;
  const no = (x.votes || []).filter((v) => v.vote === "no").length;
  const totalVotes = yes + no;
  const yesPct = totalVotes ? Math.round((yes / totalVotes) * 100) : 0;
  const [tone, stIcon] = statusMeta[x.status] || ["muted", Files];
  const summary = (x.description_ru || x.description || x.changelog || "").slice(
    0,
    150,
  );
  return `
    <article class="adm-req-card" data-open-req="${i}" tabindex="0" role="button">
      <div class="adm-req-head">
        ${pluginThumb(x, "md")}
        <div class="adm-req-title">
          <div class="adm-req-top">
            <div class="adm-pills">
              ${pill(labels[x.type] || x.type, "accent", typeGlyph[x.type] || Files)}
              ${pill(labels[x.status] || x.status, tone, stIcon)}
            </div>
          </div>
          <h3>${e(x.name || x.id)}${x.version ? ' <span class="adm-ver">v' + e(x.version) + "</span>" : ""}</h3>
          ${note(tgUser(x.username, x.user_id), date(x.submitted_at))}
        </div>
      </div>
      ${summary ? '<p class="adm-snippet">' + e(summary) + "</p>" : ""}
      <div class="adm-req-foot">
        <div class="adm-votes-bar">
          <span class="adm-vote-yes">${ic(ThumbUp, 13)}${yes}</span>
          <span class="adm-vote-no">${ic(ThumbDown, 13)}${no}</span>
          ${totalVotes ? `<span class="adm-vtrack"><i style="width:${yesPct}%"></i></span>` : ""}
          ${(x.examples || []).length ? `<span class="adm-media-badge" title="Приложены примеры">${ic(ImageIcon, 13)}${x.examples.length}</span>` : ""}
        </div>
        <span class="adm-open-hint">Открыть ${ic(ChevronRight, 15)}</span>
      </div>
    </article>`;
}

function card(section, x, i, data) {
  const write = data.writable;
  const heading = (title) => `<h3>${e(title)}</h3>`;
  switch (section) {
    case "catalog":
      return (
        `<div class="adm-req-head">${pluginThumb(x, "sm")}<div class="adm-req-title">` +
        note(label(x.status), date(x.updated_at)) +
        heading(x.name || x.id) +
        note(e(x.id), x.version ? "v" + e(x.version) : "") +
        `</div></div>` +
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
                `</div><button>${ic(Check, 15)}Сохранить категории</button>`,
              i,
            )
          : para(x.categories.map((k) => cats[k]).join(", ")))
      );
    case "users":
      return (
        `<div class="adm-pills">${pill(x.banned ? "Заблокирован" : "Активен", x.banned ? "bad" : "ok", x.banned ? Prohibited : Check)}${pill(x.language || "ru", "muted")}</div>` +
        `<h3>${x.username ? tgUser(x.username, null) : e(x.first_name || x.id)}</h3>` +
        note(tgUser(null, x.id)) +
        para(x.ban_reason) +
        (write
          ? form(
              "ban",
              x.banned
                ? `<button>${ic(Check, 15)}Разблокировать</button>`
                : reasonInput + `<button class="adm-btn-bad">${ic(Prohibited, 15)}Заблокировать</button>`,
              i,
            )
          : "")
      );
    case "poster":
      return (
        `<div class="adm-pills">${pill(labels[x.status] || x.status, (statusMeta[x.status] || ["muted"])[0], (statusMeta[x.status] || [null, Calendar])[1])}</div>` +
        note(date(x.run_at)) +
        heading(
          data.channels.find((c) => c.chat_id === x.chat_id)?.title ||
            x.chat_id,
        ) +
        para(x.text) +
        (write && x.status === "scheduled"
          ? form("cancel", `<button class="adm-btn-bad">${ic(CloseCircle, 15)}Отменить публикацию</button>`, i)
          : "")
      );
    case "broadcast":
      return (
        `<div class="adm-pills">${pill(labels[x.status] || x.status, (statusMeta[x.status] || ["muted"])[0], Megaphone)}</div>` +
        note(date(x.created_at), "ID " + e(x.actor_id)) +
        heading(x.kind === "all" ? "Все пользователи" : "Модераторы") +
        note(
          "Доставлено " + e(x.sent) + " из " + e(x.total),
          "Ошибок " + e(x.failed),
        )
      );
    case "audit":
      return (
        note(date(x.created_at)) +
        heading(x.event) +
        note(e(x.actor), e(x.actor_id), e(x.request_id))
      );
  }
}

function composer(section, data) {
  if (!data.writable) return "";
  if (section === "poster") {
    if (!data.channels.length)
      return note("Подключите канал в боте, чтобы планировать посты.");
    return (
      '<article class="adm-composer"><h3>' +
      ic(Calendar, 18) +
      " Новый отложенный пост</h3>" +
      form(
        "schedule",
        '<select name="channel" aria-label="Канал">' +
          data.channels
            .map(
              (c) => `<option value="${e(c.chat_id)}">${e(c.title)}</option>`,
            )
            .join("") +
          '</select><label>Местное время <input type="datetime-local" name="run_at" required></label><label>Повтор (дней) <input name="repeat_days" type="number" min="0" max="365" value="0"></label><label>Автоудаление (мин) <input name="delete_after_minutes" type="number" min="0" max="2879" value="0"></label><small>0 отключает повтор или удаление</small>' +
          messageInput +
          `<button>${ic(SendPlane, 15)}Запланировать</button>`,
      ) +
      "</article>"
    );
  }
  if (section === "broadcast")
    return (
      '<article class="adm-composer"><h3>' +
      ic(Megaphone, 18) +
      " Новая рассылка</h3>" +
      form(
        "broadcast",
        '<select name="kind" aria-label="Получатели"><option value="moderation">Модераторы</option><option value="all">Все подписавшиеся на рассылку</option></select>' +
          messageInput +
          `<button>${ic(SendPlane, 15)}Начать рассылку</button>`,
      ) +
      "</article>"
    );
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
    page = 0,
    seq = 0,
    pendingCount = 0,
    tplCache = null,
    lastOpener = null;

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

  function closeModal() {
    modalHost.replaceChildren();
    document.body.classList.remove("adm-modal-open");
    if (lastOpener && lastOpener.isConnected) lastOpener.focus();
    lastOpener = null;
  }

  const onKeyDown = (ev) => {
    if (ev.key === "Escape" && modalHost.childElementCount) closeModal();
  };
  document.addEventListener("keydown", onKeyDown);

  async function openRequestModal(item, idx, data, reload, opener) {
    lastOpener = opener || null;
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

    const canDecide =
      write &&
      !data.limited &&
      item.decision &&
      ["pending", "error", "rework", "approved", "scheduled"].includes(
        item.status,
      );

    modalHost.innerHTML = `
      <div class="adm-backdrop" id="adm-backdrop">
        <div class="adm-drawer" role="dialog" aria-modal="true" aria-label="${e(item.name || item.id)}">
          <div class="adm-modal-head">
            <div class="adm-drawer-id">
              ${pluginThumb(item, "lg")}
              <div>
                <div class="adm-pills">
                  ${pill(labels[item.type] || item.type, "accent", typeGlyph[item.type] || Files)}
                  ${pill(labels[item.status] || item.status, tone, stIcon)}
                </div>
                <h2>${e(item.name || item.id)}${item.version ? ' <span class="adm-ver">v' + e(item.version) + "</span>" : ""}</h2>
                <div class="adm-meta-row">
                  ${note(tgUser(item.username, item.user_id), date(item.submitted_at))}
                  <button type="button" class="adm-icon-btn" data-copy="${e(item.id)}" aria-label="Скопировать ID заявки" title="Скопировать ID: ${e(item.id)}">${ic(FileCopy, 14)}</button>
                </div>
              </div>
            </div>
            <button type="button" class="adm-close" id="adm-close" aria-label="Закрыть">${ic(X, 18)}</button>
          </div>
          <div class="adm-modal-body adm-split">
            <div class="adm-col-main">
              ${
                (item.examples || []).length
                  ? `<div class="adm-block"><h4>Примеры работы (${item.examples.length})</h4><div class="adm-media-grid">${item.examples
                      .map((ex) => {
                        const url = `/api/admin/media/${encodeURIComponent(item.id)}/${ex.idx}`;
                        return ex.type === "video"
                          ? `<video class="adm-media-item" src="${url}" controls playsinline muted preload="metadata"></video>`
                          : `<a class="adm-media-link" href="${url}" target="_blank" rel="noopener"><img class="adm-media-item" src="${url}" alt="Пример работы" loading="lazy" /></a>`;
                      })
                      .join("")}</div></div>`
                  : ""
              }
              ${item.description_ru || item.description ? '<div class="adm-block"><h4>Описание</h4><p>' + e(item.description_ru || item.description) + "</p></div>" : ""}
              ${item.usage_ru ? '<div class="adm-block"><h4>Использование</h4><p>' + e(item.usage_ru) + "</p></div>" : ""}
              ${item.changelog ? '<div class="adm-block"><h4>Список изменений</h4><p>' + e(item.changelog) + "</p></div>" : ""}
              ${item.admin_comment ? '<div class="adm-block warn"><h4>Комментарий модерации</h4><p>' + e(item.admin_comment) + "</p></div>" : ""}
              ${item.appeal_comment ? '<div class="adm-block accent"><h4>Апелляция</h4><p>' + e(item.appeal_comment) + "</p></div>" : ""}
              ${item.sha256 ? `<div class="adm-block"><div class="adm-block-head"><h4>SHA-256</h4><button type="button" class="adm-icon-btn" data-copy="${e(item.sha256)}" aria-label="Скопировать SHA-256">${ic(FileCopy, 14)}</button></div><code class="adm-hash">${e(item.sha256)}</code></div>` : ""}
              <div class="adm-block"><h4>Голоса (${(item.votes || []).length})</h4>${votesHtml}</div>
            </div>
            <div class="adm-col-side">
            ${
              (write && item.votable) || canDecide
                ? `
            <div class="adm-block adm-actions-box">
              <h4>Действия модерации</h4>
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
        if (!confirm(cfg.btnLabel + " · " + item.id + "?")) return;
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
      b.onclick = async () => {
        const val = b.dataset.instant;
        if (!confirm(b.textContent.trim() + " · " + item.id + "?")) return;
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
    body.innerHTML = '<div class="adm-loading">Загрузка…</div>';
    try {
      if (section === "overview") {
        const ov = await api("/api/admin/overview");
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
                      `<span class="adm-fseg ${tone}" style="flex:${cnt}" title="${e(title)}: ${cnt}"></span>`,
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
                        <span class="adm-bar-track"><i style="width:${Math.max(6, Math.round(((p.opens || 0) / maxPluginOpens) * 100))}%"></i></span>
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
                  <span>${e(ev.actor || ev.actor_id || "")}${ev.request_id ? " · " + e(ev.request_id) : ""}</span>
                  <small>${date(ev.created_at)}</small>
                </div>`,
                )
                .join("")}
            </div>
          </div>`
              : ""
          }
        `;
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
            if (
              !confirm(
                next
                  ? "Включить режим обслуживания?"
                  : "Выключить режим обслуживания?",
              )
            )
              return;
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
            if (!confirm("Перевыпустить ваш личный API-ключ? Старый ключ сразу перестанет работать.")) return;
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
                    if (!confirm("Отозвать ключ у ID " + b.dataset.revokeUid + "?")) return;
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

      if (section === "blocklist") {
        const bl = await api("/api/admin/blocklist");
        if (n !== seq) return;
        body.onchange = null;
        body.innerHTML = `
          <div class="adm-section-head">
            <h2>${ic(Prohibited, 20)} Чёрный список плагинов</h2>
            ${pill("Записей: " + bl.items.length, "bad")}
          </div>
          ${
            bl.writable
              ? `<article class="adm-composer">${form(
                  "bl-add",
                  `<input name="slug" placeholder="Slug или название плагина" maxlength="120" required>
                   <input name="description" placeholder="Описание плагина (необязательно)" maxlength="400">
                   <input name="reason" placeholder="Причина блокировки (необязательно)" maxlength="300">
                   <button>${ic(Plus, 15)}Добавить</button>`,
                )}</article>`
              : ""
          }
          <div class="adm-list">
            ${
              bl.items
                .map((item) => {
                  const obj =
                    typeof item === "string"
                      ? { slug: item, name: item, description: "", reason: "", cover: "" }
                      : item;
                  return `
              <article class="adm-bl-card">
                <div class="adm-req-head">
                  ${pluginThumb(obj, "md", true)}
                  <div class="adm-req-title">
                    <h3>${e(obj.name || obj.slug)}</h3>
                    <small>${e(obj.slug)}</small>
                  </div>
                </div>
                ${obj.description ? '<p class="adm-snippet">' + e(obj.description) + "</p>" : ""}
                ${obj.reason ? `<div class="adm-bl-reason">${ic(Alert, 14)}<span>${e(obj.reason)}</span></div>` : ""}
                <div class="adm-bl-foot">
                  <button type="button" class="adm-icon-btn" data-copy="${e(obj.slug)}" aria-label="Скопировать slug">${ic(FileCopy, 14)}</button>
                  ${bl.writable ? `<button type="button" class="adm-btn-bad" data-bl-remove="${e(obj.slug)}">${ic(DeleteBin, 14)}Удалить</button>` : ""}
                </div>
              </article>`;
                })
                .join("") || "<article><p>Чёрный список пуст</p></article>"
            }
          </div>`;
        body.querySelectorAll("[data-copy]").forEach((b) => {
          b.onclick = async () => {
            try {
              await navigator.clipboard.writeText(b.dataset.copy);
              toast("Slug скопирован");
            } catch {}
          };
        });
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
        body.querySelectorAll("[data-bl-remove]").forEach((b) => {
          b.onclick = async () => {
            if (
              !confirm(
                "Удалить «" + b.dataset.blRemove + "» из чёрного списка?",
              )
            )
              return;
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
          };
        });
        return;
      }

      const data = await api(
        "/api/admin/" +
          section +
          "?" +
          new URLSearchParams({ page, q, filter }),
      );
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
      const searchHtml = ["broadcast", "poster"].includes(section)
        ? ""
        : '<input aria-label="Поиск" placeholder="Поиск по имени или ID" name="q" value="' +
          e(q) +
          '">';
      const selectHtml = choices
        ? '<select aria-label="Статус" name="filter"><option value="">Все статусы</option>' +
          choices
            .map(
              (k) =>
                `<option value="${k}" ${k === filter ? "selected" : ""}>${label(k)}</option>`,
            )
            .join("") +
          "</select>"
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
            selectHtml +
            `<button>${ic(Search, 15)}${searchHtml ? "Найти" : "Обновить"}</button>`,
        )}<span class="adm-count">Записей: ${e(data.total)}</span></div>` +
        composer(section, data) +
        '<div class="adm-list">' +
        (listHtml || "<article><p>Нет записей</p></article>") +
        "</div>" +
        `<div class="adm-pager"><button type="button" data-step="-1" ${page ? "" : "disabled"}>${ic(ChevronLeft, 16)}Назад</button><span>Стр. ${page + 1}</span><button type="button" data-step="1" ${(page + 1) * data.limit >= data.total ? "disabled" : ""}>Далее${ic(ChevronRight, 16)}</button></div>`;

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
          filter = payload.filter || "";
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
          if (
            !confirm(
              "Отправить сообщение группе «" +
                f.elements.kind.selectedOptions[0].text +
                "»?\n\n" +
                payload.text,
            )
          )
            return;
          payload.confirm = payload.kind;
        } else if (action === "schedule") {
          if (
            !confirm(
              "Запланировать пост в канале «" +
                f.elements.channel.selectedOptions[0].text +
                "»?",
            )
          )
            return;
          payload.run_at = new Date(payload.run_at).toISOString();
        } else if (action === "cancel") {
          if (!confirm("Отменить отложенную публикацию?")) return;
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
    page = 0;
    load();
  };

  await load();
}
