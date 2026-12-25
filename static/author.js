import { api, esc, toast } from "./utils.js";
import {
  Alert,
  Calendar,
  Check,
  CheckDouble,
  ChevronLeft,
  CloseCircle,
  DeleteBin,
  Edit,
  External,
  Eye,
  Files,
  Link,
  Plus,
  Puzzle,
  SendPlane,
  Time,
  Update,
  UploadCloud,
} from "./remix.js";

const ic = ([u, p], s = 16) =>
  `<svg aria-hidden="true" fill="currentColor" width="${s}" height="${s}" viewBox="0 0 ${u} ${u}">${p}</svg>`;

const titles = {
  edit: "Редактирование заявки",
  new: "Новый плагин",
  update: "Обновление",
  delete: "Запрос на удаление",
  appeal: "Апелляция",
};
const statuses = {
  draft: ["Черновик", "muted", Edit],
  pending: ["На рассмотрении", "warn", Time],
  rework: ["На доработке", "warn", Edit],
  approved: ["Одобрено", "ok", Check],
  scheduled: ["Запланировано", "accent", Calendar],
  published: ["Опубликовано", "ok", CheckDouble],
  rejected: ["Отклонено", "bad", CloseCircle],
  deleted: ["Удалено", "muted", DeleteBin],
  withdrawn: ["Отозвано", "muted", CloseCircle],
};
const typeIcons = {
  new: Plus,
  update: Update,
  delete: DeleteBin,
  appeal: Alert,
};

const ver = (item) => (item.version ? " · v" + esc(item.version) : "");
const btn = (label, action, index = "", primary = false, glyph = null, extra = "") =>
  `<button type="button" class="${primary ? "au-primary" : ""} ${extra}" data-action="${action}" data-index="${index}">${glyph ? ic(glyph, 16) : ""}<span>${label}</span></button>`;

function thumb(item) {
  const cover = item?.cover;
  if (typeof cover === "string" && /^\/static\/covers\/[0-9a-f]{64}\.webp$/.test(cover)) {
    return `<span class="pr-thumb sm" aria-hidden="true"><img src="${cover}" alt="" loading="lazy" decoding="async"></span>`;
  }
  const glyph = typeIcons[item?.type] || Puzzle;
  return `<span class="pr-thumb sm fallback" aria-hidden="true">${ic(glyph, 18)}</span>`;
}

