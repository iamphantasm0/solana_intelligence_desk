import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import type { Wallet } from "@wallet-standard/base";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MESSAGES, performSignIn, useSignIn } from "./useSignIn";

const ADDRESS = "AKnL4NNf3DGWZJS6cPknBuEGnVsV4A4m5tgebLHaRSZ9";
const ISSUED = {
  domain: "localhost:3000",
  address: ADDRESS,
  statement: "Sign in to Solana Intelligence Desk.",
  uri: "http://localhost:3000",
  version: "1",
  chainId: "mainnet",
  nonce: "AbCdEf0123456789",
  issuedAt: "2026-12-04T12:00:00.000Z",
  expirationTime: "2026-12-04T12:05:00.000Z",
};
const PUBLIC_KEY = new Uint8Array(32).fill(7);
const account = { address: ADDRESS, publicKey: PUBLIC_KEY, chains: ["solana:mainnet"], features: [] };
const SIGNATURE = new Uint8Array(64).fill(9);
const b64 = (b: Uint8Array) => btoa(String.fromCharCode(...b));

function makeWallet(opts: { signIn?: ReturnType<typeof vi.fn>; signMessage?: ReturnType<typeof vi.fn> }) {
  const features: Record<string, unknown> = {
    "standard:connect": { version: "1.0.0", connect: vi.fn(async () => ({ accounts: [account] })) },
  };
  if (opts.signIn) features["solana:signIn"] = { version: "1.1.0", signIn: opts.signIn };
  if (opts.signMessage) features["solana:signMessage"] = { version: "1.1.0", signMessage: opts.signMessage };
  return { name: "Test", version: "1.0.0", icon: "", chains: ["solana:mainnet"], features, accounts: [] } as unknown as Wallet;
}

type Call = { path: string; body: { nonce?: string; output?: Record<string, unknown>; address?: string } };
let calls: Call[];
let verifyReplies: Array<{ status: number; body: unknown }>;

beforeEach(() => {
  calls = [];
  verifyReplies = [{ status: 200, body: { address: ADDRESS } }];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (path: string, init: RequestInit) => {
      calls.push({ path, body: JSON.parse(String(init.body)) });
      if (path.endsWith("/nonce")) return Response.json(ISSUED);
      const reply = verifyReplies.shift() ?? { status: 200, body: { address: ADDRESS } };
      return Response.json(reply.body, { status: reply.status });
    }),
  );
});
afterEach(() => vi.unstubAllGlobals());

const verifyCalls = () => calls.filter((c) => c.path.endsWith("/verify"));

describe("performSignIn", () => {
  it("signs in via signIn feature without offchain option", async () => {
    const signIn = vi.fn(async () => [
      { account, signedMessage: new TextEncoder().encode("siws text"), signature: SIGNATURE },
    ]);
    const signMessage = vi.fn();
    const user = await performSignIn(makeWallet({ signIn, signMessage }));
    expect(user).toEqual({ address: ADDRESS });
    expect(signIn).toHaveBeenCalledTimes(1);
    const input = signIn.mock.calls[0] as unknown[];
    expect(input).toEqual([ISSUED]);
    expect(JSON.stringify(input)).not.toContain("useOffchainMessage");
    expect(signMessage).not.toHaveBeenCalled();
    expect(calls[0]).toMatchObject({ path: "/api/v1/auth/nonce", body: { address: ADDRESS } });
    expect(verifyCalls()[0].body.nonce).toBe(ISSUED.nonce);
    expect(verifyCalls()[0].body.output).toMatchObject({
      account: { address: ADDRESS, publicKey: b64(PUBLIC_KEY) },
      signature: b64(SIGNATURE),
    });
  });

  it("falls back to signMessage", async () => {
    const signMessage = vi.fn(async ({ message }: { message: Uint8Array }) => [
      { signedMessage: message, signature: SIGNATURE },
    ]);
    await performSignIn(makeWallet({ signMessage }));
    const sent = signMessage.mock.calls[0][0] as { message: Uint8Array };
    const text = new TextDecoder().decode(sent.message);
    expect(text.startsWith("localhost:3000 wants you to sign in with your Solana account:\n" + ADDRESS)).toBe(true);
    expect(text).toContain("Nonce: AbCdEf0123456789");
    expect(verifyCalls()).toHaveLength(1);
    expect(verifyCalls()[0].body.output).toMatchObject({
      account: { address: ADDRESS, publicKey: b64(PUBLIC_KEY) },
      signedMessage: b64(sent.message),
      signature: b64(SIGNATURE),
    });
  });

  it("retries via signMessage on unsupported_message_format", async () => {
    verifyReplies = [
      { status: 401, body: { error: "unsupported_message_format" } },
      { status: 200, body: { address: ADDRESS } },
    ];
    const signIn = vi.fn(async () => [
      {
        account,
        signedMessage: new Uint8Array([0xff, 1, 2]),
        signature: SIGNATURE,
        signedMessageFormat: { kind: "offchainMessage", messageVersion: 0 },
      },
    ]);
    const signMessage = vi.fn(async ({ message }: { message: Uint8Array }) => [
      { signedMessage: message, signature: SIGNATURE },
    ]);
    const user = await performSignIn(makeWallet({ signIn, signMessage }));
    expect(user).toEqual({ address: ADDRESS });
    expect(signIn).toHaveBeenCalledTimes(1);
    expect(signMessage).toHaveBeenCalledTimes(1);
    expect(verifyCalls()).toHaveLength(2); // exactly one retry
    expect(calls.filter((c) => c.path.endsWith("/nonce"))).toHaveLength(1); // same nonce
  });

  it("does not retry twice when signMessage is also refused", async () => {
    verifyReplies = [
      { status: 401, body: { error: "unsupported_message_format" } },
      { status: 401, body: { error: "unsupported_message_format" } },
    ];
    const signIn = vi.fn(async () => [{ account, signedMessage: new Uint8Array([1]), signature: SIGNATURE }]);
    const signMessage = vi.fn(async ({ message }: { message: Uint8Array }) => [
      { signedMessage: message, signature: SIGNATURE },
    ]);
    await expect(performSignIn(makeWallet({ signIn, signMessage }))).rejects.toThrow(MESSAGES.server);
    expect(verifyCalls()).toHaveLength(2);
  });
});

describe("useSignIn", () => {
  it("user rejection shows retry message", async () => {
    const signIn = vi.fn(async () => {
      throw new Error("User rejected the request.");
    });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={new QueryClient()}>{children}</QueryClientProvider>
    );
    const { result } = renderHook(() => useSignIn(), { wrapper });
    act(() => result.current.signIn(makeWallet({ signIn })));
    await waitFor(() => expect(result.current.error).not.toBeNull());
    expect(result.current.error).toBe(MESSAGES.rejected);
    expect(result.current.error).toMatch(/try again/i);
    expect(verifyCalls()).toHaveLength(0);
  });
});
