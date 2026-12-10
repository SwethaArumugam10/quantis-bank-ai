const BASE = import.meta.env.VITE_API_URL ?? (import.meta.env.DEV ? "" : "http://127.0.0.1:8001");
const KEY = "quantis_token";

export const getToken = () => sessionStorage.getItem(KEY);
export const setToken = (t: string | null) =>
  t ? sessionStorage.setItem(KEY, t) : sessionStorage.removeItem(KEY);

export class ApiError extends Error {
  status: number;
  code: string;
  correlationId: string | null;
  constructor(status: number, code: string, message: string, correlationId: string | null) {
    super(message);
    this.status = status;
    this.code = code;
    this.correlationId = correlationId;
  }
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");

  let res: Response;
  try {
    res = await fetch(`${BASE}${path}`, { ...init, headers });
  } catch {
    throw new ApiError(0, "network", "Cannot reach the server. Is the API running?", null);
  }
  const cid = res.headers.get("X-Correlation-ID");
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);

  if (!res.ok) {
    if (res.status === 401 && token) {
      setToken(null);
      window.dispatchEvent(new Event("auth-expired"));
    }
    if (body?.error) throw new ApiError(res.status, body.error.code, body.error.message, cid);
    if (Array.isArray(body?.detail)) {      // FastAPI's own 422 validation shape
      const msg = body.detail
        .map((d: { loc: string[]; msg: string }) => `${d.loc.slice(1).join(".")}: ${d.msg}`)
        .join("; ");
      throw new ApiError(res.status, "validation", msg, cid);
    }
    throw new ApiError(res.status, "error", `Request failed (${res.status})`, cid);
  }
  return body as T;
}

export const api = {
  get: <T>(p: string) => request<T>(p),
  post: <T>(p: string, data?: unknown) =>
    request<T>(p, { method: "POST", body: data === undefined ? undefined : JSON.stringify(data) }),
  login: (username: string, password: string) =>
    request<{ access_token: string }>("/api/v1/auth/login", {
      method: "POST",
      body: new URLSearchParams({ username, password }),   // OAuth2 form, not JSON
    }),
         upload: <T>(p: string, form: FormData) => request<T>(p, { method: "POST", body: form }),

};

/** Returns null instead of throwing for "not found" or "not allowed". */
export async function optional<T>(p: Promise<T>): Promise<T | null> {
  try {
    return await p;
  } catch (e) {
    if (e instanceof ApiError && (e.status === 404 || e.status === 403)) return null;
    throw e;
  }
}

