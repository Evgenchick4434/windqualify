import logging
import re
import threading
import time
from datetime import datetime, timedelta, timezone
from functools import cached_property

from . import analytics as an
from . import sources
from .settings import ADVICE_MIN_REFRESH, ADVICE_TTL, DEFAULT_CITY, ZELENOGRADSK

log = logging.getLogger("wqcore.service")


class Snapshot:
    def __init__(self, city: dict, refresh: bool = False):
        self.city = city
        self.refresh = refresh
        self.lat, self.lon = city["lat"], city["lon"]

    def _optional(self, what: str, fetch):
        try:
            return fetch()
        except Exception as e:
            log.warning("%s недоступно для %s: %s", what, self.city["name"], type(e).__name__)
            return None

    @cached_property
    def weather(self) -> dict:
        return sources.current_weather(self.lat, self.lon, self.refresh)

    @cached_property
    def air(self) -> dict | None:
        return self._optional("air", lambda: sources.air_now(self.lat, self.lon, self.refresh))

    @cached_property
    def aqi(self) -> tuple[int | None, str | None]:
        return an.us_aqi(self.air["components"]) if self.air else (None, None)

    @cached_property
    def air_fc(self) -> list | None:
        return self._optional("air_fc", lambda: sources.air_forecast(self.lat, self.lon, self.refresh))

    @cached_property
    def meteo(self) -> dict | None:
        return self._optional("meteo", lambda: sources.meteo(self.lat, self.lon, self.refresh))

    @cached_property
    def rows(self) -> list[dict]:
        return an.hourly_rows(self.meteo) if self.meteo else []

    @cached_property
    def offset(self) -> int:
        return self.meteo["utc_offset_seconds"] if self.meteo else self.weather.get("timezone", 0)

    @cached_property
    def now(self) -> datetime:
        return an.local_now(self.offset)

    @cached_property
    def local_time(self) -> str:
        return (datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(seconds=self.offset)).strftime("%H:%M")

    @cached_property
    def now_idx(self) -> int | None:
        return an.index_at(self.rows, self.now) if self.rows else None

    @cached_property
    def days(self) -> dict:
        return an.daily_summary(self.rows) if self.rows else {}

    @cached_property
    def daily(self) -> dict:
        return an.daily_rows(self.meteo) if self.meteo else {}

    @property
    def today(self):
        return self.now.date()

    def next_rows(self, hours: int) -> list[dict]:
        if self.now_idx is None:
            return []
        return self.rows[self.now_idx:self.now_idx + hours]

    def marine_at(self, lat: float, lon: float) -> dict | None:
        return self._optional("marine", lambda: sources.marine(lat, lon, self.refresh))

    @cached_property
    def pollen(self) -> dict | None:
        return self._optional("pollen", lambda: sources.pollen(self.lat, self.lon, self.refresh))

    @property
    def kaliningrad(self) -> bool:
        return an.in_kaliningrad_region(self.lat, self.lon)


def _hm(value: str | None) -> str | None:
    return value[11:16] if value and len(value) >= 16 else None


def city_payload(city: dict) -> dict:
    query = f"{city['name']},{city['country']}" if city.get("country") else city["name"]
    return {**city, "query": query}


def resolve_city(query: str | None) -> dict | None:
    return sources.geocode((query or "").strip() or DEFAULT_CITY)


def frost_payload(frost: dict | None, now: datetime) -> dict | None:
    if not frost:
        return None
    w = an.when(frost["time"], now)
    return {
        "kind": frost["kind"], "what": frost["what"], "t": frost["t"], "time": frost["time"].isoformat(timespec="minutes"),
        "when": w, "severe": frost["kind"] != "мороз весь период",
        "text": f"{frost['kind']}: {frost['what']} до {an.signed(frost['t'])} °C (начало {w})",
    }


def aqi_payload(aqi: int | None, main: str | None) -> dict:
    return {**an.aqi_status(aqi), "main": main, "main_name": an.POLLUTANT_NAMES.get(main)}


