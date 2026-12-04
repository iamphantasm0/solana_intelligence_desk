/**
 * Reference conformance vectors for the backend SIWS verifier (backend/app/auth/siws.py).
 *
 * Every expected value comes from the reference implementation in
 * `@solana/wallet-standard-util` (`createSignInMessageText`, `parseSignInMessageText`,
 * `verifySignIn`). Keys are derived from fixed seeds and ed25519 signing is deterministic,
 * so the output is stable and can be diffed: `npm run siws:vectors` rewrites
 * backend/tests/fixtures/siws_vectors.json (scripts/check.sh diffs it). Test keys only: never
 * real wallets.
 */
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

import { ed25519 } from "@noble/curves/ed25519";
import { getAddressDecoder } from "@solana/addresses";
import type { SolanaSignInInput, SolanaSignInOutput } from "@solana/wallet-standard-features";
import {
  createSignInMessageText,
  parseSignInMessageText,
  verifySignIn,
  type SolanaSignInInputWithRequiredFields,
} from "@solana/wallet-standard-util";

// Optional first argument: write elsewhere (scripts/check.sh diffs a fresh copy).
const OUT =
  process.argv[2] ??
  path.resolve(process.cwd(), "..", "backend", "tests", "fixtures", "siws_vectors.json");
const REFERENCE = "@solana/wallet-standard-util";

type Keypair = { seed: Uint8Array; publicKey: Uint8Array; address: string };

function keypair(fill: number): Keypair {
  const seed = new Uint8Array(32).fill(fill);
  const publicKey = ed25519.getPublicKey(seed);
  return { seed, publicKey, address: getAddressDecoder().decode(publicKey) };
}

const ALICE = keypair(1);
const BOB = keypair(2);

const b64 = (bytes: Uint8Array): string => Buffer.from(bytes).toString("base64");
const utf8 = (text: string): Uint8Array => new TextEncoder().encode(text);
// JSON.stringify drops undefined members, so absent fields stay absent.
const plain = <T>(value: T): T => JSON.parse(JSON.stringify(value)) as T;

/** The input shape the SID API issues from POST /api/v1/auth/nonce. */
function serverInput(address: string): SolanaSignInInputWithRequiredFields {
  return {
    domain: "sid.example",
    address,
    statement: "Sign in to Solana Intelligence Desk. This does not send a transaction.",
    uri: "https://sid.example",
    version: "1",
    chainId: "mainnet",
    nonce: "A1b2C3d4E5f6G7h8",
    issuedAt: "2026-12-04T12:00:00.000Z",
    expirationTime: "2026-12-04T12:05:00.000Z",
  };
}

function fullInput(address: string): SolanaSignInInputWithRequiredFields {
  return {
    ...serverInput(address),
    chainId: "solana:mainnet",
    notBefore: "2026-12-04T11:59:00.000Z",
    requestId: "req-42",
    resources: ["https://sid.example/watchlist", "ipfs://bafybeigdyrzt"],
  };
}

// ---------------------------------------------------------------------------------------
// Message text cases: createSignInMessageText and parseSignInMessageText.

type MessageCase = { name: string; fields: SolanaSignInInputWithRequiredFields };

const messageCases: MessageCase[] = [
  { name: "minimal", fields: { domain: "sid.example", address: ALICE.address } },
  { name: "server_shape", fields: serverInput(ALICE.address) },
  { name: "full_fields", fields: fullInput(ALICE.address) },
  { name: "empty_resources", fields: { ...serverInput(ALICE.address), resources: [] } },
  { name: "empty_statement_omitted", fields: { ...serverInput(ALICE.address), statement: "" } },
  {
    name: "unicode_statement",
    fields: { ...serverInput(ALICE.address), statement: "Sign in ✓ — データ 🚀" },
  },
  {
    name: "multiline_statement",
    fields: { ...serverInput(ALICE.address), statement: "First line.\nSecond line." },
  },
  {
    name: "localhost_domain",
    fields: {
      ...serverInput(ALICE.address),
      domain: "localhost:3000",
      uri: "http://localhost:3000",
    },
  },
];

const messages = messageCases.map(({ name, fields }) => {
  const text = createSignInMessageText(fields);
  return { name, fields: plain(fields), text, parsed: plain(parseSignInMessageText(text)) };
});

// ---------------------------------------------------------------------------------------
// verifySignIn vectors.

type VectorCase = {
  name: string;
  intended: boolean;
  input: SolanaSignInInput;
  /** The message bytes the wallet signed (defaults to the canonical text of the input). */
  signedMessage?: Uint8Array;
  signer?: Keypair;
  account?: { address: string; publicKey: Uint8Array };
};

const text = (fields: SolanaSignInInputWithRequiredFields): string =>
  createSignInMessageText(fields);

/** A version 0 off-chain message envelope (Solana off-chain message signing proposal). */
function offchainEnvelope(message: Uint8Array, signer: Keypair): Uint8Array {
  const signingDomain = new Uint8Array([0xff, ...utf8("solana offchain")]);
  const header = new Uint8Array([
    0, // header version
    ...new Uint8Array(32), // application domain
    1, // message format: restricted UTF-8
    1, // signer count
    ...signer.publicKey,
    message.length & 0xff,
    message.length >> 8,
  ]);
  return new Uint8Array([...signingDomain, ...header, ...message]);
}

