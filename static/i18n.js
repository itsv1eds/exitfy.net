const STORAGE_KEY = "extera_lang";
const CYRILLIC_LANGS = new Set(["ru", "uk", "be", "kk"]);

let current = "ru";

function normalize(code) {
  if (!code || typeof code !== "string") return "";
  const base = code.toLowerCase().trim().split(/[-_]/)[0];
  if (CYRILLIC_LANGS.has(base)) return "ru";
  if (base === "en") return "en";
  return "";
}

export function detectLang(tgInitData = "") {
  try {
    const queryLang = new URLSearchParams(location.search).get("lang");
    if (queryLang === "ru" || queryLang === "en") {
      setLang(queryLang);
      return current;
    }
  } catch {}
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "ru" || saved === "en") {
      current = saved;
      document.documentElement.lang = current;
      return current;
    }
  } catch {}
  if (tgInitData) {
    try {
      const userRaw = new URLSearchParams(tgInitData).get("user");
      const user = userRaw ? JSON.parse(userRaw) : null;
      const tgLang = normalize(user?.language_code);
      if (tgLang) {
        current = tgLang;
        document.documentElement.lang = current;
        return current;
      }
    } catch {}
  }
  const browserLangs = navigator.languages?.length
    ? navigator.languages
    : [navigator.language || "ru"];
  for (const item of browserLangs) {
    const code = item?.toLowerCase().split(/[-_]/)[0];
    if (!code) continue;
    current = CYRILLIC_LANGS.has(code) ? "ru" : "en";
    document.documentElement.lang = current;
    return current;
  }
  current = "ru";
  document.documentElement.lang = current;
  return current;
}

export function getLang() {
  return current;
}

export function setLang(lang) {
  current = lang === "en" ? "en" : "ru";
  document.documentElement.lang = current;
  try {
    localStorage.setItem(STORAGE_KEY, current);
  } catch {}
  return current;
}

