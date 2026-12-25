import { api, esc, toast } from "./utils.js";
const options = {
  WelcomeEnabled: "Приветствовать новых участников",
  DeleteServiceMessages: "Удалять служебные сообщения",
  Enabled: "Исключать новых участников при входе",
  BanMembers: "При исключении запрещать повторный вход",
  PostGuardEnabled: "Ограничивать сообщения после поста канала",
  PostRulesEnabled: "Показывать правила после поста",
};
export async function groups(root) {
  const { ids } = await api("/api/groups");
  root.innerHTML =
    '<section class="au-panel"><h1>Группы · Joinly</h1><p>Укажите ID группы, в которой вы и бот являетесь администраторами.</p><form id="pick"><label>ID группы<input name="id" list="known" pattern="-[0-9]+" placeholder="-100…" required></label><datalist id="known">' +
    ids.map((x) => '<option value="' + esc(x) + '">').join("") +
    '</datalist><button>Открыть настройки</button></form><div id="group"></div></section>';
  const box = root.querySelector("#group");
  const form = root.querySelector("#pick");
  form.onsubmit = async (ev) => {
    ev.preventDefault();
    box.replaceChildren();
    try {
      const {
        title,
        settings: s,
        id,
        rev,
      } = await api("/api/groups", { id: form.elements.id.value });
      box.innerHTML =
        "<h2>" +
        esc(title) +
        "</h2><form>" +
        Object.entries(options)
          .map(
            ([k, label]) =>
              '<label><input type="checkbox" name="' +
              k +
              '" ' +
              (s[k] ? "checked" : "") +
              "> " +
              label +
              "</label>",
          )
          .join("") +
        '<label>Видимость приветствия<select name="WelcomeMode"><option value="public">Для всей группы</option><option value="personal">Личное</option></select></label>' +
        '<label>Приветствие · MarkdownV2, {first}, {mention}, {chatname}<textarea required maxlength="3500" name="WelcomeText">' +
        esc(s.WelcomeText) +
        "</textarea></label>" +
        '<label>Реакция на вход<input maxlength="12" name="JoinReactionEmoji" value="' +
        esc(s.JoinReactionEmoji) +
        '"></label>' +
        '<label>Ограничение после поста, секунд<input name="PostLockSeconds" type="number" min="0" max="86400" required value="' +
        esc(s.PostLockSeconds) +
        '"></label>' +
        '<label>Правила после поста<textarea required maxlength="3500" name="PostRulesText">' +
        esc(s.PostRulesText) +
        '</textarea></label><button class="au-primary">Сохранить</button></form>';
      const editor = box.querySelector("form");
      editor.elements.WelcomeMode.value = s.WelcomeMode;
      editor.onsubmit = async (e) => {
        e.preventDefault();
        const settings = Object.fromEntries(new FormData(editor));
        for (const k in options) settings[k] = editor.elements[k].checked;
        settings.PostLockSeconds = Number(settings.PostLockSeconds);
        const warning = settings.Enabled
          ? settings.BanMembers
            ? "Новых участников будут блокировать при входе. "
            : "Новых участников будут исключать при входе. "
          : "";
        if (!confirm(warning + "Сохранить настройки группы «" + title + "»?"))
          return;
        try {
          await api("/api/groups", { id, rev, settings });
          toast("Настройки сохранены");
          form.requestSubmit();
        } catch (err) {
          toast(err.message);
        }
      };
    } catch (err) {
      toast(err.message);
    }
  };
}
