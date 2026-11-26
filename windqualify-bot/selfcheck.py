import asyncio
import os
import sys
import tempfile
import time
from datetime import datetime
from html.parser import HTMLParser

os.environ["WQ_DATA_DIR"] = tempfile.mkdtemp(prefix="wq_selfcheck_")

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import TelegramMethod
from aiogram.types import Chat, Message, Update, User

from wqcore import service, sources
from wqcore.settings import OPENWEATHER_API_KEY

import bot as wq
import texts
from config import BOT_TOKEN, admin_id

USAGE = """python selfcheck.py [--print] [--no-ai]
  --print  вывести тексты сообщений
  --no-ai  не обращаться к нейросети (экономит дневной лимит OpenRouter)"""

PRINT = "--print" in sys.argv
NO_AI = "--no-ai" in sys.argv
CITIES = ["Kaliningrad", "Москва", "Saint Petersburg", "Kazan", "Vladivostok", "Barnaul", "Pskov", "Novosibirsk"]
SECTIONS = ["current", "forecast", "trees", "fertilizers", "pollution", "water", "other"]
ALLOWED_TAGS = {"b", "i", "u", "code", "a"}
failures: list[str] = []
real_advice = service.advice


def fake_advice(topic, city, refresh=False):
    return {"text": "тестовый совет", "cached": True}


class TelegramHtmlChecker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.errors = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in ALLOWED_TAGS:
            self.errors.append(f"тег <{tag}> не поддерживается Telegram")
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if not self.stack or self.stack.pop() != tag:
            self.errors.append(f"лишний или неверно вложенный </{tag}>")


def check_html(where: str, text: str) -> None:
    p = TelegramHtmlChecker()
    p.feed(text)
    p.close()
    errors = p.errors + ([f"незакрытые теги {p.stack}"] if p.stack else [])
    if len(text) > 4096:
        errors.append(f"длина {len(text)} > 4096")
    for e in errors:
        failures.append(f"{where}: {e}")


def check(name: str, fn):
    t = time.time()
    try:
        result = fn()
        print(f"[OK]   {name} ({time.time() - t:.1f} с)")
        return result
    except Exception as e:
        failures.append(f"{name}: {type(e).__name__}: {e}")
        print(f"[FAIL] {name}: {type(e).__name__}: {e}")
        return None


def check_reports() -> None:
    if not BOT_TOKEN or not OPENWEATHER_API_KEY:
        failures.append("не заполнены .env бота или ядра")
        return
    for query in CITIES:
        city = check(f"geocode {query}", lambda: sources.geocode(query))
        if not city:
            failures.append(f"geocode {query}: город не найден")
            continue
        service.advice = real_advice if query == CITIES[0] and not NO_AI else fake_advice
        for section in SECTIONS:
            name = f"{query}: {section}"
            text = check(name, lambda: texts.render(section, city))
            if text:
                check_html(name, text)
                if PRINT:
                    print("-" * 60 + "\n" + text + "\n" + "-" * 60)
    service.advice = real_advice


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.calls: list[TelegramMethod] = []
        self.next_id = 1000

    async def make_request(self, bot, method, timeout=None):
        self.calls.append(method)
        returning = getattr(method, "__returning__", None)
        if returning is Message:
            self.next_id += 1
            return Message(message_id=self.next_id, date=datetime.now(),
                           chat=Chat(id=getattr(method, "chat_id", 1), type="private"),
                           text=getattr(method, "text", None)).as_(bot)
        if returning is User:
            return User(id=1, is_bot=True, first_name="windqualify")
        return True

    async def close(self):
        pass

    async def stream_content(self, *args, **kwargs):
        yield b""


USER = {"id": admin_id, "is_bot": False, "first_name": "Test"}
CHAT = {"id": admin_id, "type": "private"}
_update_id = 0


def message_update(text: str) -> dict:
    global _update_id
    _update_id += 1
    return {"update_id": _update_id, "message": {"message_id": _update_id, "date": int(time.time()),
                                                  "chat": CHAT, "from": USER, "text": text}}