def warnings(s: Snapshot) -> list[dict]:
    out = []
    w = s.weather
    if an.fog_now(w["main"]["temp"], w["main"]["humidity"], w["wind"]["speed"], w.get("visibility")):
        out.append({"kind": "fog", "emoji": "🌫", "symbol": "foggy", "text": "сейчас туман или дымка"})
    elif fog := an.fog_hours(s.next_rows(24)):
        out.append({"kind": "fog", "emoji": "🌫", "symbol": "foggy", "text": f"туман {an.when(fog[0]['time'], s.now)}"})
    frost = frost_payload(an.frost_risk(s.next_rows(48)), s.now)
    if frost and frost["severe"]:
        out.append({"kind": "frost", "emoji": "❄️", "symbol": "ac_unit", "text": frost["text"]})
    if s.now_idx is not None and (ice := an.ice_risk(s.rows, s.now_idx)):
        out.append({"kind": "ice", "emoji": "🧊", "symbol": "severe_cold", "text": f"{ice[0]} ({an.when(ice[1], s.now)})"})
    if s.days:
        g, _ = an.nesterov(s.days).get(s.today, (0, 0))
        fc = an.fire_class(g)
        if fc["cls"] not in ("I", "II"):
            out.append({"kind": "fire", "emoji": "🔥", "symbol": "local_fire_department",
                        "text": f"пожароопасность {fc['cls']} класса ({fc['text']})"})
    if s.now_idx is not None:
        dp = an.change(s.rows, s.now_idx, "pressure_msl", 24)
        if dp is not None and abs(dp) > 8:
            out.append({"kind": "pressure", "emoji": "🤕", "symbol": "compress",
                        "text": f"резкое изменение давления за сутки ({dp:+.0f} гПа)"})
    if s.air_fc and s.meteo:
        worst = max(an.aqi_by_day(s.air_fc, s.offset, s.now), key=lambda x: x[1], default=None)
        if worst and worst[1] > 100:
            out.append({"kind": "aqi", "emoji": "🍃", "symbol": "airwave",
                        "text": f"{an.day_name(worst[0], s.today).lower()} качество воздуха ухудшится до {worst[1]}"})
    return out


def current(s: Snapshot) -> dict:
    w = s.weather
    temp, hum = w["main"]["temp"], w["main"]["humidity"]
    wind = w["wind"]
    aqi, main = s.aqi
    row = s.rows[s.now_idx] if s.now_idx is not None else {}
    day = s.days.get(s.today, {})
    daily = s.daily.get(s.today, {})
    observed = datetime.fromtimestamp(w["dt"], timezone.utc).replace(tzinfo=None) + timedelta(seconds=w.get("timezone", 0))
    return {
        "aqi": aqi_payload(aqi, main),
        "weather": {
            "temp": temp, "feels_like": w["main"]["feels_like"], "humidity": hum,
            "pressure_hpa": w["main"]["pressure"], "pressure_mmhg": w["main"]["pressure"] * 0.75006,
            "dew_point": an.dew_point(temp, hum), "visibility": w.get("visibility"),
            "wind_speed": wind["speed"], "wind_gust": wind.get("gust"), "wind_deg": wind.get("deg"),
            "wind_dir": an.wind_direction_short(wind.get("deg")), "wind_dir_text": an.wind_direction_text(wind.get("deg")),
            "clouds": w.get("clouds", {}).get("all"),
            "description": w["weather"][0]["description"] if w.get("weather") else "",
            "code": row.get("weather_code"), "is_day": row.get("is_day", 1),
        },
        "today": {
            "tmin": day.get("tmin"), "tmax": day.get("tmax"),
            "sunrise": _hm(daily.get("sunrise")), "sunset": _hm(daily.get("sunset")), "uv": daily.get("uv_index_max"),
        },
        "sea_wind_note": an.sea_wind_note(wind.get("deg")) if s.kaliningrad else None,
        "warnings": warnings(s),
        "observed": observed.strftime("%H:%M"),
    }


