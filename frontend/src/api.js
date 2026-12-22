const BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

export const save = (tokens) =>
  Object.entries(tokens).forEach(([k, v]) => sessionStorage.setItem(k, v));

export async function api(path, body, method = body ? "POST" : "GET", retry = true) {
  const token = sessionStorage.getItem("access_token");
  const res = await fetch(BASE + path, {
    method,
    headers: { "Content-Type": "application/json", ...(token && { Authorization: `Bearer ${token}` }) },
    body: body && JSON.stringify(body),
  });
  const refresh = sessionStorage.getItem("refresh_token");
  if (res.status === 401 && retry && refresh) {
    try {
      save(await api("/auth/refresh", { token: refresh }, "POST", false));
    } catch {
      sessionStorage.clear();
    }
    return api(path, body, method, false);
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "Check your details and try again.");
  return data;
}