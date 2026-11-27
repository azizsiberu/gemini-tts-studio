import { ApiError } from "./types";

export async function api<T>(path: string, init: RequestInit = {}, headers: Record<string, string> = {}): Promise<T> {
  const response = await fetch(path, {
    ...init,
    headers: {
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...headers,
      ...(init.headers || {}),
    },
  });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const code = data?.error?.code || "invalid_request";
    const message = data?.error?.message || "Permintaan gagal.";
    throw new ApiError(response.status, code, message);
  }
  return data as T;
}