def forecast(s: Snapshot, days: int = 7) -> dict:
    if not s.meteo:
        raise RuntimeError("прогноз погоды (Open-Meteo) недоступен")
    aqi_days = {d: (a, m) for d, a, m in an.aqi_by_day(s.air_fc, s.offset, s.now, days=5)} if s.air_fc else {}
    day_items = []
    for i in range(days):
        d = s.today + timedelta(days=i)
        x = s.days.get(d)
        if not x:
            continue
        dd = s.daily.get(d, {})
        a = aqi_days.get(d)
        day_items.append({
            "date": d.isoformat(), "label": an.day_name(d, s.today), "short": an.WEEKDAYS[d.weekday()],
            "weekday": an.WEEKDAYS_FULL[d.weekday()], "day_month": f"{d:%d.%m}",
            "tmin": x["tmin"], "tmax": x["tmax"], "precip": x["precip"], "precip_prob": dd.get("precipitation_probability_max"),
            "wind": x["wind_mean"], "wind_deg": x["wind_dir"], "wind_dir": an.wind_direction_short(x["wind_dir"]),
            "wind_dir_text": an.wind_direction_text(x["wind_dir"]),
            "code": dd.get("weather_code"), "text": an.weather_text(dd.get("weather_code")),
            "sunrise": _hm(dd.get("sunrise")), "sunset": _hm(dd.get("sunset")), "uv": dd.get("uv_index_max"),
            "aqi": aqi_payload(*a) if a else None,
            "stagnation": an.stagnation(x),
            "sea_wind_note": an.sea_wind_note(x["wind_dir"]) if s.kaliningrad else None,
        })
    hourly = [{
        "time": r["time"].isoformat(timespec="minutes"), "hour": f"{r['time']:%H:%M}",
        "temp": r.get("temperature_2m"), "feels": r.get("apparent_temperature"), "code": r.get("weather_code"),
        "text": an.weather_text(r.get("weather_code")), "is_day": r.get("is_day"),
        "precip": r.get("precipitation"), "precip_prob": r.get("precipitation_probability"),
        "wind": r.get("wind_speed_10m"), "wind_deg": r.get("wind_direction_10m"), "gust": r.get("wind_gusts_10m"),
        "humidity": r.get("relative_humidity_2m"),
    } for r in s.next_rows(48)]

    fog = an.fog_hours(s.next_rows(24))
    fog_payload = None
    if fog:
        smog = None
        worst_24h = max((a for d, (a, _) in aqi_days.items() if d <= s.today + timedelta(days=1)), default=0)
        if worst_24h > 100:
            smog = "вместе с загрязнением возможен смог"
        elif any(an.stagnation(s.days[r["time"].date()])["name"] == "высокий" for r in fog):
            smog = "при застое воздуха возможен смог"
        fog_payload = {"when": an.when(fog[0]["time"], s.now), "hours": len(fog), "smog": smog}
    ice = an.ice_risk(s.rows, s.now_idx) if s.now_idx is not None else None
    return {
        "days": day_items,
        "hourly": hourly,
        "fog": fog_payload,
        "ice": {"text": ice[0], "when": an.when(ice[1], s.now)} if ice else None,
        "frost": frost_payload(an.frost_risk(s.next_rows(48)), s.now),
    }


def _rec(emoji: str, symbol: str, title: str, text: str) -> dict:
    return {"emoji": emoji, "symbol": symbol, "title": title, "text": text}


def trees(s: Snapshot) -> dict:
    temp, humidity, wind_speed = s.weather["main"]["temp"], s.weather["main"]["humidity"], s.weather["wind"]["speed"]
    aqi, _ = s.aqi
    recs = []
    if temp < 5:
        recs.append(_rec("🌲", "forest", "Ель обыкновенная", "устойчива к холоду и очищает воздух зимой."))
    elif temp <= 20:
        recs.append(_rec("🌳", "park", "Берёза повислая", "быстро растёт и хорошо очищает воздух от пыли."))
        recs.append(_rec("🌿", "eco", "Липа мелколистная", "выделяет фитонциды и улучшает качество воздуха."))
    else:
        recs.append(_rec("🌴", "park", "Тополь серебристый или акация", "выносят жару и засуху."))
    if humidity < 40:
        recs.append(_rec("🌵", "forest", "Сосна или можжевельник", "хорошо чувствуют себя при низкой влажности."))
    elif humidity > 80:
        recs.append(_rec("🌾", "water_drop", "Ива белая", "любит влажные почвы и понижает уровень загрязнений."))
    if wind_speed > 8:
        recs.append(_rec("🌲", "air", "Еловые или сосновые ряды", "служат отличной ветрозащитой."))
    if aqi is not None and aqi >= 60:
        recs.append(_rec("🌿", "eco", "Деревья с крупной листвой", "клён, каштан, липа — больше зелёных насаждений против загрязнения."))
    elif aqi is not None:
        recs.append(_rec("🌼", "nutrition", "Плодовые деревья", "яблони, груши: они улавливают пыль и очищают воздух."))

    planting = []
    if s.days:
        dates = [s.today + timedelta(days=i) for i in range(3)]
        planting = [{"date": d.isoformat(), "label": an.day_name(d, s.today), "ok": ok, "reasons": reasons}
                    for d, ok, reasons in an.planting_days(s.days, dates)]
    frost = frost_payload(an.frost_risk(s.next_rows(48)), s.now)
    return {
        "recommendations": recs,
        "season": an.planting_season(s.now.month, s.lat),
        "planting_days": planting,
        "all_frost": bool(planting) and all("заморозок ночью" in p["reasons"] for p in planting),
        "frost": frost if frost and frost["severe"] else None,
    }


