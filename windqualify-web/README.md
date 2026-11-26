# windqualify-web

Сайт windqualify показывает сводку по городу, прогноз погоды, качество воздуха, воду, садовые рекомендации, риски, карту и сведения о проекте. Данные обрабатывает общее ядро `windqualify-core`.

## Запуск

```bash
python -m venv .venv
```

```bash
.venv\Scripts\pip install -r requirements.txt
```

```bash
.venv\Scripts\python server.py
```

Сайт откроется на http://127.0.0.1:8080. Адрес и порт можно поменять в `.env` (шаблон — `.env.example`).

Бот и сайт — отдельные процессы и могут работать одновременно.

## Проверка

```bash
.venv\Scripts\python selfcheck.py
```

Проверяет все API-эндпоинты для нескольких городов, ошибки, обновление данных и раздачу файлов. С флагом `--ai` проверяет и советы ИИ (тратит дневной лимит OpenRouter).

## Где что лежит

| Путь | Что это |
|---|---|
| `server.py` | веб-сервер (aiohttp) и API: `/api/section/{раздел}`, `/api/advice/{тема}`, `/api/city`, `/api/links` |
| `static/index.html`, `static/css/style.css` | каркас и оформление |
| `static/js/app.js` | навигация, выбор города |
| `static/js/pages/*.js` | страницы сайта |
| `static/js/chart.js` | почасовой график температуры |
| `static/data/places.json` | список мест, где был представлен проект — дополняйте его |

Иконки — Google Material Symbols. В интерфейсе используются Onest, Literata и IBM Plex Mono; карта построена на Leaflet и OpenStreetMap.
