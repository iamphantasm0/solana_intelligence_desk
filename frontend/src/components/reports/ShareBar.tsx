"use client";

import { useEffect, useRef, useState } from "react";
import { buttonClass } from "@/components/ui/Message";

const btn = buttonClass("secondary");

export function ShareBar({ path, title }: { path: string; title: string }) {
  const [copied, setCopied] = useState(false);
  const [fallback, setFallback] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const abs = () => `${window.location.origin}${path}`;
  const intent = (url: string) =>
    `https://twitter.com/intent/tweet?text=${encodeURIComponent(title)}&url=${encodeURIComponent(url)}`;
  const xLink = useRef<HTMLAnchorElement>(null);
  // The origin is only known in the browser: set the absolute href on the DOM node after mount.
  useEffect(() => {
    if (xLink.current) xLink.current.href = intent(`${window.location.origin}${path}`);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [path, title]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(abs());
      setCopied(true);
      setFallback(false);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setFallback(true);
      setTimeout(() => input.current?.select(), 0);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2 print:hidden" data-print="hide" aria-label="Share this report" role="group">
      <button type="button" onClick={copy} className={btn}>
        {copied ? "Copied" : "Copy link"}
      </button>
      <a
        ref={xLink}
        href={intent(path)}
        target="_blank"
        rel="noopener noreferrer"
        className={btn}
      >
        Share on X
      </a>
      <button type="button" onClick={() => window.print()} className={btn}>
        Print
      </button>
      {fallback && (
        <input
          ref={input}
          readOnly
          aria-label="Report link"
          value={abs()}
          onFocus={(e) => e.currentTarget.select()}
          className="h-[34px] min-w-64 rounded-lg border border-line bg-surface px-2.5 text-[13px]"
        />
      )}
      <span role="status" className="sr-only">
        {copied ? "Link copied" : ""}
      </span>
    </div>
  );
}