def callback_update(data: str) -> dict:
    global _update_id
    _update_id += 1
    return {"update_id": _update_id, "callback_query": {
        "id": str(_update_id), "from": USER, "chat_instance": "1", "data": data,
        "message": {"message_id": 1, "date": int(time.time()), "chat": CHAT, "from": USER, "text": "x"}}}


async def check_handlers() -> None:
    if NO_AI:
        service.advice = fake_advice
    session = FakeSession()
    bot = Bot(token=BOT_TOKEN, session=session)
    steps = [
        ("/start", message_update("/start")),
        ("Текущая информация", message_update(wq.BTN_INFO)),
        ("Прогноз (кнопка меню)", message_update(wq.BTN_FORECAST)),
        *[(f"callback {d}", callback_update(d)) for d in wq.REPORTS],
        ("Карта", message_update(wq.BTN_MAP)),
        ("Настройки", message_update(wq.BTN_SETTINGS)),
        ("Смена города: кнопка", callback_update("another_city")),
        ("Смена города: несуществующий", message_update("Ыкщзшгнекщ")),
        ("Смена города: Казань", message_update("Казань")),
        ("Текущая информация (Казань)", message_update(wq.BTN_INFO)),
        ("Случайный текст", message_update("привет")),
        ("/stats", message_update("/stats")),
    ]
    for name, raw in steps:
        before = len(session.calls)
        t = time.time()
        await wq.dp.feed_update(bot, Update.model_validate(raw, context={"bot": bot}))
        sent = session.calls[before:]
        sent_texts = [m.text for m in sent if type(m).__name__ == "SendMessage"]
        kinds = sorted({type(m).__name__ for m in sent})
        errors = [x for x in sent_texts if x and ("Ошибка" in x or "⚠️ Не удалось" in x)]
        ok = bool(sent) and not errors
        print(f"[{'OK' if ok else 'FAIL'}]   кнопка «{name}» ({time.time() - t:.1f} с): {', '.join(kinds)}")
        for x in sent_texts:
            if x:
                check_html(f"кнопка «{name}»", x)
        if not ok:
            failures.append(f"кнопка «{name}»: {errors or 'бот ничего не ответил'}")
        if PRINT:
            for x in sent_texts:
                print("   > " + (x or "")[:300].replace("\n", "\n     "))

    original = sources.current_weather

    def broken(lat, lon, refresh=False):
        raise RuntimeError("401 Client Error: Unauthorized for url: https://api.openweathermap.org/x?appid=SECRET")
    sources.current_weather = broken
    try:
        before = len(session.calls)
        await wq.dp.feed_update(bot, Update.model_validate(message_update(wq.BTN_INFO), context={"bot": bot}))
        sent_text = " ".join(m.text or "" for m in session.calls[before:] if type(m).__name__ == "SendMessage")
        ok = "Ошибка получения данных" in sent_text and "SECRET" not in sent_text and "appid" not in sent_text
        print(f"[{'OK' if ok else 'FAIL'}]   сбой источника: {sent_text!r}")
        if not ok:
            failures.append(f"сообщение об ошибке некорректно: {sent_text!r}")
    finally:
        sources.current_weather = original

    city_after = wq.storage.user_city(wq.storage.get_user(admin_id))
    if not city_after or city_after["name"] != "Kazan":
        failures.append(f"смена города не сохранилась: {city_after}")
    n = await asyncio.to_thread(wq.log_all_cities)
    rows, last, cities = wq.storage.history_stats()
    print(f"[{'OK' if rows >= n else 'FAIL'}]   история измерений: {rows} записей, {cities} городов")
    if rows < n:
        failures.append("история измерений не записалась")
    await bot.session.close()


if __name__ == "__main__":
    if "--help" in sys.argv:
        print(USAGE)
        sys.exit(0)
    import logging
    logging.basicConfig(level=logging.WARNING)
    print("=== Разделы на живых данных ===")
    check_reports()
    print("\n=== Кнопки бота (Telegram подменён заглушкой) ===")
    asyncio.run(check_handlers())
    print("\n" + ("ВСЁ В ПОРЯДКЕ ✅" if not failures else "ПРОБЛЕМЫ:\n" + "\n".join("• " + f for f in failures)))
    sys.exit(1 if failures else 0)
