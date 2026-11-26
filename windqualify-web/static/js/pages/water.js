import * as api from "../api.js";
import { aiCard, capital, chip, esc, icon, loadAdvice, mountPage, num, pageHead } from "../ui.js";

function point(p) {
  return `<section class="water-point reveal"><span class="water-place">${esc(p.name)}</span><span class="water-value"><span data-count="${p.sst}" data-digits="1">${num(p.sst, 1)}</span> °C</span>
    <span class="water-detail">Среднее за 3 дня: ${num(p.sst3, 1)} °C${p.wave !== null ? ` · высота волны ${num(p.wave, 1)} м` : ""}</span></section>`;
}

export default {
  title: "Вода",
  async render(ctx) {
    await mountPage(ctx, {
      head: pageHead("Вода", `${esc(ctx.cityName)}: температура поверхности и модельная оценка условий для купания`),
      skeletonHeights: [220, 200],
      load: async (force) => {
        const r = await api.section("water", ctx.city, force);
        const d = r.data;
        let html;
        if (d.coastal) {
          const sw = d.swim;
          html = `<div class="water-points">${d.points.map(point).join("") || `<div class="empty-state"><p>Температура воды для этого побережья не получена.</p></div>`}</div>
            <div class="grid grid-2 mt">
              <div class="alert ${d.bloom.level} reveal">${icon("eco", "fill")}<div><b>Риск цветения воды: ${esc(d.bloom.name)}</b><p>${esc(capital(d.bloom.text))}</p></div></div>
              <div class="alert ${sw.level} reveal">${icon(sw.ok ? "pool" : "do_not_disturb_on", "fill")}<div><b>Купание: ${esc(sw.name)}</b><p>${esc(capital(sw.reasons.join(", ")) || "Условия подходят для купания")}</p></div></div>
            </div>`;
        } else {
          html = `<section class="card reveal"><h2>Морская модель не вернула данные</h2>
            <p class="muted mt">Температура воды для выбранных координат недоступна. Оценка внутренних водоёмов основана на погоде; лабораторный анализ качества воды не выполняется.</p></section>
            ${d.inland ? `<div class="alert ${d.inland.bloom.level} mt reveal">${icon("eco", "fill")}<div><b>Риск цветения озёр и прудов: ${esc(d.inland.bloom.name)}</b>
              <p>${esc(capital(d.inland.bloom.text))}. Средняя температура воздуха за неделю: ${num(d.inland.t7)} °C.</p></div></div>` : `<div class="empty-state mt"><p>Оценка для внутренних водоёмов недоступна.</p></div>`}`;
        }
        html += `<section class="card mt reveal"><h2>Как я оцениваю</h2><ul class="list">
            <li>${icon("thermostat")}<span>Температура поверхности воды берётся из модели Open-Meteo Marine и не заменяет измерение на месте.</span></li>
            <li>${icon("eco")}<span>Риск цветения оценивается по температуре, ветру и солнечной погоде.</span></li>
            <li>${icon("pool")}<span>Рекомендация о купании — расчётная оценка, а не санитарное заключение.</span></li>
          </ul><div class="card-actions">${chip("none", `воздух сейчас ${num(d.air_temp)} °C`, "device_thermostat")}</div></section>
          <div class="mt">${aiCard("water")}</div>`;
        return { html, time: r.local_time, after: (root, refresh) => loadAdvice(root, ctx.city, refresh) };
      },
    });
  },
};
