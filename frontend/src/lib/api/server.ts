import "server-only";
import { headers } from "next/headers";

export type ApiResult<T> =
  | { ok: true; data: T }
  | { ok: false; status: number; error: string };

const BASE = process.env.INTERNAL_API_URL ?? "http://127.0.0.1:8310";

async function clientIp(): Promise<string | null> {
  try {
    const h = await headers();
    const fwd = h.get("x-forwarded-for")?.split(",")[0]?.trim();
    return fwd || h.get("x-real-ip")?.trim() || null;
  } catch {
    return null; // outside a request scope (e.g. build time)
  }
}

/**
 * Server-side fetch of the backend API. Never throws on HTTP errors.
 * Forwards the visitor IP as X-Forwarded-For so per-IP rate limits apply per visitor.
 */
export async function apiServer<T>(
  path: string,
  opts: { revalidate?: number } = {},
): Promise<ApiResult<T>> {
  const revalidate = opts.revalidate ?? 30;
  const ip = await clientIp();
  const reqHeaders: Record<string, string> = { Accept: "application/json" };
  if (ip) reqHeaders["X-Forwarded-For"] = ip;
  try {
    const res = await fetch(`${BASE}${path}`, {
      headers: reqHeaders,
      next: { revalidate },
    });
    if (!res.ok) {
      let error = `http_${res.status}`;
      try {
        const body = await res.json();
        const code = body?.error ?? body?.detail?.error ?? body?.code;
        if (typeof code === "string") error = code;
      } catch {
        /* non-JSON body */
      }
      return { ok: false, status: res.status, error };
    }
    return { ok: true, data: (await res.json()) as T };
  } catch {
    return { ok: false, status: 503, error: "upstream_unavailable" };
  }
}
