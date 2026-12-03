"use client";

import { useId, useState } from "react";

/** Chips shown before the "+N more" toggle, so a long CoinGecko list keeps "The read" in view. */
export const VISIBLE_CATEGORIES = 5;

export function CategoryChips({ categories }: { categories: string[] }) {
  const [open, setOpen] = useState(false);
  const id = useId();
  const hidden = categories.length - VISIBLE_CATEGORIES;
  const shown = open || hidden <= 0 ? categories : categories.slice(0, VISIBLE_CATEGORIES);
  if (categories.length === 0) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <ul id={id} className="flex flex-wrap gap-1.5" aria-label="Categories">
        {shown.map((c) => (
          <li key={c} className="rounded-full border border-line px-2.5 py-0.5 text-xs text-muted">
            {c}
          </li>
        ))}
      </ul>
      {hidden > 0 && (
        <button
          type="button"
          aria-expanded={open}
          aria-controls={id}
          onClick={() => setOpen((o) => !o)}
          className="rounded-full px-2 py-0.5 text-xs text-muted underline-offset-2 hover:text-fg hover:underline focus-visible:outline-2 focus-visible:outline-accent"
        >
          {open ? "Show fewer" : `+${hidden} more`}
        </button>
      )}
    </div>
  );
}
