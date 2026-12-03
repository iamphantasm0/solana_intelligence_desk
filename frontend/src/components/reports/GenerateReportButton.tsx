"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

function messageFor(status: number): string {
  if (status === 429) return "Report limit reached — try again later.";
  if (status === 503) return "Market data is temporarily unavailable, so a report can't be built right now.";
  return "Couldn't create the report.";
}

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
    <div className="flex flex-wrap items-center gap-3 print:hidden" data-print="hide">
      <button
        type="button"
        onClick={onClick}
        disabled={pending}
        aria-busy={pending}
        className="rounded-sm border border-accent/60 bg-accent-soft px-3 py-1.5 text-[13px] font-medium text-accent hover:bg-hover disabled:cursor-wait disabled:opacity-70"
      >
        {pending ? "Building report…" : "Generate research report"}
      </button>
      {error && (
        <p role="alert" className="text-[13px] text-neg">
          {error}
        </p>
      )}
    </div>
  );
}
