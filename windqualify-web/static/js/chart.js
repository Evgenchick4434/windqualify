import { esc, num, signed, wxIcon } from "./ui.js";

const COL = 64;
const HEIGHT = 150;
const TOP = 26;
const LINE_BOTTOM = 92;
const BAR_BOTTOM = 140;
const BAR_MAX = 34;

function smoothPath(points) {
  if (!points.length) return "";
  if (points.length === 1) return `M${points[0][0]},${points[0][1]}`;
  let d = `M${points[0][0]},${points[0][1]}`;
  for (let i = 0; i < points.length - 1; i++) {
    const p0 = points[i - 1] || points[i];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[i + 2] || p2;
    const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
    const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
    d += ` C${c1[0].toFixed(1)},${c1[1].toFixed(1)} ${c2[0].toFixed(1)},${c2[1].toFixed(1)} ${p2[0]},${p2[1].toFixed(1)}`;
  }
  return d;
}

const DAYS = ["Вс", "Пн", "Вт", "Ср", "Чт", "Пт", "Сб"];

export function hourlyHtml(hours) {
  hours = Array.isArray(hours) ? hours.filter((hour) => hour && hour.temp !== null && Number.isFinite(Number(hour.temp))) : [];
  if (!hours.length) return `<div class="empty-state"><div><b>Почасовой прогноз недоступен</b><p>Обновите данные позже.</p></div></div>`;
  const temps = hours.map((h) => h.temp).filter((t) => t !== null);
  const min = Math.min(...temps);
  const max = Math.max(...temps);
  const span = Math.max(max - min, 4);
  const y = (t) => LINE_BOTTOM - ((t - min) / span) * (LINE_BOTTOM - TOP);
  const pts = hours.map((h, i) => [i * COL + COL / 2, y(h.temp ?? min)]);
  const width = hours.length * COL;
  const line = smoothPath(pts);
  const area = `${line} L${pts[pts.length - 1][0]},${BAR_BOTTOM} L${pts[0][0]},${BAR_BOTTOM} Z`;
  const iMin = hours.findIndex((h) => h.temp === min);
  const iMax = hours.findIndex((h) => h.temp === max);
  const bars = hours.map((h, i) => {
    const p = h.precip_prob ?? 0;
    if (p < 5) return "";
    const hgt = Math.max(3, (p / 100) * BAR_MAX);
    const x = i * COL + COL / 2 - 9;
    const label = p >= 30 ? `<text class="precip-label" x="${x + 9}" y="${BAR_BOTTOM - hgt - 4}" text-anchor="middle">${p}%</text>` : "";
    return `<rect class="precip" x="${x}" y="${BAR_BOTTOM - hgt}" width="18" height="${hgt}" rx="4" opacity="${(0.2 + p / 160).toFixed(2)}"/>${label}`;
  }).join("");
  const mark = (i, below) => {
    const [x, yy] = pts[i];
    return `<circle class="mark" cx="${x}" cy="${yy}" r="5"/>
      <text class="mark-label" x="${x}" y="${below ? yy + 20 : yy - 10}" text-anchor="middle">${below ? "мин" : "макс"}</text>`;
  };
  const cols = hours.map((h, i) => {
    const date = new Date(h.time);
    const midnight = h.hour === "00:00" && i > 0;
    const day = `${DAYS[date.getDay()]} ${String(date.getDate()).padStart(2, "0")}.${String(date.getMonth() + 1).padStart(2, "0")}`;
    return `<div class="hcol${i === 0 ? " now" : ""}${midnight ? " midnight" : ""}" data-day="${day}">
      <span class="t">${i === 0 ? "Сейчас" : h.hour}</span>${wxIcon(h.code, h.is_day)}<span class="temp">${signed(h.temp)}°</span></div>`;
  }).join("");
  return `<div class="hourly">
    <div class="hourly-scroll">
      <div class="hourly-grid">
        <div class="hourly-cols">${cols}</div>
        <svg class="hourly-chart" width="${width}" height="${HEIGHT}" viewBox="0 0 ${width} ${HEIGHT}" role="img"
          aria-label="Температура по часам: от ${signed(min)} до ${signed(max)} градусов. Стрелки влево и вправо меняют час." tabindex="0">
          <line class="grid-line" x1="0" x2="${width}" y1="${BAR_BOTTOM + .5}" y2="${BAR_BOTTOM + .5}"/>
          <path class="area" d="${area}"/>
          ${bars}
          <path class="line" d="${line}"/>
          ${iMax !== iMin ? mark(iMax, false) + mark(iMin, true) : ""}
          <line class="cross" x1="0" x2="0" y1="0" y2="${BAR_BOTTOM}"/>
          <circle class="hover-dot" r="6" cx="0" cy="0"/>
          <rect class="hit" x="0" y="0" width="${width}" height="${HEIGHT}" fill="transparent"/>
        </svg>
        <div class="tooltip" role="status"></div>
      </div>
    </div>
    <div class="legend-note"><span><i></i>температура воздуха</span><span><i class="bar-i"></i>вероятность осадков</span></div>
  </div>`;
}

