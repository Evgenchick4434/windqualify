import asyncio
import html
import logging
import re

from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import Command
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardMarkup, InlineKeyboardButton,
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

from wqcore import analytics, service, sources
from wqcore.settings import OPENWEATHER_API_KEY

import storage
import texts
from config import BOT_TOKEN, admin_id, default_city, HISTORY_INTERVAL

log = logging.getLogger("windqualify")

dp = Dispatcher()

BTN_INFO = "🌡 Текущая информация"
BTN_FORECAST = "📈 Прогноз на 3 дня"
BTN_MAP = "🗺 Карта"
BTN_SETTINGS = "⚙ Настройки"


def main_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        resize_keyboard=True,
        keyboard=[
            [KeyboardButton(text=BTN_INFO)],
            [KeyboardButton(text=BTN_FORECAST)],
            [KeyboardButton(text=BTN_MAP), KeyboardButton(text=BTN_SETTINGS)],
        ],
    )


def error_text(e: Exception) -> str:
    return html.escape(re.sub(r"(\s*for url:)?\s*https?://\S+", "", str(e)).strip())[:300]


async def get_user_city(user_id: int) -> dict:
    record = storage.get_user(user_id)
    city = storage.user_city(record)
    if city:
        return city
    name = (record or {}).get("city") or default_city
    city = await asyncio.to_thread(sources.geocode, name)
    if city is None:
        city = await asyncio.to_thread(sources.geocode, default_city)
    storage.save_user(user_id, city)
    return city


async def send_report(message: types.Message, user_id: int, section: str, reply_markup=None) -> None:
    tmp = await message.answer("⌛")
    try:
        city = await get_user_city(user_id)
        text = await asyncio.to_thread(texts.render, section, city)
        await message.answer(text, reply_markup=reply_markup, parse_mode="html")
    except Exception as e:
        log.exception("Ошибка раздела %s", section)
        await message.answer(f"⚠️ Ошибка получения данных: {error_text(e)}", parse_mode="html")
    finally:
        try:
            await tmp.delete()
        except Exception:
            pass


@dp.message(Command("start"))
async def cmd_start(message: types.Message):
    await message.answer(
        "👋<b> Здравствуйте!</b>\n\n"
        "В <b>Windqualify</b> можно узнать качество воздуха и погоду в вашем городе, "
        "получить прогнозы (загрязнение, туман, заморозки, гололёд, пожароопасность, цветение воды, пыльца) "
        "и рекомендации по улучшению экологической обстановки.\n\n"
        "<b>&gt;</b> По умолчанию выбран <i>📍 Калининград</i>, сменить город можно в <b>⚙ Настройках</b>.",
        reply_markup=main_keyboard(), parse_mode="html"
    )
    try:
        await get_user_city(message.chat.id)
    except Exception:
        log.exception("Не удалось сохранить город по умолчанию")


def info_buttons() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="📈 Прогноз на 3 дня", callback_data="forecast"))
    builder.row(InlineKeyboardButton(text="🌳 Высадка деревьев", callback_data="trees_for_planting"))
    builder.row(InlineKeyboardButton(text="🚜 Рекомендуемые удобрения", callback_data="grow_catalizators"))
    builder.row(InlineKeyboardButton(text="🌊 Качество воды", callback_data="sea_water_quality"))
    builder.row(InlineKeyboardButton(text="🗑 Информация о загрязнениях", callback_data="pollution_info"))
    builder.row(InlineKeyboardButton(text="🔍 Другое", callback_data="other_info"))
    return builder.as_markup()


@dp.message(F.text == BTN_INFO)
async def send_information(message: types.Message):
    await send_report(message, message.chat.id, "current", reply_markup=info_buttons())


@dp.message(F.text == BTN_FORECAST)
async def send_forecast(message: types.Message):
    await send_report(message, message.chat.id, "forecast")


@dp.message(F.text == BTN_MAP)
async def send_map(message: types.Message):
    try:
        city = await get_user_city(message.chat.id)
    except Exception as e:
        await message.answer(f"⚠️ Ошибка получения данных: {error_text(e)}", parse_mode="html")
        return
    await message.answer_location(latitude=city["lat"], longitude=city["lon"])
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{x['emoji']} {x['title']}", url=x["url"])] for x in service.map_links(city)
    ])
    await message.answer(f"🗺 <b>{html.escape(city['name_ru'])}</b> — интерактивные карты:", reply_markup=kb, parse_mode="html")


