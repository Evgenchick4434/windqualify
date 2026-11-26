import html

from wqcore import analytics as an
from wqcore import service

NO_DATA = "<i>нет данных</i>"
e = html.escape


def aqi_label(a: dict) -> str:
    return f"{a['text']} {a['emoji']}".strip()


def advice_block(topic: str, city: dict) -> str:
    text = service.advice(topic, city)["text"]
    if not text:
        return "\n\n🤖 <i>Совет ИИ сейчас недоступен (бесплатные модели перегружены), попробуйте позже.</i>"
    return f"\n\n🤖 <b>Совет ИИ</b>: {e(text)}"


def current(r: dict) -> str:
    d = r["data"]
    w, a = d["weather"], d["aqi"]
    lines = [f"📍 <b>{e(r['city']['name_ru'])}</b>\n"]
    if a["value"] is None:
        lines.append(f"🍃 <b><u>Качество воздуха</u></b>: {NO_DATA}\n")
    else:
        lines.append(f"🍃 <b><u>Качество воздуха</u></b>: <b>{a['value']}</b>, {aqi_label(a)}")
        lines.append(f"<i>US AQI, основной загрязнитель — {a['main_name']}</i>\n")
    lines.append(f"🌡 <u>Температура</u>: <b>{w['temp']:.1f}</b> °C (ощущается как {round(w['feels_like'])} °C)")
    gust = f", порывы до {w['wind_gust']:.0f}" if w["wind_gust"] else ""
    lines.append(f"💨 <u>Ветер</u>: <b>{w['wind_speed']:.1f}</b> м/с{gust}, {w['wind_dir_text']}")
    lines.append(f"♨ <u>Давление</u>: <b>{w['pressure_mmhg']:.1f}</b> мм рт. ст.")
    dew = f" (точка росы {w['dew_point']:.1f} °C)" if w["dew_point"] is not None else ""
    lines.append(f"💧 <u>Влажность</u>: <b>{w['humidity']}%</b>{dew}")
    lines.append(f"🌫 <u>Видимость</u>: <b>{w['visibility'] or 0}</b> м")
    if w["description"]:
        lines.append(f"☁ <u>Небо</u>: {e(w['description'])}")
    if d["sea_wind_note"]:
        lines.append(f"🧭 {d['sea_wind_note']}")
    if d["warnings"]:
        lines.append("\n⚠️ <b>Предупреждения (48 ч)</b>:\n" + "\n".join(f"• {x['emoji']} {x['text']}" for x in d["warnings"]))
    else:
        lines.append("\n✅ Опасных явлений в ближайшие 48 ч не ожидается")
    lines.append("\n<i>Источники: OpenWeather, Open-Meteo</i>")
    return "\n".join(lines)


def forecast(r: dict) -> str:
    d = r["data"]
    days = d["days"][:3]
    lines = [f"📈 <b>Прогноз на 3 дня — {e(r['city']['name_ru'])}</b>\n", "🍃 <b>Качество воздуха (US AQI, максимум за сутки)</b>"]
    for day in days:
        a = day["aqi"]
        head = f"до <b>{a['value']}</b>, {aqi_label(a)} ({a['main_name']})" if a else NO_DATA
        st = day["stagnation"]
        line = f"• {day['label']}: {head}\n   застой воздуха: {st['name']} — {st['text']}"
        if day["sea_wind_note"]:
            line += f"\n   🧭 {day['wind_dir_text']}: {day['sea_wind_note']}"
        lines.append(line)
    lines.append("\n🌡 <b>Погода</b>")
    for day in days:
        lines.append(f"• {day['label']}: {an.signed(day['tmin'])}…{an.signed(day['tmax'])} °C, "
                     f"осадки {day['precip']:.1f} мм, ветер {day['wind']:.1f} м/с")
    fog = d["fog"]
    if fog:
        smog = f" — ⚠️ {fog['smog'].replace('смог', '<b>смог</b>')}" if fog["smog"] else ""
        fog_text = f"вероятен {fog['when']}, около {fog['hours']} ч{smog}"
    else:
        fog_text = "не ожидается"
    lines.append(f"\n🌫 <b>Туман/смог (24 ч)</b>: {fog_text}")
    ice = d["ice"]
    lines.append("🧊 <b>Гололёд (48 ч)</b>: " + (f"{ice['text']}, {ice['when']}" if ice else "не ожидается"))
    lines.append("❄️ <b>Заморозки (48 ч)</b>: " + (d["frost"]["text"] if d["frost"] else "не ожидаются"))
    lines.append("\n<i>Источники: Open-Meteo, OpenWeather. Прогноз — оценка, а не официальное предупреждение.</i>")
    return "\n".join(lines)


