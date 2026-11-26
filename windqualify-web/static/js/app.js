import * as api from "./api.js";
import { esc, toast } from "./ui.js";
import home from "./pages/home.js";
import forecast from "./pages/forecast.js";
import air from "./pages/air.js";
import water from "./pages/water.js";
import garden from "./pages/garden.js";
import risks from "./pages/risks.js";
import map from "./pages/map.js";
import about from "./pages/about.js";

const ROUTES = { "": home, forecast, air, water, garden, risks, map, about };
const DEFAULT_CITY = { query: "Kaliningrad,RU", name_ru: "Калининград" };
const POPULAR = [
  ["Kaliningrad,RU", "Калининград"], ["Moscow,RU", "Москва"], ["Saint Petersburg,RU", "Санкт-Петербург"],
  ["Kazan,RU", "Казань"], ["Novosibirsk,RU", "Новосибирск"], ["Vladivostok,RU", "Владивосток"],
  ["Barnaul,RU", "Барнаул"], ["Pskov,RU", "Псков"], ["Sochi,RU", "Сочи"], ["Murmansk,RU", "Мурманск"],
];

const state = { city: loadCity(), token: 0 };

function loadCity() {
  try {
    const saved = JSON.parse(localStorage.getItem("wq-city"));
    if (saved && saved.query && saved.name_ru) return saved;
  } catch {}
  return DEFAULT_CITY;
}

function setCity(city) {
  state.city = { query: city.query, name_ru: city.name_ru };
  try {
    localStorage.setItem("wq-city", JSON.stringify(state.city));
  } catch {}
  document.getElementById("city-name").textContent = state.city.name_ru;
  toast(`Город: ${state.city.name_ru}`);
  render();
  document.getElementById("city-button").focus();
}

function parseRoute() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  return [parts[0] || "", parts[1] || ""];
}

async function render() {
  const [route, sub] = parseRoute();
  const page = ROUTES[route] || home;
  const token = ++state.token;
  document.querySelectorAll(".header-nav a[data-route]").forEach((a) => a.classList.toggle("active", a.dataset.route === route));
  document.getElementById("nav").classList.remove("open");
  document.getElementById("menu-button").setAttribute("aria-expanded", "false");
  document.title = page.title ? `${page.title} — windqualify` : "windqualify — экология вашего города";
  const view = document.getElementById("view");
  view.classList.remove("view-enter");
  void view.offsetWidth;
  view.classList.add("view-enter");
  if (!sub) window.scrollTo({ top: 0, behavior: "instant" });
  await page.render({
    city: state.city.query,
    cityName: state.city.name_ru,
    sub,
    view,
    isCurrent: () => token === state.token,
    openCityDialog,
  });
}

const dialog = document.getElementById("city-dialog");
const input = document.getElementById("city-input");
const error = document.getElementById("city-error");
let dialogReturnFocus;

function openCityDialog() {
  dialogReturnFocus = document.activeElement;
  dialog.hidden = false;
  document.getElementById("city-button").setAttribute("aria-expanded", "true");
  error.hidden = true;
  input.value = "";
  document.getElementById("city-suggest").innerHTML = POPULAR.map(([query, name]) =>
    `<button type="button" data-query="${esc(query)}" data-name="${esc(name)}" class="${query === state.city.query ? "on" : ""}">${esc(name)}</button>`).join("");
  setTimeout(() => {
    if (!dialog.hidden) input.focus();
  }, 50);
}

function closeCityDialog() {
  dialog.hidden = true;
  document.getElementById("city-button").setAttribute("aria-expanded", "false");
  if (dialogReturnFocus?.isConnected) dialogReturnFocus.focus();
}

document.getElementById("city-button").addEventListener("click", openCityDialog);
dialog.addEventListener("click", (e) => {
  if (e.target === dialog || e.target.closest("[data-close]")) closeCityDialog();
  const pick = e.target.closest("[data-query]");
  if (pick) {
    closeCityDialog();
    setCity({ query: pick.dataset.query, name_ru: pick.dataset.name });
  }
});
document.addEventListener("keydown", (e) => {
  if (dialog.hidden) return;
  if (e.key === "Escape") {
    closeCityDialog();
    return;
  }
  if (e.key !== "Tab") return;
  const focusable = [...dialog.querySelectorAll("button:not(:disabled), input:not(:disabled), [href], [tabindex]:not([tabindex='-1'])")]
    .filter((element) => !element.hidden);
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault();
    last?.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first?.focus();
  }
});
document.getElementById("city-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const form = e.currentTarget;
  const text = input.value.trim();
  if (!text) {
    error.textContent = "Введите название города.";
    error.hidden = false;
    input.focus();
    return;
  }
  error.hidden = true;
  const button = e.target.querySelector("button");
  button.disabled = true;
  button.textContent = "Ищем…";
  form.setAttribute("aria-busy", "true");
  try {
    const { city } = await api.findCity(text);
    closeCityDialog();
    setCity(city);
  } catch (err) {
    error.textContent = err.message;
    error.hidden = false;
  } finally {
    button.disabled = false;
    button.textContent = "Найти город";
    form.removeAttribute("aria-busy");
  }
});

document.getElementById("menu-button").addEventListener("click", (e) => {
  const nav = document.getElementById("nav");
  const open = nav.classList.toggle("open");
  e.currentTarget.setAttribute("aria-expanded", String(open));
});

document.getElementById("city-name").textContent = state.city.name_ru;
window.addEventListener("hashchange", render);
render();
