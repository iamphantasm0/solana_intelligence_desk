"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { ApiError, apiClient, apiSend } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { useSession } from "./useSignIn";

type Mints = { mints: string[]; max: number };
export const WATCH_MINTS_KEY = ["watchlist", "mints"] as const;

function messageFor(e: unknown): string {
  if (e instanceof ApiError && e.status === 409) return "Your watchlist is full (50 tokens). Remove one first.";
  if (e instanceof ApiError && e.status === 401) return "Connect your wallet to use the watchlist.";
  return "Couldn't update your watchlist. Try again.";
}

/** Star toggle on a token page: adds or removes the token from the signed-in user's watchlist. */
export function WatchButton({ mint }: { mint: string }) {
  const qc = useQueryClient();
  const session = useSession();
  const signedIn = !!session.data;
  const [hint, setHint] = useState<string | null>(null);
  const mints = useQuery({
    queryKey: WATCH_MINTS_KEY,
    queryFn: () => apiClient<Mints>("/api/v1/watchlist/mints"),
    enabled: signedIn,
  });
  const watched = signedIn && !!mints.data?.mints.includes(mint);

  const toggle = useMutation({
    mutationFn: () => apiSend(watched ? "DELETE" : "PUT", `/api/v1/watchlist/${mint}`),
    onSuccess: () => {
      setHint(null);
      void qc.invalidateQueries({ queryKey: ["watchlist"] });
    },
    onError: (e) => setHint(messageFor(e)),
  });

  function onClick() {
    if (!signedIn) return setHint("Connect your wallet to watch tokens.");
    setHint(null);
    toggle.mutate();
  }

  return (
    <div className="relative print:hidden" data-print="hide">
      <button
        type="button"
        onClick={onClick}
        disabled={toggle.isPending}
        aria-pressed={watched}
        aria-label={watched ? "Remove from watchlist" : "Add to watchlist"}
        title={watched ? "Remove from watchlist" : "Add to watchlist"}
        className={cn(
          "inline-flex size-8 items-center justify-center rounded-lg border border-line hover:bg-raised",
          watched ? "text-accent" : "text-muted hover:text-fg",
        )}
      >
        <svg viewBox="0 0 24 24" width="17" height="17" aria-hidden="true" fill={watched ? "currentColor" : "none"} stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round">
          <path d="m12 3 2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z" />
        </svg>
      </button>
      {hint && (
        <p role="alert" className="absolute top-full right-0 z-30 mt-2 w-60 rounded-lg border border-line bg-raised px-3 py-2 text-[13px] text-fg">
          {hint}
        </p>
      )}
    </div>
  );
}
