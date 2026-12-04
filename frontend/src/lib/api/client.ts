export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Browser fetcher for relative `/api/v1/...` paths. Throws ApiError on failure (for TanStack Query). */
export async function apiClient<T>(
  path: string,
  init?: { signal?: AbortSignal },
): Promise<T> {
  if (!path.startsWith("/api/")) throw new Error("apiClient expects a /api/ path");
  const res = await fetch(path, {
    headers: { Accept: "application/json" },
    signal: init?.signal,
  });
  if (!res.ok) {
    let msg = `http_${res.status}`;
    try {
      const b = await res.json();
      if (typeof b?.error === "string") msg = b.error;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

/**
 * Same-origin mutation (`POST`/`PUT`/`DELETE`) on a `/api/` path with the session cookie.
 * Resolves to the parsed JSON body (`undefined` for 204) and throws ApiError carrying the
 * API's `error` code as its message otherwise.
 */
export async function apiSend<T = undefined>(
  method: "POST" | "PUT" | "DELETE",
  path: string,
  body?: unknown,
): Promise<T> {
  if (!path.startsWith("/api/")) throw new Error("apiSend expects a /api/ path");
  const res = await fetch(path, {
    method,
    credentials: "same-origin",
    headers: {
      Accept: "application/json",
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
    },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!res.ok) {
    let msg = `http_${res.status}`;
    try {
      const b = await res.json();
      if (typeof b?.error === "string") msg = b.error;
    } catch {
      /* ignore */
    }
    throw new ApiError(res.status, msg);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
