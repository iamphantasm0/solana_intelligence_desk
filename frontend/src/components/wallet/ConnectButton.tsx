"use client";

import type { Wallet } from "@wallet-standard/base";
import { useState } from "react";
import { buttonClass } from "@/components/ui/Message";
import { cn } from "@/lib/cn";
import { shortAddress } from "@/lib/format";
import { useWallets } from "./WalletProviders";
import { useSession, useSignIn, useSignOut } from "./useSignIn";

const POPOVER =
  "absolute top-full right-0 z-30 mt-2 w-64 rounded-lg border border-line bg-raised px-3 py-2 text-[13px] text-fg shadow-lg";

/** Header action: sign in with a Solana wallet (Wallet Standard), or show the signed-in address and sign out. */
export function ConnectButton() {
  const wallets = useWallets();
  const session = useSession();
  const { signIn, pending, error, reset } = useSignIn();
  const signOut = useSignOut();
  const [open, setOpen] = useState(false);
  const user = session.data;

  function start(wallet: Wallet) {
    setOpen(false);
    signIn(wallet);
  }

  function onConnect() {
    reset();
    if (wallets.length === 1) return start(wallets[0]);
    setOpen((o) => !o);
  }

  const button = "max-sm:px-2.5 max-sm:text-[12.5px]";

  if (user) {
    return (
      <div className="relative print:hidden" data-print="hide">
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          aria-expanded={open}
          aria-haspopup="menu"
          aria-label={`Wallet ${user.address}`}
          title={user.address}
          className={cn(buttonClass("secondary"), button, "num")}
        >
          {shortAddress(user.address, 4, 4)}
        </button>
        {open && (
          <div role="menu" className={POPOVER}>
            <button
              type="button"
              role="menuitem"
              disabled={signOut.isPending}
              onClick={() => {
                setOpen(false);
                signOut.mutate();
              }}
              className="w-full rounded-md px-2 py-1.5 text-left hover:bg-surface"
            >
              Sign out
            </button>
          </div>
        )}
      </div>
    );
  }

  return (
    <div className="relative print:hidden" data-print="hide">
      <button
        type="button"
        onClick={onConnect}
        disabled={pending}
        aria-busy={pending}
        aria-haspopup={wallets.length > 1 ? "listbox" : undefined}
        aria-expanded={wallets.length > 1 ? open : undefined}
        className={cn(buttonClass("secondary"), button)}
      >
        {pending ? "Check your wallet…" : "Connect wallet"}
      </button>
      {open && wallets.length === 0 && (
        <p role="status" className={POPOVER}>
          No Solana wallet found. Install Phantom, Solflare or Backpack, then reload.
        </p>
      )}
      {open && wallets.length > 1 && (
        <ul role="listbox" aria-label="Choose a wallet" className={cn(POPOVER, "space-y-0.5 px-1.5")}>
          {wallets.map((w) => (
            <li key={w.name} role="option" aria-selected={false}>
              <button
                type="button"
                onClick={() => start(w)}
                className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left hover:bg-surface"
              >
                {/* eslint-disable-next-line @next/next/no-img-element -- wallet-provided data: URI */}
                <img src={w.icon} alt="" width={18} height={18} className="size-[18px] rounded" />
                {w.name}
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className={POPOVER}>
          {error}
        </p>
      )}
    </div>
  );
}
