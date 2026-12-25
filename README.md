# exitfy.net

Веб-клиент и Telegram Mini App для каталога плагинов и иконпаков exteraGram Utilities ([exitfy.net](https://exitfy.net)).

## Что внутри

- Каталог из 570+ плагинов и 18 иконпаков с поиском, фильтрацией по 8 категориям и сортировкой по дате, обновлениям, популярности и названию.
- Лента новых релизов и обновлений с боковым листанием внутри карточки.
- Автоопределение русского и английского языков с ручным переключателем RU/EN.
- Вход через Telegram (OIDC в браузере и подпись Mini App), подписки на обновления, подача заявок и модерация при подключении к `exteraPluginsRobot`.
- Прямые ссылки `/plugin/<slug>` и `/icon/<slug>` с генерацией Open Graph карточек 1200x630.

## Публичное API

Интерактивная справка открывается по адресу `/api/docs`, схема OpenAPI 3.1 доступна на `/api/openapi.json`.

| Метод | Маршрут | Назначение |
|---|---|---|
| `GET` | `/api/catalog` | Список плагинов и иконпаков (`type`, `lang`, `sort`, `feed`, `category`, `q`, `page`, `limit` до 96) |
| `GET` | `/api/catalog/{type}/{slug}` | Подробная карточка плагина или иконпака (`type`: `plugin` или `icon`) |
| `GET` | `/api/rules` | Правила публикации |
| `GET` | `/og/site.jpg` | Обложка сайта 1200x630 для соцсетей |
| `GET` | `/og/{type}/{slug}.png` | Карточка превью 1200x630 для конкретного плагина или иконпака |
| `GET` | `/sitemap.xml` | Карта сайта со всеми страницами каталога |

Пример запроса:

```bash
curl "https://exitfy.net/api/catalog?type=plugin&sort=popular&lang=ru&limit=12"
```

## Локальный запуск

Требуются Python 3.13+ и Node.js 20+.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
npm ci
npm run build
WEB_WITH_BOT=0 WEB_WRITE=0 .venv/bin/python server.py
```

Сайт откроется на `http://127.0.0.1:8174`. Для совместного запуска с ботом `exteraPluginsRobot` задайте `WEB_WITH_BOT=1`, `WEB_WRITE=1`, `WEB_ORIGIN=https://exitfy.net` и `TG_CLIENT_SECRET`.

## Тесты и проверки

```bash
.venv/bin/python -m pytest -q
.venv/bin/ruff check . --select F,E9
```

## Лицензия

Исходный код распространяется под лицензией MIT ([LICENSE](LICENSE)). Сторонние лицензии перечислены в [static/NOTICE.txt](static/NOTICE.txt).
