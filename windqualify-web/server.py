import asyncio
import json
import logging
import mimetypes
import os
import re
from pathlib import Path

from aiohttp import web

from wqcore import service
from wqcore.settings import OPENWEATHER_API_KEY, load_env

BASE_DIR = Path(__file__).resolve().parent
load_env(BASE_DIR / ".env")

STATIC_DIR = BASE_DIR / "static"
HOST = os.environ.get("WQ_WEB_HOST", "127.0.0.1")
PORT = int(os.environ.get("WQ_WEB_PORT", "8080"))

for ext, mime in {".js": "text/javascript", ".css": "text/css", ".json": "application/json",
                  ".svg": "image/svg+xml", ".png": "image/png"}.items():
    mimetypes.add_type(mime, ext)

log = logging.getLogger("windqualify.web")


def error_text(e: Exception) -> str:
    return re.sub(r"(\s*for url:)?\s*https?://\S+", "", str(e)).strip()[:300] or type(e).__name__


def reply(payload: dict, status: int = 200) -> web.Response:
    return web.json_response(payload, status=status, dumps=lambda x: json.dumps(x, ensure_ascii=False),
                             headers={"Cache-Control": "no-store"})


def wants_refresh(request: web.Request) -> bool:
    return request.query.get("refresh") in ("1", "true")


async def resolve(request: web.Request) -> dict:
    query = request.query.get("city", "")[:80]
    city = await asyncio.to_thread(service.resolve_city, query)
    if city is None:
        raise web.HTTPNotFound(text=json.dumps({"error": "Город не найден"}, ensure_ascii=False),
                               content_type="application/json")
    return city


@web.middleware
async def errors(request: web.Request, handler):
    try:
        return await handler(request)
    except web.HTTPException:
        raise
    except Exception as e:
        log.exception("Ошибка %s", request.path)
        return reply({"error": f"Не удалось получить данные: {error_text(e)}"}, 502)


async def api_city(request: web.Request) -> web.Response:
    q = request.query.get("q", "").strip()[:80]
    if not q:
        return reply({"error": "Введите название города"}, 400)
    city = await asyncio.to_thread(service.resolve_city, q)
    if city is None:
        return reply({"error": "Город не найден"}, 404)
    return reply({"city": service.city_payload(city)})


async def api_section(request: web.Request) -> web.Response:
    name = request.match_info["name"]
    if name not in service.SECTIONS:
        return reply({"error": "Неизвестный раздел"}, 404)
    city = await resolve(request)
    return reply(await asyncio.to_thread(service.build, name, city, wants_refresh(request)))


async def api_advice(request: web.Request) -> web.Response:
    topic = request.match_info["topic"]
    if topic not in service.TOPICS:
        return reply({"error": "Неизвестная тема"}, 404)
    city = await resolve(request)
    return reply(await asyncio.to_thread(service.advice, topic, city, wants_refresh(request)))


async def api_links(request: web.Request) -> web.Response:
    city = await resolve(request)
    return reply({"city": service.city_payload(city), "links": service.map_links(city)})


async def index(request: web.Request) -> web.FileResponse:
    return web.FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


async def no_stale_static(request: web.Request, response: web.StreamResponse) -> None:
    if request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-cache"


def create_app() -> web.Application:
    app = web.Application(middlewares=[errors])
    app.on_response_prepare.append(no_stale_static)
    app.router.add_get("/", index)
    app.router.add_get("/api/city", api_city)
    app.router.add_get("/api/section/{name}", api_section)
    app.router.add_get("/api/advice/{topic}", api_advice)
    app.router.add_get("/api/links", api_links)
    app.router.add_static("/static", STATIC_DIR)
    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if not OPENWEATHER_API_KEY:
        raise SystemExit("Заполните OPENWEATHER_API_KEY в windqualify-core/.env")
    print(f"windqualify: сайт работает на http://{HOST}:{PORT}")
    web.run_app(create_app(), host=HOST, port=PORT, print=None)
