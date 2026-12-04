"use client";

import {
  SolanaSignIn,
  SolanaSignMessage,
  type SolanaSignInFeature,
  type SolanaSignMessageFeature,
} from "@solana/wallet-standard-features";
import { createSignInMessageText } from "@solana/wallet-standard-util";
import type { Wallet, WalletAccount } from "@wallet-standard/base";
import { StandardConnect, type StandardConnectFeature } from "@wallet-standard/features";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ApiError, apiClient, apiSend } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type Issued = components["schemas"]["IssuedSignInInput"];
type SignedInUser = components["schemas"]["SignedInUser"];

export const SESSION_KEY = ["session"] as const;

export const MESSAGES = {
  rejected: "Sign-in was cancelled or the wallet refused. Try again when you're ready.",
  noMethod: "This wallet can't sign messages, so it can't be used to sign in. Try another wallet.",
  server: "Couldn't complete sign-in. Try again.",
} as const;

/** A sign-in failure with a message that is safe to show as is. */
export class SignInError extends Error {
  constructor(
    message: string,
    public code?: string,
  ) {
    super(message);
    this.name = "SignInError";
  }
}

const UNSUPPORTED = "unsupported_message_format";

const b64 = (bytes: Uint8Array) => btoa(String.fromCharCode(...bytes));

type VerifyOutput = {
  account: { address: string; publicKey: string };
  signedMessage: string;
  signature: string;
  signedMessageFormat?: { kind: string; messageVersion?: number };
};

async function guard<T>(call: () => Promise<T>): Promise<T> {
  try {
    return await call();
  } catch {
    throw new SignInError(MESSAGES.rejected, "guardrefused");
  }
}

/** Wallet Standard `solana:signIn`, WITHOUT `useOffchainMessage`: the server only accepts the plain SIWS text. */
async function viaSignIn(wallet: Wallet, issued: Issued): Promise<VerifyOutput> {
  const { signIn } = (wallet.features as unknown as SolanaSignInFeature)[SolanaSignIn];
  const [out] = await guard(() => signIn({ ...issued }));
  const format = out.signedMessageFormat as { kind: string; messageVersion?: number } | undefined;
  return {
    account: { address: out.account.address, publicKey: b64(new Uint8Array(out.account.publicKey)) },
    signedMessage: b64(out.signedMessage),
    signature: b64(out.signature),
    ...(format ? { signedMessageFormat: format } : {}),
  };
}

/** Fallback: sign the canonical SIWS text with `solana:signMessage` and assemble the same output. */
async function viaSignMessage(
  wallet: Wallet,
  account: WalletAccount,
  issued: Issued,
): Promise<VerifyOutput> {
  const feature = (wallet.features as unknown as Partial<SolanaSignMessageFeature>)[SolanaSignMessage];
  if (!feature) throw new SignInError(MESSAGES.noMethod, "no_sign_method");
  const message = new TextEncoder().encode(
    createSignInMessageText({ ...issued }),
  );
  const [out] = await guard(() => feature.signMessage({ account, message }));
  return {
    account: { address: account.address, publicKey: b64(new Uint8Array(account.publicKey)) },
    signedMessage: b64(out.signedMessage),
    signature: b64(out.signature),
  };
}

async function verify(nonce: string, output: VerifyOutput): Promise<SignedInUser> {
  return apiSend<SignedInUser>("POST", "/api/v1/auth/verify", { nonce, output });
}

/**
 * Connect, get a server nonce, sign the SIWS input and verify it: no RPC calls, no transaction.
 * Uses `solana:signIn` when the wallet has it (once retried via `signMessage` if the server
 * reports `unsupported_message_format`), else `signMessage`.
 */
export async function performSignIn(wallet: Wallet): Promise<SignedInUser> {
  const connect = (wallet.features as unknown as StandardConnectFeature)[StandardConnect];
  const { accounts } = await guard(() => connect.connect());
  const list = accounts.length ? accounts : wallet.accounts;
  const account = list.find((a) => a.chains.some((c) => c.startsWith("solana:"))) ?? list[0];
  if (!account) throw new SignInError(MESSAGES.rejected, "no_account");

  let issued: Issued;
  try {
    issued = await apiSend<Issued>("POST", "/api/v1/auth/nonce", { address: account.address });
  } catch {
    throw new SignInError(MESSAGES.server, "nonce_failed");
  }
  try {
    if (SolanaSignIn in wallet.features) {
      try {
        return await verify(issued.nonce, await viaSignIn(wallet, issued));
      } catch (e) {
        // The wallet produced an off-chain envelope: retry once with plain signMessage.
        if (!(e instanceof ApiError && e.message === UNSUPPORTED)) throw e;
      }
    }
    return await verify(issued.nonce, await viaSignMessage(wallet, account, issued));
  } catch (e) {
    if (e instanceof SignInError) throw e;
    throw new SignInError(MESSAGES.server, e instanceof ApiError ? e.message : undefined);
  }
}

/** The signed-in wallet address, or null when signed out. */
export function useSession() {
  return useQuery({
    queryKey: SESSION_KEY,
    queryFn: async () => {
      try {
        return await apiClient<SignedInUser>("/api/v1/auth/me");
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return null;
        throw e;
      }
    },
    staleTime: 60_000,
    retry: false,
  });
}

export function useSignIn() {
  const qc = useQueryClient();
  const m = useMutation({
    mutationFn: (wallet: Wallet) => performSignIn(wallet),
    onSuccess: (user) => {
      qc.setQueryData(SESSION_KEY, user);
      void qc.invalidateQueries({ queryKey: ["watchlist"] });
    },
  });
  return {
    signIn: m.mutate,
    pending: m.isPending,
    error: m.error ? (m.error instanceof SignInError ? m.error.message : MESSAGES.server) : null,
    reset: m.reset,
  };
}

export function useSignOut() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiSend("POST", "/api/v1/auth/logout"),
    onSuccess: () => {
      qc.setQueryData(SESSION_KEY, null);
      qc.removeQueries({ queryKey: ["watchlist"] });
    },
  });
}
