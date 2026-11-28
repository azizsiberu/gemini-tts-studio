import type { ApiError } from "./types";

export class ApiRequestError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function api<T>(path: string, init: RequestInit = {}, headers: Record<string, string> = {}): Promise<T> {
  const response = await fetch(path, {
    credentials: "include",
    ...init,
    headers: {
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      ...headers,
      ...(init.headers || {}),
    },
  });
  const text = await response.text();
  let data: unknown = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      if (!response.ok) {
        throw new ApiRequestError(response.status, "request_failed", `Server merespons status ${response.status}.`);
      }
      throw new ApiRequestError(response.status, "invalid_response", "Format respons server tidak valid.");
    }
  }
  if (!response.ok) {
    const err = data as ApiError | null;
    throw new ApiRequestError(
      response.status,
      err?.error?.code || "request_failed",
      err?.error?.message || "Permintaan gagal diproses.",
    );
  }
  return data as T;
}
