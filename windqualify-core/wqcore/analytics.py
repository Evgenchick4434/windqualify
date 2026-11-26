import math
from datetime import date, datetime, timedelta, timezone

EMOJI = {"good": "🟢", "warning": "🟡", "serious": "🟠", "critical": "🔴", "none": "⚪"}

_AQI_TABLE = {
    "pm2_5": [(0.0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
              (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)],
    "pm10": [(0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150),
             (255, 354, 151, 200), (355, 424, 201, 300), (425, 604, 301, 500)],
    "o3": [(0, 54, 0, 50), (55, 70, 51, 100), (71, 85, 101, 150), (86, 105, 151, 200), (106, 200, 201, 300)],
    "no2": [(0, 53, 0, 50), (54, 100, 51, 100), (101, 360, 101, 150),
            (361, 649, 151, 200), (650, 1249, 201, 300), (1250, 2049, 301, 500)],
    "so2": [(0, 35, 0, 50), (36, 75, 51, 100), (76, 185, 101, 150),
            (186, 304, 151, 200), (305, 604, 201, 300), (605, 1004, 301, 500)],
    "co": [(0.0, 4.4, 0, 50), (4.5, 9.4, 51, 100), (9.5, 12.4, 101, 150),
           (12.5, 15.4, 151, 200), (15.5, 30.4, 201, 300), (30.5, 50.4, 301, 500)],
}
_MOLAR_MASS = {"o3": 48.00, "no2": 46.01, "so2": 64.07, "co": 28.01}

POLLUTANT_NAMES = {"pm2_5": "PM2.5", "pm10": "PM10", "o3": "O₃", "no2": "NO₂",
                   "so2": "SO₂", "co": "CO", "nh3": "NH₃"}


def _floor(x: float, digits: int) -> float:
    k = 10 ** digits
    return math.floor(x * k + 1e-9) / k


def _sub_index(c: float, bands: list) -> int:
    for c_lo, c_hi, i_lo, i_hi in bands:
        if c <= c_hi:
            c = max(c, c_lo)
            return round((i_hi - i_lo) / (c_hi - c_lo) * (c - c_lo) + i_lo)
    return 500


def us_aqi(components: dict) -> tuple[int | None, str | None]:
    sub = {}
    for key in _AQI_TABLE:
        value = components.get(key)
        if value is None:
            continue
        if key == "pm2_5":
            c = _floor(value, 1)
        elif key == "pm10":
            c = _floor(value, 0)
        elif key == "co":
            c = _floor(value * 24.45 / _MOLAR_MASS["co"] / 1000, 1)
        else:
            c = _floor(value * 24.45 / _MOLAR_MASS[key], 0)
        sub[key] = _sub_index(c, _AQI_TABLE[key])
    if not sub:
        return None, None
    main = max(sub, key=sub.get)
    return sub[main], main


def aqi_status(aqi: int | None) -> dict:
    if aqi is None:
        return {"value": None, "level": "none", "text": "нет данных", "emoji": ""}
    for limit, level, text, emoji in [
        (50, "good", "хорошее", "🟢"),
        (100, "warning", "приемлемое", "🟡"),
        (150, "serious", "неприемлемо для чувствительных", "🟠"),
        (200, "critical", "нездоровое", "🔴"),
        (300, "critical", "очень нездоровое", "🟣"),
    ]:
        if aqi <= limit:
            return {"value": aqi, "level": level, "text": text, "emoji": emoji}
    return {"value": aqi, "level": "critical", "text": "опасное для жизни", "emoji": "🟤⚠"}


PDK_MR = {"pm2_5": 160, "pm10": 300, "no2": 200, "so2": 500, "co": 5000, "o3": 160, "nh3": 200}


def ratio_level(ratio: float) -> str:
    return "good" if ratio < 0.5 else "warning" if ratio < 1 else "critical"


def pdk_table(components: dict) -> list[dict]:
    rows = []
    for key, pdk in PDK_MR.items():
        value = components.get(key)
        if value is not None:
            level = ratio_level(value / pdk)
            rows.append({"key": key, "name": POLLUTANT_NAMES[key], "value": value, "ratio": value / pdk,
                         "level": level, "emoji": EMOJI[level]})
    return rows


def pollution_sources(c: dict, stagnant: bool = False) -> list[dict]:
    out = []
    pm25, pm10 = c.get("pm2_5", 0), c.get("pm10", 0)
    if c.get("no2", 0) > 40 or c.get("co", 0) > 1000:
        out.append(("🚗", "directions_car", "автотранспорт и котельные (повышены NO₂/CO)"))
    if c.get("so2", 0) > 20:
        out.append(("🏭", "factory", "сжигание угля или мазута: ТЭЦ, котельные, суда (повышен SO₂)"))
    if pm25 > 25 and pm10 > 0 and pm25 / pm10 >= 0.6:
        out.append(("🔥", "local_fire_department", "горение: печное отопление, пожары, выхлоп (мелкие частицы PM2.5)"))
    if pm10 > 50 and pm25 / pm10 < 0.5:
        out.append(("🚧", "construction", "пыль: дороги, стройки, сухая почва (крупные частицы PM10)"))
    if c.get("nh3", 0) > 20:
        out.append(("🐄", "agriculture", "сельское хозяйство: удобрения, животноводство (повышен NH₃)"))
    if c.get("o3", 0) > 100:
        out.append(("☀️", "sunny", "фотохимический смог: солнце + выхлопные газы (повышен O₃)"))
    if out and stagnant:
        out.append(("🌫", "foggy", "слабый ветер не рассеивает выбросы — они накапливаются"))
    return [{"emoji": e, "symbol": s, "text": t} for e, s, t in out]


def wind_direction_text(deg: float | None) -> str:
    if deg is None:
        return ""
    directions = ["С ⬆️", "СВ ↗️", "В ➡️", "ЮВ ↘️", "Ю ⬇️", "ЮЗ ↙️", "З ⬅️", "СЗ ↖️"]
    return directions[int(((deg % 360) + 22.5) // 45) % 8]


def wind_direction_short(deg: float | None) -> str:
    return wind_direction_text(deg).split(" ")[0]


def mean_wind_direction(speeds: list[float], dirs: list[float]) -> float | None:
    u = sum(s * math.sin(math.radians(d)) for s, d in zip(speeds, dirs))
    v = sum(s * math.cos(math.radians(d)) for s, d in zip(speeds, dirs))
    if abs(u) < 1e-9 and abs(v) < 1e-9:
        return None
    return round(math.degrees(math.atan2(u, v)), 6) % 360


def dew_point(t: float, rh: float) -> float | None:
    if rh is None or rh <= 0:
        return None
    a, b = 17.62, 243.12
    g = math.log(rh / 100) + a * t / (b + t)
    return b * g / (a - g)


KALININGRAD_REGION = (54.3, 55.35, 19.6, 22.95)


def in_kaliningrad_region(lat: float, lon: float) -> bool:
    la1, la2, lo1, lo2 = KALININGRAD_REGION
    return la1 <= lat <= la2 and lo1 <= lon <= lo2


def sea_wind_note(deg: float | None) -> str | None:
    if deg is None:
        return None
    deg %= 360
    if deg >= 225 or deg < 22.5:
        return "ветер с Балтики — приносит чистый морской воздух"
    if 45 <= deg <= 180:
        return "ветер с материка — может приносить загрязнения"
    return "ветер вдоль побережья — влияние моря слабое"


WMO_TEXT = {
    0: "ясно", 1: "преимущественно ясно", 2: "переменная облачность", 3: "пасмурно",
    45: "туман", 48: "туман с изморозью",
    51: "слабая морось", 53: "морось", 55: "сильная морось", 56: "ледяная морось", 57: "сильная ледяная морось",
    61: "небольшой дождь", 63: "дождь", 65: "сильный дождь", 66: "ледяной дождь", 67: "сильный ледяной дождь",
    71: "небольшой снег", 73: "снег", 75: "сильный снег", 77: "снежная крупа",
    80: "небольшой ливень", 81: "ливень", 82: "сильный ливень", 85: "снегопад", 86: "сильный снегопад",
    95: "гроза", 96: "гроза с градом", 99: "сильная гроза с градом",
}


def weather_text(code: int | None) -> str:
    return WMO_TEXT.get(code, "") if code is not None else ""


def hourly_rows(meteo: dict) -> list[dict]:
    h = meteo["hourly"]
    keys = [k for k in h if k != "time"]
    return [{"time": datetime.fromisoformat(t), **{k: h[k][i] for k in keys}} for i, t in enumerate(h["time"])]


def daily_rows(meteo: dict) -> dict[date, dict]:
    d = meteo.get("daily")
    if not d:
        return {}
    keys = [k for k in d if k != "time"]
    return {date.fromisoformat(t): {k: d[k][i] for k in keys} for i, t in enumerate(d["time"])}


def local_now(utc_offset_seconds: int, now_utc: datetime | None = None) -> datetime:
    now_utc = now_utc or datetime.now(timezone.utc)
    local = now_utc.replace(tzinfo=None) + timedelta(seconds=utc_offset_seconds)
    return local.replace(minute=0, second=0, microsecond=0)


def index_at(rows: list[dict], moment: datetime) -> int | None:
    for i, r in enumerate(rows):
        if r["time"] >= moment:
            return i
    return None


def numbers(values) -> list[float]:
    return [v for v in values if v is not None]


def mean(values) -> float | None:
    values = numbers(values)
    return sum(values) / len(values) if values else None


def daily_summary(rows: list[dict]) -> dict[date, dict]:
    groups: dict[date, list[dict]] = {}
    for r in rows:
        groups.setdefault(r["time"].date(), []).append(r)
    out = {}
    for d, rs in groups.items():
        temps = numbers(r.get("temperature_2m") for r in rs)
        winds = [(r.get("wind_speed_10m"), r.get("wind_direction_10m")) for r in rs
                 if r.get("wind_speed_10m") is not None and r.get("wind_direction_10m") is not None]
        at13 = next((r for r in rs if r["time"].hour == 13), None)
        out[d] = {
            "tmin": min(temps) if temps else None,
            "tmax": max(temps) if temps else None,
            "tmean": sum(temps) / len(temps) if temps else None,
            "precip": sum(numbers(r.get("precipitation") for r in rs)),
            "wind_mean": mean(w for w, _ in winds),
            "wind_dir": mean_wind_direction([w for w, _ in winds], [d_ for _, d_ in winds]) if winds else None,
            "pressure_mean": mean(r.get("pressure_msl") for r in rs),
            "cloud_mean": mean(r.get("cloud_cover") for r in rs),
            "t13": at13.get("temperature_2m") if at13 else None,
            "td13": at13.get("dew_point_2m") if at13 else None,
            "snow13": at13.get("snow_depth") if at13 else None,
        }
    for d in out:
        start = datetime.combine(d, datetime.min.time()) + timedelta(hours=18)
        night = numbers(r.get("temperature_2m") for r in rows if start <= r["time"] < start + timedelta(hours=15))
        out[d]["night_min"] = min(night) if night else None
    return out


FIRE_CLASSES = [
    (300, "I", "отсутствует", "good", "🟢"),
    (1000, "II", "малая", "warning", "🟡"),
    (4000, "III", "средняя", "serious", "🟠"),
    (10000, "IV", "высокая", "critical", "🔴"),
    (math.inf, "V", "чрезвычайная", "critical", "🔴🔥"),
]


def nesterov(days: dict[date, dict]) -> dict[date, tuple[float, int]]:
    out = {}
    g, dry = 0.0, 0
    for d in sorted(days):
        x = days[d]
        if x["precip"] >= 3.0 or (x.get("snow13") or 0) > 0:
            g, dry = 0.0, 0
        else:
            dry += 1
            t, td = x.get("t13"), x.get("td13")
            if t is not None and td is not None and t > 0:
                g += t * max(t - td, 0)
        out[d] = (g, dry)
    return out


def fire_class(g: float) -> dict:
    for limit, cls, text, level, emoji in FIRE_CLASSES:
        if g <= limit:
            return {"cls": cls, "text": text, "level": level, "emoji": emoji}
    return {}


def stagnation(day: dict) -> dict:
    w, p = day.get("wind_mean"), day.get("pressure_mean")
    if w is None:
        return {"name": "нет данных", "level": "none", "text": ""}
    if w <= 2.0 and p is not None and p >= 1018:
        return {"name": "высокий", "level": "serious", "text": "штиль и антициклон — загрязнения будут накапливаться"}
    if w <= 2.5:
        return {"name": "умеренный", "level": "warning", "text": "слабый ветер — рассеивание затруднено"}
    return {"name": "низкий", "level": "good", "text": "ветер рассеивает загрязнения"}


def aqi_by_day(air_fc: list[dict], tz_offset: int, from_local: datetime, days: int = 3) -> list[tuple[date, int, str]]:
    best: dict[date, tuple[int, str]] = {}
    last_day = from_local.date() + timedelta(days=days - 1)
    for item in air_fc:
        t = datetime.fromtimestamp(item["dt"], timezone.utc).replace(tzinfo=None) + timedelta(seconds=tz_offset)
        if t < from_local or t.date() > last_day:
            continue
        aqi, main = us_aqi(item["components"])
        if aqi is not None and (t.date() not in best or aqi > best[t.date()][0]):
            best[t.date()] = (aqi, main)
    return [(d, *best[d]) for d in sorted(best)]


def fog_now(t: float, rh: float, wind: float, visibility: float | None) -> bool:
    td = dew_point(t, rh)
    if visibility is not None and visibility < 1000:
        return True
    return td is not None and t - td <= 1.5 and wind <= 3


def fog_hours(rows: list[dict]) -> list[dict]:
    out = []
    for r in rows:
        t, td, w, vis = r.get("temperature_2m"), r.get("dew_point_2m"), r.get("wind_speed_10m"), r.get("visibility")
        if vis is not None and vis < 1000:
            out.append(r)
        elif None not in (t, td, w) and t - td <= 1.0 and w <= 3:
            out.append(r)
    return out


def frost_risk(rows: list[dict]) -> dict | None:
    temps = [r for r in rows if r.get("temperature_2m") is not None]
    if not temps:
        return None
    t_min = min(r["temperature_2m"] for r in temps)
    if max(r["temperature_2m"] for r in temps) <= 0:
        return {"kind": "мороз весь период", "what": "воздух", "t": t_min, "time": temps[0]["time"]}
    if t_min <= 0:
        first = next(r for r in temps if r["temperature_2m"] <= 0)
        return {"kind": "заморозок в воздухе", "what": "воздух", "t": t_min, "time": first["time"]}
    soil = [r for r in rows if r.get("soil_temperature_0cm") is not None]
    if soil:
        soil_min = min(r["soil_temperature_0cm"] for r in soil)
        if soil_min <= 0:
            first = next(r for r in soil if r["soil_temperature_0cm"] <= 0)
            return {"kind": "заморозок на почве", "what": "почва", "t": soil_min, "time": first["time"]}
    for r in temps:
        cloud, wind = r.get("cloud_cover"), r.get("wind_speed_10m")
        if (r["temperature_2m"] <= 3 and cloud is not None and cloud <= 30
                and wind is not None and wind <= 2 and r.get("is_day") == 0):
            return {"kind": "возможен заморозок на почве (ясная тихая ночь)", "what": "воздух",
                    "t": r["temperature_2m"], "time": r["time"]}
    return None


FREEZING_CODES = {56, 57, 66, 67}


def ice_risk(rows: list[dict], start: int, hours: int = 48) -> tuple[str, datetime] | None:
    for i in range(start, min(start + hours, len(rows))):
        r = rows[i]
        t, p = r.get("temperature_2m"), r.get("precipitation") or 0
        if t is None:
            continue
        if r.get("weather_code") in FREEZING_CODES:
            return "гололёд — ледяной дождь или морось", r["time"]
        if p >= 0.1 and -1 <= t <= 1:
            return "гололедица — осадки при температуре около 0 °C", r["time"]
        if t < 0:
            wet = any((rows[j].get("precipitation") or 0) >= 0.1 and (rows[j].get("temperature_2m") or 0) > 0
                      for j in range(max(0, i - 12), i))
            if wet:
                return "гололедица — мокрые дороги подмерзают", r["time"]
    return None


def work_windows(rows: list[dict], start: int, hours: int = 72, rain_free_after: int = 6) -> list[tuple[datetime, datetime]]:
    def ok(i: int) -> bool:
        if i + rain_free_after >= len(rows):
            return False
        r = rows[i]
        t, w, g = r.get("temperature_2m"), r.get("wind_speed_10m"), r.get("wind_gusts_10m")
        if r.get("is_day") != 1 or t is None or w is None or not (5 <= t <= 25) or w > 4 or (g is not None and g > 8):
            return False
        return sum((rows[j].get("precipitation") or 0) for j in range(i, i + rain_free_after + 1)) < 0.1

    windows, begin = [], None
    end = min(start + hours, len(rows))
    for i in range(start, end + 1):
        good = i < end and ok(i)
        if good and begin is None:
            begin = i
        elif not good and begin is not None:
            if i - begin >= 2:
                windows.append((rows[begin]["time"], rows[i - 1]["time"] + timedelta(hours=1)))
            begin = None
    return windows


def planting_days(days: dict[date, dict], dates: list[date]) -> list[tuple[date, bool, list[str]]]:
    out = []
    for d in dates:
        x = days.get(d)
        if not x or x["tmin"] is None:
            continue
        reasons = []
        night = x.get("night_min")
        if night is not None and night < 0:
            reasons.append("заморозок ночью")
        if x["tmax"] < 5:
            reasons.append("холодно")
        if x["tmax"] > 25:
            reasons.append("жара")
        if x["precip"] >= 10:
            reasons.append("сильный дождь")
        if (x["wind_mean"] or 0) >= 8:
            reasons.append("сильный ветер")
        out.append((d, not reasons, reasons))
    return out


def northern_month(month: int, lat: float) -> int:
    return month if lat >= 0 else (month + 5) % 12 + 1


def planting_season(month: int, lat: float) -> dict:
    month = northern_month(month, lat)
    if month in (4, 5):
        return {"emoji": "🌱", "level": "good", "text": "весна — лучшее время для посадки деревьев"}
    if month in (9, 10):
        return {"emoji": "🍂", "level": "good",
                "text": "осень — хорошее время для посадки (успейте за 3–4 недели до устойчивых морозов)"}
    if month in (6, 7, 8):
        return {"emoji": "☀️", "level": "warning", "text": "лето — сажайте только саженцы с закрытыми корнями и поливайте"}
    return {"emoji": "❄️", "level": "critical",
            "text": "сезон посадки закончен — почва промерзает, планируйте посадку на весну"}


def change(rows: list[dict], idx: int, key: str, hours: int) -> float | None:
    j = idx + hours
    if not (0 <= j < len(rows)):
        return None
    a, b = rows[idx].get(key), rows[j].get(key)
    if a is None or b is None:
        return None
    return b - a if hours > 0 else a - b


def pressure_load(delta: float | None) -> dict:
    if delta is None:
        return {"name": "нет данных", "level": "none", "emoji": ""}
    d = abs(delta)
    if d < 5:
        return {"name": "спокойно", "level": "good", "emoji": "🟢"}
    if d <= 8:
        return {"name": "умеренная нагрузка", "level": "warning", "emoji": "🟡"}
    return {"name": "сильная нагрузка", "level": "critical", "emoji": "🔴"}


def bloom_risk(water_t: float | None, wind_mean: float | None, cloud_mean: float | None) -> dict | None:
    if water_t is None:
        return None
    calm = wind_mean is not None and wind_mean <= 4
    sunny = cloud_mean is not None and cloud_mean <= 50
    if water_t < 16:
        name, text = "низкий", "вода холоднее 16 °C — водоросли не развиваются"
    elif water_t >= 20 and calm and sunny:
        name, text = "высокий", "тёплая вода, штиль и солнце"
    elif water_t >= 18:
        name, text = ("высокий", "вода прогрелась, штиль и солнце") if calm and sunny else ("умеренный", "вода прогрелась выше 18 °C")
    elif calm and sunny:
        name, text = "умеренный", "вода 16–18 °C при штиле и солнце"
    else:
        name, text = "низкий", "вода 16–18 °C, ветер и облачность сдерживают цветение"
    level = {"низкий": "good", "умеренный": "serious", "высокий": "critical"}[name]
    return {"name": name, "level": level, "emoji": EMOJI[level], "text": text}


def swim_advice(water_t: float | None, wave: float | None, air_t: float | None,
                month: int, lat: float, bloom_name: str | None) -> dict | None:
    if water_t is None:
        return None
    summer = (6, 7, 8) if lat >= 0 else (12, 1, 2)
    problems = []
    if month not in summer:
        problems.append("вне купального сезона (июнь–август)")
    if water_t < 17:
        problems.append(f"холодная вода ({water_t:.0f} °C)")
    if wave is not None and wave >= 1.5:
        problems.append(f"сильное волнение ({wave:.1f} м) — опасно")
    if bloom_name == "высокий":
        problems.append("цветение воды")
    if problems:
        return {"ok": False, "name": "не рекомендуется", "level": "critical", "emoji": "🔴", "reasons": problems}
    notes = []
    if water_t < 20:
        notes.append("прохладно, для закалённых")
    if wave is not None and wave >= 0.8:
        notes.append(f"волна {wave:.1f} м — будьте осторожны")
    if air_t is not None and air_t < 18:
        notes.append("прохладный воздух")
    return {"ok": True, "name": "можно", "level": "warning" if notes else "good", "emoji": "🟢", "reasons": notes}


POLLEN_TYPES = {
    "alder_pollen": ("ольха", 10, 50),
    "birch_pollen": ("берёза", 10, 100),
    "grass_pollen": ("злаки", 5, 30),
    "mugwort_pollen": ("полынь", 5, 30),
    "ragweed_pollen": ("амброзия", 5, 20),
}


def pollen_levels(pollen: dict, from_local: datetime, hours: int = 24) -> list[dict] | None:
    h = pollen.get("hourly", {})
    times = [datetime.fromisoformat(t) for t in h.get("time", [])]
    idx = [i for i, t in enumerate(times) if from_local <= t < from_local + timedelta(hours=hours)]
    out = []
    for key, (name, low, mid) in POLLEN_TYPES.items():
        values = numbers(h.get(key, [None] * len(times))[i] for i in idx)
        if not values:
            continue
        m = max(values)
        if m < 1:
            level_name, level = "нет", "none"
        elif m <= low:
            level_name, level = "низкий", "good"
        elif m <= mid:
            level_name, level = "средний", "warning"
        else:
            level_name, level = "высокий", "critical"
        out.append({"key": key, "name": name, "value": m, "level_name": level_name, "level": level,
                    "emoji": EMOJI[level] if level != "none" else ""})
    return out or None


WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]
WEEKDAYS_FULL = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]


def signed(x: float) -> str:
    r = round(x)
    return "0" if r == 0 else f"{r:+d}"


def day_name(d: date, today: date) -> str:
    if d == today:
        return "Сегодня"
    if d == today + timedelta(days=1):
        return "Завтра"
    return f"{WEEKDAYS[d.weekday()]} {d:%d.%m}"


def when(t: datetime, now: datetime) -> str:
    if t.date() == now.date():
        return f"сегодня в {t:%H:%M}"
    if t.date() == now.date() + timedelta(days=1):
        return f"завтра в {t:%H:%M}"
    return f"{t:%d.%m} в {t:%H:%M}"