function withByte(bytes: Uint8Array, index: number, value: number): Uint8Array {
  const copy = Uint8Array.from(bytes);
  copy[index] = value;
  return copy;
}

const server = serverInput(ALICE.address);
const serverText = text(server);
const statementAt = serverText.indexOf("Sign in to");

const vectorCases: VectorCase[] = [
  {
    name: "valid_minimal",
    intended: true,
    input: { domain: "sid.example", address: ALICE.address },
  },
  { name: "valid_server_shape", intended: true, input: server },
  { name: "valid_full_fields", intended: true, input: fullInput(ALICE.address) },
  {
    name: "valid_unicode_statement",
    intended: true,
    input: { ...server, statement: "Sign in ✓ — データ 🚀" },
  },
  {
    name: "valid_input_without_domain_or_address",
    intended: true,
    input: { ...server, domain: undefined, address: undefined },
    signedMessage: utf8(serverText),
  },
  {
    name: "tampered_statement",
    intended: false,
    input: server,
    signedMessage: utf8(text({ ...server, statement: "Sign in to something else." })),
  },
  {
    name: "tampered_nonce",
    intended: false,
    input: server,
    signedMessage: utf8(text({ ...server, nonce: "Z9y8X7w6V5u4T3s2" })),
  },
  {
    name: "tampered_domain",
    intended: false,
    input: server,
    signedMessage: utf8(text({ ...server, domain: "evil.example" })),
  },
  {
    name: "tampered_chain_id",
    intended: false,
    input: server,
    signedMessage: utf8(text({ ...server, chainId: "devnet" })),
  },
  {
    // Impersonation: BOB validly signs the canonical message naming ALICE and claims ALICE's
    // address with his own key. Only the address/public-key binding rejects it.
    name: "public_key_address_mismatch",
    intended: false,
    input: server,
    signer: BOB,
    account: { address: ALICE.address, publicKey: BOB.publicKey },
  },
  {
    name: "signature_from_another_key",
    intended: false,
    input: server,
    signer: BOB,
  },
  {
    name: "public_key_wrong_length",
    intended: false,
    input: server,
    account: { address: ALICE.address, publicKey: ALICE.publicKey.slice(0, 31) },
  },
  {
    name: "reordered_lines",
    intended: false,
    input: server,
    signedMessage: utf8(
      serverText.replace(
        `Chain ID: mainnet\nNonce: ${server.nonce}`,
        `Nonce: ${server.nonce}\nChain ID: mainnet`,
      ),
    ),
  },
  {
    name: "trailing_newline",
    intended: false,
    input: server,
    signedMessage: utf8(`${serverText}\n`),
  },
  {
    name: "crlf_line_endings",
    intended: false,
    input: server,
    signedMessage: utf8(serverText.replaceAll("\n", "\r\n")),
  },
  {
    name: "non_utf8_bytes",
    intended: false,
    input: server,
    signedMessage: withByte(utf8(serverText), statementAt, 0xff),
  },
  {
    name: "extra_unexpected_field",
    intended: false,
    input: server,
    signedMessage: utf8(`${serverText}\nExtra Field: surprise`),
  },
  {
    name: "unrequested_request_id",
    intended: false,
    input: server,
    signedMessage: utf8(text({ ...server, requestId: "req-1" })),
  },
  {
    name: "offchain_envelope_with_valid_signature",
    intended: false,
    input: server,
    signedMessage: offchainEnvelope(utf8(serverText), ALICE),
  },
];

const vectors = vectorCases.map((c) => {
  const signer = c.signer ?? ALICE;
  const account = c.account ?? { address: ALICE.address, publicKey: ALICE.publicKey };
  const signedMessage =
    c.signedMessage ?? utf8(text({ ...c.input, domain: c.input.domain!, address: account.address }));
  const signature = ed25519.sign(signedMessage, signer.seed);
  const output = {
    account: { ...account, chains: ["solana:mainnet"], features: [] },
    signedMessage,
    signature,
  } as unknown as SolanaSignInOutput;
  const expected = verifySignIn(c.input, output);
  if (expected !== c.intended) {
    throw new Error(`vector ${c.name}: reference returned ${expected}, intended ${c.intended}`);
  }
  return {
    name: c.name,
    input: plain(c.input),
    output: {
      account: { address: account.address, publicKey: b64(account.publicKey) },
      signedMessage: b64(signedMessage),
      signature: b64(signature),
    },
    expected,
  };
});

const pkg = JSON.parse(
  readFileSync(path.resolve("node_modules", REFERENCE, "package.json"), "utf8"),
) as { version: string };

const doc = {
  generator: "frontend/scripts/gen-siws-vectors.ts (npm run siws:vectors)",
  reference: `${REFERENCE}@${pkg.version}`,
  keys: { alice: ALICE.address, bob: BOB.address },
  messages,
  vectors,
};

writeFileSync(OUT, `${JSON.stringify(doc, null, 2)}\n`, "utf8");
console.log(`wrote ${messages.length} message cases and ${vectors.length} vectors to ${OUT}`);
