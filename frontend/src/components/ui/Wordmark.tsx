import Link from "next/link";

/**
 * Ring mark: a lens ring wearing the Solana gradient. With the overview hairline,
 * the only place the gradient appears.
 */
export function RingMark({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 20 20" aria-hidden="true" focusable="false" className="flex-none">
      <defs>
        <linearGradient id="sid-ring" x1="0" y1="1" x2="1" y2="0">
          <stop offset="0" stopColor="#9945FF" />
          <stop offset=".55" stopColor="#64A8F2" />
          <stop offset="1" stopColor="#14F195" />
        </linearGradient>
      </defs>
      <circle cx="10" cy="10" r="7.5" fill="none" stroke="url(#sid-ring)" strokeWidth="2.5" />
      <circle cx="10" cy="10" r="2.2" fill="currentColor" />
    </svg>
  );
}

export function Wordmark() {
  return (
    <Link
      href="/"
      aria-label="Solana Intelligence Desk, home"
      className="inline-flex items-center gap-2.5 text-[15px] font-semibold tracking-[-0.01em] whitespace-nowrap"
    >
      <RingMark />
      <span className="hidden sm:inline">Solana Intelligence Desk</span>
      <span className="sm:hidden">SID</span>
    </Link>
  );
}
