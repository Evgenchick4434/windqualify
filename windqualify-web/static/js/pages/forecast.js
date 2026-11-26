import * as api from "../api.js";
import { bindHourly, hourlyHtml } from "../chart.js";
import { capital, chip, esc, icon, mountPage, num, pageHead, signed, windArrow, wxIcon } from "../ui.js";

function hero(c, cityName) {
  const w = c.weather;
  const detail = (ico, k, v) => `<div class="wh-d"><div class="k">${icon(ico)}${k}</div><div class="v">${v}</div></div>`;
  return `<section class="weather-hero reveal">
    <div class="wh-main">
      <div class="wh-place">${icon("location_on")}${esc(cityName)}, наблюдение в ${esc(c.observed)}</div>
      <div class="wh-temp"><span><span data-count="${w.temp}" data-fmt="signed">${signed(w.temp)}</span>°</span>${wxIcon(w.code, w.is_day)}</div>
      <div class="wh-desc">${esc(w.description)}</div>
      <div class="wh-range">Ощущается как ${signed(w.feels_like)}°. Сегодня от ${signed(c.today.tmin)}° до ${signed(c.today.tmax)}°</div>
    </div>
    <div class="wh-details">
      ${detail("air", "Ветер", `${num(w.wind_speed, 1)} м/с ${windArrow(w.wind_deg)}<small>${esc(w.wind_dir)}${w.wind_gust ? `, порывы ${num(w.wind_gust)}` : ""}</small>`)}
      ${detail("humidity_percentage", "Влажность", `${w.humidity}%`)}
      ${detail("compress", "Давление", `${num(w.pressure_mmhg)} <small>мм рт. ст.</small>`)}
      ${detail("visibility", "Видимость", w.visibility !== null ? `${num(w.visibility / 1000, 1)} км` : "—")}
      ${detail("dew_point", "Точка росы", w.dew_point !== null ? `${signed(w.dew_point)}°` : "—")}
      ${detail("wb_sunny", "УФ-индекс", c.today.uv !== null ? num(c.today.uv, 1) : "—")}
      ${detail("wb_twilight", "Восход", esc(c.today.sunrise || "—"))}
      ${detail("bedtime", "Закат", esc(c.today.sunset || "—"))}
    </div>
  </section>`;
}

function week(days) {
  if (!days.length) return `<div class="empty-state"><p>Прогноз на неделю недоступен.</p></div>`;
  const lo = Math.min(...days.map((d) => d.tmin));
  const hi = Math.max(...days.map((d) => d.tmax));
  const span = Math.max(hi - lo, 1);
  return days.map((d, i) => {
    const left = ((d.tmin - lo) / span) * 100;
    const width = Math.max(((d.tmax - d.tmin) / span) * 100, 4);
    const aqi = d.aqi ? chip(d.aqi.level, `${d.aqi.value}, ${d.aqi.text}`) : `<span class="muted small">AQI —</span>`;
    return `<div class="day-row">
      <div class="dname"><b>${esc(i < 2 ? d.label : d.weekday[0].toUpperCase() + d.weekday.slice(1))}</b><span>${esc(d.day_month)}, ${esc(d.text || "")}</span></div>
      ${wxIcon(d.code, 1)}
      <span class="pp">${d.precip_prob >= 10 ? `${icon("water_drop")} ${d.precip_prob}%` : ""}</span>
      <div class="range-wrap"><span class="tmin">${signed(d.tmin)}°</span>
        <div class="range" title="${signed(d.tmin)}…${signed(d.tmax)} °C"><i style="left:${left}%;width:${width}%"></i></div>
        <span class="tmax">${signed(d.tmax)}°</span></div>
      <div class="wind">${windArrow(d.wind_deg)}${num(d.wind, 1)} м/с</div>
      <div class="aqi-cell">${aqi}</div>
    </div>`;
  }).join("");
}

function alerts(f) {
  const items = [];
  items.push(f.fog
    ? ["foggy", f.fog.smog ? "serious" : "warning", "Туман", `вероятен ${f.fog.when}, около ${f.fog.hours} ч${f.fog.smog ? ` — ${f.fog.smog}` : ""}`]
    : ["foggy", "good", "Туман", "в ближайшие 24 часа не ожидается"]);
  items.push(f.ice
    ? ["severe_cold", "critical", "Гололёд", `${f.ice.text}, ${f.ice.when}`]
    : ["severe_cold", "good", "Гололёд", "в ближайшие 48 часов не ожидается"]);
  items.push(f.frost
    ? ["ac_unit", f.frost.severe ? "serious" : "warning", "Заморозки", f.frost.text]
    : ["ac_unit", "good", "Заморозки", "в ближайшие 48 часов не ожидаются"]);
  return `<div class="notice-list">${items.map(([ico, level, title, text]) =>
    `<div class="alert ${level} reveal">${icon(ico)}<div><b>${title}</b><p>${esc(text)}</p></div>${chip(level, level === "good" ? "не ожидается" : "есть риск")}</div>`).join("")}</div>`;
}

function stagnation(days) {
  return days.filter((d) => d.aqi).map((d) => `<div class="daybox ${d.aqi.level} reveal">
      <span class="muted small">${esc(d.label)}</span>
      <span class="big">AQI ${d.aqi.value}</span>
      <span>${esc(capital(d.aqi.text))}, больше всего ${esc(d.aqi.main_name)}</span>
      <span class="small">${icon("air")} застой воздуха: ${esc(d.stagnation.name)}</span>
      ${d.sea_wind_note ? `<span class="small muted">${esc(d.wind_dir)}: ${esc(d.sea_wind_note)}</span>` : ""}
    </div>`).join("");
}

export default {
  title: "Прогноз погоды",
  async render(ctx) {
    await mountPage(ctx, {
      head: pageHead("Погода", `${esc(ctx.cityName)}: текущие условия, почасовой прогноз и следующие 7 дней`),
      skeletonHeights: [360, 260, 420],
      load: async (force) => {
        const [c, f] = await Promise.all([api.section("current", ctx.city, force), api.section("forecast", ctx.city, force)]);
        const fc = f.data;
        const html = `${hero(c.data, c.city.name_ru)}
          <section class="card mt reveal"><div class="section-title"><h2>По часам</h2><span class="muted small">на 48 часов вперёд, наведите курсор на график</span></div>
            ${hourlyHtml(fc.hourly)}</section>
          <section class="card mt reveal"><div class="section-title"><h2>На ${fc.days.length} дней</h2><span class="muted small">мин. и макс. температура, осадки, ветер, качество воздуха</span></div>
            <div class="days">${week(fc.days)}</div></section>
          <section class="mt-l"><div class="section-title reveal"><h2>Предупреждения</h2></div>${alerts(fc)}</section>
          <section class="mt-l"><div class="section-title reveal"><h2>Воздух по дням</h2><a class="btn btn-light btn-small" href="#/air">Все показатели</a></div>
            <div class="air-days">${stagnation(fc.days) || `<div class="empty-state"><p>Нет прогноза качества воздуха.</p></div>`}</div></section>`;
        return { html, time: f.local_time, after: (root) => bindHourly(root, fc.hourly) };
      },
    });
  },
};
