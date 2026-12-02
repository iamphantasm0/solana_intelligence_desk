"use client";

import { useState } from "react";

export function CopyButton({ value, label = "Copy mint address" }: { value: string; label?: string }) {
  const [done, setDone] = useState(false);
  return (
    <button
      type="button"
      aria-label={label}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value);
          setDone(true);
          setTimeout(() => setDone(false), 1500);
        } catch {
          /* clipboard unavailable */
        }
      }}
      className="rounded-sm border border-line px-1.5 py-px text-[11px] text-muted hover:bg-hover hover:text-fg"
    >
      {done ? "Copied" : "Copy"}
    </button>
  );
}
