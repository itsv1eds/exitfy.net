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
  new: "Новая заявка",
  update: "Обновление",
  delete: "Удаление",
  unban_appeal: "Апелляция",
  1: "Заблокированы",
  0: "Без блокировки",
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
const date = (value) =>
  value && !isNaN(Date.parse(value))
    ? new Date(value).toLocaleString("ru-RU")
    : "";
const note = (...xs) => "<small>" + xs.filter(Boolean).join(" · ") + "</small>";
const para = (x) => (x ? "<p>" + e(x) + "</p>" : "");
const reason =
  '<input name="reason" placeholder="Причина" aria-label="Причина" maxlength="500" required>';
const message =
  '<textarea name="text" placeholder="Текст без разметки" aria-label="Текст без разметки" maxlength="3500" required></textarea>';
const form = (action, fields, idx = "") =>
  `<form data-action="${action}" data-index="${idx}">${fields}</form>`;

function card(section, x, i, data) {
  const write = data.writable;
  const heading = (title) => `<h3>${e(title)}</h3>`;
  switch (section) {
    case "queue": {
      const votes = x.votes
        .map(
          (v) =>
            "<li>" +
            (v.mine ? "Вы · " : "") +
            (v.vote === "yes" ? "За" : "Против") +
            " — " +
            e(v.reason) +
            "</li>",
        )
        .join("");
      return (
        note(label(x.type), label(x.status), date(x.submitted_at)) +
        heading(x.name || x.id) +
        note(
          e(x.id),
          e(x.version),
          e(x.user_id),
          x.username && "@" + e(x.username),
        ) +
        para(x.description_ru || x.description) +
        para(x.usage_ru) +
        para(x.changelog) +
        para(x.admin_comment) +
        para(x.appeal_comment) +
        para(x.sha256) +
        (votes
          ? `<details><summary>Голоса · ${x.votes.length}</summary><ul>${votes}</ul></details>`
          : note(data.limited ? "Вы ещё не голосовали" : "Пока нет голосов")) +
        (write && x.votable
          ? form(
              "vote",
              reason +
                '<button value="yes">За</button><button value="no">Против</button>',
              i,
            )
          : "") +
        (write &&
        !data.limited &&
        x.decision &&
        ["pending", "error", "rework", "approved", "scheduled"].includes(
          x.status,
        )
          ? (["approved", "scheduled"].includes(x.status)
              ? form(
                  "decision",
                  '<button value="publish">Опубликовать в канале</button>',
                  i,
                ) +
                (x.type === "new"
                  ? form(
                      "decision",
                      '<label>Местное время <input type="datetime-local" name="run_at" required></label><button value="schedule">Запланировать публикацию</button>',
                      i,
                    )
                  : "")
              : form(
                  "decision",
                  '<button value="approve">Одобрить без публикации</button>',
                  i,
                )) +
            form(
              "decision",
              reason +
                '<button value="rework">На доработку</button><button value="reject">' +
                (x.appeal
                  ? "Отклонить апелляцию и заблокировать плагин"
                  : "Отклонить заявку") +
                "</button>",
              i,
            )
          : "")
      );
    }
    case "catalog":
      return (
        note(label(x.status), date(x.updated_at)) +
        heading(x.name || x.id) +
        note(e(x.id), e(x.version)) +
        (write
          ? form(
              "category",
              data.categories
                .map(
                  (k) =>
                    `<label><input type="checkbox" name="categories" value="${e(k)}" ${x.categories.includes(k) ? "checked" : ""}>${e(cats[k])}</label>`,
                )
                .join("") + "<button>Сохранить категории</button>",
              i,
            )
          : para(x.categories.map((k) => cats[k]).join(", ")))
      );
    case "users":
      return (
        note(x.banned ? "Заблокирован" : "Есть доступ", e(x.language)) +
        heading(x.username ? "@" + x.username : x.first_name || x.id) +
        note(e(x.id)) +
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
        note(label(x.status), date(x.run_at)) +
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
        note(date(x.created_at), label(x.status), e(x.actor_id)) +
        heading(x.kind === "all" ? "Пользователи" : "Модераторы") +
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
    return form(
      "schedule",
      '<select name="channel" aria-label="Канал">' +
        data.channels
          .map((c) => `<option value="${e(c.chat_id)}">${e(c.title)}</option>`)
          .join("") +
        '</select><label>Местное время <input type="datetime-local" name="run_at" required></label><label>Интервал повтора в днях <input name="repeat_days" type="number" min="0" max="365" value="0"></label><label>До удаления в минутах <input name="delete_after_minutes" type="number" min="0" max="2879" value="0"></label><small>0 отключает повтор или удаление</small>' +
        message +
        "<button>Запланировать</button>",
    );
  }
  if (section === "broadcast")
    return form(
      "broadcast",
      '<select name="kind" aria-label="Получатели"><option value="moderation">Модераторы</option><option value="all">Все подписавшиеся на рассылку</option></select>' +
        message +
        "<button>Начать рассылку</button>",
    );
  return "";
}

export async function admin(root, limited = false) {
  root.innerHTML =
    '<section class="ad-panel"><div class="ad-head"><h1>Управление</h1><span class="ad-mode"></span></div><div class="ad-tabs"></div><div class="ad-body"></div></section>';
  if (limited) root.querySelector("h1").textContent = "Модерация";
  const nav = root.querySelector(".ad-tabs"),
    body = root.querySelector(".ad-body"),
    modeBadge = root.querySelector(".ad-mode");
  let section = "overview",
    q = "",
    filter = "",
    page = 0,
    seq = 0,
    pendingCount = 0;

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
            ? ` <span class="ad-badge">${pendingCount}</span>`
            : "";
        return `<button type="button" data-tab="${k}" aria-pressed="${section === k}">${v}${badge}</button>`;
      })
      .join("");
  }

  async function load() {
    const n = ++seq;
    renderTabs();
    body.innerHTML = '<div class="ad-loading">Загрузка…</div>';
    try {
      if (section === "overview") {
        const ov = await api("/api/admin/overview");
        if (n !== seq) return;
        pendingCount = ov.queue.pending || 0;
        renderTabs();
        modeBadge.textContent = ov.writable ? "Живой бот" : "Только чтение";
        modeBadge.className = "ad-mode " + (ov.writable ? "live" : "ro");
        body.onchange = null;
        body.onsubmit = null;
        body.innerHTML = `
          <div class="ad-kpis">
            <button type="button" class="ad-kpi ${ov.queue.pending ? "accent" : ""}" data-go="queue" data-filter="${ov.queue.pending ? "pending" : ""}">
              <strong>${e(ov.queue.pending)}</strong>
              <span>На проверке</span>
              <small>Всего заявок: ${e(ov.queue.total)}</small>
            </button>
            <button type="button" class="ad-kpi" data-go="queue" data-filter="scheduled">
              <strong>${e(ov.queue.scheduled + ov.queue.rework)}</strong>
              <span>Отложенные и доработка</span>
              <small>Заплан.: ${e(ov.queue.scheduled)} · Дораб.: ${e(ov.queue.rework)}</small>
            </button>
            <button type="button" class="ad-kpi" data-go="${limited ? "overview" : "catalog"}">
              <strong>${e(ov.catalog.plugins)}</strong>
              <span>Плагины в каталоге</span>
              <small>Иконпаков: ${e(ov.catalog.icons)}</small>
            </button>
            <button type="button" class="ad-kpi" data-go="${limited ? "overview" : "users"}">
              <strong>${e(ov.users.total)}</strong>
              <span>Пользователи</span>
              <small>Банов: ${e(ov.users.banned)} · Подписок: ${e(ov.users.subscriptions)}</small>
            </button>
          </div>

          ${
            !limited
              ? `
          <div class="ad-actions-bar">
            <article class="ad-action-card">
              <h3>Резервное копирование</h3>
              <small>${ov.backup.auto_enabled ? "Автобэкап каждые " + e(ov.backup.interval_hours) + " ч" : "Автобэкап выключен"}${ov.backup.last_run ? " · Последний: " + date(ov.backup.last_run) : ""}</small>
              <button type="button" id="ad-backup-now" ${ov.writable ? "" : "disabled"}>Отправить бэкап в Telegram</button>
            </article>
            <article class="ad-action-card">
              <h3>Режим обслуживания</h3>
              <small>${ov.maintenance.enabled ? "Бот сейчас в режиме обслуживания" : "Бот работает в штатном режиме"}</small>
              <button type="button" id="ad-maint-toggle" ${ov.writable ? "" : "disabled"}>${ov.maintenance.enabled ? "Выключить обслуживание" : "Включить обслуживание"}</button>
            </article>
            <article class="ad-action-card">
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
          <div class="ad-recent">
            <div class="ad-recent-head">
              <h2>Последние события</h2>
              <button type="button" data-go="audit">Весь журнал</button>
            </div>
            <div class="ad-audit-list">
              ${ov.recent_audit
                .map(
                  (ev) => `
                <div class="ad-audit-row">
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
        const backupBtn = body.querySelector("#ad-backup-now");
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
        const maintBtn = body.querySelector("#ad-maint-toggle");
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
          <div class="ad-list">
            ${
              bl.items
                .map(
                  (slug) => `
              <article class="ad-bl-item">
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
            if (!confirm("Удалить «" + b.dataset.blRemove + "» из чёрного списка?"))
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
        '<div class="ad-list">' +
        (data.items
          .map((x, i) => "<article>" + card(section, x, i, data) + "</article>")
          .join("") || "<article><p>Нет записей</p></article>") +
        "</div>" +
        `<div class="ad-tabs"><button type="button" data-step="-1" ${page ? "" : "disabled"}>Назад</button><span>${page + 1}</span><button type="button" data-step="1" ${(page + 1) * data.limit >= data.total ? "disabled" : ""}>Далее</button></div>`;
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
          if (action === "decision") {
            payload.decision = payload.confirm = ev.submitter?.value;
            if (payload.run_at)
              payload.run_at = new Date(payload.run_at).toISOString();
          }
          if (action === "ban") payload.banned = !item.banned;
          if (action === "vote") payload.vote = ev.submitter?.value;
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
          '<article><h3>Не удалось загрузить раздел</h3><p>' +
          e(error.message || "Ошибка запроса") +
          '</p><button type="button" id="ad-retry">Повторить</button></article>';
        const retry = body.querySelector("#ad-retry");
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
