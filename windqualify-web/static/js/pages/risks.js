import * as api from "../api.js";
import { aiCard, capital, chip, esc, icon, loadAdvice, mountPage, num, pageHead, signed } from "../ui.js";

function fire(d) {
  const rows = d.fire.map((f) => `<div class="risk-row"><span>${esc(f.label)}</span><b>${esc(f.cls)} класс</b><span>${esc(capital(f.text))}</span><span class="num">${num(f.g)}</span></div>`).join("");
  return `<section id="fire">
    <div class="section-title reveal"><h2>Пожароопасность</h2><span class="muted small">комплексный показатель Нестерова</span></div>
    <div class="risk-table">${rows || `<div class="empty-state"><p>Расчёт пожароопасности недоступен.</p></div>`}</div>
    <p class="muted small mt reveal">Дней без дождя от 3 мм: ${d.dry_days ?? "—"}. Это расчёт по погоде; официальный класс устанавливают МЧС и лесничества.</p>
  </section>`;
}

function pollen(d) {
  const p = d.pollen;
  let body;
  if (!p.available) body = `<div class="empty-state"><div><b>Модель не покрывает этот регион</b><p>Данные о пыльце недоступны для выбранного города.</p></div></div>`;
  else if (!p.active.length) body = `<div class="empty-state"><div><b>Активная пыльца не выявлена</b><p>Модельный прогноз на ближайшие 24 часа.</p></div></div>`;
  else body = `<div class="table-wrap"><table class="table"><tbody>${p.active.map((x) => `<tr><td><div class="name">${esc(capital(x.name))}</div></td>
      <td class="num">${num(x.value)} зёрен/м³</td><td class="num">${chip(x.level, x.level_name)}</td></tr>`).join("")}</tbody></table></div>`;
  return `<section id="pollen" class="card reveal"><h2>${icon("filter_vintage")} Пыльца</h2><p class="card-sub">максимум за ближайшие 24 часа</p><div class="mt">${body}</div></section>`;
}

function meteo(d) {
  const m = d.meteo;
  const row = (title, x) => x ? `<div class="now-row spread">
      <span>${title}: <b>${x.value > 0 ? "+" : ""}${num(x.value, 1)} гПа</b></span>${chip(x.level, x.name)}</div>` : "";
  return `<section id="meteo" class="card reveal"><h2>${icon("ecg_heart")} Самочувствие</h2><p class="card-sub">перепады давления и температуры</p>
    <div class="stack mt">
      ${row("Давление за прошедшие сутки", m.dp_past)}
      ${row("Давление в ближайшие сутки", m.dp_next)}
      ${m.dt_tomorrow !== null ? `<div class="now-row spread"><span>Температура завтра: <b>${m.dt_tomorrow > 0 ? "+" : ""}${num(m.dt_tomorrow, 1)} °C</b></span>
        ${chip(m.swing ? "critical" : "good", m.swing ? "резкая смена погоды" : "без резких скачков")}</div>` : ""}
      <div class="now-row">${icon("thermostat")}Ощущается как <b>${signed(m.feels_like)} °C</b></div>
    </div></section>`;
}

export default {
  title: "Риски",
  async render(ctx) {
    await mountPage(ctx, {
      head: pageHead("Риски", `${esc(ctx.cityName)}: пожарная опасность, пыльца и погодные перепады`),
      skeletonHeights: [220, 260],
      load: async (force) => {
        const r = await api.section("other", ctx.city, force);
        const d = r.data;
        return {
          html: `${fire(d)}<div class="risk-columns mt-l">${pollen(d)}${meteo(d)}</div><div class="mt">${aiCard("other")}</div>`,
          time: r.local_time,
          after: (root, refresh) => loadAdvice(root, ctx.city, refresh),
        };
      },
    });
  },
};