const STRINGS = {
  ru: {
    subtitle: "Плагины и иконпаки для exteraGram",
    subsTitle: "Мои подписки",
    subsSubtitle: "Плагины, за обновлениями которых вы следите",
    searchPlaceholder: "Поиск по названию или автору",
    searchAria: "Поиск по каталогу",
    feedNew: "Новые",
    feedUpdated: "Обновления",
    feedNewAria: "Новые плагины",
    feedUpdatedAria: "Обновления плагинов",
    noUpdates: "Пока нет обновлений",
    details: "Подробнее",
    subscribe: "Подписаться",
    unsubscribe: "Отписаться",
    subscribeTo: "Подписаться на ",
    unsubscribeFrom: "Отписаться от ",
    close: "Закрыть",
    loginTitle: "Вход через Telegram",
    loginPrompt:
      "Войдите, чтобы следить за обновлениями плагинов и управлять своими заявками.",
    loginContinue: "Продолжить в Telegram",
    loginStaging:
      "Тестовая версия каталога. Вход доступен внутри мини-приложения Telegram. Заявки и подписки пока отключены.",
    loginLocal:
      "В локальном просмотре вход отключён. Подписки и заявки доступны в боте.",
    openBot: "Открыть бота",
    profileTitle: "Профиль",
    profileStagingNote:
      "Вход подтверждён через Telegram. Тестовый каталог работает в режиме чтения.",
    botLang: "Язык бота",
    broadcastLabel: "Получать рассылки бота",
    followAllLabel: "Следить за всеми плагинами",
    joinlyLink: "Joinly и настройки групп →",
    logout: "Выйти",
    settingsSaved: "Настройки сохранены",
    subAdded: "Подписка оформлена",
    subRemoved: "Подписка отменена",
    rulesTitle: "Правила публикации",
    published: "Публикация",
    updated: "Обновление",
    views: "Просмотры поста",
    inPack: "В наборе",
    versionPrefix: "Версия ",
    copyLink: "Скопировать ссылку",
    linkCopied: "Ссылка скопирована",
    linkForCopy: "Ссылка для копирования",
    descriptionAria: "Описание",
    transparentIcons: "Прозрачные иконки",
    transparentShort: "прозрачные",
    howToUse: "Использование",
    changelogTitle: "История обновлений",
    ownerFooter: "Владелец: @itsv2eds",
    sourceFooter: "Исходный код",
    openInTelegram: "Открыть в Telegram",
    hideSpoiler: "Скрыть текст",
    showSpoiler: "Показать скрытый текст",
    pluginNotFound: "Плагин не найден",
    iconPack: "Иконпак",
    newBadge: "Новый",
    defaultPackDesc: "Набор иконок для exteraGram",
    updatedPrefix: "Обновлено ",
    emptySubs: "Здесь появятся ваши подписки",
    emptySearch: "Ничего не найдено",
    backToCatalog: "К каталогу",
    showMore: "Показать ещё ",
    perPageAria: "Карточек на странице",
    perPagePrefix: "По ",
    prev: "Назад",
    next: "Далее",
    ofWord: " из ",
    subsHeading: "Подписки · ",
    pluginsTab: "Плагины",
    iconsTab: "Иконпаки",
    allCategories: "Все категории",
    categoryAria: "Категория",
    sortAria: "Порядок",
    sortNew: "Сначала новые",
    sortPopular: "По популярности",
    sortUpdated: "По обновлению",
    sortOld: "Сначала старые",
    sortName: "По названию",
    viewGrid: "Сетка",
    viewList: "Список",
    navCatalog: "Каталог",
    navSubs: "Подписки",
    navAuthor: "Мои заявки",
    navMod: "Модерация",
    navAdmin: "Админка",
    navSearch: "Поиск",
    addPlugin: "Добавить плагин",
    profileBtn: "Профиль",
    loginBtn: "Войти",
    loginViaTg: " через Telegram",
    miniAuthFailed: "Не удалось подтвердить вход из Telegram",
    loginFailed: "Telegram не подтвердил вход",
    licenses: "Лицензии",
    legalFooter: "FAQ и право",
    botFooter: "Бот",
    channelFooter: "Канал",
    langSwitchAria: "Switch language to English",
    cat_appearance: "Внешний вид",
    cat_tools: "Инструменты",
    cat_fun: "Развлечения",
    cat_libraries: "Библиотеки",
    cat_chats: "Чаты",
    cat_privacy: "Приватность",
    cat_media: "Медиа",
    cat_integrations: "Интеграции",
  },
  en: {
    subtitle: "Plugins & icon packs for exteraGram",
    subsTitle: "My subscriptions",
    subsSubtitle: "Plugins whose updates you follow",
    searchPlaceholder: "Search by name or author",
    searchAria: "Search catalog",
    feedNew: "New",
    feedUpdated: "Updates",
    feedNewAria: "New plugins",
    feedUpdatedAria: "Plugin updates",
    noUpdates: "No updates yet",
    details: "Details",
    subscribe: "Subscribe",
    unsubscribe: "Unsubscribe",
    subscribeTo: "Subscribe to ",
    unsubscribeFrom: "Unsubscribe from ",
    close: "Close",
    loginTitle: "Sign in with Telegram",
    loginPrompt:
      "Sign in to follow plugin updates and manage your submissions.",
    loginContinue: "Continue with Telegram",
    loginStaging:
      "Test catalog preview. Sign-in is available inside the Telegram Mini App. Submissions and subscriptions are currently disabled.",
    loginLocal:
      "Sign-in is disabled in local preview. Subscriptions and submissions are available in the bot.",
    openBot: "Open bot",
    profileTitle: "Profile",
    profileStagingNote:
      "Signed in via Telegram. The test catalog is running in read-only mode.",
    botLang: "Bot language",
    broadcastLabel: "Receive bot announcements",
    followAllLabel: "Follow all plugins",
    joinlyLink: "Joinly & group settings →",
    logout: "Log out",
    settingsSaved: "Settings saved",
    subAdded: "Subscribed",
    subRemoved: "Unsubscribed",
    rulesTitle: "Publishing rules",
    published: "Published",
    updated: "Updated",
    views: "Post views",
    inPack: "Included",
    versionPrefix: "Version ",
    copyLink: "Copy link",
    linkCopied: "Link copied",
    linkForCopy: "Link to copy",
    descriptionAria: "Description",
    transparentIcons: "Transparent icons",
    transparentShort: "transparent",
    howToUse: "Usage",
    changelogTitle: "Changelog",
    ownerFooter: "Owner: @itsv2eds",
    sourceFooter: "Source code",
    openInTelegram: "Open in Telegram",
    hideSpoiler: "Hide spoiler",
    showSpoiler: "Reveal spoiler",
    pluginNotFound: "Plugin not found",
    iconPack: "Icon pack",
    newBadge: "New",
    defaultPackDesc: "Icon pack for exteraGram",
    updatedPrefix: "Updated ",
    emptySubs: "Your subscriptions will appear here",
    emptySearch: "Nothing found",
    backToCatalog: "Back to catalog",
    showMore: "Show more ",
    perPageAria: "Cards per page",
    perPagePrefix: "Show ",
    prev: "Previous",
    next: "Next",
    ofWord: " of ",
    subsHeading: "Subscriptions · ",
    pluginsTab: "Plugins",
    iconsTab: "Icon Packs",
    allCategories: "All categories",
    categoryAria: "Category",
    sortAria: "Sort order",
    sortNew: "Newest first",
    sortPopular: "Most popular",
    sortUpdated: "Recently updated",
    sortOld: "Oldest first",
    sortName: "By name",
    viewGrid: "Grid",
    viewList: "List",
    navCatalog: "Catalog",
    navSubs: "Subscriptions",
    navAuthor: "My submissions",
    navMod: "Moderation",
    navAdmin: "Admin",
    navSearch: "Search",
    addPlugin: "Add plugin",
    profileBtn: "Profile",
    loginBtn: "Sign in",
    loginViaTg: " with Telegram",
    miniAuthFailed: "Could not verify Telegram sign-in",
    loginFailed: "Telegram did not confirm sign-in",
    licenses: "Licenses",
    legalFooter: "FAQ & Legal",
    botFooter: "Bot",
    channelFooter: "Channel",
    langSwitchAria: "Переключить язык на русский",
    cat_appearance: "Appearance",
    cat_tools: "Tools",
    cat_fun: "Fun",
    cat_libraries: "Libraries",
    cat_chats: "Chats",
    cat_privacy: "Privacy",
    cat_media: "Media",
    cat_integrations: "Integrations",
  },
};

export function tr(key) {
  return STRINGS[current]?.[key] ?? STRINGS.ru[key] ?? key;
}

const numFormats = {
  ru: new Intl.NumberFormat("ru-RU"),
  en: new Intl.NumberFormat("en-US"),
};
const pluralRu = new Intl.PluralRules("ru");
const shortDates = {
  ru: new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "short" }),
  en: new Intl.DateTimeFormat("en-US", { day: "numeric", month: "short" }),
};
const fullDates = {
  ru: new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }),
  en: new Intl.DateTimeFormat("en-US", {
    day: "numeric",
    month: "long",
    year: "numeric",
  }),
};

export function fmtNum(n) {
  return numFormats[current].format(n);
}

export function fmtIcons(n) {
  if (current === "en") {
    return fmtNum(n) + (n === 1 ? " icon" : " icons");
  }
  return (
    fmtNum(n) +
    " " +
    ({ one: "иконка", few: "иконки", many: "иконок" }[pluralRu.select(n)] ||
      "иконок")
  );
}

export function fmtDateParts(date) {
  const d = new Date(date);
  return {
    short: shortDates[current].format(d).replace(/\.$/, ""),
    full: fullDates[current].format(d),
  };
}