def _recs(items: list[dict]) -> str:
    return "\n".join(f"<b>{x['emoji']} {x['title']}</b> — {x['text']}" for x in items)


def trees(r: dict) -> str:
    d = r["data"]
    lines = [f"<b>🌍 Рекомендации по высадке деревьев — 📍 {e(r['city']['name_ru'])}:</b>\n", _recs(d["recommendations"])]
    lines.append(f"\n🗓 <b>Сезон</b>: {d['season']['emoji']} {d['season']['text']}")
    if d["planting_days"]:
        lines.append("\n🌱 <b>Подходящие дни для посадки</b>:")
        for p in d["planting_days"]:
            lines.append(f"• {p['label']}: " + ("подходит ✅" if p["ok"] else "не стоит ❌ — " + ", ".join(p["reasons"])))
        if d["all_frost"]:
            lines.append("<i>Заморозки каждую ночь, посадку лучше перенести на весну.</i>")
    if d["frost"]:
        lines.append(f"\n❄️ <b>Внимание</b>: {d['frost']['text']} — укройте молодые саженцы, не сажайте накануне.")
    return "\n".join(lines)


def fertilizers(r: dict) -> str:
    d = r["data"]
    lines = [f"<b>🍀 Рекомендации по удобрениям — 📍 {e(r['city']['name_ru'])}:</b>\n", _recs(d["recommendations"])]
    if d["windows_available"]:
        lines.append("\n🕐 <b>Окна для опрыскивания и внекорневой подкормки (72 ч)</b>:")
        lines.append("<i>светло, 5–25 °C, ветер ≤ 4 м/с и 6 ч без дождя после обработки</i>")
        if d["windows"]:
            lines += [f"• {w['label']} {w['start']}–{w['end']}" for w in d["windows"]]
        else:
            lines.append("• подходящих окон нет — используйте гранулированные удобрения в почву")
    if d["frost"]:
        lines.append(f"\n❄️ {d['frost']['text']} — не вносите азот перед заморозком, он стимулирует нежный прирост.")
    return "\n".join(lines)


def water(r: dict) -> str:
    d = r["data"]
    lines = [f"🌊 <b>Вода — {e(r['city']['name_ru'])}</b>\n"]
    if d["coastal"]:
        for p in d["points"]:
            icon = "🌊" if p["kind"] == "sea" else "🏞"
            wave = f", волна {p['wave']:.1f} м" if p["wave"] is not None else ""
            lines.append(f"{icon} <b>{p['name']}</b>: <b>{p['sst']:.1f}</b> °C{wave} <i>(среднее за 3 дня {p['sst3']:.1f} °C)</i>")
        b, sw = d["bloom"], d["swim"]
        lines.append(f"\n🌿 <b>Риск цветения воды</b>: {b['emoji']} {b['name']} — {b['text']}")
        reasons = " — " + ", ".join(sw["reasons"]) if sw["reasons"] else ""
        lines.append(f"🏖️ <b>Купание</b>: {sw['name']} {sw['emoji']}{reasons}")
    else:
        lines.append("Город не на морском побережье — данных о морской воде нет.")
        if d["inland"]:
            b = d["inland"]["bloom"]
            lines.append(f"\n🌿 <b>Риск цветения озёр и прудов</b>: {b['emoji']} {b['name']} — "
                         f"<i>оценка по средней температуре воздуха за неделю ({d['inland']['t7']:.0f} °C)</i>")
    lines.append("\n<i>Источник: Open-Meteo Marine (спутниковые и модельные данные)</i>")
    return "\n".join(lines) + advice_block("water", r["city"])


