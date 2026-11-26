# windqualify-core

Общее ядро windqualify: получение данных и все расчёты. Его используют и Telegram-бот (`windqualify-bot`), и сайт (`windqualify-web`) — значения в обоих проектах одинаковые, потому что считаются одним кодом.

| Модуль | Что делает |
|---|---|
| `wqcore/settings.py` | ключи API из `.env`, общие настройки |
| `wqcore/sources.py` | запросы к OpenWeather, Open-Meteo, OpenRouter с кэшем и принудительным обновлением |
| `wqcore/analytics.py` | US AQI, ПДК, показатель Нестерова, туман, заморозки, гололёд, окна для работ, цветение воды, пыльца |
| `wqcore/service.py` | разделы (`current`, `forecast`, `trees`, `fertilizers`, `water`, `pollution`, `other`) в виде структурированных данных и советы ИИ |

## Настройка

Скопируйте `.env.example` в `.env` и впишите ключи OpenWeather и OpenRouter, а для запуска бота — токен Telegram. Этот файл общий для сайта и бота; не добавляйте его в репозиторий.

Ядро ставится в окружение каждого проекта в режиме редактирования (это делает `pip install -r requirements.txt` бота и сайта):

```bash
pip install -e ../windqualify-core
```

## Тесты

```bash
python -m unittest discover -s tests
```
