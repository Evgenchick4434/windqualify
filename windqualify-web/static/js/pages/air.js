import * as api from "../api.js";
import { aiCard, capital, chip, esc, icon, loadAdvice, mountPage, num, pageHead, windArrow } from "../ui.js";

function summary(aqi) {
  return `<div class="aqi-hero ${aqi.level}"><span class="aqi-number">${aqi.value ?? "—"}</span><div><span class="eyebrow">Индекс US AQI</span><h2>${esc(capital(aqi.text))}</h2><p>Основной загрязнитель — <b>${esc(aqi.main_name || "не определён")}</b>. Индекс рассчитывается по методике EPA.</p></div></div>`;
}

function pollutants(list) {
  return `<div class="table-wrap"><table class="table"><thead><tr><th>Вещество</th><th class="num">мкг/м³</th><th class="num">% ПДК м.р.</th><th>Оценка</th></tr></thead><tbody>
    ${list.map((x) => `<tr>
      <td><div class="name"><span class="dot ${x.level}"></span>${esc(x.name)}</div></td>
      <td class="num">${num(x.value, 1)}</td>
      <td class="num">${num(x.ratio * 100)}%</td>
      <td><span class="level-text ${x.level}">${x.ratio < 0.5 ? "ниже половины ПДК" : x.ratio < 1 ? "ниже ПДК" : "превышение ПДК"}</span></td>
    </tr>`).join("") || `<tr><td colspan="4" class="muted">Концентрации для этого города не получены.</td></tr>`}</tbody></table></div>`;
}

export default {
  title: "Качество воздуха",
  async render(ctx) {
    await mountPage(ctx, {
      head: pageHead("Качество воздуха", `${esc(ctx.cityName)}: индекс US AQI, модельные концентрации веществ и прогноз`),
      skeletonHeights: [300, 360, 200],
      load: async (force) => {
        const [p, f] = await Promise.allSettled([api.section("pollution", ctx.city, force), api.section("forecast", ctx.city, force)]);
        if (p.status === "rejected") throw p.reason;
        const d = p.value.data;
        const days = f.status === "fulfilled" ? f.value.data.days.filter((x) => x.aqi) : [];
        const sources = d.sources.length
          ? d.sources.map((s) => `<li>${icon(s.symbol)}<span>${esc(capital(s.text))}</span></li>`).join("")
          : `<li>${icon("check_circle")}<span>Концентрации на уровне фона — явных источников не видно</span></li>`;
        const html = `<div class="grid grid-2 air-summary-layout">
            <section class="card reveal">${summary(d.aqi)}</section>
            <section class="card reveal">
              <h2>Рассеивание</h2>
              <div class="grid grid-2 mt">
                <div class="metric"><span class="k">${icon("air")}Ветер</span><span class="v">${num(d.wind.speed, 1)} <small>м/с</small> ${windArrow(d.wind.deg)}</span><span class="muted small">${esc(d.wind.dir)}</span></div>
                <div class="metric"><span class="k">${icon("blur_on")}Застой воздуха</span><span class="v">${esc(capital(d.stagnation?.name || "—"))}</span><span class="muted small">${esc(d.stagnation?.text || "")}</span></div>
              </div>
              ${d.sea_wind_note ? `<div class="alert mt">${icon("explore")}<div><b>Ветер и море</b><p>${esc(capital(d.sea_wind_note))}</p></div></div>` : ""}
            </section>
          </div>
          <section class="card mt reveal"><div class="section-title"><h2>Концентрации веществ</h2><span class="muted small">ПДК максимально разовые · СанПиН 1.2.3685-21</span></div>${pollutants(d.pollutants)}</section>
          <div class="grid grid-2 mt">
            <section class="card reveal"><h2>Вероятные источники</h2><ul class="list">${sources}</ul></section>
            <section class="card reveal"><h2>Прогноз индекса</h2>
              <div class="stack mt">${days.map((x) => `<div class="now-row spread">
                <span><b>${esc(x.label)}</b></span>${chip(x.aqi.level, `${x.aqi.value}, ${x.aqi.text}`)}</div>`).join("") || `<p class="muted">Нет прогноза</p>`}</div></section>
          </div>
          <div class="mt">${aiCard("pollution")}</div>`;
        return {
          html,
          time: p.value.local_time,
          after: (root, refresh) => loadAdvice(root, ctx.city, refresh),
        };
      },
    });
  },
};