def fertilizers(s: Snapshot) -> dict:
    temp, humidity, wind_speed = s.weather["main"]["temp"], s.weather["main"]["humidity"], s.weather["wind"]["speed"]
    aqi, _ = s.aqi
    late_season = an.northern_month(s.now.month, s.lat) in (8, 9, 10, 11)
    recs = []
    if temp < 5:
        recs.append(_rec("🧊", "ac_unit", "Фосфорно-калийные удобрения", "повышают морозостойкость растений."))
    elif temp <= 20 and late_season:
        recs.append(_rec("🍂", "eco", "Фосфорно-калийные удобрения",
                         "во второй половине сезона помогут подготовиться к зиме; азот сейчас вреден — вызывает рост побегов, которые не успеют одревеснеть."))
    elif temp <= 20 and humidity <= 80:
        recs.append(_rec("🌾", "grass", "Азотные удобрения", "аммиачная селитра, мочевина — способствуют активному росту побегов."))
    elif temp > 20:
        recs.append(_rec("☀️", "compost", "Органика — перегной, компост", "при жаре лучше органика, чтобы не обжечь корни."))
    if humidity < 40:
        recs.append(_rec("💦", "water_drop", "Только после полива", "в сухую погоду вносите удобрения после полива, иначе корни могут пострадать."))
        recs.append(_rec("🌿", "science", "Жидкие удобрения с микроэлементами", "Mg, Zn, Fe."))
    elif humidity > 80:
        recs.append(_rec("🌧", "rainy", "Калийные и фосфорные вместо азотных", "при высокой влажности укрепляют корни."))
    if wind_speed > 8:
        recs.append(_rec("💨", "air", "Гранулированные удобрения в почву", "в ветреную погоду не распыляйте листовые удобрения."))
    if aqi is not None and aqi >= 60:
        recs.append(_rec("🩺", "health_and_safety", "Удобрения с кальцием и магнием",
                         "помогают растениям справляться с загрязнением воздуха."))
    elif aqi is not None:
        recs.append(_rec("🌼", "spa", "Органические удобрения и гуматы",
                         "повышают иммунитет растений к неблагоприятным факторам."))

    windows = []
    if s.now_idx is not None:
        windows = [{"date": a.date().isoformat(), "label": an.day_name(a.date(), s.today), "start": f"{a:%H:%M}", "end": f"{b:%H:%M}"}
                   for a, b in an.work_windows(s.rows, s.now_idx)[:3]]
    frost = frost_payload(an.frost_risk(s.next_rows(48)), s.now)
    return {
        "recommendations": recs,
        "windows": windows,
        "windows_available": s.now_idx is not None,
        "frost": frost if frost and frost["severe"] else None,
    }


def _water_point(s: Snapshot, lat: float, lon: float) -> dict | None:
    m = s.marine_at(lat, lon)
    if not m or "hourly" not in m:
        return None
    rows = an.hourly_rows(m)
    idx = an.index_at(rows, s.now)
    if idx is None:
        return None
    sst = rows[idx].get("sea_surface_temperature")
    if sst is None:
        return None
    past = an.numbers(r.get("sea_surface_temperature") for r in rows[max(0, idx - 72):idx + 1])
    return {"sst": sst, "sst3": sum(past) / len(past), "wave": rows[idx].get("wave_height")}


