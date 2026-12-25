import { api, esc, toast } from "./utils.js";

const titles = {
  edit: "Редактирование заявки",
  new: "Новый плагин",
  update: "Обновление",
  delete: "Запрос на удаление",
  appeal: "Апелляция",
};
const statuses = {
  draft: "Черновик",
  pending: "На рассмотрении",
  rework: "На доработке",
  approved: "Одобрено",
  scheduled: "Запланировано",
  published: "Опубликовано",
  rejected: "Отклонено",
  deleted: "Удалено",
  withdrawn: "Отозвано",
};
const ver = (item) => (item.version ? " · " + esc(item.version) : "");
const btn = (label, action, index = "", primary = false) =>
  `<button type="button" class="${primary ? "au-primary" : ""}" data-action="${action}" data-index="${index}">${label}</button>`;

export async function author(root, mode = "list", targetIndex = null) {
  const el = document.createElement("section");
  el.className = "au-panel";
  root.replaceChildren(el);
  let data = await api("/api/author");
  const page = (title, body, actions = btn("Мои заявки", "list")) => {
    el.innerHTML = `<header><h1>${title}</h1>${actions}</header>${body}`;
  };
  const list = () => {
    const plugins = data.plugins
      .map(
        (p, i) => `<article>
            <strong>${esc(p.name)}${ver(p)}</strong>
            <div>${btn("Обновить", "update", i)}${btn("Снять с публикации", "delete", i)}</div>
        </article>`,
      )
      .join("");
    const requests = data.requests
      .map(
        (r, i) => `<article>
            <div class="au-meta">${esc(titles[r.type] || r.type || "Заявка")} · ${r.updated ? new Date(r.updated).toLocaleDateString("ru") : ""}</div>
            <strong>${esc(r.name)}${ver(r)}</strong>
            <span>${esc(statuses[r.status] || r.status)}</span>
            ${r.reason ? `<p>${esc(r.reason)}</p>` : ""}
            ${r.editable ? btn("Изменить заявку", "edit", i) : ""}
            ${r.appeal ? btn("Подать апелляцию", "appeal", i) : ""}
        </article>`,
      )
      .join("");
    page(
      "Мои заявки",
      `${plugins ? `<h2>Опубликованные плагины</h2>${plugins}<h2>История заявок</h2>` : ""}
            ${requests || "<article>Здесь появятся ваши заявки и решения модераторов.</article>"}`,
      `<div>${btn("Правила", "rules")}${btn("Подать плагин", "new", "", true)}</div>`,
    );
  };
  const gate = async (index) => {
    const state = await api(
      "/api/author/rules/" + (index == null ? "open" : "next"),
      { index },
    );
    if (!el.isConnected) return;
    if (state.accepted) {
      data.accepted = true;
      return form("new", {});
    }
    const { rule, total, wait } = state;
    page(
      "Правила каталога",
      `<article>
            <div class="au-meta">Раздел ${state.index + 1} из ${total}</div>
            <progress value="${state.index + 1}" max="${total}"></progress>
            <h2>${esc(rule.title)}</h2><p>${esc(rule.body)}</p>
            ${btn("Прочитано", "next", state.index, true)}
        </article>`,
    );
    const button = el.querySelector("[data-action=next]");
    const end = performance.now() + wait * 1000;
    const tick = () => {
      if (!button.isConnected) return;
      const left = Math.ceil((end - performance.now()) / 1000);
      button.disabled = left > 0;
      button.textContent =
        left > 0
          ? `Прочитано · ${left} с`
          : state.index + 1 === total
            ? "Прочитано, продолжить"
            : "Следующий раздел";
      if (left > 0) setTimeout(tick, 500);
    };
    tick();
  };
  function form(kind, item) {
    const upload = kind === "edit" || kind === "new" || kind === "update";
    const area = (label, key, min = 1) =>
      `<label>${label}<textarea rows="3" name="${key}" maxlength="2000" ${min ? `required minlength="${min}"` : ""}>${esc(item[key] || "")}</textarea></label>`;
    const categories = Object.entries(data.categories)
      .map(
        ([k, v]) => `<label>
            <input type="checkbox" name="categories" value="${esc(k)}" ${item.categories?.includes(k) ? "checked" : ""}>${esc(v)}
        </label>`,
      )
      .join("");
    const files = `<label>Файл плагина<input type="file" name="plugin" required accept=".plugin,.elyx,.eaf,.zip">
            <small>.plugin до 8 МБ · .elyx, .eaf, .elyx.zip или .eaf.zip до 100 МБ</small></label>
            ${kind === "update" || item.type === "update" ? area("Что изменилось", "changelog") : ""}
            <fieldset><legend>Категории · от 1 до 3</legend>${categories}</fieldset>
            <div class="au-pair">${area("Описание", "description_ru")}${area("Description", "description_en")}
            ${area("Как использовать", "usage_ru")}${area("How to use", "usage_en")}</div>
            <label>Пример работы<input type="file" name="example" required accept=".jpg,.jpeg,.png,.mp4">
            <small>JPG или PNG до 10 МБ, MP4 до 50 МБ. При отправке бот пришлёт пример вам в личный чат Telegram и прикрепит его к заявке.</small></label>
            ${kind === "edit" ? area("Что изменилось в заявке", "comment") : area("Комментарий модераторам · необязательно", "comment", 0)}`;
    page(
      titles[kind],
      `<form>
            ${item.name ? `<strong>${esc(item.name)}${ver(item)}</strong>` : ""}
            ${upload ? files : kind === "appeal" ? area("Почему стоит пересмотреть решение · минимум 40 символов", "comment", 40) : area("Почему вы хотите снять плагин с публикации", "comment")}
            <div role="alert"></div><button class="au-primary">${kind === "appeal" ? "Отправить апелляцию" : "Отправить на рассмотрение"}</button>
        </form>`,
    );
    const node = el.querySelector("form");
    node.onsubmit = async (event) => {
      event.preventDefault();
      const button = node.querySelector("button");
      const error = node.querySelector("[role=alert]");
      if (button.disabled) return;
      const fields = new FormData(node);
      let body = {
        id: item.id,
        slug: item.slug,
        comment: fields.get("comment"),
      };
      if (upload) {
        const keys = fields.getAll("categories");
        if (!keys.length || keys.length > 3) {
          error.textContent = "Выберите от одной до трёх категорий.";
          return;
        }
        fields.set("categories", JSON.stringify(keys));
        if (kind === "edit") {
          fields.set("id", item.id);
          fields.set("updated", item.updated || "");
        }
        if (kind === "update") fields.set("slug", item.slug);
        body = fields;
      }
      button.disabled = true;
      error.textContent = "";
      const label = button.textContent;
      button.textContent = "Отправляем…";
      try {
        await api("/api/author/" + kind, body);
      } catch (e) {
        error.textContent = e.message;
        button.disabled = false;
        button.textContent = label;
        return;
      }
      toast("Заявка отправлена на рассмотрение");
      if (el.isConnected) author(root).catch((e) => toast(e.message));
    };
  }
  el.onclick = async (event) => {
    const button = event.target.closest("[data-action]");
    if (!button) return;
    const { action, index } = button.dataset;
    button.disabled = true;
    try {
      if (action === "list") list();
      else if (action === "rules")
        page(
          "Правила каталога",
          data.rules
            .map(
              (r) =>
                `<details><summary>${esc(r.title)}</summary><p>${esc(r.body)}</p></details>`,
            )
            .join("") || "Нет активных правил.",
        );
      else if (action === "next") await gate(Number(index));
      else if (action === "new" && !data.accepted) await gate();
      else
        form(
          action,
          (action === "edit" || action === "appeal"
            ? data.requests
            : data.plugins)[index] || {},
        );
    } catch (e) {
      toast(e.message);
    } finally {
      button.disabled = false;
    }
  };
  if (mode === "new") data.accepted ? form("new", {}) : await gate();
  else if (
    ["update", "delete", "edit", "appeal"].includes(mode) &&
    targetIndex != null
  ) {
    const src =
      mode === "edit" || mode === "appeal" ? data.requests : data.plugins;
    form(mode, src[targetIndex] || {});
  } else list();
}