export function bindHourly(root, hours) {
  hours = Array.isArray(hours) ? hours.filter((hour) => hour && hour.temp !== null && Number.isFinite(Number(hour.temp))) : [];
  if (!hours.length) return;
  const grid = root.querySelector(".hourly-grid");
  if (!grid) return;
  const svg = grid.querySelector(".hourly-chart");
  const cross = svg.querySelector(".cross");
  const dot = svg.querySelector(".hover-dot");
  const tip = grid.querySelector(".tooltip");
  const temps = hours.map((h) => h.temp).filter((t) => t !== null);
  const min = Math.min(...temps);
  const span = Math.max(Math.max(...temps) - min, 4);
  const y = (t) => LINE_BOTTOM - ((t - min) / span) * (LINE_BOTTOM - TOP);
  let activeIndex = 0;
  const show = (i) => {
    activeIndex = Math.max(0, Math.min(hours.length - 1, i));
    const rect = svg.getBoundingClientRect();
    i = activeIndex;
    const h = hours[i];
    const x = i * COL + COL / 2;
    cross.setAttribute("x1", x);
    cross.setAttribute("x2", x);
    dot.setAttribute("cx", x);
    dot.setAttribute("cy", y(h.temp ?? min));
    svg.classList.add("hovering");
    tip.innerHTML = `<b>${signed(h.temp)}°</b> в ${esc(h.hour)}<br>${esc(h.text || "")}<br>
      ощущается как ${signed(h.feels)}°, ветер ${num(h.wind, 1)} м/с<br>осадки ${h.precip_prob ?? 0}%, влажность ${h.humidity ?? "—"}%`;
    tip.classList.add("show");
    const right = x + 14 + tip.offsetWidth <= grid.offsetWidth;
    tip.style.left = `${right ? x + 14 : x - 14 - tip.offsetWidth}px`;
    tip.style.top = `${grid.querySelector(".hourly-cols").offsetHeight + 2}px`;
  };
  const hide = () => {
    svg.classList.remove("hovering");
    tip.classList.remove("show");
  };
  const showPointer = (event) => {
    const rect = svg.getBoundingClientRect();
    show(Math.floor((event.clientX - rect.left) / COL));
  };
  svg.addEventListener("pointermove", showPointer);
  svg.addEventListener("pointerdown", showPointer);
  svg.addEventListener("pointerleave", hide);
  svg.addEventListener("focus", () => show(activeIndex));
  svg.addEventListener("blur", hide);
  svg.addEventListener("keydown", (event) => {
    if (event.key !== "ArrowLeft" && event.key !== "ArrowRight") return;
    event.preventDefault();
    show(activeIndex + (event.key === "ArrowRight" ? 1 : -1));
  });
}
