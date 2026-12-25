import { api, esc, toast } from "./utils.js";
import { author } from "./author.js";
import { groups } from "./groups.js";

const statuses = {
  draft: ["Черновик", "muted"],
  pending: ["На рассмотрении", "warn"],
  rework: ["На доработке", "warn"],
  approved: ["Одобрено", "ok"],
  scheduled: ["Запланировано", "accent"],
  published: ["Опубликовано", "ok"],
  rejected: ["Отклонено", "bad"],
  deleted: ["Удалено", "muted"],
  withdrawn: ["Отозвано", "muted"],
};
const reqTypes = {
  new: "Новый плагин",
  update: "Обновление",
  delete: "Удаление",
  appeal: "Апелляция",
};

export async function profilePage(root, user, initialProfile, onProfileChange) {
  let prof = initialProfile;
  let authorData = { plugins: [], requests: [], categories: {}, rules: [] };
  let tab = "plugins";

  root.innerHTML =
    '<section class="pr-panel"><div class="pr-loading">Загрузка профиля…</div></section>';

  try {
    const [p, a] = await Promise.all([api("/api/profile"), api("/api/author")]);
    prof = p;
    authorData = a;
    onProfileChange?.(prof);
  } catch (e) {
    toast(e.message);
  }

  const displayName =
    prof.first_name || (prof.username ? "@" + prof.username : "Пользователь");
  const initial = (
    (prof.first_name || prof.username || "U").replace(/^@/, "")[0] || "U"
  ).toUpperCase();
  const roleLabel = user.admin
    ? user.moderator
      ? "Модератор"
      : "Суперадмин"
    : authorData.plugins.length
      ? "Автор плагинов"
      : "Участник";

  function render() {
    const subs = prof.subscriptions || [];
    const subAll = subs.includes("all");
    const specificSubs = subs.filter((s) => s !== "all");

    root.innerHTML = `
      <section class="pr-panel">
        <div class="pr-hero">
          <div class="pr-id">
            <div class="pr-avatar" aria-hidden="true">${esc(initial)}</div>
            <div class="pr-meta">
              <div class="pr-name-row">
                <h1>${esc(displayName)}</h1>
                <span class="pr-role ${user.admin ? "admin" : ""}">${esc(roleLabel)}</span>
              </div>
              <small>${prof.username ? "@" + esc(prof.username) + " · " : ""}Telegram ID ${esc(user.user)}</small>
            </div>
          </div>
          <div class="pr-hero-actions">
            <a href="#new" class="au-primary pr-btn">Подать плагин</a>
            ${user.admin ? '<a href="#admin" class="pr-btn">' + (user.moderator ? "Модерация" : "Админка") + "</a>" : ""}
            <button type="button" class="pr-btn danger" id="pr-logout">Выйти</button>
          </div>
        </div>

        <div class="pr-stats">
          <button type="button" class="pr-stat" data-jump="plugins">
            <strong>${authorData.plugins.length}</strong>
            <span>Мои плагины</span>
          </button>
          <button type="button" class="pr-stat" data-jump="requests">
            <strong>${authorData.requests.length}</strong>
            <span>Заявки</span>
          </button>
          <button type="button" class="pr-stat" data-jump="subs">
            <strong>${subAll ? "Все" : specificSubs.length}</strong>
            <span>Подписки</span>
          </button>
          <button type="button" class="pr-stat" data-jump="settings">
            <strong>${prof.broadcast ? "Вкл" : "Выкл"}</strong>
            <span>Рассылка</span>
          </button>
        </div>

        <div class="pr-tabs" role="tablist">
          ${[
            ["plugins", "Мои плагины"],
            ["requests", "Мои заявки"],
            ["subs", "Подписки"],
            ["groups", "Группы (Joinly)"],
            ["settings", "Настройки"],
          ]
            .map(
              ([id, label]) =>
                `<button type="button" role="tab" data-tab="${id}" aria-pressed="${tab === id}">${label}</button>`,
            )
            .join("")}
        </div>

        <div class="pr-body" id="pr-body"></div>
      </section>
    `;

    root.querySelector("#pr-logout").onclick = async () => {
      await api("/api/logout", {});
      location.replace("/");
    };
    root.querySelectorAll("[data-jump]").forEach((btn) => {
      btn.onclick = () => {
        tab = btn.dataset.jump;
        render();
      };
    });
    root.querySelectorAll(".pr-tabs button").forEach((btn) => {
      btn.onclick = () => {
        tab = btn.dataset.tab;
        render();
      };
    });

    const body = root.querySelector("#pr-body");
    if (tab === "plugins") {
      if (!authorData.plugins.length) {
        body.innerHTML = `
          <div class="pr-empty">
            <h3>У вас пока нет опубликованных плагинов</h3>
            <p>Отправьте свой первый плагин на модерацию — после проверки он появится в каталоге и канале.</p>
            <a href="#new" class="au-primary pr-btn">Подать плагин</a>
          </div>`;
      } else {
        body.innerHTML =
          '<div class="pr-grid">' +
          authorData.plugins
            .map(
              (p, i) => `
            <article class="pr-card">
              <div class="pr-card-head">
                <strong>${esc(p.name)}</strong>
                ${p.version ? '<span class="pr-pill accent">v' + esc(p.version) + "</span>" : ""}
              </div>
              <small>slug: ${esc(p.slug)}</small>
              <div class="pr-card-actions">
                <a class="pr-btn" href="/plugin/${encodeURIComponent(p.slug)}">Открыть</a>
                <button type="button" class="pr-btn" data-au="update" data-i="${i}">Обновить</button>
                <button type="button" class="pr-btn danger" data-au="delete" data-i="${i}">Снять</button>
              </div>
            </article>`,
            )
            .join("") +
          "</div>";
        body.querySelectorAll("[data-au]").forEach((b) => {
          b.onclick = () => author(root, b.dataset.au, Number(b.dataset.i));
        });
      }
    } else if (tab === "requests") {
      if (!authorData.requests.length) {
        body.innerHTML = `
          <div class="pr-empty">
            <h3>Заявок пока нет</h3>
            <p>Здесь отображаются все ваши отправки, обновления, апелляции и решения модераторов.</p>
            <a href="#new" class="au-primary pr-btn">Подать плагин</a>
          </div>`;
      } else {
        body.innerHTML =
          '<div class="pr-list">' +
          authorData.requests
            .map((r, i) => {
              const [stLabel, tone] = statuses[r.status] || [
                r.status || "Заявка",
                "muted",
              ];
              return `
              <article class="pr-card">
                <div class="pr-card-head">
                  <strong>${esc(r.name)}${r.version ? " · v" + esc(r.version) : ""}</strong>
                  <span class="pr-pill ${tone}">${esc(stLabel)}</span>
                </div>
                <small>${esc(reqTypes[r.type] || r.type || "Заявка")}${r.updated ? " · " + new Date(r.updated).toLocaleString("ru-RU") : ""}</small>
                ${r.reason ? "<p>" + esc(r.reason) + "</p>" : ""}
                <div class="pr-card-actions">
                  ${r.editable ? `<button type="button" class="pr-btn" data-au="edit" data-i="${i}">Изменить заявку</button>` : ""}
                  ${r.appeal ? `<button type="button" class="pr-btn" data-au="appeal" data-i="${i}">Подать апелляцию</button>` : ""}
                </div>
              </article>`;
            })
            .join("") +
          "</div>";
        body.querySelectorAll("[data-au]").forEach((b) => {
          b.onclick = () => author(root, b.dataset.au, Number(b.dataset.i));
        });
      }
    } else if (tab === "subs") {
      body.innerHTML = `
        <div class="pr-card pr-settings-card">
          <label class="pr-switch">
            <span>
              <strong>Следить за всеми плагинами</strong>
              <small>Уведомления о каждом новом релизе и обновлении в Telegram</small>
            </span>
            <input type="checkbox" id="pr-sub-all" ${subAll ? "checked" : ""}>
          </label>
        </div>
        ${
          specificSubs.length
            ? '<div class="pr-grid">' +
              specificSubs
                .map(
                  (slug) => `
              <article class="pr-card">
                <div class="pr-card-head">
                  <strong>${esc(slug)}</strong>
                </div>
                <div class="pr-card-actions">
                  <a class="pr-btn" href="/plugin/${encodeURIComponent(slug)}">Открыть</a>
                  <button type="button" class="pr-btn danger" data-unsub="${esc(slug)}">Отписаться</button>
                </div>
              </article>`,
                )
                .join("") +
              "</div>"
            : '<div class="pr-empty"><p>Индивидуальных подписок пока нет. Откройте любой плагин в каталоге и нажмите на колокольчик.</p><a href="#catalog" class="pr-btn">К каталогу</a></div>'
        }
      `;
      body.querySelector("#pr-sub-all").onchange = async (e) => {
        try {
          prof = await api("/api/subscriptions", {
            slug: "all",
            enabled: e.target.checked,
          });
          onProfileChange?.(prof);
          toast(
            e.target.checked
              ? "Подписка на все плагины включена"
              : "Подписка на все плагины отключена",
          );
          render();
        } catch (err) {
          toast(err.message);
          render();
        }
      };
      body.querySelectorAll("[data-unsub]").forEach((b) => {
        b.onclick = async () => {
          try {
            prof = await api("/api/subscriptions", {
              slug: b.dataset.unsub,
              enabled: false,
            });
            onProfileChange?.(prof);
            toast("Подписка отменена");
            render();
          } catch (err) {
            toast(err.message);
          }
        };
      });
    } else if (tab === "groups") {
      groups(body).catch((e) => toast(e.message));
    } else if (tab === "settings") {
      body.innerHTML = `
        <div class="pr-card pr-settings-card">
          <label class="pr-field">
            <span>Язык бота в Telegram</span>
            <select id="pr-lang">
              <option value="ru">Русский</option>
              <option value="en">English</option>
              <option value="ua">Українська</option>
              <option value="zh">中文</option>
            </select>
          </label>
          <label class="pr-switch">
            <span>
              <strong>Получать рассылки бота</strong>
              <small>Важные новости и обновления каталога в личные сообщения</small>
            </span>
            <input type="checkbox" id="pr-mail" ${prof.broadcast ? "checked" : ""}>
          </label>
        </div>
      `;
      const langSel = body.querySelector("#pr-lang");
      const mailChk = body.querySelector("#pr-mail");
      langSel.value = prof.language || "ru";
      const saveSettings = async () => {
        try {
          prof = await api("/api/settings", {
            language: langSel.value,
            broadcast: mailChk.checked,
          });
          onProfileChange?.(prof);
          toast("Настройки сохранены");
          render();
        } catch (err) {
          toast(err.message);
          render();
        }
      };
      langSel.onchange = saveSettings;
      mailChk.onchange = saveSettings;
    }
  }

  render();
}
