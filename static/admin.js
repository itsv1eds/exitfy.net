import { api, esc, toast } from "./utils.js";

const tabs = {
  queue: "Заявки",
  users: "Пользователи",
  catalog: "Каталог",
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
        !data.limited && x.decision &&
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
    '<section class="ad-panel"><h1>Управление</h1><div class="ad-tabs"></div><div class="ad-body"></div></section>';
  if (limited) root.querySelector("h1").textContent = "Модерация";
  const nav = root.querySelector(".ad-tabs"),
    body = root.querySelector(".ad-body");
  let section = "queue",
    q = "",
    filter = "pending",
    page = 0,
    seq = 0;
  async function load() {
    const n = ++seq;
    nav.innerHTML = Object.entries(
      limited ? { queue: tabs.queue, preferences: tabs.preferences } : tabs,
    )
      .map(
        ([k, v]) =>
          `<button data-tab="${k}" aria-pressed="${section === k}">${v}</button>`,
      )
      .join("");
    body.textContent = "Загрузка…";
    try {
      const data = await api(
        "/api/admin/" +
          section +
          "?" +
          new URLSearchParams({ page, q, filter }),
      );
      if (n !== seq) return;
      if (section === "preferences") {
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
          .join("") || "<p>Нет записей</p>") +
        "</div>" +
        `<div class="ad-tabs"><button data-step="-1" ${page ? "" : "disabled"}>Назад</button>${page + 1}<button data-step="1" ${(page + 1) * data.limit >= data.total ? "disabled" : ""}>Далее</button></div>`;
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
      if (seq === n) body.textContent = error.message;
    }
  }
  nav.onclick = (ev) => {
    const next = ev.target.dataset.tab;
    if (!next) return;
    section = next;
    q = "";
    page = 0;
    filter = section === "queue" ? "pending" : "";
    load();
  };
  body.onclick = (ev) => {
    if (ev.target.dataset.step) {
      page += Number(ev.target.dataset.step);
      load();
    }
  };
  await load();
}
