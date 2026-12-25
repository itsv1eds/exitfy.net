import { api, esc, toast } from "./utils.js";

const tabs = {
  overview: "Обзор",
  queue: "Заявки",
  catalog: "Каталог",
  users: "Пользователи",
  blocklist: "Чёрный список",
  poster: "Постинг",
  broadcast: "Рассылки",
  audit: "Журнал",
  preferences: "Уведомления",
};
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
const statusTone = {
  pending: "warn",
  rework: "warn",
  approved: "ok",
  published: "ok",
  scheduled: "accent",
  rejected: "bad",
  error: "bad",
  sent: "ok",
  completed: "ok",
  canceled: "muted",
  running: "accent",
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
const pill = (text, tone = "muted") =>
  `<span class="adm-pill ${tone}">${e(text)}</span>`;
const date = (value) =>
  value && !isNaN(Date.parse(value))
    ? new Date(value).toLocaleString("ru-RU")
    : "";
const note = (...xs) => "<small>" + xs.filter(Boolean).join(" · ") + "</small>";
const para = (x) => (x ? "<p>" + e(x) + "</p>" : "");
const reason =
  '<input name="reason" placeholder="Причина или выберите шаблон выше" aria-label="Причина" maxlength="500" required>';
const message =
  '<textarea name="text" placeholder="Текст без разметки" aria-label="Текст без разметки" maxlength="3500" required></textarea>';
const form = (action, fields, idx = "") =>
  `<form data-action="${action}" data-index="${idx}">${fields}</form>`;

function queuePreviewCard(x, i, data) {
  const yes = (x.votes || []).filter((v) => v.vote === "yes").length;
  const no = (x.votes || []).filter((v) => v.vote === "no").length;
  const tone = statusTone[x.status] || "muted";
  const summary = (x.description_ru || x.description || x.changelog || "").slice(
    0,
    150,
  );
  return `
    <article class="adm-req-card" data-open-req="${i}" tabindex="0" role="button">
      <div class="adm-req-top">
        <div class="adm-pills">
          ${pill(labels[x.type] || x.type, "accent")}
          ${pill(labels[x.status] || x.status, tone)}
        </div>
        <small>${date(x.submitted_at)}</small>
      </div>
      <h3>${e(x.name || x.id)}${x.version ? ' <span class="adm-ver">v' + e(x.version) + "</span>" : ""}</h3>
      ${note(x.username ? "@" + e(x.username) : "ID " + e(x.user_id), e(x.id))}
      ${summary ? '<p class="adm-snippet">' + e(summary) + "</p>" : ""}
      <div class="adm-req-foot">
        <span class="adm-votes-pill">За: ${yes} · Против: ${no}</span>
        <span class="adm-open-hint">Открыть карточку →</span>
      </div>
    </article>`;
}

function card(section, x, i, data) {
  const write = data.writable;
  const heading = (title) => `<h3>${e(title)}</h3>`;
  switch (section) {
    case "catalog":
      return (
        note(label(x.status), date(x.updated_at)) +
        heading(x.name || x.id) +
        note(e(x.id), e(x.version)) +
        (write
          ? form(
              "category",
              '<div class="adm-cat-grid">' +
                data.categories
                  .map(
                    (k) =>
                      `<label><input type="checkbox" name="categories" value="${e(k)}" ${x.categories.includes(k) ? "checked" : ""}>${e(cats[k])}</label>`,
                  )
                  .join("") +
                "</div><button>Сохранить категории</button>",
              i,
            )
          : para(x.categories.map((k) => cats[k]).join(", ")))
      );
    case "users":
      return (
        `<div class="adm-pills">${pill(x.banned ? "Заблокирован" : "Активен", x.banned ? "bad" : "ok")}${pill(x.language || "ru", "muted")}</div>` +
        heading(x.username ? "@" + x.username : x.first_name || x.id) +
        note("ID " + e(x.id)) +
        para(x.ban_reason) +
        (write
          ? form(
              "ban",
              x.banned
                ? "<button>Разблокировать</button>"
                : reason + "<button>Заблокировать</button>",
              i,
            )
          : "")
      );
    case "poster":
      return (
        `<div class="adm-pills">${pill(labels[x.status] || x.status, statusTone[x.status] || "muted")}</div>` +
        note(date(x.run_at)) +
        heading(
          data.channels.find((c) => c.chat_id === x.chat_id)?.title ||
            x.chat_id,
        ) +
        para(x.text) +
        (write && x.status === "scheduled"
          ? form("cancel", "<button>Отменить публикацию</button>", i)
          : "")
      );
    case "broadcast":
      return (
        `<div class="adm-pills">${pill(labels[x.status] || x.status, statusTone[x.status] || "muted")}</div>` +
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
      '<article class="adm-composer"><h3>Новый отложенный пост</h3>' +
      form(
        "schedule",
        '<select name="channel" aria-label="Канал">' +
          data.channels
            .map(
              (c) => `<option value="${e(c.chat_id)}">${e(c.title)}</option>`,
            )
            .join("") +
          '</select><label>Местное время <input type="datetime-local" name="run_at" required></label><label>Повтор (дней) <input name="repeat_days" type="number" min="0" max="365" value="0"></label><label>Автоудаление (мин) <input name="delete_after_minutes" type="number" min="0" max="2879" value="0"></label><small>0 отключает повтор или удаление</small>' +
          message +
          "<button>Запланировать</button>",
      ) +
      "</article>"
    );
  }
  if (section === "broadcast")
    return (
      '<article class="adm-composer"><h3>Новая рассылка</h3>' +
      form(
        "broadcast",
        '<select name="kind" aria-label="Получатели"><option value="moderation">Модераторы</option><option value="all">Все подписавшиеся на рассылку</option></select>' +
          message +
          "<button>Начать рассылку</button>",
      ) +
      "</article>"
    );
  return "";
}

export async function admin(root, limited = false) {
  root.innerHTML =
    '<section class="adm-panel"><div class="adm-head"><h1>Управление</h1><span class="adm-mode"></span></div><div class="adm-tabs"></div><div class="adm-body"></div><div class="adm-modal-host"></div></section>';
  if (limited) root.querySelector("h1").textContent = "Модерация";
  const nav = root.querySelector(".adm-tabs"),
    body = root.querySelector(".adm-body"),
    modalHost = root.querySelector(".adm-modal-host"),
    modeBadge = root.querySelector(".adm-mode");
  let section = "overview",
    q = "",
    filter = "",
    page = 0,
    seq = 0,
    pendingCount = 0,
    tplCache = null;

  async function getTemplates() {
    if (tplCache) return tplCache;
    try {
      tplCache = await api("/api/admin/templates");
    } catch {
      tplCache = { reject: [], approve: [], update_reject: [], update_approve: [] };
    }
    return tplCache;
  }

  function closeModal() {
    modalHost.replaceChildren();
    document.body.classList.remove("adm-modal-open");
  }

  async function openRequestModal(item, idx, data, reload) {
    const tpls = await getTemplates();
    const isUpdate = item.type === "update";
    const rejTpls = isUpdate ? tpls.update_reject || [] : tpls.reject || [];
    const appTpls = isUpdate ? tpls.update_approve || [] : tpls.approve || [];
    const write = data.writable;
    const tone = statusTone[item.status] || "muted";
    const votesHtml = (item.votes || []).length
      ? '<ul class="adm-votes-list">' +
        item.votes
          .map(
            (v) =>
              `<li>${pill(v.vote === "yes" ? "За" : "Против", v.vote === "yes" ? "ok" : "bad")} <strong>${v.mine ? "Вы" : "Модератор"}</strong> — ${e(v.reason)}</li>`,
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
        <div class="adm-modal" role="dialog" aria-modal="true">
          <div class="adm-modal-head">
            <div>
              <div class="adm-pills">
                ${pill(labels[item.type] || item.type, "accent")}
                ${pill(labels[item.status] || item.status, tone)}
              </div>
              <h2>${e(item.name || item.id)}${item.version ? ' <span class="adm-ver">v' + e(item.version) + "</span>" : ""}</h2>
              ${note(item.username ? "@" + e(item.username) : "ID " + e(item.user_id), "Заявка " + e(item.id), date(item.submitted_at))}
            </div>
            <button type="button" class="adm-close" id="adm-close" aria-label="Закрыть">✕</button>
          </div>
          <div class="adm-modal-body adm-split">
            <div class="adm-col-main">
              ${item.description_ru || item.description ? '<div class="adm-block"><h4>Описание</h4><p>' + e(item.description_ru || item.description) + "</p></div>" : ""}
              ${item.usage_ru ? '<div class="adm-block"><h4>Использование</h4><p>' + e(item.usage_ru) + "</p></div>" : ""}
              ${item.changelog ? '<div class="adm-block"><h4>Список изменений</h4><p>' + e(item.changelog) + "</p></div>" : ""}
              ${item.admin_comment ? '<div class="adm-block"><h4>Комментарий модерации</h4><p>' + e(item.admin_comment) + "</p></div>" : ""}
              ${item.appeal_comment ? '<div class="adm-block"><h4>Апелляция</h4><p>' + e(item.appeal_comment) + "</p></div>" : ""}
              ${item.sha256 ? '<div class="adm-block"><h4>SHA-256</h4><code class="adm-hash">' + e(item.sha256) + "</code></div>" : ""}
              <div class="adm-block"><h4>Голоса (${(item.votes || []).length})</h4>${votesHtml}</div>
            </div>
            <div class="adm-col-side">

            ${
              (write && item.votable) || canDecide
                ? `
            <div class="adm-block adm-actions-box">
              <h4>Шаблоны причин</h4>
              ${
                rejTpls.length
                  ? '<div class="adm-tpl-group"><small>Отклонение / доработка:</small><div class="adm-tpl-chips">' +
                    rejTpls
                      .map(
                        (t) =>
                          `<button type="button" class="adm-tpl-chip" data-tpl="${e(t)}">${e(t.length > 64 ? t.slice(0, 64) + "…" : t)}</button>`,
                      )
                      .join("") +
                    "</div></div>"
                  : ""
              }
              ${
                appTpls.length
                  ? '<div class="adm-tpl-group"><small>Одобрение / голос «За»:</small><div class="adm-tpl-chips">' +
                    appTpls
                      .map(
                        (t) =>
                          `<button type="button" class="adm-tpl-chip ok" data-tpl="${e(t)}">${e(t.length > 64 ? t.slice(0, 64) + "…" : t)}</button>`,
                      )
                      .join("") +
                    "</div></div>"
                  : ""
              }

              ${
                write && item.votable
                  ? `<form class="adm-modal-form" data-maction="vote">
                      <label>Комментарий к голосу<textarea name="reason" rows="2" maxlength="500" placeholder="Выберите шаблон выше или напишите причину" required></textarea></label>
                      <div class="adm-btn-row">
                        <button type="submit" value="yes" class="adm-btn-ok">Голосовать «За»</button>
                        <button type="submit" value="no" class="adm-btn-bad">Голосовать «Против»</button>
                      </div>
                    </form>`
                  : ""
              }

              ${
                canDecide
                  ? `
                  <div class="adm-decision-box">
                    ${
                      ["approved", "scheduled"].includes(item.status)
                        ? `<form class="adm-modal-form" data-maction="decision">
                            <div class="adm-btn-row">
                              <button type="submit" value="publish" class="adm-btn-primary">Опубликовать в канале</button>
                            </div>
                          </form>` +
                          (item.type === "new"
                            ? `<form class="adm-modal-form" data-maction="decision">
                                <label>Запланировать публикацию (местное время)<input type="datetime-local" name="run_at" required></label>
                                <button type="submit" value="schedule">Запланировать</button>
                              </form>`
                            : "")
                        : `<form class="adm-modal-form" data-maction="decision">
                            <button type="submit" value="approve" class="adm-btn-primary">Одобрить без публикации</button>
                          </form>`
                    }
                    <form class="adm-modal-form" data-maction="decision">
                      <label>Причина доработки / отклонения<textarea name="reason" rows="3" maxlength="500" placeholder="Выберите шаблон выше или введите причину" required></textarea></label>
                      <div class="adm-btn-row">
                        <button type="submit" value="rework" class="adm-btn-warn">На доработку</button>
                        <button type="submit" value="reject" class="adm-btn-bad">${item.appeal ? "Отклонить апелляцию и заблокировать" : "Отклонить заявку"}</button>
                      </div>
                    </form>
                  </div>`
                  : ""
              }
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
    modalHost.querySelectorAll("[data-tpl]").forEach((chip) => {
      chip.onclick = () => {
        const text = chip.dataset.tpl;
        const fields = modalHost.querySelectorAll('textarea[name="reason"]');
        fields.forEach((f) => {
          f.value = f.value ? f.value + "\n" + text : text;
        });
        fields[fields.length - 1]?.focus();
      };
    });
    modalHost.querySelectorAll("form[data-maction]").forEach((f) => {
      f.onsubmit = async (ev) => {
        ev.preventDefault();
        const action = f.dataset.maction;
        const payload = Object.fromEntries(new FormData(f));
        Object.assign(payload, { id: item.id, rev: item.rev });
        if (action === "vote") payload.vote = ev.submitter?.value;
        if (action === "decision") {
          payload.decision = payload.confirm = ev.submitter?.value;
          if (payload.run_at)
            payload.run_at = new Date(payload.run_at).toISOString();
        }
        if (
          !confirm(
            (ev.submitter?.textContent || "Подтвердить") + " · " + item.id + "?",
          )
        )
          return;
        const btns = f.querySelectorAll("button");
        btns.forEach((b) => (b.disabled = true));
        try {
          const res = await api("/api/admin/" + action, payload);
          toast(res.message);
          closeModal();
          await reload();
        } catch (err) {
          toast(err.message);
          btns.forEach((b) => (b.disabled = false));
        }
      };
    });
  }

  function renderTabs() {
    const allowed = limited
      ? {
          overview: tabs.overview,
          queue: tabs.queue,
          preferences: tabs.preferences,
        }
      : tabs;
    nav.innerHTML = Object.entries(allowed)
      .map(([k, v]) => {
        const badge =
          k === "queue" && pendingCount > 0
            ? ` <span class="adm-badge">${pendingCount}</span>`
            : "";
        return `<button type="button" data-tab="${k}" aria-pressed="${section === k}">${v}${badge}</button>`;
      })
      .join("");
  }

  async function load() {
    const n = ++seq;
    closeModal();
    renderTabs();
    body.innerHTML = '<div class="adm-loading">Загрузка…</div>';
    try {
      if (section === "overview") {
        const ov = await api("/api/admin/overview");
        if (n !== seq) return;
        pendingCount = ov.queue.pending || 0;
        renderTabs();
        modeBadge.textContent = ov.writable ? "Живой бот" : "Только чтение";
        modeBadge.className = "adm-mode " + (ov.writable ? "live" : "ro");
        body.onchange = null;
        body.onsubmit = null;
        body.innerHTML = `
          <div class="adm-kpis">
            <button type="button" class="adm-kpi ${ov.queue.pending ? "accent" : ""}" data-go="queue" data-filter="${ov.queue.pending ? "pending" : ""}">
              <strong>${e(ov.queue.pending)}</strong>
              <span>На проверке</span>
              <small>Всего заявок: ${e(ov.queue.total)}</small>
            </button>
            <button type="button" class="adm-kpi" data-go="queue" data-filter="rework">
              <strong>${e(ov.queue.scheduled + ov.queue.rework)}</strong>
              <span>Отложенные и доработка</span>
              <small>Заплан.: ${e(ov.queue.scheduled)} · Дораб.: ${e(ov.queue.rework)}</small>
            </button>
            <button type="button" class="adm-kpi" data-go="${limited ? "overview" : "catalog"}">
              <strong>${e(ov.catalog.plugins)}</strong>
              <span>Плагины в каталоге</span>
              <small>Иконпаков: ${e(ov.catalog.icons)}</small>
            </button>
            <button type="button" class="adm-kpi" data-go="${limited ? "overview" : "users"}">
              <strong>${e(ov.users.total)}</strong>
              <span>Пользователи</span>
              <small>Банов: ${e(ov.users.banned)} · Подписок: ${e(ov.users.subscriptions)}</small>
            </button>
          </div>

          ${
            !limited
              ? `
          <div class="adm-actions-bar">
            <article class="adm-action-card">
              <h3>Резервное копирование</h3>
              <small>${ov.backup.auto_enabled ? "Автобэкап каждые " + e(ov.backup.interval_hours) + " ч" : "Автобэкап выключен"}${ov.backup.last_run ? " · Последний: " + date(ov.backup.last_run) : ""}</small>
              <button type="button" id="adm-backup-now" ${ov.writable ? "" : "disabled"}>Отправить бэкап в Telegram</button>
            </article>
            <article class="adm-action-card">
              <h3>Режим обслуживания</h3>
              <small>${ov.maintenance.enabled ? "Бот сейчас в режиме обслуживания" : "Бот работает в штатном режиме"}</small>
              <button type="button" id="adm-maint-toggle" ${ov.writable ? "" : "disabled"}>${ov.maintenance.enabled ? "Выключить обслуживание" : "Включить обслуживание"}</button>
            </article>
            <article class="adm-action-card">
              <h3>Чёрный список плагинов</h3>
              <small>Заблокировано записей: ${e(ov.blocklist_count)}</small>
              <button type="button" data-go="blocklist">Открыть список</button>
            </article>
          </div>`
              : ""
          }

          ${
            ov.recent_audit?.length
              ? `
          <div class="adm-recent">
            <div class="adm-recent-head">
              <h2>Последние события</h2>
              <button type="button" data-go="audit">Весь журнал</button>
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
              backupBtn.textContent = "Отправить бэкап в Telegram";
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
                  ? "Включить режим обслуживания в боте?"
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
        return;
      }

      if (section === "blocklist") {
        const bl = await api("/api/admin/blocklist");
        if (n !== seq) return;
        body.onchange = null;
        body.innerHTML = `
          ${
            bl.writable
              ? form(
                  "bl-add",
                  '<input name="slug" placeholder="Slug или название плагина" maxlength="120" required><button>Добавить в чёрный список</button>',
                )
              : ""
          }
          <div class="adm-list">
            ${
              bl.items
                .map(
                  (slug) => `
              <article class="adm-bl-item">
                <strong>${e(slug)}</strong>
                ${bl.writable ? `<button type="button" data-bl-remove="${e(slug)}">Удалить</button>` : ""}
              </article>`,
                )
                .join("") || "<article><p>Чёрный список пуст</p></article>"
            }
          </div>`;
        body.onsubmit = async (ev) => {
          ev.preventDefault();
          const slug = new FormData(ev.target).get("slug");
          try {
            await api("/api/admin/blocklist", { slug, action: "add" });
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
          "<h2>Мои уведомления в Telegram</h2>" +
          data
            .map(
              (x, i) =>
                '<form><label><input data-row="' +
                i +
                '" type="checkbox" ' +
                (x.enabled ? "checked" : "") +
                "> " +
                e(x.label) +
                "</label></form>",
            )
            .join("");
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
      const search = ["broadcast", "poster"].includes(section)
        ? ""
        : '<input aria-label="Поиск" placeholder="Поиск по имени или ID" name="q" value="' +
          e(q) +
          '">';
      const select = choices
        ? '<select aria-label="Статус" name="filter"><option value="">Все</option>' +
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
          ? data.items.map((x, i) => queuePreviewCard(x, i, data)).join("")
          : data.items
              .map((x, i) => "<article>" + card(section, x, i, data) + "</article>")
              .join("");

      body.innerHTML =
        note(
          data.writable ? "Изменения попадут в бот" : "Только чтение",
          "Записей " + e(data.total),
        ) +
        form(
          "search",
          search +
            select +
            "<button>" +
            (search ? "Найти" : "Обновить") +
            "</button>",
        ) +
        composer(section, data) +
        '<div class="adm-list">' +
        (listHtml || "<article><p>Нет записей</p></article>") +
        "</div>" +
        `<div class="adm-tabs"><button type="button" data-step="-1" ${page ? "" : "disabled"}>Назад</button><span>${page + 1}</span><button type="button" data-step="1" ${(page + 1) * data.limit >= data.total ? "disabled" : ""}>Далее</button></div>`;

      if (section === "queue") {
        body.querySelectorAll("[data-open-req]").forEach((el) => {
          const open = () => {
            const idx = Number(el.dataset.openReq);
            if (data.items[idx]) openRequestModal(data.items[idx], idx, data, load);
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
        } else if (
          !confirm(
            (ev.submitter?.textContent || "Подтвердить") +
              " · " +
              payload.id +
              "?",
          )
        )
          return;
        const buttons = f.querySelectorAll("button");
        buttons.forEach((b) => (b.disabled = true));
        try {
          const result = await api("/api/admin/" + action, payload);
          toast(result.message);
          if (seq === n) await load();
        } catch (error) {
          toast(error.message);
          buttons.forEach((b) => (b.disabled = false));
        }
      };
    } catch (error) {
      if (seq === n) {
        body.innerHTML =
          "<article><h3>Не удалось загрузить раздел</h3><p>" +
          e(error.message || "Ошибка запроса") +
          '</p><button type="button" id="adm-retry">Повторить</button></article>';
        const retry = body.querySelector("#adm-retry");
        if (retry) retry.onclick = () => load();
      }
    }
  }
  nav.onclick = (ev) => {
    const btn = ev.target.closest("[data-tab]");
    if (!btn) return;
    section = btn.dataset.tab;
    q = "";
    page = 0;
    filter = section === "queue" && pendingCount > 0 ? "pending" : "";
    load();
  };
  body.onclick = (ev) => {
    const step = ev.target.closest("[data-step]")?.dataset.step;
    if (step) {
      page += Number(step);
      load();
    }
  };
  await load();
}
