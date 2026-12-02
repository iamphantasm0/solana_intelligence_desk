import { describe, expect, it } from "vitest";
import { VOLUME_LABEL, volumeMode } from "./volumeMode";

describe("volumeMode", () => {
  it("uses a rolling line for CoinGecko market chart", () => {
    expect(volumeMode("coingecko_market_chart")).toBe("rolling-line");
    expect(VOLUME_LABEL["rolling-line"]).toBe("24h volume (rolling)");
  });
  it("uses bars for on-chain pool OHLCV", () => {
    expect(volumeMode("onchain_pool_ohlcv")).toBe("bars");
    expect(VOLUME_LABEL.bars).toBe("Volume per candle");
  });
});