def pollution(r: dict) -> str:
    d = r["data"]
    a = d["aqi"]
    lines = [f"🗑 <b>Загрязнение воздуха — {e(r['city']['name_ru'])}</b>\n",
             f"🍃 Индекс: <b>{a['value']}</b>, {aqi_label(a)}, главный — {a['main_name']}\n",
             "<i>сейчас, мкг/м³ (доля ПДК м.р. по СанПиН 1.2.3685-21)</i>"]
    lines += [f"{p['emoji']} {p['name']}: <b>{p['value']:.1f}</b> ({p['ratio'] * 100:.0f}% ПДК)" for p in d["pollutants"]]
    lines.append("\n🏭 <b>Вероятные источники</b>:")
    lines.append("\n".join(f"• {x['emoji']} {x['text']}" for x in d["sources"]) if d["sources"]
                 else "• концентрации на уровне фона — явных источников не видно")
    wind_line = f"\n💨 <b>Рассеивание</b>: ветер {d['wind']['speed']:.1f} м/с {d['wind']['dir_text']}"
    if d["stagnation"]:
        wind_line += f"; застой воздуха сегодня — {d['stagnation']['name']}"
    lines.append(wind_line)
    if d["sea_wind_note"]:
        lines.append(f"🧭 {d['sea_wind_note']}")
    lines.append("\n<i>Источник: OpenWeather Air Pollution (модель CAMS)</i>")
    return "\n".join(lines) + advice_block("pollution", r["city"])


def other(r: dict) -> str:
    d = r["data"]
    lines = [f"🔍 <b>Другое — {e(r['city']['name_ru'])}</b>\n", "🔥 <b>Пожароопасность (показатель Нестерова)</b>"]
    lines += [f"• {f['label']}: {f['g']:.0f} — {f['cls']} класс, {f['text']} {f['emoji']}" for f in d["fire"]]
    if d["dry_days"] is not None:
        lines.append(f"<i>дней без дождя ≥ 3 мм: {d['dry_days']}</i>")
    pol = d["pollen"]
    if not pol["available"]:
        lines.append("\n🌼 <b>Пыльца</b>: <i>нет данных для этого региона (модель покрывает только Европу)</i>")
    elif not pol["active"]:
        lines.append("\n🌼 <b>Пыльца (24 ч)</b>: в воздухе нет — сезон цветения не идёт")
    else:
        lines.append("\n🌼 <b>Пыльца (24 ч, зёрен/м³)</b>:")
        lines += [f"• {p['name']}: {p['value']:.0f} — {p['level_name']} {p['emoji']}" for p in pol["active"]]
    m = d["meteo"]
    lines.append("\n🤕 <b>Метеочувствительность</b>")
    if m["dp_past"]:
        lines.append(f"• давление за прошедшие сутки: {m['dp_past']['value']:+.1f} гПа — {m['dp_past']['name']} {m['dp_past']['emoji']}")
    if m["dp_next"]:
        lines.append(f"• давление в ближайшие сутки: {m['dp_next']['value']:+.1f} гПа — {m['dp_next']['name']} {m['dp_next']['emoji']}")
    if m["dt_tomorrow"] is not None:
        lines.append(f"• температура завтра: {m['dt_tomorrow']:+.1f} °C к сегодняшней" + (" — резкая смена погоды ⚠️" if m["swing"] else ""))
    lines.append(f"• ощущается как {round(m['feels_like'])} °C")
    lines.append("\n<i>Источники: Open-Meteo (погода, пыльца CAMS), OpenWeather. "
                 "Класс пожароопасности — оценка по погоде, официальный класс объявляет МЧС/лесхоз.</i>")
    return "\n".join(lines) + advice_block("other", r["city"])


FORMATTERS = {
    "current": current,
    "forecast": forecast,
    "trees": trees,
    "fertilizers": fertilizers,
    "water": water,
    "pollution": pollution,
    "other": other,
}


def render(section: str, city: dict) -> str:
    return FORMATTERS[section](service.build(section, city))
