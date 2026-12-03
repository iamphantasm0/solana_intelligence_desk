import { cardClass } from "@/components/ui/Card";
import { Statement } from "@/components/reports/Statement";
import type { Statement as StatementT } from "@/lib/api/types";
import { formatAsOf } from "@/lib/format";
import { cn } from "@/lib/cn";

/**
 * "The read": the token's computed statements, each marked Fact or Analysis. The backend
 * supplies the statements; with none, nothing renders, so the page has no placeholder.
 */
export function TheRead({ statements, asOf }: { statements?: StatementT[] | null; asOf?: string | null }) {
  if (!statements || statements.length === 0) return null;
  return (
    <section
      aria-labelledby="read-h"
      className={cn(cardClass, "mb-3 grid gap-x-10 gap-y-5 px-[18px] py-[18px] sm:px-6 sm:py-[22px] lg:grid-cols-[minmax(0,3fr)_minmax(0,9fr)]")}
    >
      <div>
        <h2 id="read-h" className="font-serif text-[28px] leading-[1.1] sm:text-[34px]">
          The read
        </h2>
        <p className="mt-2 max-w-[30ch] text-[13px] text-muted max-lg:max-w-none">
          Each line is computed from the figures on this page.{asOf ? ` Market data at ${formatAsOf(asOf)}.` : ""}
        </p>
      </div>
      <ul className="grid gap-x-8 gap-y-[18px] md:grid-cols-2">
        {statements.map((s, i) => (
          <Statement key={i} statement={s} />
        ))}
      </ul>
    </section>
  );
}
