import * as api from "../api.js";
import { capital, esc, icon, mountPage, pageHead } from "../ui.js";

const rec = (x) => `<div class="rec reveal"><span class="ico">${icon(x.symbol)}</span><div><b>${esc(x.title)}</b><p>${esc(capital(x.text))}</p></div></div>`;

function trees(d) {
  const days = d.planting_days.map((p) => `<div class="planting-row"><span>${esc(p.label)}</span><b>${p.ok ? "Подходит" : "Отложить"}</b><span>${p.ok ? "Условия для посадки подходят." : esc(capital(p.reasons.join(", ")))}</span></div>`).join("");
  return `<section id="trees">
    <div class="section-title reveal"><h2>Высадка деревьев</h2></div>
    <div class="grid grid-2">
      <div class="card stack">${d.recommendations.map(rec).join("") || `<div class="empty-state"><p>Рекомендации для текущих условий не рассчитаны.</p></div>`}</div>
      <div class="stack">
        <div class="alert ${d.season.level} reveal">${icon("calendar_month", "fill")}<div><b>Сезон</b><p>${esc(capital(d.season.text))}</p></div></div>
        <div class="planting-list">${days || `<p class="muted">Прогноз для посадки недоступен.</p>`}</div>
        ${d.all_frost ? `<p class="muted small reveal">Заморозки каждую ночь — посадку лучше перенести на весну.</p>` : ""}
        ${d.frost ? `<div class="alert serious reveal">${icon("ac_unit", "fill")}<div><b>Внимание</b><p>${esc(capital(d.frost.text))} — укройте молодые саженцы, не сажайте накануне.</p></div></div>` : ""}
      </div>
    </div></section>`;
}

function fertilizers(d) {
  const windows = !d.windows_available
    ? `<div class="empty-state"><p>Почасовой прогноз для расчёта окон недоступен.</p></div>`
    : d.windows.length
      ? d.windows.map((w) => `<div class="planting-row"><span>${esc(w.label)}</span><b>${esc(w.start)}–${esc(w.end)}</b><span>Подходит для опрыскивания.</span></div>`).join("")
      : `<div class="empty-state"><p>В ближайшие 72 часа нет подходящего окна для опрыскивания.</p></div>`;
  return `<section id="fertilizers" class="mt-l">
    <div class="section-title reveal"><h2>Удобрения</h2></div>
    <div class="grid grid-2">
      <div class="card stack">${d.recommendations.map(rec).join("") || `<div class="empty-state"><p>Рекомендации для текущих условий не рассчитаны.</p></div>`}</div>
      <div class="stack">
        <div class="card reveal"><h3>Окна для опрыскивания и внекорневой подкормки</h3>
          <p class="card-sub">светло, 5–25 °C, ветер до 4 м/с и 6 часов без дождя после обработки</p>
          <div class="planting-list mt">${windows}</div></div>
        ${d.frost ? `<div class="alert serious reveal">${icon("ac_unit", "fill")}<div><b>${esc(capital(d.frost.text))}</b><p>Не вносите азот перед заморозком: он стимулирует нежный прирост.</p></div></div>` : ""}
      </div>
    </div></section>`;
}

export default {
  title: "Сад",
  async render(ctx) {
    await mountPage(ctx, {
      head: pageHead("Сад и огород", `${esc(ctx.cityName)}: что посадить и когда подкармливать растения`),
      skeletonHeights: [320, 320],
      load: async (force) => {
        const [t, f] = await Promise.all([api.section("trees", ctx.city, force), api.section("fertilizers", ctx.city, force)]);
        return { html: trees(t.data) + fertilizers(f.data), time: t.local_time };
      },
    });
  },
};
