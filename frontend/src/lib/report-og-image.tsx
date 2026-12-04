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
          <div style={{ display: "flex", fontSize: 40, color: "#b6b0ff" }}>SID</div>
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
          <div style={{ display: "flex", color: "#b6b0ff", fontSize: 36 }}>SID research report</div>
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
