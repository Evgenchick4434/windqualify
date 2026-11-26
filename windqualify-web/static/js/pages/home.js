import * as api from "../api.js";
import { bindHourly, hourlyHtml } from "../chart.js";
import { capital, chip, esc, icon, mountPage, num, refreshControl, signed, wxIcon } from "../ui.js";

function reading(label, value) {
  return `<div class="reading"><span class="label">${esc(label)}</span><span class="value">${esc(value)}</span></div>`;
}

function notice(label, value, detail, level = "none") {
  return `<div class="notice-row"><span class="label">${esc(label)}</span>${chip(level, value)}<span class="detail">${esc(detail)}</span></div>`;
}

function topic(index, href, title, summary, value) {
  return `<a href="${href}"><span class="index">${index}</span><span class="title">${esc(title)}</span><span class="summary">${esc(summary)}</span><span class="value">${esc(value)}</span></a>`;
}

function dayRows(days) {
  if (!days.length) return `<div class="empty-state"><p>Прогноз на ближайшие дни недоступен.</p></div>`;
  const low = Math.min(...days.map((day) => day.tmin));
  const high = Math.max(...days.map((day) => day.tmax));
  const span = Math.max(high - low, 1);
  return days.map((day, index) => {
    const left = ((day.tmin - low) / span) * 100;
    const width = Math.max(((day.tmax - day.tmin) / span) * 100, 4);
    return `<div class="home-day"><span class="date"><b>${esc(index < 2 ? day.label : capital(day.weekday))}</b><small>${esc(day.day_month)} · ${esc(day.text || "")}</small></span>${wxIcon(day.code, 1)}<span class="temps">${signed(day.tmin)}° … ${signed(day.tmax)}°</span><span class="rain">${day.precip_prob >= 10 ? `${icon("water_drop")}${day.precip_prob}%` : ""}</span><span class="range" aria-label="${signed(day.tmin)}–${signed(day.tmax)} градусов"><i style="left:${left}%;width:${width}%"></i></span></div>`;
  }).join("");
}

function notices(current, forecast, water, other) {
  const rows = [];
  const warning = current.warnings[0];
  rows.push(warning
    ? notice("Предупреждение", capital(warning.text), warning.detail || "Смотрите почасовой прогноз перед выходом.", warning.level || "warning")
    : notice("Предупреждения", "Не ожидаются", "По доступному прогнозу на ближайшие двое суток.", "good"));
  rows.push(forecast.ice
    ? notice("Гололёд", forecast.ice.text, forecast.ice.when || "Проверьте прогноз перед поездкой.", "critical")
    : forecast.frost
      ? notice("Заморозки", forecast.frost.text, "Учитывайте ночную температуру.", forecast.frost.severe ? "serious" : "warning")
      : notice("Заморозки и гололёд", "Не выявлены", "По прогнозу на ближайшие 48 часов.", "good"));
  const sea = water && water.points && water.points.length ? water.points[water.points.length - 1] : null;
  if (sea) rows.push(notice("Температура воды", `${num(sea.sst, 1)} °C`, sea.name, "none"));
  else if (water && water.inland) rows.push(notice("Водоёмы", water.inland.bloom.name, water.inland.bloom.text, water.inland.bloom.level));
  const fire = other && other.fire && other.fire[0];
  if (fire) rows.push(notice("Пожароопасность", `${fire.cls} класс`, fire.text, fire.level));
  const pollen = other && other.pollen;
  if (pollen && pollen.available) {
    const active = pollen.active && pollen.active[0];
    rows.push(active
      ? notice("Пыльца", active.level_name, active.name, active.level)
      : notice("Пыльца", "Не обнаружена", "Активного сезона по модели сейчас нет.", "good"));
  }
  return rows.slice(0, 5).join("");
}

