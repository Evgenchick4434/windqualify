import * as api from "../api.js";
import { aqiBadge, esc, icon, mountPage, num, pageHead, signed } from "../ui.js";

let leaflet;
let mapInstance;

function loadLeaflet() {
  leaflet ??= new Promise((resolve, reject) => {
    if (!document.getElementById("leaflet-css")) {
      const css = document.createElement("link");
      css.id = "leaflet-css";
      css.rel = "stylesheet";
      css.href = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.css";
      document.head.append(css);
    }
    const script = document.createElement("script");
    script.src = "https://unpkg.com/leaflet@1.9.4/dist/leaflet.js";
    script.onload = () => resolve(window.L);
    script.onerror = () => {
      leaflet = null;
      script.remove();
      reject(new Error("Не удалось загрузить картографическую библиотеку"));
    };
    document.head.append(script);
  });
  return leaflet;
}

async function drawMap(root, city, current) {
  const box = root.querySelector("#map-box");
  try {
    const L = await loadLeaflet();
    if (!box || !box.isConnected) return;
    mapInstance?.remove();
    box.classList.remove("map-loading");
    box.textContent = "";
    mapInstance = L.map(box, { scrollWheelZoom: false }).setView([city.lat, city.lon], 10);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 18,
      attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
    }).addTo(mapInstance);
    L.circleMarker([city.lat, city.lon], { radius: 6, color: "#f8f9f6", weight: 2, fillColor: "#252b30", fillOpacity: 1 })
      .addTo(mapInstance)
      .bindPopup(`<div class="map-popup"><b>${esc(city.name_ru)}</b><br>${signed(current.weather.temp)} °C, ${esc(current.weather.description)}<br>
        US AQI: <b>${current.aqi.value ?? "—"}</b> — ${esc(current.aqi.text)}<br>Расчётная сводка для города</div>`)
      .openPopup();
  } catch (e) {
    mapInstance?.remove();
    mapInstance = null;
    if (box && box.isConnected) {
      box.classList.remove("map-loading");
      box.innerHTML = `<div class="error-box map-error" role="alert">${icon("cloud_off")}<div><b>Карта недоступна</b><p>${esc(e.message)}</p><button class="btn btn-light" type="button" data-retry>Повторить загрузку</button></div></div>`;
    }
  }
}

export default {
  title: "Карта",
  async render(ctx) {
    await mountPage(ctx, {
      head: pageHead("Карта", `${esc(ctx.cityName)}: положение города и карты внешних источников`),
      skeletonHeights: [560],
      load: async (force) => {
        const [c, l] = await Promise.all([api.section("current", ctx.city, force), api.links(ctx.city)]);
        const city = c.city;
        const html = `<div class="grid map-layout">
            <section class="card map-card reveal"><div id="map-box" class="map-loading" role="status">Загружаем карту…</div><p class="map-caption">Отметка задаёт координаты запроса. Наземная станция здесь не показана.</p></section>
            <aside class="stack">
              <section class="card reveal"><h3>${esc(city.name_ru)}</h3>
                <p class="card-sub">${esc([city.state, city.country].filter(Boolean).join(", "))}. Координаты ${num(city.lat, 3)}, ${num(city.lon, 3)}</p>
                <div class="mt">${aqiBadge(c.data.aqi)}</div>
                <p class="muted small mt">Координаты получены геокодированием города. Значения относятся к модели для этой области.</p></section>
              <section class="card reveal"><h3>Интерактивные карты</h3><div class="stack mt">
                ${l.links.map((x) => `<a class="btn btn-light map-link" href="${esc(x.url)}" target="_blank" rel="noopener">${icon(x.symbol)}${esc(x.title)}</a>`).join("")}
              </div></section>
            </aside>
          </div>`;
        return { html, time: c.local_time, after: (root) => drawMap(root, city, c.data) };
      },
    });
  },
};
