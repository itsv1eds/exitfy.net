import { api, esc, toast } from "./utils.js";
import { author } from "./author.js";
import { groups } from "./groups.js";
import { enhanceSelects } from "./md3.js";
import {
  Alert,
  Bell,
  BellRing,
  Calendar,
  Check,
  CheckDouble,
  CloseCircle,
  DeleteBin,
  Edit,
  External,
  Eye,
  FileCopy,
  Files,
  Link,
  LogOut,
  Megaphone,
  MessageCircle,
  Plus,
  Puzzle,
  Settings,
  Shield,
  Sparkling,
  Time,
  Update,
  User,
} from "./remix.js";

const ic = ([u, p], s = 16) =>
  `<svg aria-hidden="true" fill="currentColor" width="${s}" height="${s}" viewBox="0 0 ${u} ${u}">${p}</svg>`;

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
const reqTypes = {
  new: ["Новый плагин", Plus],
  update: ["Обновление", Update],
  delete: ["Удаление", DeleteBin],
  appeal: ["Апелляция", Alert],
};

function pluginThumb(item, size = "md") {
  const cover = item?.cover;
  if (typeof cover === "string" && /^\/static\/covers\/[0-9a-f]{64}\.webp$/.test(cover)) {
    return `<span class="pr-thumb ${size}" aria-hidden="true"><img src="${cover}" alt="" loading="lazy" decoding="async"></span>`;
  }
  const typeMeta = reqTypes[item?.type];
  const glyph = typeMeta ? typeMeta[1] : Puzzle;
  return `<span class="pr-thumb ${size} fallback" aria-hidden="true">${ic(glyph, size === "sm" ? 18 : 22)}</span>`;
}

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
  const roleIcon = user.admin
    ? Shield
    : authorData.plugins.length
      ? Sparkling
      : User;

  function render() {
    const subs = prof.subscriptions || [];
    const subAll = subs.includes("all");
    const specificSubs = subs.filter((s) => s !== "all");
    const activeReqs = authorData.requests.filter((r) =>
      ["pending", "rework"].includes(r.status),
    ).length;

    root.innerHTML = `
      <section class="pr-panel">
        <div class="pr-hero">
          <div class="pr-id">
            <div class="pr-avatar" id="pr-avatar">
              <span class="pr-avatar-fallback" aria-hidden="true">${esc(initial)}</span>
              <img src="/api/avatar" alt="" loading="lazy" decoding="async" />
            </div>
            <div class="pr-meta">
              <div class="pr-name-row">
                <h1>${esc(displayName)}</h1>
                <span class="pr-role ${user.admin ? "admin" : ""}">${ic(roleIcon, 13)}${esc(roleLabel)}</span>
              </div>
              <div class="pr-sub-row">
                <small>${prof.username ? `<a class="tg-user-link" href="https://t.me/${encodeURIComponent(prof.username)}" target="_blank" rel="noopener">@${esc(prof.username)}</a> · ` : ""}<a class="tg-user-link" href="tg://user?id=${esc(user.user)}">ID ${esc(user.user)}</a></small>
                <button type="button" class="pr-copy-id" id="pr-copy-id" aria-label="Скопировать ID" title="Скопировать Telegram ID">${ic(FileCopy, 14)}</button>
              </div>
            </div>
          </div>
          <div class="pr-hero-actions">
            <a href="#new" class="au-primary pr-btn">${ic(Plus, 16)}Подать плагин</a>
            ${user.admin ? `<a href="#admin" class="pr-btn">${ic(Shield, 16)}${user.moderator ? "Модерация" : "Админка"}</a>` : ""}
            <button type="button" class="pr-btn danger" id="pr-logout">${ic(LogOut, 16)}Выйти</button>
          </div>
        </div>

        <div class="pr-stats">
          <button type="button" class="pr-stat ${tab === "plugins" ? "active" : ""}" data-jump="plugins">
            <span class="pr-stat-ico accent">${ic(Puzzle, 18)}</span>
            <strong>${authorData.plugins.length}</strong>
            <span>Мои плагины</span>
          </button>
          <button type="button" class="pr-stat ${tab === "requests" ? "active" : ""}" data-jump="requests">
            <span class="pr-stat-ico ${activeReqs ? "warn" : "accent"}">${ic(Files, 18)}</span>
            <strong>${authorData.requests.length}</strong>
            <span>Заявки${activeReqs ? ` · ${activeReqs} акт.` : ""}</span>
          </button>
          <button type="button" class="pr-stat ${tab === "subs" ? "active" : ""}" data-jump="subs">
            <span class="pr-stat-ico accent">${ic(BellRing, 18)}</span>
            <strong>${subAll ? "Все" : specificSubs.length}</strong>
            <span>Подписки</span>
          </button>
          <button type="button" class="pr-stat ${tab === "settings" ? "active" : ""}" data-jump="settings">
            <span class="pr-stat-ico ${prof.broadcast ? "ok" : "muted"}">${ic(Megaphone, 18)}</span>
            <strong>${prof.broadcast ? "Вкл" : "Выкл"}</strong>
            <span>Рассылка</span>
          </button>
        </div>

        <div class="pr-tabs" role="tablist">
          ${[
            ["plugins", "Мои плагины", Puzzle],
            ["requests", "Мои заявки", Files],
            ["subs", "Подписки", Bell],
            ["groups", "Группы (Joinly)", MessageCircle],
            ["settings", "Настройки", Settings],
          ]
            .map(
              ([id, label, glyph]) =>
                `<button type="button" role="tab" data-tab="${id}" aria-pressed="${tab === id}">${ic(glyph, 16)}<span>${label}</span></button>`,
            )
            .join("")}
        </div>

        <div class="pr-body" id="pr-body"></div>
      </section>
    `;

    const avatarImg = root.querySelector("#pr-avatar img");
    if (avatarImg) {
      avatarImg.onload = () => avatarImg.classList.add("loaded");
      avatarImg.onerror = () => avatarImg.remove();
    }

    root.querySelector("#pr-copy-id").onclick = async () => {
      try {
        await navigator.clipboard.writeText(String(user.user));
        toast("Telegram ID скопирован");
      } catch {
        toast("ID: " + user.user);
      }
    };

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
            <span class="pr-empty-ico">${ic(Puzzle, 28)}</span>
            <h3>У вас пока нет опубликованных плагинов</h3>
            <p>Отправьте свой первый плагин на модерацию, и после проверки он появится в каталоге и канале.</p>
            <a href="#new" class="au-primary pr-btn">${ic(Plus, 16)}Подать плагин</a>
          </div>`;
      } else {
        body.innerHTML =
          '<div class="pr-grid">' +
          authorData.plugins
            .map(
              (p, i) => `
            <article class="pr-card">
              <div class="pr-card-top">
                ${pluginThumb(p, "md")}
                <div class="pr-card-title">
                  <div class="pr-card-head">
                    <strong>${esc(p.name)}</strong>
                    ${p.version ? '<span class="pr-pill accent">v' + esc(p.version) + "</span>" : ""}
                  </div>
                  <small>${esc(p.slug)}</small>
                </div>
              </div>
              <div class="pr-plugin-stats">
                <span title="Открытий карточки">${ic(Eye, 14)}<strong>${p.stats?.opens ?? 0}</strong> открытий</span>
                <span title="Переходов в Telegram">${ic(External, 14)}<strong>${p.stats?.tg_clicks ?? 0}</strong> переходов</span>
                ${p.stats?.shares ? `<span title="Копирований ссылки">${ic(Link, 14)}<strong>${p.stats.shares}</strong></span>` : ""}
              </div>
              <div class="pr-card-actions">
                <a class="pr-btn" href="/plugin/${encodeURIComponent(p.slug)}">${ic(External, 15)}Открыть</a>
                <button type="button" class="pr-btn soft" data-au="update" data-i="${i}">${ic(Update, 15)}Обновить</button>
                <button type="button" class="pr-btn danger" data-au="delete" data-i="${i}">${ic(DeleteBin, 15)}Снять</button>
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
            <span class="pr-empty-ico">${ic(Files, 28)}</span>
            <h3>Заявок пока нет</h3>
            <p>Здесь отображаются все ваши отправки, обновления, апелляции и решения модераторов.</p>
            <a href="#new" class="au-primary pr-btn">${ic(Plus, 16)}Подать плагин</a>
          </div>`;
      } else {
        body.innerHTML =
          '<div class="pr-timeline">' +
          authorData.requests
            .map((r, i) => {
              const [stLabel, tone, stIcon] = statuses[r.status] || [
                r.status || "Заявка",
                "muted",
                Files,
              ];
              const typeMeta = reqTypes[r.type] || [r.type || "Заявка", Files];
              return `
              <div class="pr-tl-item">
                <div class="pr-tl-rail">
                  <span class="pr-tl-node ${tone}">${ic(stIcon, 14)}</span>
                </div>
                <article class="pr-card pr-tl-card">
                  <div class="pr-card-top">
                    ${pluginThumb(r, "sm")}
                    <div class="pr-card-title">
                      <div class="pr-card-head">
                        <strong>${esc(r.name)}${r.version ? " · v" + esc(r.version) : ""}</strong>
                        <span class="pr-pill ${tone}">${ic(stIcon, 12)}${esc(stLabel)}</span>
                      </div>
                      <small>${esc(typeMeta[0])}${r.updated ? " · " + new Date(r.updated).toLocaleString("ru-RU") : ""}</small>
                    </div>
                  </div>
                  ${r.reason ? `<div class="pr-reason ${tone}">${esc(r.reason)}</div>` : ""}
                  <div class="pr-card-actions">
                    ${r.editable ? `<button type="button" class="pr-btn soft" data-au="edit" data-i="${i}">${ic(Edit, 15)}Изменить заявку</button>` : ""}
                    ${r.appeal ? `<button type="button" class="pr-btn warn" data-au="appeal" data-i="${i}">${ic(Alert, 15)}Подать апелляцию</button>` : ""}
                  </div>
                </article>
              </div>`;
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
                <div class="pr-card-top">
                  ${pluginThumb({ slug }, "sm")}
                  <div class="pr-card-title">
                    <div class="pr-card-head">
                      <strong>${esc(slug)}</strong>
                    </div>
                  </div>
                </div>
                <div class="pr-card-actions">
                  <a class="pr-btn" href="/plugin/${encodeURIComponent(slug)}">${ic(External, 15)}Открыть</a>
                  <button type="button" class="pr-btn danger" data-unsub="${esc(slug)}">${ic(Bell, 15)}Отписаться</button>
                </div>
              </article>`,
                )
                .join("") +
              "</div>"
            : `<div class="pr-empty"><span class="pr-empty-ico">${ic(Bell, 28)}</span><p>Индивидуальных подписок пока нет. Откройте любой плагин в каталоге и нажмите на колокольчик.</p><a href="#catalog" class="pr-btn">${ic(External, 15)}К каталогу</a></div>`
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
      enhanceSelects(body);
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
