import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GenerateReportButton } from "./GenerateReportButton";
import { ReportSection } from "./ReportSection";
import { ShareBar } from "./ShareBar";
import { EvidenceList } from "./EvidenceList";
import { Statement } from "./Statement";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

afterEach(() => {
  vi.restoreAllMocks();
  push.mockReset();
});

describe("Statement", () => {
  it("marks facts and analysis with their own chips", () => {
    render(
      <ul>
        <Statement statement={{ kind: "fact", text: "Price is $1.", refs: [], evidence: [] }} />
        <Statement statement={{ kind: "analysis", text: "Volume is elevated.", refs: [], evidence: [] }} />
      </ul>,
    );
    const fact = screen.getByText("Price is $1.").closest("li")!;
    const analysis = screen.getByText("Volume is elevated.").closest("li")!;
    expect(fact).toHaveAttribute("data-kind", "fact");
    expect(analysis).toHaveAttribute("data-kind", "analysis");
    expect(fact).not.toHaveTextContent("Analysis");
    expect(fact).toHaveTextContent("Fact");
    expect(analysis).toHaveTextContent("Analysis");
    expect(fact.querySelector('[data-chip="fact"]')).not.toBeNull();
    expect(analysis.querySelector('[data-chip="analysis"]')).not.toBeNull();
  });
});

describe("ReportSection", () => {
  it("renders statements in order and a table with null as a dash", () => {
    render(
      <ReportSection
        section={{
          id: "pools",
          heading: "Liquidity & pools",
          statements: [
            { kind: "fact", text: "First.", refs: [], evidence: [] },
            { kind: "analysis", text: "Second.", refs: [], evidence: [] },
          ],
          table: {
            columns: ["Pool", "Reserves (USD)", "Buys (24h)"],
            rows: [
              ["JUP / SOL", 1616002.892, 725],
              ["Other", null, 1234.5],
            ],
          },
        }}
      />,
    );
    const items = screen.getAllByRole("listitem").map((li) => li.textContent);
    expect(items[0]).toContain("First.");
    expect(items[1]).toContain("Second.");
    expect(screen.getByRole("table", { name: "Liquidity & pools" })).toBeInTheDocument();
    expect(screen.getByText("$1.62M")).toBeInTheDocument();
    expect(screen.getByText("725")).toBeInTheDocument();
    expect(screen.getByText("1,234.5")).toBeInTheDocument();
    const cells = screen.getAllByRole("cell");
    expect(cells[4]).toHaveTextContent("—");
  });
});

describe("ReportSection pool amounts", () => {
  it("shows reserves and volume as compact dollars", () => {
    render(
      <ReportSection
        section={{
          id: "pools",
          heading: "Liquidity & pools",
          statements: [],
          table: {
            columns: ["Pool", "Reserves (USD)", "24h volume (USD)"],
            rows: [["STRK / USDC", 121_707.12, 451_674.03]],
          },
        }}
      />,
    );
    expect(screen.getByText("$122K")).toBeInTheDocument();
    expect(screen.getByText("$452K")).toBeInTheDocument();
    expect(screen.queryByText("$121,707.12")).toBeNull();
  });
});

describe("ReportSection summary", () => {
  it("sets a v2 summary section as a card with its statements", () => {
    render(
      <ReportSection
        section={{
          id: "summary",
          heading: "Summary",
          statements: [
            { kind: "fact", text: "JUP is down 3.9% today.", refs: [], evidence: [] },
            { kind: "analysis", text: "Trading volume is about normal.", refs: [], evidence: [] },
          ],
          table: null,
        }}
      />,
    );
    const sec = screen.getByRole("heading", { level: 2, name: "Summary" }).closest("section")!;
    expect(sec).toHaveAttribute("data-section", "summary");
    expect(sec.querySelectorAll("li")).toHaveLength(2);
  });

  it("renders a v1 section without the summary treatment", () => {
    render(
      <ReportSection
        section={{ id: "market", heading: "Market", statements: [{ kind: "fact", text: "Price is $1.", refs: [], evidence: [] }], table: null }}
      />,
    );
    const sec = screen.getByRole("heading", { level: 2, name: "Market" }).closest("section")!;
    expect(sec).not.toHaveAttribute("data-section");
    expect(screen.getByText("Price is $1.")).toBeInTheDocument();
  });
});