def water(s: Snapshot) -> dict:
    recent = [s.days[d] for d in sorted(s.days) if s.today - timedelta(days=3) <= d <= s.today]
    wind3 = an.mean(d["wind_mean"] for d in recent)
    cloud3 = an.mean(d["cloud_mean"] for d in recent)
    air_t = s.weather["main"]["temp"]
    points = [("lagoon" if s.kaliningrad else "coast",
               "Калининградский залив" if s.kaliningrad else "Вода у города", s.lat, s.lon)]
    if s.kaliningrad:
        points.append(("sea", "Балтийское море (Зеленоградск)", *ZELENOGRADSK))
    found = []
    for kind, name, lat, lon in points:
        if p := _water_point(s, lat, lon):
            found.append({"kind": kind, "name": name, **p})
    result = {"coastal": bool(found), "points": found, "bloom": None, "swim": None, "inland": None,
              "air_temp": air_t, "month": s.now.month}
    if found:
        main = found[-1]
        bloom = an.bloom_risk(max(p["sst3"] for p in found), wind3, cloud3)
        result["bloom"] = bloom
        result["swim"] = an.swim_advice(main["sst"], main["wave"], air_t, s.now.month, s.lat, bloom["name"])
    else:
        t7 = an.mean(s.days[d]["tmean"] for d in s.days if s.today - timedelta(days=7) <= d <= s.today)
        if t7 is not None:
            result["inland"] = {"t7": t7, "bloom": an.bloom_risk(t7, wind3, cloud3)}
    return result


def pollution(s: Snapshot) -> dict:
    if not s.air:
        raise RuntimeError("данные о загрязнении воздуха (OpenWeather) недоступны")
    comp = s.air["components"]
    aqi, main = s.aqi
    if aqi is None:
        raise RuntimeError("OpenWeather не вернул концентрации загрязнителей")
    today = s.days.get(s.today)
    stag = an.stagnation(today) if today else None
    wind = s.weather["wind"]
    return {
        "aqi": aqi_payload(aqi, main),
        "pollutants": an.pdk_table(comp),
        "sources": an.pollution_sources(comp, stagnant=bool(stag) and stag["name"] == "высокий"),
        "wind": {"speed": wind["speed"], "deg": wind.get("deg"), "dir": an.wind_direction_short(wind.get("deg")),
                 "dir_text": an.wind_direction_text(wind.get("deg"))},
        "stagnation": stag,
        "sea_wind_note": an.sea_wind_note(wind.get("deg")) if s.kaliningrad else None,
    }


def other(s: Snapshot) -> dict:
    if not s.meteo:
        raise RuntimeError("погодные ряды (Open-Meteo) недоступны")
    series = an.nesterov(s.days)
    fire = []
    for i in range(3):
        d = s.today + timedelta(days=i)
        if d in series:
            g, dry = series[d]
            fire.append({"date": d.isoformat(), "label": an.day_name(d, s.today), "g": g, "dry": dry, **an.fire_class(g)})
    pol = an.pollen_levels(s.pollen, s.now) if s.pollen else None
    dp_past = an.change(s.rows, s.now_idx, "pressure_msl", -24) if s.now_idx is not None else None
    dp_next = an.change(s.rows, s.now_idx, "pressure_msl", 24) if s.now_idx is not None else None
    today, tomorrow = s.days.get(s.today), s.days.get(s.today + timedelta(days=1))
    dt = tomorrow["tmean"] - today["tmean"] if today and tomorrow else None
    return {
        "fire": fire,
        "dry_days": series[s.today][1] if s.today in series else None,
        "pollen": {"available": pol is not None, "items": pol or [],
                   "active": [p for p in (pol or []) if p["level"] != "none"]},
        "meteo": {
            "dp_past": {"value": dp_past, **an.pressure_load(dp_past)} if dp_past is not None else None,
            "dp_next": {"value": dp_next, **an.pressure_load(dp_next)} if dp_next is not None else None,
            "dt_tomorrow": dt, "swing": dt is not None and abs(dt) >= 8,
            "feels_like": s.weather["main"]["feels_like"],
        },
    }


SECTIONS = {
    "current": current,
    "forecast": forecast,
    "trees": trees,
    "fertilizers": fertilizers,
    "water": water,
    "pollution": pollution,
    "other": other,
}


def build(section: str, city: dict, refresh: bool = False) -> dict:
    s = Snapshot(city, refresh)
    data = SECTIONS[section](s)
    return {"city": city_payload(city), "section": section, "local_time": s.local_time, "data": data}


