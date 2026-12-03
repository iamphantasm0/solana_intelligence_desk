import Image from "next/image";
import { cn } from "@/lib/cn";

type Props = { src: string | null | undefined; symbol: string; size?: number; eager?: boolean; className?: string };

/** Token logo with a lettered fallback. Remote images are served as-is (no optimizer). */
export function TokenIcon({ src, symbol, size = 24, eager, className }: Props) {
  if (!src) {
    return (
      <span
        aria-hidden="true"
        style={{ width: size, height: size, fontSize: Math.max(10, Math.round(size * 0.42)) }}
        className={cn(
          "inline-flex shrink-0 items-center justify-center rounded-full bg-raised font-semibold text-muted",
          className,
        )}
      >
        {symbol.slice(0, 1).toUpperCase()}
      </span>
    );
  }
  return (
    <Image
      src={src}
      alt=""
      width={size}
      height={size}
      unoptimized
      loading={eager ? "eager" : "lazy"}
      className={cn("shrink-0 rounded-full bg-raised object-cover", className)}
    />
  );
}
