import json
import sqlite3
import threading
from datetime import datetime, timezone

from config import DB_FILE, HISTORY_DB

_lock = threading.Lock()


def _read() -> dict:
    if not DB_FILE.exists():
        return {}
    with open(DB_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def get_user(user_id: int) -> dict | None:
    with _lock:
        return _read().get(str(user_id))


def save_user(user_id: int, city: dict) -> None:
    with _lock:
        data = _read()
        data[str(user_id)] = {"city": city["name"], **{k: city[k] for k in ("name_ru", "lat", "lon", "country", "state")}}
        DB_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)


def user_city(record: dict) -> dict | None:
    if not record or "lat" not in record:
        return None
    return {"name": record["city"], "name_ru": record["name_ru"], "lat": record["lat"], "lon": record["lon"],
            "country": record.get("country", ""), "state": record.get("state", "")}


def known_cities() -> list[dict]:
    with _lock:
        data = _read()
    cities = {}
    for record in data.values():
        city = user_city(record)
        if city:
            cities[(round(city["lat"], 2), round(city["lon"], 2))] = city
    return list(cities.values())


def users_count() -> int:
    with _lock:
        return len(_read())


_COLUMNS = ["ts", "city", "lat", "lon", "temp", "humidity", "pressure", "wind_speed", "wind_deg", "visibility",
            "clouds", "aqi", "pm2_5", "pm10", "no2", "o3", "so2", "co", "nh3"]


def _connect() -> sqlite3.Connection:
    con = sqlite3.connect(HISTORY_DB)
    con.execute(f"""CREATE TABLE IF NOT EXISTS measurements (
        {", ".join(c + (" TEXT" if c in ("ts", "city") else " REAL") for c in _COLUMNS)})""")
    return con


def log_measurement(city: dict, weather: dict, air: dict, aqi: int | None) -> None:
    c = air.get("components", {})
    row = {
        "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "city": city["name"], "lat": city["lat"], "lon": city["lon"],
        "temp": weather["main"]["temp"], "humidity": weather["main"]["humidity"],
        "pressure": weather["main"]["pressure"], "wind_speed": weather["wind"]["speed"],
        "wind_deg": weather["wind"].get("deg"), "visibility": weather.get("visibility"),
        "clouds": weather.get("clouds", {}).get("all"), "aqi": aqi,
        **{k: c.get(k) for k in ("pm2_5", "pm10", "no2", "o3", "so2", "co", "nh3")},
    }
    with _lock, _connect() as con:
        con.execute(f"INSERT INTO measurements ({', '.join(_COLUMNS)}) VALUES ({', '.join('?' * len(_COLUMNS))})",
                    [row[k] for k in _COLUMNS])
    con.close()


def history_stats() -> tuple[int, str | None, int]:
    with _lock:
        con = _connect()
        try:
            n, last, cities = con.execute("SELECT COUNT(*), MAX(ts), COUNT(DISTINCT city) FROM measurements").fetchone()
        finally:
            con.close()
    return n, last, cities
