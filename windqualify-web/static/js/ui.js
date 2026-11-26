import * as api from "./api.js";

const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

const formats = new Map();
export function num(v, digits = 0) {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  if (!formats.has(digits)) {
    formats.set(digits, new Intl.NumberFormat("ru-RU", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
  }
  return formats.get(digits).format(v).replace("-", "−");
}

export function signed(v) {
  if (v === null || v === undefined) return "—";
  const r = Math.round(v);
  if (r === 0) return "0";
  return (r > 0 ? "+" : "−") + Math.abs(r);
}

export const icon = (name, cls = "") => `<span class="ms ${cls}" aria-hidden="true">${name}</span>`;

export function chip(level, text, symbol = null) {
  const ico = symbol ? icon(symbol) : `<i class="dot ${level}"></i>`;
  return `<span class="chip ${level}">${ico}<span>${esc(text)}</span></span>`;
}

export function aqiBadge(aqi) {
  if (!aqi || aqi.value === null) return `<span class="aqi-badge none"><span class="num">—</span><span class="lbl"><b>Индекс воздуха</b>нет данных</span></span>`;
  return `<span class="aqi-badge ${aqi.level}"><span class="num">${aqi.value}</span>
    <span class="lbl"><b>${esc(capital(aqi.text))}</b>индекс US AQI</span></span>`;
}

export const capital = (s) => (s ? s[0].toUpperCase() + s.slice(1) : "");

export function wxSymbol(code, isDay = 1) {
  const day = isDay !== 0;
  if (code === null || code === undefined) return ["cloud", "wx-cloud"];
  if (code === 0) return day ? ["sunny", "wx-sun"] : ["clear_night", "wx-night"];
  if (code <= 2) return day ? ["partly_cloudy_day", "wx-sun"] : ["partly_cloudy_night", "wx-night"];
  if (code === 3) return ["cloud", "wx-cloud"];
  if (code === 45 || code === 48) return ["foggy", "wx-fog"];
  if ([56, 57, 66, 67].includes(code)) return ["weather_mix", "wx-snow"];
  if (code >= 51 && code <= 55) return ["rainy_light", "wx-rain"];
  if ((code >= 61 && code <= 65) || (code >= 80 && code <= 82)) return ["rainy", "wx-rain"];
  if ((code >= 71 && code <= 77) || code === 85 || code === 86) return ["weather_snowy", "wx-snow"];
  if (code >= 95) return ["thunderstorm", "wx-storm"];
  return ["cloud", "wx-cloud"];
}

export function wxIcon(code, isDay = 1, extra = "") {
  const [name, cls] = wxSymbol(code, isDay);
  return `<span class="ms fill wx ${cls} ${extra}" aria-hidden="true">${name}</span>`;
}

export const windArrow = (degFrom) =>
  degFrom === null || degFrom === undefined ? "" :
    `<span class="ms wind-arrow" style="transform: rotate(${Math.round(degFrom) + 180}deg)" aria-hidden="true">navigation</span>`;

export function errorBox(message) {
  return `<div class="error-box" role="alert">${icon("cloud_off")}<div><b>Не удалось загрузить данные</b><p>${esc(message)}</p><button class="btn btn-light" type="button" data-retry>Повторить загрузку</button></div></div>`;
}

export function skeleton(shapes = ["head", "chart"]) {
  return `<div class="loading-layout" role="status" aria-label="Загрузка данных">${shapes.map((shape, index) => {
    const kind = typeof shape === "string" ? shape : index === 0 ? "head" : index === 1 ? "chart" : "rows";
    return `<div class="skeleton skeleton-${esc(kind)}" aria-hidden="true"></div>`;
  }).join("")}</div>`;
}

let observer;
export function reveal(root) {
  const items = root.querySelectorAll(".reveal:not(.in)");
  if (!("IntersectionObserver" in window)) {
    items.forEach((el) => el.classList.add("in"));
    return;
  }
  observer ??= new IntersectionObserver((entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.classList.add("in");
        observer.unobserve(entry.target);
      }
    });
  }, { rootMargin: "0px 0px -40px 0px" });
  items.forEach((el) => observer.observe(el));
}

