export const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
let timer;
export function toast(message) {
  const box = document.querySelector(".toast");
  box.textContent = message;
  box.hidden = false;
  clearTimeout(timer);
  timer = setTimeout(() => (box.hidden = true), 4500);
}
export async function api(path, body) {
  const form = body instanceof FormData;
  const resp = await fetch(
    path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: {
            "X-Extera": "1",
            ...(!form && { "Content-Type": "application/json" }),
          },
          body: form ? body : JSON.stringify(body),
        },
  );
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok)
    throw new Error(
      data.error ||
        {
          401: "Войдите в Telegram заново",
          403: "Нет доступа",
          429: "Слишком много запросов. Повторите через минуту.",
        }[resp.status] ||
        "Не удалось выполнить запрос",
    );
  return data;
}