@dp.message(F.text == BTN_SETTINGS)
async def send_settings(message: types.Message):
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📍 Ваш город", callback_data="another_city")],
        ]
    )
    await message.answer("👇 Выберите параметр, который хотите изменить:", reply_markup=kb)


@dp.message(Command("stats"))
async def cmd_stats(message: types.Message):
    if message.from_user is None or message.from_user.id != admin_id:
        return
    rows, last, cities = storage.history_stats()
    await message.answer(
        f"👥 Пользователей: <b>{storage.users_count()}</b>\n"
        f"🗄 Записей в истории: <b>{rows}</b> (городов: {cities})\n"
        f"🕐 Последняя запись (UTC): {last or '—'}",
        parse_mode="html",
    )


waiting_city: set[int] = set()


@dp.callback_query(F.data == "another_city")
async def callback_change_city(cq: types.CallbackQuery):
    await cq.answer()
    user_id = cq.from_user.id
    record = storage.user_city(storage.get_user(user_id))
    current = record["name_ru"] if record else "не выбран"
    waiting_city.add(user_id)
    await cq.message.answer(
        f"📍 Текущий город: <b>{html.escape(current)}</b>\n\n"
        "Введите новый город на русском или английском (например: <code>Москва</code>, <code>Kazan</code>, "
        "<code>Владивосток</code>). Данные доступны для любого города мира.",
        parse_mode="html",
    )


@dp.message()
async def any_text(message: types.Message):
    if not (message.from_user and message.from_user.id in waiting_city):
        await message.answer("Воспользуйтесь кнопками меню 👇", reply_markup=main_keyboard())
        return
    query = (message.text or "").strip()
    if not query or len(query) > 80:
        await message.answer("❌ Введите название города текстом.")
        return
    try:
        city = await asyncio.to_thread(sources.geocode, query)
    except Exception as e:
        await message.answer(f"⚠️ Не удалось проверить город: {error_text(e)}. Попробуйте ещё раз.", parse_mode="html")
        return
    if city is None:
        await message.answer("❌ Город не найден. Проверьте написание и попробуйте ещё раз.")
        return
    storage.save_user(message.from_user.id, city)
    waiting_city.discard(message.from_user.id)
    region = ", ".join(html.escape(x) for x in (city["state"], city["country"]) if x)
    await message.answer(f"✅ Ваш новый город: <b>{html.escape(city['name_ru'])}</b> ({region}).",
                         parse_mode="html", reply_markup=main_keyboard())


REPORTS = {
    "forecast": "forecast",
    "trees_for_planting": "trees",
    "grow_catalizators": "fertilizers",
    "sea_water_quality": "water",
    "pollution_info": "pollution",
    "other_info": "other",
}


@dp.callback_query()
async def callback_inline(call: types.CallbackQuery):
    await call.answer()
    section = REPORTS.get(call.data or "")
    if section is None or call.message is None:
        return
    await send_report(call.message, call.from_user.id, section)


def log_all_cities() -> int:
    cities = storage.known_cities() or [sources.geocode(default_city)]
    for city in cities:
        try:
            weather = sources.current_weather(city["lat"], city["lon"])
            air = sources.air_now(city["lat"], city["lon"])
            aqi, _ = analytics.us_aqi(air["components"])
            storage.log_measurement(city, weather, air, aqi)
        except Exception as e:
            log.warning("История: %s — %s", city["name"], type(e).__name__)
    return len(cities)


async def history_logger():
    while True:
        try:
            n = await asyncio.to_thread(log_all_cities)
            log.info("История: записаны измерения для %d городов", n)
        except Exception:
            log.exception("История: сбой")
        await asyncio.sleep(HISTORY_INTERVAL)


async def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not BOT_TOKEN or not OPENWEATHER_API_KEY:
        raise SystemExit("Заполните BOT_TOKEN в windqualify-bot/.env и OPENWEATHER_API_KEY в windqualify-core/.env")
    bot = Bot(token=BOT_TOKEN)
    asyncio.create_task(history_logger())
    print("========================================< Бот запущен >========================================")
    while True:
        try:
            await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
            break
        except Exception as e:
            print(f"КРИТИЧЕСКАЯ ОШИБКА: {e}")
            await asyncio.sleep(3)


if __name__ == "__main__":
    asyncio.run(main())