export default {
  title: "Сводка",
  async render(ctx) {
    const head = `<div class="page-head home-head"><div><span class="eyebrow">Погодные и экологические данные</span><h1>Условия в ${esc(ctx.cityName)}</h1></div><div class="home-head-actions">${refreshControl()}<button class="btn btn-light" type="button" data-city>${icon("location_on")}Сменить город</button></div></div>`;
    await mountPage(ctx, {
      head,
      skeletonHeights: ["head", "chart", "rows"],
      load: async (force) => {
        const names = ["current", "pollution", "forecast", "water", "other"];
        const results = await Promise.allSettled(names.map((name) => api.section(name, ctx.city, force)));
        if (results[0].status === "rejected") throw results[0].reason;
        const values = results.map((result) => result.status === "fulfilled" ? result.value : null);
        const [currentResponse, pollutionResponse, forecastResponse, waterResponse, otherResponse] = values;
        const current = currentResponse.data;
        const pollution = pollutionResponse && pollutionResponse.data;
        const forecast = forecastResponse && forecastResponse.data;
        const water = waterResponse && waterResponse.data;
        const other = otherResponse && otherResponse.data;
        const weather = current.weather;
        const missing = results.slice(1).filter((result) => result.status === "rejected").length;
        const airNote = current.aqi.main_name ? `Основной загрязнитель — ${current.aqi.main_name}.` : "Состав загрязнения не определён.";
        const readings = [
          reading("Ветер", `${num(weather.wind_speed, 1)} м/с · ${weather.wind_dir || "направление неизвестно"}`),
          reading("Влажность", `${weather.humidity}%`),
          reading("Давление", `${num(weather.pressure_mmhg)} мм рт. ст.`),
          reading("Ощущается как", `${signed(weather.feels_like)}°`),
        ].join("");
        const forecastMarkup = forecast && forecast.hourly && forecast.hourly.length
          ? `<section><div class="section-title"><h2>Почасовая погода</h2><span class="small">Ближайшие 24 часа · ${esc(currentResponse.city.name_ru)}</span></div>${hourlyHtml(forecast.hourly.slice(0, 24))}</section>`
          : `<div class="empty-state"><div><b>Почасовой прогноз недоступен</b><p>Обновите данные или откройте раздел погоды.</p></div><a class="btn btn-light" href="#/forecast">Прогноз погоды</a></div>`;
        const daysMarkup = forecast && forecast.days && forecast.days.length
          ? `<section class="home-days"><div class="section-title"><h2>Следующие дни</h2><a class="btn btn-light btn-small" href="#/forecast">Полный прогноз</a></div><div>${dayRows(forecast.days.slice(0, 7))}</div></section>`
          : "";
        const topics = [
          topic("01", "#/air", "Качество воздуха", "Индекс и концентрации загрязняющих веществ", `${current.aqi.value ?? "—"} US AQI`),
          topic("02", "#/forecast", "Погода", "Почасовой прогноз, осадки и опасные явления", `${signed(weather.temp)}°`),
          topic("03", "#/water", "Вода", "Температура и модельная оценка цветения", water && water.points && water.points.length ? `${num(water.points[water.points.length - 1].sst, 1)}°C` : "Открыть раздел"),
          topic("04", "#/garden", "Сад и огород", "Условия для посадки и подкормки растений", "Открыть раздел"),
          topic("05", "#/risks", "Пожары и пыльца", "Пожароопасность, аллергены и перепады погоды", other && other.fire && other.fire.length ? `${other.fire[0].cls} класс` : "Открыть раздел"),
          topic("06", "#/map", "Карта", "Координаты города и карты внешних источников", "Открыть карту"),
        ].join("");
        const html = `${missing ? `<div class="inline-error" role="status"><span>Не загрузилось дополнительных разделов: ${missing}. Остальные показатели доступны.</span></div>` : ""}
          <section class="home-overview">
            <div class="home-air ${current.aqi.level}"><span class="aqi-value">${current.aqi.value ?? "—"}</span><div class="aqi-copy"><span class="eyebrow">Индекс воздуха · US AQI</span><h2>${esc(capital(current.aqi.text || "Нет оценки"))}</h2><p>${esc(airNote)}</p>${pollution ? `<a class="btn btn-light mt" href="#/air">Состав воздуха</a>` : ""}</div></div>
            <div class="home-weather"><span class="eyebrow">Сейчас · ${esc(current.observed || current.local_time || "местное время")}</span><div class="wx-line">${wxIcon(weather.code, weather.is_day)}<span class="temperature">${signed(weather.temp)}°</span></div><span class="description">${esc(capital(weather.description || "Погода"))}</span><p>Сегодня ${signed(current.today.tmin)}° … ${signed(current.today.tmax)}°</p><a class="btn btn-light mt" href="#/forecast">Открыть прогноз</a></div>
          </section>
          <div class="reading-strip">${readings}</div>
          <div class="home-columns"><div>${forecastMarkup}</div><aside><div class="section-title"><h2>Риски и условия</h2><a class="small" href="#/risks">Все показатели</a></div><div class="home-side">${notices(current, forecast || {}, water, other) || `<div class="empty-state"><p>Данные о рисках недоступны.</p></div>`}</div></aside></div>
          ${daysMarkup}
          <section class="mt-l"><div class="section-title"><h2>Разделы</h2><a class="small" href="#/about">Методика и источники</a></div><nav class="topic-index" aria-label="Разделы сводки">${topics}</nav></section>`;
        return {
          html,
          time: currentResponse.local_time,
          after: (root) => {
            if (forecast && forecast.hourly) bindHourly(root, forecast.hourly.slice(0, 24));
            root.querySelector("[data-city]")?.addEventListener("click", ctx.openCityDialog);
          },
        };
      },
    });
  },
};
