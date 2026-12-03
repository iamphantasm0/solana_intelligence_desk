import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/** Neutral flag with a hollow diamond: "Stale", "Thin market". Never colour alone. */
export function Flag({ children, className, title }: { children: ReactNode; className?: string; title?: string }) {
  return (
    <span
      title={title}
      className={cn(
        "inline-flex items-center gap-[5px] rounded-md border border-line bg-raised px-2 py-px text-xs whitespace-nowrap text-fg",
        className,
      )}
    >
      <span aria-hidden="true" className="size-1.5 rotate-45 rounded-[1px] border-[1.5px] border-muted" />
      {children}
    </span>
  );
}
