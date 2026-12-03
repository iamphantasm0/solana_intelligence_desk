import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { GenerateReportButton } from "./GenerateReportButton";
import { ReportSection } from "./ReportSection";
import { ShareBar } from "./ShareBar";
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
        <Statement statement={{ kind: "fact", text: "Price is $1.", refs: [] }} />
        <Statement statement={{ kind: "analysis", text: "Volume is elevated.", refs: [] }} />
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
            { kind: "fact", text: "First.", refs: [] },
            { kind: "analysis", text: "Second.", refs: [] },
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
            { kind: "fact", text: "JUP is down 3.9% today.", refs: [] },
            { kind: "analysis", text: "Trading volume is about normal.", refs: [] },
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
        section={{ id: "market", heading: "Market", statements: [{ kind: "fact", text: "Price is $1.", refs: [] }], table: null }}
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
