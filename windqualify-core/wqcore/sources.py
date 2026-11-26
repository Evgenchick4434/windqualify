import logging
import threading
import time

import requests

from .settings import LLM_MODELS, MIN_REFRESH_SECONDS, OPENROUTER_API_KEY, OPENWEATHER_API_KEY

log = logging.getLogger("wqcore.sources")

HTTP_TIMEOUT = 15
OWM = "https://api.openweathermap.org"

_cache: dict = {}
_cache_lock = threading.Lock()


def _cached(key: tuple, ttl: int, fetch, refresh: bool = False):
    now = time.time()
    with _cache_lock:
        hit = _cache.get(key)
    if hit:
        age = now - hit[0]
        if age < ttl and (not refresh or age < MIN_REFRESH_SECONDS):
            return hit[1]
    value = fetch()
    with _cache_lock:
        _cache[key] = (now, value)
    return value


def fetched_at(key: tuple) -> float | None:
    with _cache_lock:
        hit = _cache.get(key)
    return hit[0] if hit else None


def _get(url: str, params: dict) -> dict | list:
    r = requests.get(url, params=params, timeout=HTTP_TIMEOUT)
    r.raise_for_status()
    return r.json()


def _ll(lat: float, lon: float) -> tuple:
    return round(lat, 3), round(lon, 3)


def geocode(query: str) -> dict | None:
    def fetch():
        data = _get(f"{OWM}/geo/1.0/direct", {"q": query, "limit": 1, "appid": OPENWEATHER_API_KEY})
        if not data:
            return None
        x = data[0]
        return {
            "name": x["name"],
            "name_ru": x.get("local_names", {}).get("ru") or x["name"],
            "lat": x["lat"],
            "lon": x["lon"],
            "country": x.get("country", ""),
            "state": x.get("state", ""),
        }
    return _cached(("geo", query.strip().lower()), 86400, fetch)


def current_weather(lat: float, lon: float, refresh: bool = False) -> dict:
    return _cached(("weather", *_ll(lat, lon)), 600, lambda: _get(
        f"{OWM}/data/2.5/weather",
        {"lat": lat, "lon": lon, "appid": OPENWEATHER_API_KEY, "units": "metric", "lang": "ru"},
    ), refresh)


def air_now(lat: float, lon: float, refresh: bool = False) -> dict:
    return _cached(("air", *_ll(lat, lon)), 600, lambda: _get(
        f"{OWM}/data/2.5/air_pollution", {"lat": lat, "lon": lon, "appid": OPENWEATHER_API_KEY},
    )["list"][0], refresh)


def air_forecast(lat: float, lon: float, refresh: bool = False) -> list[dict]:
    return _cached(("air_fc", *_ll(lat, lon)), 1800, lambda: _get(
        f"{OWM}/data/2.5/air_pollution/forecast", {"lat": lat, "lon": lon, "appid": OPENWEATHER_API_KEY},
    )["list"], refresh)


METEO_HOURLY = ",".join([
    "temperature_2m", "apparent_temperature", "dew_point_2m", "relative_humidity_2m", "precipitation",
    "precipitation_probability", "pressure_msl", "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m",
    "cloud_cover", "visibility", "weather_code", "is_day", "snow_depth", "soil_temperature_0cm",
])
METEO_DAILY = ",".join([
    "weather_code", "sunrise", "sunset", "uv_index_max", "precipitation_probability_max",
])


def meteo(lat: float, lon: float, refresh: bool = False) -> dict:
    return _cached(("meteo", *_ll(lat, lon)), 1800, lambda: _get(
        "https://api.open-meteo.com/v1/forecast",
        {"latitude": lat, "longitude": lon, "hourly": METEO_HOURLY, "daily": METEO_DAILY,
         "past_days": 30, "forecast_days": 7, "timezone": "auto", "wind_speed_unit": "ms"},
    ), refresh)


def marine(lat: float, lon: float, refresh: bool = False) -> dict:
    return _cached(("marine", *_ll(lat, lon)), 3600, lambda: _get(
        "https://marine-api.open-meteo.com/v1/marine",
        {"latitude": lat, "longitude": lon, "hourly": "sea_surface_temperature,wave_height",
         "past_days": 7, "forecast_days": 2, "timezone": "auto"},
    ), refresh)


POLLEN_VARS = "alder_pollen,birch_pollen,grass_pollen,mugwort_pollen,ragweed_pollen"


def pollen(lat: float, lon: float, refresh: bool = False) -> dict:
    return _cached(("pollen", *_ll(lat, lon)), 3600, lambda: _get(
        "https://air-quality-api.open-meteo.com/v1/air-quality",
        {"latitude": lat, "longitude": lon, "hourly": POLLEN_VARS, "forecast_days": 2, "timezone": "auto"},
    ), refresh)


def llm(prompt: str, deadline: float = 45.0) -> str | None:
    if not OPENROUTER_API_KEY:
        return None
    start = time.time()
    for model in LLM_MODELS:
        left = deadline - (time.time() - start)
        if left < 5:
            break
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}"},
                json={"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": 2000,
                      "reasoning": {"effort": "low", "exclude": True}},
                timeout=min(30, left),
            )
            if r.status_code != 200:
                log.warning("LLM %s: HTTP %s", model, r.status_code)
                continue
            content = (r.json()["choices"][0]["message"].get("content") or "").strip()
            if content:
                return content
        except Exception as e:
            log.warning("LLM %s: %s", model, e)
    return None
