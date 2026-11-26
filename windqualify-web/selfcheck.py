import asyncio
import json
import sys
import time

from aiohttp.test_utils import TestClient, TestServer

from wqcore import service

import server

USAGE = """python selfcheck.py [--ai]
  --ai  проверить и советы ИИ (тратит дневной лимит OpenRouter)"""

CITIES = ["Kaliningrad,RU", "Москва", "Kazan", "Vladivostok", "Novosibirsk"]
SECTIONS = list(service.SECTIONS)
STATIC = {
    "/": "text/html",
    "/static/css/style.css": "text/css",
    "/static/js/app.js": "text/javascript",
    "/static/js/pages/home.js": "text/javascript",
    "/static/data/places.json": "application/json",
    "/static/img/logo.svg": "image/svg+xml",
    "/static/img/research-geography.png": "image/png",
}
failures: list[str] = []


def report(ok: bool, name: str, detail: str = "") -> None:
    print(f"[{'OK' if ok else 'FAIL'}]   {name}{f' — {detail}' if detail else ''}")
    if not ok:
        failures.append(f"{name}: {detail}")


def walk(value, path="data"):
    if isinstance(value, dict):
        for k, v in value.items():
            yield from walk(v, f"{path}.{k}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from walk(v, f"{path}[{i}]")
    else:
        yield path, value


async def main(with_ai: bool) -> None:
    if not with_ai:
        service.advice = lambda topic, city, refresh=False: {"text": "тестовый совет", "cached": True}
    client = TestClient(TestServer(server.create_app()))
    await client.start_server()
    try:
        for path, mime in STATIC.items():
            r = await client.get(path)
            ctype = r.headers.get("Content-Type", "")
            report(r.status == 200 and ctype.startswith(mime), f"статика {path}", f"{r.status} {ctype}")

        for city in CITIES:
            for section in SECTIONS:
                t = time.time()
                r = await client.get(f"/api/section/{section}", params={"city": city})
                body = await r.json()
                ok = r.status == 200 and body.get("section") == section and isinstance(body.get("data"), dict)
                bad = [p for p, v in walk(body.get("data", {})) if isinstance(v, float) and v != v]
                report(ok and not bad, f"{city}: {section}", f"{r.status} за {time.time() - t:.1f} с" + (f", NaN в {bad}" if bad else ""))
            r = await client.get(f"/api/section/forecast", params={"city": city, "refresh": "1"})
            report(r.status == 200, f"{city}: обновление (refresh=1)", str(r.status))
            r = await client.get("/api/links", params={"city": city})
            report(r.status == 200 and len((await r.json())["links"]) == 3, f"{city}: ссылки на карты", str(r.status))

        for topic in service.TOPICS:
            r = await client.get(f"/api/advice/{topic}", params={"city": CITIES[0]})
            body = await r.json()
            report(r.status == 200 and "text" in body, f"совет ИИ: {topic}", (body.get("text") or "нет ответа")[:80])

        r = await client.get("/api/city", params={"q": "Санкт-Петербург"})
        body = await r.json()
        report(r.status == 200 and body["city"]["name"] == "Saint Petersburg", "поиск города по-русски", body.get("city", {}).get("query", ""))
        r = await client.get("/api/city", params={"q": "Ыкщзшгнекщ"})
        report(r.status == 404, "несуществующий город → 404", str(r.status))
        r = await client.get("/api/section/forecast", params={"city": "Ыкщзшгнекщ"})
        report(r.status == 404, "раздел для несуществующего города → 404", str(r.status))
        r = await client.get("/api/section/unknown", params={"city": CITIES[0]})
        report(r.status == 404, "неизвестный раздел → 404", str(r.status))

        original = service.SECTIONS["current"]

        def broken(s):
            raise RuntimeError("401 Client Error: Unauthorized for url: https://api.openweathermap.org/x?appid=SECRET")
        service.SECTIONS["current"] = broken
        try:
            r = await client.get("/api/section/current", params={"city": CITIES[0]})
            text = json.dumps(await r.json(), ensure_ascii=False)
            report(r.status == 502 and "SECRET" not in text and "appid" not in text, "сбой источника → 502 без ключа API", text)
        finally:
            service.SECTIONS["current"] = original
    finally:
        await client.close()


if __name__ == "__main__":
    if "--help" in sys.argv:
        print(USAGE)
        sys.exit(0)
    import logging
    logging.basicConfig(level=logging.CRITICAL)
    asyncio.run(main("--ai" in sys.argv))
    print("\n" + ("ВСЁ В ПОРЯДКЕ ✅" if not failures else "ПРОБЛЕМЫ:\n" + "\n".join("• " + f for f in failures)))
    sys.exit(1 if failures else 0)
