"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { GenerateReportButton } from "@/components/reports/GenerateReportButton";
import { buttonClass } from "@/components/ui/Message";
import { BASE58_MINT } from "@/lib/chart-range";
import { cn } from "@/lib/cn";

const NAV = [
  { href: "/", label: "Overview" },
  { href: "/discover", label: "Discover" },
  { href: "/reports", label: "Reports" },
  { href: "/methodology", label: "Methodology" },
];

function isCurrent(pathname: string, href: string): boolean {
  if (href === "/") return pathname === "/";
  if (href === "/discover") return pathname.startsWith("/discover") || pathname.startsWith("/token") || pathname.startsWith("/pool");
  return pathname.startsWith(href);
}

export function MainNav() {
  const pathname = usePathname() ?? "/";
  return (
    <nav
      aria-label="Main"
      className="order-last -mx-3 flex w-[calc(100%+1.5rem)] gap-0.5 overflow-x-auto pb-2.5 xl:order-none xl:mx-0 xl:w-auto xl:pb-0"
    >
      {NAV.map((n) => {
        const current = isCurrent(pathname, n.href);
        return (
          <Link
            key={n.href}
            href={n.href}
            aria-current={current ? "page" : undefined}
            className={cn(
              "rounded-lg px-3 py-[7px] font-medium whitespace-nowrap",
              current ? "bg-raised text-fg" : "text-muted hover:text-fg",
            )}
          >
            {n.label}
          </Link>
        );
      })}
    </nav>
  );
}

/** The primary action follows the page: build a report on a token page, otherwise browse tokens. */
export function HeaderCta() {
  const pathname = usePathname() ?? "/";
  const m = pathname.match(/^\/token\/([^/]+)$/);
  if (m && BASE58_MINT.test(m[1])) return <GenerateReportButton mint={m[1]} />;
  return (
    <Link href="/discover" className={cn(buttonClass("primary"), "max-sm:px-3 max-sm:text-[13px]")}>
      Discover tokens
    </Link>
  );
}
