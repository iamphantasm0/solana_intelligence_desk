"use client";

import { useEffect, useId, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { apiClient } from "@/lib/api/client";
import type { SearchResults } from "@/lib/api/types";
import { formatDex, formatUsd, shortAddress } from "@/lib/format";

const DEBOUNCE_MS = 250;
const BASE58_ADDRESS = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;

type Item = { href: string; key: string; primary: string; secondary: string };

function toItems(r: SearchResults): Item[] {
  const tokens = r.tokens.map((t) => ({
    href: `/token/${t.mint}`,
    key: `t:${t.mint}`,
    primary: `${t.symbol}, ${t.name}`,
    secondary: shortAddress(t.mint),
  }));
  const pools = r.pools.map((p) => ({
    href: `/pool/${p.address}`,
    key: `p:${p.address}`,
    primary: p.name ?? shortAddress(p.address),
    secondary: `${formatDex(p.dex) ?? "pool"} · ${formatUsd(p.reserve_usd)}`,
  }));
  return [...tokens, ...pools];
}

export function SearchBox() {
  const router = useRouter();
  const listId = useId();
  const [q, setQ] = useState("");
  const [items, setItems] = useState<Item[]>([]);
  const [groups, setGroups] = useState<{ tokens: number; pools: number }>({ tokens: 0, pools: 0 });
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const [status, setStatus] = useState<"idle" | "loading" | "error">("idle");
  const rootRef = useRef<HTMLDivElement>(null);

  const query = q.trim();
  const searchable = query.length >= 2 && query.length <= 64;

  useEffect(() => {
    if (!searchable) return;
    const ctrl = new AbortController();
    const timer = setTimeout(async () => {
      setStatus("loading");
      try {
        const res = await apiClient<SearchResults>(
          `/api/v1/search?q=${encodeURIComponent(query)}`,
          { signal: ctrl.signal },
        );
        setItems(toItems(res));
        setGroups({ tokens: res.tokens.length, pools: res.pools.length });
        setActive(-1);
        setStatus("idle");
        setOpen(true);
      } catch (e) {
        if ((e as Error).name === "AbortError") return;
        setItems([]);
        setStatus("error");
        setOpen(true);
      }
    }, DEBOUNCE_MS);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [query, searchable]);

  useEffect(() => {
    function onDoc(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  function go(href: string) {
    setOpen(false);
    setQ("");
    router.push(href);
  }

  function onKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setOpen(true);
      setActive((a) => (items.length ? (a + 1) % items.length : -1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => (items.length ? (a <= 0 ? items.length - 1 : a - 1) : -1));
    } else if (e.key === "Escape") {
      setOpen(false);
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (open && active >= 0 && items[active]) go(items[active].href);
      else if (BASE58_ADDRESS.test(query)) go(`/token/${query}`);
      else if (open && items.length > 0) go(items[0].href);
    }
  }

  const showList = open && searchable;
  const activeId = active >= 0 ? `${listId}-opt-${active}` : undefined;

  return (
    <div ref={rootRef} className="relative w-full min-w-0 max-w-[280px] xl:w-[200px]">
      <label
        htmlFor={`${listId}-input`}
        className="flex h-[38px] items-center gap-2 rounded-lg border border-line bg-surface px-3 text-muted focus-within:border-accent focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-accent"
      >
        <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true" className="flex-none">
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5" />
        </svg>
        <span className="sr-only">Search tokens and pools</span>
        <input
          id={`${listId}-input`}
          type="search"
          role="combobox"
          aria-expanded={showList}
          aria-controls={listId}
          aria-autocomplete="list"
          aria-activedescendant={activeId}
          autoComplete="off"
          spellCheck={false}
          placeholder="Search token or mint"
          value={q}
          onChange={(e) => {
            setQ(e.target.value);
            setOpen(true);
          }}
          onFocus={() => setOpen(true)}
          onKeyDown={onKeyDown}
          className="min-w-0 flex-1 bg-transparent text-[13px] text-fg outline-none placeholder:text-muted"
        />
      </label>
      {showList && (
        <ul
          id={listId}
          role="listbox"
          aria-label="Search results"
          className="z-30 mt-1 max-h-80 overflow-auto rounded-[10px] border border-line bg-raised py-1 max-sm:fixed max-sm:inset-x-4 max-sm:top-[54px] sm:absolute sm:top-full sm:right-0 sm:w-[min(26rem,calc(100vw-2rem))]"
        >
          {status === "error" && (
            <li className="px-3 py-2 text-xs text-muted" role="presentation">
              Search is temporarily unavailable
            </li>
          )}
          {status !== "error" && items.length === 0 && status === "idle" && (
            <li className="px-3 py-2 text-xs text-muted" role="presentation">
              No matches
            </li>
          )}
          {items.map((it, i) => (
            <li
              key={it.key}
              id={`${listId}-opt-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(e) => {
                e.preventDefault();
                go(it.href);
              }}
              className={`flex cursor-pointer items-baseline justify-between gap-3 px-3 py-2 text-[13px] ${
                i === active ? "bg-line" : ""
              }`}
            >
              <span className="truncate">
                <span className="mr-2 text-[11px] text-muted">{i < groups.tokens ? "Token" : "Pool"}</span>
                {it.primary}
              </span>
              <span className="num shrink-0 text-xs text-muted">{it.secondary}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