def map_links(city: dict) -> list[dict]:
    lat, lon = city["lat"], city["lon"]
    return [
        {"title": "PM2.5 на карте (Windy)", "emoji": "🍃", "symbol": "airwave", "url": f"https://www.windy.com/?pm2p5,{lat:.3f},{lon:.3f},9"},
        {"title": "Ветер на карте (Windy)", "emoji": "💨", "symbol": "air", "url": f"https://www.windy.com/?wind,{lat:.3f},{lon:.3f},9"},
        {"title": "Погодная карта (OpenWeather)", "emoji": "🌡", "symbol": "thermostat",
         "url": f"https://openweathermap.org/weathermap?basemap=map&cities=true&layer=temperature&lat={lat:.3f}&lon={lon:.3f}&zoom=9"},
    ]


TOPICS = {
    "water": "вода и купание",
    "pollution": "загрязнение воздуха",
    "other": "пожароопасность, аллергия и самочувствие",
}


def facts(topic: str, data: dict) -> list[str]:
    out = []
    if topic == "water":
        for p in data["points"]:
            wave = f", волна {p['wave']:.1f} м" if p["wave"] is not None else ""
            out.append(f"{p['name']}: температура воды {p['sst']:.1f} °C{wave}")
        if data["bloom"]:
            out.append(f"риск цветения воды: {data['bloom']['name']} ({data['bloom']['text']})")
        if data["swim"]:
            reasons = ", ".join(data["swim"]["reasons"])
            out.append(f"купание: {data['swim']['name']}" + (f" — {reasons}" if reasons else ""))
        if data["inland"]:
            out.append(f"средняя температура воздуха за неделю {data['inland']['t7']:.0f} °C, "
                       f"риск цветения водоёмов {data['inland']['bloom']['name']}")
        out.append(f"температура воздуха {data['air_temp']:.0f} °C, месяц {data['month']}")
    elif topic == "pollution":
        out.append(f"US AQI {data['aqi']['value']}, главный загрязнитель {data['aqi']['main_name']}")
        out += [f"{p['name']} {p['value']:.1f} мкг/м³ = {p['ratio'] * 100:.0f}% ПДК" for p in data["pollutants"]]
        out += [x["text"] for x in data["sources"]] or ["концентрации на уровне фона"]
        if data["sea_wind_note"]:
            out.append(data["sea_wind_note"])
    elif topic == "other":
        if data["fire"]:
            f = data["fire"][0]
            out.append(f"пожароопасность сегодня {f['cls']} класс ({f['text']}), дней без дождя {f['dry']}")
        if data["pollen"]["available"]:
            out += [f"пыльца {p['name']}: {p['level_name']}" for p in data["pollen"]["active"]] or ["пыльцы в воздухе нет"]
        m = data["meteo"]
        if m["dp_next"]:
            out.append(f"изменение давления в ближайшие сутки {m['dp_next']['value']:+.1f} гПа ({m['dp_next']['name']})")
        if m["dt_tomorrow"] is not None:
            out.append(f"температура завтра изменится на {m['dt_tomorrow']:+.1f} °C")
    return out


_advice_cache: dict[tuple, tuple[float, str]] = {}
_advice_lock = threading.Lock()


def advice(topic: str, city: dict, refresh: bool = False) -> dict:
    key = (city["name"], topic)
    with _advice_lock:
        hit = _advice_cache.get(key)
    if hit:
        age = time.time() - hit[0]
        if age < ADVICE_TTL and (not refresh or age < ADVICE_MIN_REFRESH):
            return {"text": hit[1], "cached": True}
    data = SECTIONS[topic](Snapshot(city))
    prompt = (
        f"Ты — эколог-консультант проекта Windqualify. Город: {city['name_ru']}. Тема: {TOPICS[topic]}.\n"
        "Ниже — измеренные и рассчитанные данные, других данных у тебя нет:\n"
        + "\n".join(f"- {f}" for f in facts(topic, data)) +
        "\n\nДай 2–3 коротких практических совета жителям по этой теме, опираясь ТОЛЬКО на эти данные. "
        "Не придумывай события, происшествия, числа и источники и не утверждай ничего, чего нет в данных. "
        "Ответ на русском, обычным текстом без markdown-разметки, не более 60 слов."
    )
    answer = sources.llm(prompt)
    if not answer:
        return {"text": None, "cached": False}
    answer = re.sub(r"<think>.*?</think>", "", answer, flags=re.S)
    answer = re.sub(r"[*_#`]+", "", answer).strip()
    if len(answer) > 700:
        answer = answer[:700].rsplit(" ", 1)[0] + "…"
    with _advice_lock:
        _advice_cache[key] = (time.time(), answer)
    return {"text": answer, "cached": False}
