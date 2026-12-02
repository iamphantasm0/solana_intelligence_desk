export type VolumeMode = "rolling-line" | "bars";

/** CoinGecko market_chart volumes are rolling 24h totals; on-chain OHLCV volumes are per candle. */
export function volumeMode(source: string | null | undefined): VolumeMode {
  return source === "onchain_pool_ohlcv" ? "bars" : "rolling-line";
}

export const VOLUME_LABEL: Record<VolumeMode, string> = {
  "rolling-line": "24h volume (rolling)",
  bars: "Volume per candle",
};
