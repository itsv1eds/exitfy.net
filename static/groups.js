import { api, esc, toast } from "./utils.js";
import { enhanceSelects } from "./md3.js";

const options = {
  WelcomeEnabled: "Приветствовать новых участников",
  DeleteServiceMessages: "Удалять служебные сообщения",
  Enabled: "Исключать новых участников при входе",
  BanMembers: "При исключении запрещать повторный вход",
  PostGuardEnabled: "Ограничивать сообщения после поста канала",
  PostRulesEnabled: "Показывать правила после поста",
};

function renderWelcomePreview(template, groupTitle) {
  const vars = {
    first: "Имя",
    last: "Фамилия",
    fullname: "Имя Фамилия",
    username: "@username",
    mention: "Имя",
    id: "123456789",
    chatname: groupTitle || "Группа",
  };
  let body = String(template || "");
  body = body.replace(
    /\{(preview|nonotif|protect|mediaspoiler|noresize)\}/gi,
    "",
  );
  const buttons = [];
  body = body.replace(
    /\[([^\]]+)\]\(buttonurl:\/\/([^)\s]+?)(:same)?\)/gi,
    (_, text, url, same) => {
      buttons.push({ text, url, same: Boolean(same) });
      return "";
    },
  );
  body = body.replace(/\{([a-z]+)\}/gi, (m, k) => vars[k.toLowerCase()] ?? m);
  body = body.replace(/\\([_*\[\]()~`>#+\-=|{}.!])/g, "$1");
  return {
    text: body.trim(),
    buttons,
  };
}

export async function groups(root) {
  root.innerHTML = `<section class="au-panel jn-shell"><h1>Группы · Joinly</h1><p>Загрузка списка групп…</p></section>`;
  let res;
  try {
    res = await api("/api/groups");
  } catch (err) {
    root.innerHTML = `<section class="au-panel jn-shell"><h1>Группы · Joinly</h1><p>${esc(err.message)}</p></section>`;
    return;
  }
  const groupList = Array.isArray(res.groups)
    ? res.groups
    : (res.ids || []).map((id) => ({ id, title: String(id) }));
  const ids = res.ids || groupList.map((g) => g.id);

  root.innerHTML = `
    <section class="au-panel jn-shell">
      <div class="jn-head">
        <div>
          <h1>Группы · Joinly</h1>
          <p>Управляйте приветствиями, защитой после постов и ограничениями для групп, где вы и бот — администраторы.</p>
        </div>
      </div>
      ${
        groupList.length
          ? `<div class="jn-grid">${groupList
              .map(
                (g) => `
          <button type="button" class="jn-group-btn" data-gid="${esc(g.id)}">
            <strong>${esc(g.title || g.id)}</strong>
            <small>ID ${esc(g.id)}</small>
            <div class="jn-badges">
              ${g.welcome ? '<span class="adm-pill ok">Приветствие</span>' : ""}
              ${g.post_guard ? '<span class="adm-pill accent">Post Guard</span>' : ""}
              ${g.enabled ? '<span class="adm-pill bad">Анти-вход</span>' : ""}
            </div>
          </button>`,
              )
              .join("")}</div>`
          : ""
      }
      <form id="pick" class="jn-pick">
        <label>ID группы
          <input name="id" list="known" pattern="-[0-9]+" placeholder="-100…" required>
        </label>
        <datalist id="known">${ids.map((x) => `<option value="${esc(x)}">`).join("")}</datalist>
        <button type="submit">Открыть настройки</button>
      </form>
      <div id="group"></div>
    </section>`;

  const box = root.querySelector("#group");
  const form = root.querySelector("#pick");

  async function openGroup(rawId) {
    box.innerHTML = `<div class="jn-loading"><small>Загрузка настроек группы…</small></div>`;
    try {
      const data = await api("/api/groups", { id: rawId });
      renderEditor(data);
    } catch (err) {
      box.innerHTML = `<article class="adm-block warn"><p>${esc(err.message)}</p></article>`;
      toast(err.message);
    }
  }

  function renderEditor(data) {
    const {
      title,
      settings: s,
      id,
      rev,
      available_permissions: availPerms = [],
      preset_welcome: presetWelcome = "",
      locked_until: lockedUntil = 0,
    } = data;
    const selectedPerms = new Set(
      Array.isArray(s.PostLockPermissions) && s.PostLockPermissions.length
        ? s.PostLockPermissions
        : ["can_send_messages"],
    );
    const isLocked = lockedUntil > Math.floor(Date.now() / 1000);
    const lockUntilText = isLocked
      ? new Date(lockedUntil * 1000).toLocaleString("ru-RU")
      : "";

    box.innerHTML = `
      <div class="jn-editor">
        <div class="jn-editor-head">
          <div>
            <h2>${esc(title)}</h2>
            <small>ID ${esc(id)}${isLocked ? " · Чат ограничен до " + esc(lockUntilText) : ""}</small>
          </div>
          <div class="jn-editor-actions">
            <button type="button" id="jn-test-welcome">Тест в ЛС</button>
            <button type="button" id="jn-unlock" class="adm-btn-ok">Разблокировать чат</button>
            <button type="button" id="jn-reset" class="adm-btn-bad">Сбросить</button>
          </div>
        </div>
        <form id="jn-form" class="jn-form">
          <div class="jn-card">
            <h3>Основные переключатели</h3>
            <div class="adm-pref-list">
              ${Object.entries(options)
                .map(
                  ([k, label]) => `
                <label class="adm-pref-row">
                  <span>${esc(label)}</span>
                  <input type="checkbox" name="${k}" ${s[k] ? "checked" : ""}>
                </label>`,
                )
                .join("")}
            </div>
          </div>

          <div class="jn-card">
            <div class="jn-card-head">
              <h3>Приветствие</h3>
              ${presetWelcome ? '<button type="button" id="jn-preset">Шаблон сообщества</button>' : ""}
            </div>
            <label>Видимость приветствия
              <select name="WelcomeMode">
                <option value="public">Для всей группы</option>
                <option value="personal">Личное (видит только вошедший)</option>
              </select>
            </label>
            <label>Текст приветствия · MarkdownV2, {first}, {last}, {fullname}, {username}, {mention}, {id}, {chatname}
              <textarea required maxlength="3500" name="WelcomeText" rows="6">${esc(s.WelcomeText || "")}</textarea>
            </label>
            <small class="jn-hint">Кнопки: <code>[Текст](buttonurl://https://example.com)</code> или <code>:same</code> в конце для того же ряда. Флаги: <code>{preview}</code>, <code>{nonotif}</code>, <code>{protect}</code>.</small>
            <div class="jn-preview" id="jn-welcome-preview"></div>
            <label>Реакция на вход (один эмодзи)
              <input maxlength="12" name="JoinReactionEmoji" value="${esc(s.JoinReactionEmoji || "")}" placeholder="👋">
            </label>
          </div>

          <div class="jn-card">
            <h3>Защита после поста канала (Post Guard)</h3>
            <label>Ограничение после поста, секунд (0 — выключено)
              <input name="PostLockSeconds" type="number" min="0" max="86400" required value="${esc(s.PostLockSeconds ?? 0)}">
            </label>
            <div class="jn-perms">
              <span class="jn-perms-label">Какие права ограничивать на время блокировки:</span>
              <div class="adm-cat-grid">
                ${availPerms
                  .map(
                    (p) => `
                  <label class="adm-cat-chip">
                    <input type="checkbox" name="PostLockPermissions" value="${esc(p.key)}" ${selectedPerms.has(p.key) ? "checked" : ""}>
                    <span>${esc(p.label)}</span>
                  </label>`,
                  )
                  .join("")}
              </div>
            </div>
            <label>Текст правил после поста
              <textarea required maxlength="3500" name="PostRulesText" rows="4">${esc(s.PostRulesText || "")}</textarea>
            </label>
          </div>

          <button type="submit" class="au-primary jn-save">Сохранить настройки группы</button>
        </form>
      </div>`;

    const editor = box.querySelector("#jn-form");
    editor.elements.WelcomeMode.value = s.WelcomeMode || "public";
    enhanceSelects(box);
    const previewEl = box.querySelector("#jn-welcome-preview");
    const updatePreview = () => {
      const pv = renderWelcomePreview(editor.elements.WelcomeText.value, title);
      previewEl.innerHTML =
        `<small>Предпросмотр приветствия:</small><div class="jn-pv-body">${esc(pv.text).replace(/\n/g, "<br>")}</div>` +
        (pv.buttons.length
          ? `<div class="jn-pv-btns">${pv.buttons.map((b) => `<span class="adm-pill accent">${esc(b.text)}</span>`).join("")}</div>`
          : "");
    };
    updatePreview();
    editor.elements.WelcomeText.addEventListener("input", updatePreview);

    const presetBtn = box.querySelector("#jn-preset");
    if (presetBtn && presetWelcome) {
      presetBtn.onclick = () => {
        editor.elements.WelcomeText.value = presetWelcome;
        updatePreview();
        toast("Подставлен шаблон сообщества");
      };
    }

    box.querySelector("#jn-test-welcome").onclick = async () => {
      try {
        const r = await api("/api/groups", { id, action: "test_welcome" });
        toast(r.message || "Тест отправлен");
      } catch (err) {
        toast(err.message);
      }
    };

    box.querySelector("#jn-unlock").onclick = async () => {
      try {
        const r = await api("/api/groups", { id, action: "unlock_now" });
        toast("Чат разблокирован");
        renderEditor(r);
      } catch (err) {
        toast(err.message);
      }
    };

    const resetBtn = box.querySelector("#jn-reset");
    resetBtn.onclick = async () => {
      if (resetBtn.dataset.armed !== "1") {
        resetBtn.dataset.armed = "1";
        resetBtn.textContent = "Точно сбросить?";
        setTimeout(() => {
          if (resetBtn.isConnected) {
            resetBtn.dataset.armed = "";
            resetBtn.textContent = "Сбросить";
          }
        }, 3000);
        return;
      }
      resetBtn.dataset.armed = "";
      try {
        const r = await api("/api/groups", { id, action: "reset" });
        toast("Настройки сброшены к стандартным");
        renderEditor(r);
      } catch (err) {
        toast(err.message);
      }
    };

    editor.onsubmit = async (e) => {
      e.preventDefault();
      const fd = new FormData(editor);
      const settings = {
        WelcomeMode: fd.get("WelcomeMode") || "public",
        WelcomeText: fd.get("WelcomeText") || "",
        JoinReactionEmoji: fd.get("JoinReactionEmoji") || "",
        PostLockSeconds: Number(fd.get("PostLockSeconds") || 0),
        PostRulesText: fd.get("PostRulesText") || "",
        PostLockPermissions: fd.getAll("PostLockPermissions"),
      };
      for (const k in options) settings[k] = editor.elements[k].checked;
      if (availPerms.length && !settings.PostLockPermissions.length) {
        toast("Выберите хотя бы одно разрешение для ограничения");
        return;
      }
      try {
        const r = await api("/api/groups", { id, rev, settings });
        toast("Настройки сохранены");
        renderEditor(r);
      } catch (err) {
        toast(err.message);
      }
    };
  }

  root.querySelectorAll("[data-gid]").forEach((btn) => {
    btn.onclick = () => {
      const gid = btn.dataset.gid;
      form.elements.id.value = gid;
      openGroup(gid);
    };
  });

  form.onsubmit = (ev) => {
    ev.preventDefault();
    openGroup(form.elements.id.value.trim());
  };
}