export async function author(root, mode = "list", targetIndex = null) {
  const el = document.createElement("section");
  el.className = "au-panel";
  root.replaceChildren(el);
  let data = await api("/api/author");
  const page = (
    title,
    body,
    actions = btn("Мои заявки", "list", "", false, ChevronLeft),
  ) => {
    el.innerHTML = `<header><h1>${title}</h1><div class="au-head-actions">${actions}</div></header>${body}`;
  };
  const list = () => {
    const plugins = data.plugins
      .map(
        (p, i) => `<article class="au-plugin-card">
            <div class="pr-card-top">
              ${thumb(p)}
              <div class="pr-card-title">
                <strong>${esc(p.name)}${ver(p)}</strong>
                <small>${esc(p.slug)}</small>
              </div>
            </div>
            <div class="pr-plugin-stats">
              <span title="Открытий карточки">${ic(Eye, 14)}<strong>${p.stats?.opens ?? 0}</strong> открытий</span>
              <span title="Переходов в Telegram">${ic(External, 14)}<strong>${p.stats?.tg_clicks ?? 0}</strong> переходов</span>
              ${p.stats?.shares ? `<span title="Копирований ссылки">${ic(Link, 14)}<strong>${p.stats.shares}</strong></span>` : ""}
            </div>
            <div class="au-card-btns">
              <a class="pr-btn" href="/plugin/${encodeURIComponent(p.slug)}">${ic(External, 15)}Открыть</a>
              ${btn("Обновить", "update", i, false, Update)}
              ${btn("Снять", "delete", i, false, DeleteBin, "au-danger")}
            </div>
        </article>`,
      )
      .join("");
    const requests = data.requests
      .map((r, i) => {
        const [stLabel, tone, stIcon] = statuses[r.status] || [
          r.status || "Заявка",
          "muted",
          Files,
        ];
        return `<div class="pr-tl-item">
          <div class="pr-tl-rail">
            <span class="pr-tl-node ${tone}">${ic(stIcon, 14)}</span>
          </div>
          <article class="pr-card pr-tl-card">
            <div class="pr-card-top">
              ${thumb(r)}
              <div class="pr-card-title">
                <div class="pr-card-head">
                  <strong>${esc(r.name)}${ver(r)}</strong>
                  <span class="pr-pill ${tone}">${ic(stIcon, 12)}${esc(stLabel)}</span>
                </div>
                <small>${esc(titles[r.type] || r.type || "Заявка")}${r.updated ? " · " + new Date(r.updated).toLocaleString("ru-RU") : ""}</small>
              </div>
            </div>
            ${r.reason ? `<div class="pr-reason ${tone}">${esc(r.reason)}</div>` : ""}
            <div class="pr-card-actions">
              ${r.editable ? btn("Изменить заявку", "edit", i, false, Edit) : ""}
              ${r.appeal ? btn("Подать апелляцию", "appeal", i, false, Alert) : ""}
            </div>
          </article>
        </div>`;
      })
      .join("");
    page(
      "Мои заявки",
      `${plugins ? `<h2>Опубликованные плагины</h2><div class="pr-grid">${plugins}</div><h2>История заявок</h2>` : ""}
            ${requests ? `<div class="pr-timeline">${requests}</div>` : `<div class="pr-empty"><span class="pr-empty-ico">${ic(Files, 28)}</span><p>Здесь появятся ваши заявки и решения модераторов.</p></div>`}`,
      `${btn("Правила", "rules", "", false, Files)}${btn("Подать плагин", "new", "", true, Plus)}`,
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
      `<article class="au-rule-card">
            <div class="au-meta">Раздел ${state.index + 1} из ${total}</div>
            <progress value="${state.index + 1}" max="${total}"></progress>
            <h2>${esc(rule.title)}</h2><p>${esc(rule.body)}</p>
            ${btn("Прочитано", "next", state.index, true, Check)}
        </article>`,
    );
    const button = el.querySelector("[data-action=next]");
    const span = button.querySelector("span") || button;
    const end = performance.now() + wait * 1000;
    const tick = () => {
      if (!button.isConnected) return;
      const left = Math.ceil((end - performance.now()) / 1000);
      button.disabled = left > 0;
      span.textContent =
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
    const files = `<label class="au-file-label"><span>${ic(UploadCloud, 16)} Файл плагина</span><input type="file" name="plugin" required accept=".plugin,.elyx,.eaf,.zip">
            <small>.plugin до 8 МБ · .elyx, .eaf, .elyx.zip или .eaf.zip до 100 МБ</small></label>
            ${kind === "update" || item.type === "update" ? area("Что изменилось", "changelog") : ""}
            <fieldset><legend>Категории · от 1 до 3</legend>${categories}</fieldset>
            <div class="au-pair">${area("Описание", "description_ru")}${area("Description", "description_en")}
            ${area("Использование", "usage_ru")}${area("Usage", "usage_en")}</div>
            <label class="au-file-label"><span>${ic(UploadCloud, 16)} Пример работы</span><input type="file" name="example" required accept=".jpg,.jpeg,.png,.mp4">
            <small>JPG или PNG до 10 МБ, MP4 до 50 МБ. При отправке бот пришлёт пример вам в личный чат Telegram и прикрепит его к заявке.</small></label>
            ${kind === "edit" ? area("Что изменилось в заявке", "comment") : area("Комментарий модераторам · необязательно", "comment", 0)}`;
    page(
      titles[kind],
      `<form>
            ${item.name ? `<div class="pr-card-top">${thumb(item)}<div class="pr-card-title"><strong>${esc(item.name)}${ver(item)}</strong>${item.slug ? "<small>" + esc(item.slug) + "</small>" : ""}</div></div>` : ""}
            ${upload ? files : kind === "appeal" ? area("Почему стоит пересмотреть решение · минимум 40 символов", "comment", 40) : area("Почему вы хотите снять плагин с публикации", "comment")}
            <div role="alert"></div><button class="au-primary">${ic(SendPlane, 16)}<span>${kind === "appeal" ? "Отправить апелляцию" : "Отправить на рассмотрение"}</span></button>
        </form>`,
    );
    const node = el.querySelector("form");
    node.onsubmit = async (event) => {
      event.preventDefault();
      const button = node.querySelector("button");
      const span = button.querySelector("span") || button;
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
      const label = span.textContent;
      span.textContent = "Отправляем…";
      try {
        await api("/api/author/" + kind, body);
      } catch (e) {
        error.textContent = e.message;
        button.disabled = false;
        span.textContent = label;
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
