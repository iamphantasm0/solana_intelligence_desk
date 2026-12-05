import { ImageResponse } from "next/og";
import { apiServer } from "@/lib/api/server";
import type { StoredReport } from "@/lib/api/types";
import { ogContent } from "@/lib/report-og";

export const OG_SIZE = { width: 1200, height: 630 };

const frame = {
  width: "100%",
  height: "100%",
  display: "flex",
  flexDirection: "column",
  justifyContent: "space-between",
  padding: 64,
  background: "#0d1217",
  color: "#e9eef2",
} as const;

// The SID mark (public/brand/sid/sid-mark.svg) as a data URI, so ImageResponse needs no fetch.
const MARK_SVG =
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><g fill="none" stroke-width="4" stroke-linecap="round">' +
  '<path d="M24 6a18 18 0 0 1 15.6 9" stroke="#9945FF"/><path d="M41.6 21a18 18 0 0 1-4.8 15.6" stroke="#9945FF"/>' +
  '<path d="M31 40.6a18 18 0 0 1-16 .6" stroke="#B6B0FF"/><path d="M10 37a18 18 0 0 1-4-14" stroke="#9945FF"/>' +
  '<path d="M7.4 16.5A18 18 0 0 1 18 7" stroke="#B6B0FF"/></g><circle cx="24" cy="24" r="6" fill="#4BCC00"/></svg>';
const MARK_SRC = `data:image/svg+xml;base64,${Buffer.from(MARK_SVG).toString("base64")}`;

/** The mark beside the "SID" brand text. */
function Brand({ label, size }: { label: string; size: number }) {
  return (
    <div style={{ display: "flex", alignItems: "center", color: "#b6b0ff", fontSize: size }}>
      {/* eslint-disable-next-line @next/next/no-img-element -- ImageResponse, not the DOM */}
      <img src={MARK_SRC} width={size * 1.4} height={size * 1.4} alt="" style={{ marginRight: 18 }} />
      <div style={{ display: "flex" }}>{label}</div>
    </div>
  );
}

/**
 * The share image for /reports/[slug]. Built from the stored report only; a missing or unreadable
 * report gets the generic SID card, never a 500.
 */
export async function reportOgImage(slug: string): Promise<ImageResponse> {
  const res = await apiServer<StoredReport>(`/api/v1/reports/${encodeURIComponent(slug)}`, { revalidate: 3600 });
  if (!res.ok) {
    return new ImageResponse(
      (
        <div style={frame}>
          <Brand label="SID" size={40} />
          <div style={{ display: "flex", fontSize: 68, lineHeight: 1.1 }}>Solana Intelligence Desk</div>
          <div style={{ display: "flex", fontSize: 28, color: "#8f9ba7" }}>SID · Data: CoinGecko</div>
        </div>
      ),
      OG_SIZE,
    );
  }
  const c = ogContent(res.data.payload);
  return new ImageResponse(
    (
      <div style={frame}>
        <div style={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", fontSize: 28, color: "#8f9ba7" }}>
          <Brand label="SID research report" size={36} />
          <div style={{ display: "flex" }}>{c.date}</div>
        </div>
        <div style={{ display: "flex", flexDirection: "column" }}>
          <div style={{ display: "flex", fontSize: 120, lineHeight: 1 }}>{c.symbol}</div>
          <div style={{ display: "flex", fontSize: 44, color: "#8f9ba7", marginTop: 8 }}>{c.name}</div>
          <div style={{ display: "flex", fontSize: 38, lineHeight: 1.3, marginTop: 36 }}>{c.headline}</div>
        </div>
        <div style={{ display: "flex", fontSize: 28, color: "#8f9ba7" }}>{c.footer}</div>
      </div>
    ),
    OG_SIZE,
  );
}
