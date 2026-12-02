import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

type Props = {
  title: string;
  caption?: string;
  aside?: ReactNode;
  children: ReactNode;
  className?: string;
};

export function Panel({ title, caption, aside, children, className }: Props) {
  return (
    <section className={cn("rounded-sm border border-line bg-raised", className)}>
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-4 py-2.5">
        <h2 className="text-[17px] leading-tight">{title}</h2>
        {aside}
      </header>
      <div className="p-4">
        {children}
        {caption && <p className="mt-3 text-xs text-muted">{caption}</p>}
      </div>
    </section>
  );
}

export function PanelSkeleton({ title, rows = 5, className }: { title: string; rows?: number; className?: string }) {
  return (
    <section
      aria-busy="true"
      aria-label={`Loading ${title}`}
      className={cn("rounded-sm border border-line bg-raised", className)}
    >
      <header className="border-b border-line px-4 py-2.5">
        <h2 className="text-[17px] leading-tight text-muted">{title}</h2>
      </header>
      <div className="space-y-2.5 p-4">
        {Array.from({ length: rows }, (_, i) => (
          <div key={i} className="h-6 animate-pulse rounded-sm bg-hover" />
        ))}
      </div>
    </section>
  );
}
