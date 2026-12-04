"use client";

import { SolanaSignIn, SolanaSignMessage } from "@solana/wallet-standard-features";
import { getWallets } from "@wallet-standard/app";
import { StandardConnect } from "@wallet-standard/features";
import type { Wallet } from "@wallet-standard/base";
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";

/** A wallet that can connect on a Solana chain and prove ownership by signing a message. */
export function isSignInWallet(w: Wallet): boolean {
  const f = w.features;
  return (
    StandardConnect in f &&
    (SolanaSignIn in f || SolanaSignMessage in f) &&
    w.chains.some((c) => c.startsWith("solana:"))
  );
}

const WalletsContext = createContext<readonly Wallet[]>([]);

/** Wallet Standard autodetect: lists every installed Solana wallet that can sign in, live. */
export function WalletProviders({ children }: { children: ReactNode }) {
  const [wallets, setWallets] = useState<readonly Wallet[]>([]);

  useEffect(() => {
    const api = getWallets();
    const sync = () => setWallets(api.get().filter(isSignInWallet));
    sync();
    const offRegister = api.on("register", sync);
    const offUnregister = api.on("unregister", sync);
    return () => {
      offRegister();
      offUnregister();
    };
  }, []);

  return <WalletsContext.Provider value={wallets}>{children}</WalletsContext.Provider>;
}

export function useWallets(): readonly Wallet[] {
  return useContext(WalletsContext);
}
