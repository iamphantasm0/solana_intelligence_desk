import Link from "next/link";
import type { ReactNode } from "react";

/** Full-page message for not-found and error states: what happened and where to go next. */
export function Message({
  title,
  body,
  action,
}: {
  title: string;
  body: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div className="mx-auto max-w-xl py-16 text-center sm:py-24">
      <h1 className="font-serif text-[40px] leading-[1.08]">{title}</h1>
      <p className="mt-3 text-[15px] text-muted">{body}</p>
      <div className="mt-6 flex flex-wrap justify-center gap-3">
        {action ?? (
          <Link href="/discover" className={buttonClass("primary")}>
            Browse tokens
          </Link>
        )}
      </div>
    </div>
  );
}

/** Button styling shared by links and buttons. */
export function buttonClass(variant: "primary" | "secondary" = "secondary"): string {
  return variant === "primary"
    ? "inline-flex h-[38px] items-center rounded-lg bg-accent-fill px-4 font-semibold whitespace-nowrap text-on-accent hover:brightness-110 disabled:cursor-wait disabled:opacity-70"
    : "inline-flex h-[34px] items-center rounded-lg border border-line bg-surface px-3 text-[13px] font-medium whitespace-nowrap text-fg hover:bg-raised";
}
