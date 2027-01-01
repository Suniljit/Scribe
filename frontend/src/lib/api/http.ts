export const API_BASE = import.meta.env.VITE_API_BASE ?? "http://127.0.0.1:8001";

export async function send(path: string, init?: RequestInit): Promise<Response> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail.detail ?? `Request failed: ${res.status}`);
  }
  return res;
}

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  return (await send(path, init)).json();
}
