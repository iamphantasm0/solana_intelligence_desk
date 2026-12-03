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
