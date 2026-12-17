// One place that knows where the two backends live and how to talk to them.
//
//   API_URL   FastAPI  (settings, contacts, memory, learned style)   default http://localhost:8000
//   NODE_URL  Fastify  (WhatsApp session: status, QR, logout)        default http://localhost:3001
//
// Change them with NEXT_PUBLIC_API_URL / NEXT_PUBLIC_NODE_URL in Frontend/web_app/.env.local.
// (NEXT_PUBLIC_* values are inlined when Next builds the page, so restart `next dev` after changing them.)

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");
export const NODE_URL = (process.env.NEXT_PUBLIC_NODE_URL ?? "http://localhost:3001").replace(/\/+$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

type Options = { method?: string; json?: unknown; signal?: AbortSignal };

function messageFrom(body: unknown, status: number): string {
  const b = body as { detail?: unknown; message?: unknown } | null;
  const detail = b?.detail ?? b?.message;
  if (typeof detail === "string" && detail) return detail;
  if (Array.isArray(detail)) {
    const parts = detail.map((d) => (d && typeof d === "object" && "msg" in d ? String((d as { msg: unknown }).msg) : "")).filter(Boolean);
    if (parts.length) return parts.join("; ");
  }
  return `Request failed (${status})`;
}

async function request<T>(base: string, path: string, { method = "GET", json, signal }: Options = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${base}${path}`, {
      method,
      credentials: "include",
      signal,
      headers: json !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: json !== undefined ? JSON.stringify(json) : undefined,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new ApiError("Cannot reach the server. Is it running?", 0);
  }
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    throw new ApiError(res.status === 401 ? "You are logged out. Please sign in again." : messageFrom(body, res.status), res.status);
  }
  return body as T;
}

function client(base: string) {
  return {
    get: <T>(path: string, signal?: AbortSignal) => request<T>(base, path, { signal }),
    post: <T>(path: string, json?: unknown) => request<T>(base, path, { method: "POST", json: json ?? {} }),
    patch: <T>(path: string, json: unknown) => request<T>(base, path, { method: "PATCH", json }),
    del: <T>(path: string) => request<T>(base, path, { method: "DELETE" }),
  };
}

export const py = client(API_URL);
export const node = client(NODE_URL);

export function qs(params: Record<string, string | number | boolean | undefined | null>): string {
  const entries = Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "");
  return entries.length ? "?" + entries.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&") : "";
}

export function errorText(err: unknown, fallback = "Something went wrong"): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

// ---------------------------------------------------------------- small display helpers

export function timeAgo(iso?: string | null): string {
  if (!iso) return "";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "";
  const s = Math.max(0, (Date.now() - then) / 1000);
  if (s < 60) return "now";
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  if (s < 86400 * 7) return `${Math.floor(s / 86400)}d`;
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

/** timeAgo() as a phrase: "just now", "5m ago", "3d ago", "on 3 Dec". */
export function agoPhrase(iso?: string | null): string {
  const t = timeAgo(iso);
  if (!t) return "";
  if (t === "now") return "just now";
  return /^\d+[mhd]$/.test(t) ? `${t} ago` : `on ${t}`;
}

/** "919876543210" -> "+91 98765 43210". Other lengths are grouped loosely. */
export function prettyNumber(number: string): string {
  const d = number.replace(/\D/g, "");
  if (d.length === 12 && d.startsWith("91")) return `+91 ${d.slice(2, 7)} ${d.slice(7)}`;
  if (d.length >= 8) return `+${d.slice(0, d.length - 10 > 0 ? d.length - 10 : 1)} ${d.slice(-10, -5)} ${d.slice(-5)}`;
  return number;
}

export function displayName(name: string | undefined | null, number: string): string {
  return name && name.trim() ? name.trim() : prettyNumber(number);
}

export function initials(name: string | undefined | null, number: string): string {
  const clean = (name ?? "").replace(/[^\p{L}\p{N}\s]/gu, "").trim();
  if (!clean) return number.slice(-2);
  const parts = clean.split(/\s+/);
  return (parts.length > 1 ? parts[0][0] + parts[1][0] : parts[0].slice(0, 2)).toUpperCase();
}

/** A stable colour per contact, so the same person always has the same avatar. */
export function avatarHue(seed: string): number {
  let h = 0;
  for (let i = 0; i < seed.length; i++) h = (h * 31 + seed.charCodeAt(i)) % 360;
  return h;
}
