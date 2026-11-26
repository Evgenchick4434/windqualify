async function request(url) {
  let response;
  try {
    response = await fetch(url, { headers: { Accept: "application/json" } });
  } catch {
    throw new Error("Сервер недоступен. Проверьте, что сайт запущен, и обновите страницу.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.error || `Ошибка сервера (${response.status})`);
  return body;
}

const q = (city, refresh) => `city=${encodeURIComponent(city)}${refresh ? "&refresh=1" : ""}`;

export const section = (name, city, refresh = false) => request(`/api/section/${name}?${q(city, refresh)}`);
export const advice = (topic, city, refresh = false) => request(`/api/advice/${topic}?${q(city, refresh)}`);
export const links = (city) => request(`/api/links?${q(city)}`);
export const findCity = (text) => request(`/api/city?q=${encodeURIComponent(text)}`);
