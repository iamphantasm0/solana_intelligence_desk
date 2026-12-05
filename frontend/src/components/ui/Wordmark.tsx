import Link from "next/link";

/** SID "Signal ring" mark (public/brand/sid/sid-mark.svg). Decorative: the wordmark text names the site. */
export function RingMark({ size = 20 }: { size?: number }) {
  return (
    // eslint-disable-next-line @next/next/no-img-element -- a static SVG; next/image adds nothing
    <img src="/brand/sid/sid-mark.svg" alt="" aria-hidden="true" width={size} height={size} data-testid="sid-mark" className="flex-none" />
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
