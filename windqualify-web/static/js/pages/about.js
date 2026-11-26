import { esc, icon, mountPage, refreshControl } from "../ui.js";

async function loadPlaces(force) {
  const response = await fetch(`/static/data/places.json${force ? `?t=${Date.now()}` : ""}`, { cache: force ? "reload" : "default" });
  if (!response.ok) throw new Error("Не удалось загрузить список мест");
  return response.json();
}

const stats = [
  ["48", "участников опроса об экологической информированности"],
  ["12", "регионов России представлены в ответах"],
];

const features = [
  ["airwave", "Качество воздуха", "Индекс US AQI, вещества в долях от ПДК и откуда, скорее всего, берётся загрязнение."],
  ["thermostat", "Погода", "По часам и на неделю, туман, гололёд, заморозки и застой воздуха."],
  ["park", "Сад и огород", "Какие деревья сажать, в какие дни и когда можно опрыскивать растения."],
  ["waves", "Вода", "Температура поверхности моря и расчётная оценка условий для купания."],
  ["local_fire_department", "Пожары и пыльца", "Пожароопасность по Нестерову, пыльца и перепады давления."],
  ["lightbulb", "Пояснения", "Краткий текстовый разбор показателей на основе доступных данных."],
];

export default {
  title: "О проекте",
  async render(ctx) {
    const head = `<nav class="crumbs" aria-label="Навигация"><a href="#/">Главная</a><span>/</span><span>О проекте</span></nav>
      <section class="about-hero">
        <div>
          <h1>Погода и экологические данные города</h1>
          <p>windqualify собирает прогноз погоды, оценку качества воздуха и связанные с погодой риски. Сейчас основной интерфейс проекта — этот сайт.</p>
          <div class="card-actions">
            <a class="btn btn-accent" href="#/">Открыть сводку</a>
            <a class="btn btn-light" href="#/about/places">Места выступлений</a>
          </div>
        </div>
      </section>
      <div class="page-head mt-l"><h2>Исследование</h2>${refreshControl()}</div>`;
    await mountPage(ctx, {
      head,
      skeletonHeights: [160, 360],
      load: async (force) => {
        const places = await loadPlaces(force);
        const html = `<div class="project-facts">${stats.map(([value, label]) => `<div class="stat reveal"><b>${value}</b><span>${label}</span></div>`).join("")}</div>
          <section class="grid grid-2 mt-l">
            <div class="card reveal"><h2>Цель проекта</h2>
              <p class="body-copy">Перед разработкой я провёл опрос об экологической информированности в регионах России. Ответы собраны в декабре 2025 и январе 2026 года через Google Forms.</p>
              <ul class="list">
                <li>${icon("campaign")}<span>Показывать данные и прогнозы для выбранного города на одной странице.</span></li>
                <li>${icon("calculate")}<span>Объяснять расчётные показатели и указывать их источники.</span></li>
                <li>${icon("warning")}<span>Отделять модельную оценку от измерений наземных станций.</span></li>
              </ul></div>
            <div class="card reveal"><h2>Разделы сайта</h2><div class="stack mt">${features.map(([ico, t, d]) =>
              `<div class="rec"><span class="ico">${icon(ico)}</span><div><b>${t}</b><p>${d}</p></div></div>`).join("")}</div></div>
          </section>
          <section class="mt-l"><div class="section-title"><h2>Результаты опроса</h2></div>
            <div class="grid grid-2">
              <figure class="figure reveal"><img src="/static/img/research-geography.png" alt="Карта регионов России, жители которых участвовали в исследовании" loading="lazy"><figcaption>Откуда были участники опроса</figcaption></figure>
              <figure class="figure reveal"><img src="/static/img/research-interest.png" alt="Карта интереса к экологической повестке по регионам, шкала от 1 до 10" loading="lazy"><figcaption>Насколько интересна экология, по самооценке от 1 до 10</figcaption></figure>
            </div></section>
          <section class="mt-l" id="places"><div class="section-title"><h2>Где я выступал</h2></div>
            <div class="timeline">${places.map((p) => `<div class="card tl-item reveal">
              <span class="when">${esc(p.when)}${p.place ? `, ${esc(p.place)}` : ""}</span>
              <h3>${esc(p.title)}</h3>${p.details ? `<p>${esc(p.details)}</p>` : ""}</div>`).join("")}</div></section>
          <section class="grid grid-2 mt-l">
            <div class="card reveal"><h2>Как устроен</h2><ul class="list">
              <li>${icon("hub")}<span>Сервер на Python принимает запрос города, получает сведения от погодных API и собирает ответ для раздела сайта.</span></li>
              <li>${icon("cloud")}<span>OpenWeather предоставляет текущие условия и загрязнение; Open-Meteo — почасовой прогноз, морские данные и модель пыльцы CAMS.</span></li>
              <li>${icon("calculate")}<span>В расчётах используются US AQI (EPA), предельно допустимые концентрации по СанПиН 1.2.3685-21, показатель Нестерова и точка росы.</span></li>
              <li>${icon("location_on")}<span>Сводка привязана к координатам города. Она не является показанием локальной измерительной станции.</span></li>
              <li>${icon("lightbulb")}<span>Дополнительные текстовые пояснения запрашиваются через OpenRouter; основные значения доступны и без них.</span></li>
            </ul></div>
            <div class="card reveal"><h2>Автор</h2>
              <div class="rec mt"><span class="ico">${icon("person")}</span><div><b>Евгений Зарубин</b><p>Автор и разработчик проекта, МАОУ лицей № 49, г. Калининград.</p></div></div>
            </div>
          </section>`;
        return { html, time: null };
      },
    });
  },
};
