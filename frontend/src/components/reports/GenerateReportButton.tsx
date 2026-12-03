"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { buttonClass } from "@/components/ui/Message";
import { cn } from "@/lib/cn";

function messageFor(status: number): string {
  if (status === 429) return "Report limit reached — try again later.";
  if (status === 503) return "Market data is temporarily unavailable, so a report can't be built right now.";
  return "Couldn't create the report.";
}

/** Primary action on a token page: builds an immutable report and opens it. */
export function GenerateReportButton({ mint }: { mint: string }) {
  const router = useRouter();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function onClick() {
    setPending(true);
    setError(null);
    try {
      const res = await fetch(`/api/v1/reports/token/${mint}`, {
        method: "POST",
        credentials: "same-origin",
        headers: { Accept: "application/json" },
      });
      if (res.status === 201) {
        const body = (await res.json()) as { slug: string };
        router.push(`/reports/${body.slug}`);
        return; // stay pending while navigating
      }
      setError(messageFor(res.status));
    } catch {
      setError(messageFor(0));
    }
    setPending(false);
  }

  return (
    <div className="relative print:hidden" data-print="hide">
      <button
        type="button"
        onClick={onClick}
        disabled={pending}
        aria-busy={pending}
        className={cn(buttonClass("primary"), "max-sm:px-3 max-sm:text-[13px]")}
      >
        {pending ? "Building report…" : "Generate report"}
      </button>
      {error && (
        <p
          role="alert"
          className="absolute top-full right-0 z-30 mt-2 w-64 rounded-lg border border-line bg-raised px-3 py-2 text-[13px] text-fg"
        >
          {error}
        </p>
      )}
    </div>
  );
}
