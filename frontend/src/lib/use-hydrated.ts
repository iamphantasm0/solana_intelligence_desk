import { useSyncExternalStore } from "react";

const noop = () => () => {};

/**
 * False during SSR and the hydration render, true after. Client-only data (a warm query
 * cache) must wait for it, so the first client render matches the server HTML.
 */
export function useHydrated(): boolean {
  return useSyncExternalStore(
    noop,
    () => true,
    () => false,
  );
}
