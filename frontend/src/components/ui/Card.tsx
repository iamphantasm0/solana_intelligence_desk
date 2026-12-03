import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/** Base card surface: flat, one border, 14px radius. */
export const cardClass = "rounded-[14px] border border-line bg-surface";

type Props = {
  /** Card heading (15px, semibold). Omit for a bare card. */
  title?: ReactNode;
  /** Small muted label on the right of the heading row, e.g. "CoinGecko". */
  source?: ReactNode;
  /** Extra content on the right of the heading row (tabs, badges). */
  aside?: ReactNode;
  /** Heading level for the title. */
  level?: 2 | 3;
  /** Element to render: a standalone section, or an article inside a grid. */
  as?: "section" | "article" | "div";
  /** Footer row under a border, e.g. attribution links. */
  footer?: ReactNode;
  /** Remove the body padding (tables that run edge to edge). */
  flush?: boolean;
  id?: string;
  className?: string;
  bodyClassName?: string;
  children?: ReactNode;
};

export function Card({
  title,
  source,
  aside,
  level = 2,
  as: Tag = "section",
  footer,
  flush = false,
  id,
  className,
  bodyClassName,
  children,
}: Props) {
  const H = level === 2 ? "h2" : "h3";
  const headed = title != null || source != null || aside != null;
  const headingId = id ? `${id}-h` : undefined;
  return (
    <Tag id={id} aria-labelledby={title != null ? headingId : undefined} className={cn(cardClass, "flex flex-col", className)}>
      {headed && (
        <div className={cn("flex flex-wrap items-center justify-between gap-x-3 gap-y-2 px-[18px] pt-4", flush ? "pb-3" : "pb-0")}>
          {title != null && (
            <H id={headingId} className="text-[15px] leading-snug font-semibold">
              {title}
            </H>
          )}
          {(source != null || aside != null) && (
            <div className="ml-auto flex flex-wrap items-center gap-3">
              {source != null && <span className="text-xs whitespace-nowrap text-muted">{source}</span>}
              {aside}
            </div>
          )}
        </div>
      )}
      <div className={cn("min-w-0 flex-1", !flush && "px-[18px] pt-3 pb-[18px]", bodyClassName)}>{children}</div>
      {footer && (
        <div className="flex flex-wrap items-center justify-between gap-x-[22px] gap-y-1.5 border-t border-line px-5 py-3 text-[12.5px] text-muted">
          {footer}
        </div>
      )}
    </Tag>
  );
}

/** Loading placeholder with the same frame as a Card. */
export function CardSkeleton({ title, rows = 5, className }: { title: string; rows?: number; className?: string }) {
  return (
    <section aria-busy="true" aria-label={`Loading ${title}`} className={cn(cardClass, "px-[18px] py-4", className)}>
      <h2 className="text-[15px] font-semibold text-muted">{title}</h2>
      <div className="mt-3 space-y-2.5">
        {Array.from({ length: rows }, (_, i) => (
          <div key={i} className="h-6 animate-pulse rounded-md bg-raised motion-reduce:animate-none" />
        ))}
      </div>
    </section>
  );
}