describe("ShareBar", () => {
  it("copies the absolute URL and builds the X intent", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });
    render(<ShareBar path="/reports/jup-1" title="JUP report" />);
    fireEvent.click(screen.getByRole("button", { name: "Copy link" }));
    const abs = `${window.location.origin}/reports/jup-1`;
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(abs));
    expect(await screen.findByRole("button", { name: "Copied" })).toBeInTheDocument();
    const x = screen.getByRole("link", { name: "Share on X" });
    expect(x).toHaveAttribute("href", expect.stringContaining(`url=${encodeURIComponent(abs)}`));
    expect(x).toHaveAttribute("rel", "noopener noreferrer");
    expect(x).toHaveAttribute("target", "_blank");
  });
});

describe("GenerateReportButton", () => {
  it("shows pending then navigates on 201", async () => {
    let resolve!: (r: Response) => void;
    const fetchMock = vi.fn().mockReturnValue(new Promise<Response>((r) => (resolve = r)));
    vi.stubGlobal("fetch", fetchMock);
    render(<GenerateReportButton mint="MINT" />);
    fireEvent.click(screen.getByRole("button", { name: "Generate report" }));
    const busy = await screen.findByRole("button", { name: "Building report…" });
    expect(busy).toBeDisabled();
    expect(busy).toHaveAttribute("aria-busy", "true");
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/reports/token/MINT",
      expect.objectContaining({ method: "POST", credentials: "same-origin" }),
    );
    resolve(new Response(JSON.stringify({ slug: "jup-20261202-abc123" }), { status: 201 }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/reports/jup-20261202-abc123"));
  });

  it("shows the limit message on 429", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("{}", { status: 429 })));
    render(<GenerateReportButton mint="MINT" />);
    fireEvent.click(screen.getByRole("button"));
    expect(await screen.findByRole("alert")).toHaveTextContent("Report limit reached — try again later.");
    expect(push).not.toHaveBeenCalled();
    expect(screen.getByRole("button")).not.toBeDisabled();
  });
});

describe("Evidence", () => {
  const trade = {
    id: "trade:abc123",
    kind: "trade" as const,
    label: "Buy of $5.0K by 9xQe…aB3d",
    ref: "abc123",
    observed_at: "2026-12-09T11:45:00Z",
    source: "GeckoTerminal trades (CoinGecko API)",
  };
  const wallet = { ...trade, id: "wallet:W1", kind: "wallet" as const, label: "Wallet W1", ref: "W1" };

  it("lists items grouped, with Solscan links, source and observed time", () => {
    render(<EvidenceList evidence={[wallet, trade]} />);
    expect(screen.getByRole("link", { name: trade.label })).toHaveAttribute("href", "https://solscan.io/tx/abc123");
    expect(screen.getByRole("link", { name: "Wallet W1" })).toHaveAttribute("href", "https://solscan.io/account/W1");
    expect(screen.getAllByText(/GeckoTerminal trades/)).toHaveLength(2);
    expect(screen.getAllByText(/observed 9 Dec 2026, 11:45 UTC/)).toHaveLength(2);
    const groups = [...document.querySelectorAll("[data-evidence-group]")].map((g) => g.getAttribute("data-evidence-group"));
    expect(groups).toEqual(["trade", "wallet"]);
  });

  it("gives a statement with evidence an 'Evidence (n)' toggle, and none without", () => {
    render(
      <ul>
        <Statement
          statement={{ kind: "fact", text: "Three wallets bought.", refs: [], evidence: ["trade:abc123", "missing:id"] }}
          evidence={new Map([[trade.id, trade]])}
        />
        <Statement statement={{ kind: "fact", text: "Plain.", refs: [], evidence: [] }} />
      </ul>,
    );
    expect(screen.getAllByText(/^Evidence \(/)).toHaveLength(1);
    expect(screen.getByText("Evidence (1)")).toBeInTheDocument();
  });

  it("labels a Jupiter figure 'Quote by Jupiter' next to the sentence", () => {
    render(
      <ul>
        <Statement
          statement={{ kind: "fact", text: "Jupiter's quote implies about 2.0%.", refs: [], evidence: ["quote:10000"] }}
        />
        <Statement statement={{ kind: "fact", text: "Pool only.", refs: [], evidence: ["pool:p"] }} />
      </ul>,
    );
    expect(screen.getAllByText(/Quote by Jupiter: an estimate, not a guaranteed fill/)).toHaveLength(1);
    expect(screen.getByText("Jupiter's quote implies about 2.0%.").closest("li")).toHaveTextContent("Quote by Jupiter");
  });
});