export function countUp(root) {
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  root.querySelectorAll("[data-count]").forEach((el) => {
    const to = Number(el.dataset.count);
    const fmt = el.dataset.fmt === "signed" ? (v) => signed(v) : (v) => num(v, Number(el.dataset.digits || 0));
    if (reduce || Number.isNaN(to)) {
      el.textContent = fmt(to);
      return;
    }
    const start = performance.now();
    const step = (now) => {
      const k = Math.min(1, (now - start) / 700);
      el.textContent = fmt(to * (1 - Math.pow(1 - k, 3)));
      if (k < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  });
}

let toastTimer;
export function toast(message) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 2200);
}

export function refreshControl() {
  return `<div class="refresh" aria-live="polite"><span class="stamp">Загрузка…</span>
    <button class="btn btn-light refresh-btn" type="button" aria-label="Обновить данные">${icon("refresh")}Обновить</button></div>`;
}

export function pageHead(title, lead) {
  return `<nav class="crumbs" aria-label="Навигация"><a href="#/">Главная</a><span>/</span><span>${esc(title)}</span></nav>
    <div class="page-head"><div><h1>${esc(title)}</h1>${lead ? `<p>${lead}</p>` : ""}</div>${refreshControl()}</div>`;
}

export async function mountPage(ctx, { head, skeletonHeights, load }) {
  ctx.view.innerHTML = `${head}<div class="page-body">${skeleton(skeletonHeights)}</div>`;
  const body = ctx.view.querySelector(".page-body");
  const control = ctx.view.querySelector(".refresh");
  const button = control.querySelector(".refresh-btn");
  const stamp = control.querySelector(".stamp");
  body.addEventListener("click", (event) => {
    if (event.target.closest("[data-retry]")) run(true);
  });
  const run = async (force) => {
    control.classList.add("loading");
    button.disabled = true;
    ctx.view.setAttribute("aria-busy", "true");
    if (!body.dataset.loaded) stamp.textContent = "Загрузка…";
    try {
      const result = await load(force);
      if (!ctx.isCurrent()) return;
      body.innerHTML = result.html;
      body.dataset.loaded = "true";
      stamp.textContent = result.time ? `Обновлено ${result.time}` : "Данные обновлены";
      result.after?.(body, force);
      reveal(body);
      countUp(body);
      if (!force && ctx.sub) document.getElementById(ctx.sub)?.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (e) {
      if (!ctx.isCurrent()) return;
      stamp.textContent = "Ошибка загрузки";
      if (body.dataset.loaded) {
        body.querySelector(".inline-error")?.remove();
        body.insertAdjacentHTML("afterbegin", `<div class="inline-error" role="alert"><span>Не удалось обновить данные: ${esc(e.message)}</span><button class="btn btn-light btn-small" type="button" data-retry>Повторить</button></div>`);
      } else {
        body.innerHTML = errorBox(e.message);
      }
    } finally {
      control.classList.remove("loading");
      button.disabled = false;
      if (ctx.isCurrent()) ctx.view.removeAttribute("aria-busy");
    }
  };
  button.addEventListener("click", () => run(true));
  await run(false);
}

export function aiCard(topic) {
  return `<div class="ai-card reveal" data-ai="${topic}">
    <div class="ico">${icon("lightbulb")}</div>
    <div><span class="label">Пояснение к показателям</span><p class="ai-text" aria-live="polite" aria-busy="true">Получаем пояснение…</p></div>
  </div>`;
}

export async function loadAdvice(root, city, force = false) {
  const card = root.querySelector("[data-ai]");
  if (!card) return;
  const text = card.querySelector(".ai-text");
  try {
    const res = await api.advice(card.dataset.ai, city, force);
    text.textContent = res.text || "Пояснение для этих данных недоступно.";
  } catch {
    text.textContent = "Не удалось получить пояснение. Основные показатели доступны выше.";
  } finally {
    text.removeAttribute("aria-busy");
  }
}
