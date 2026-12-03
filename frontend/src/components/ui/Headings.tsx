import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

/** Page title: serif headline with an optional lede and right-hand aside. */
export function PageTitle({
  title,
  lede,
  aside,
  className,
}: {
  title: ReactNode;
  lede?: ReactNode;
  aside?: ReactNode;
  className?: string;
}) {
  return (
    <header className={cn("mt-8 mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3 sm:mt-11", className)}>
      <div className="min-w-0">
        <h1 className="font-serif text-[34px] leading-[1.08] tracking-[-0.01em] sm:text-[44px]">{title}</h1>
        {lede && <p className="mt-2.5 max-w-[72ch] text-[15px] text-muted">{lede}</p>}
      </div>
      {aside && <div className="flex flex-wrap items-center gap-3">{aside}</div>}
    </header>
  );
}

/**
 * Question-led section header: a serif question, the answer in one sentence and a muted
 * note on method. `id` names the heading so the section can be labelled by it.
 */
export function QuestionHeader({
  id,
  question,
  answer,
  note,
  className,
}: {
  id?: string;
  question: ReactNode;
  answer?: ReactNode;
  note?: ReactNode;
  className?: string;
}) {
  return (
    <div className={className}>
      <h2 id={id} className="font-serif text-[28px] leading-[1.12] tracking-[-0.005em] text-balance sm:text-[34px]">
        {question}
      </h2>
      {answer && <p className="mt-2.5 max-w-[66ch] text-[16.5px] leading-normal">{answer}</p>}
      {note && <p className="mt-2.5 max-w-[60ch] text-[13px] text-muted">{note}</p>}
    </div>
  );
}

/** Serif section heading with a short muted note on the right ("Analysis"). */
export function SectionHeader({ id, title, note }: { id?: string; title: ReactNode; note?: ReactNode }) {
  return (
    <div className="mt-14 mb-3.5 flex flex-wrap items-baseline justify-between gap-3">
      <h2 id={id} className="font-serif text-[28px] leading-[1.1] sm:text-[34px]">
        {title}
      </h2>
      {note && <p className="text-[13px] text-muted">{note}</p>}
    </div>
  );
}

/** Small sans band heading ("At a glance") with optional right-hand meta. */
export function BandHeader({ id, title, aside }: { id?: string; title: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
      <h2 id={id} className="text-[15px] font-semibold">
        {title}
      </h2>
      {aside && <div className="text-[12.5px] text-muted">{aside}</div>}
    </div>
  );
}
