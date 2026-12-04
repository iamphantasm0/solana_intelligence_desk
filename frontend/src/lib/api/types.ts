import type { components } from "./schema";

type S = components["schemas"];

export type Overview = S["Overview"];
export type TokenRow = S["TokenRow"];
export type TokenDetail = S["TokenDetail"];
export type Series = S["Series"];
export type PoolRow = S["PoolRow"];
export type PoolDetail = S["PoolDetail"];
export type TokenWallets = S["TokenWallets"];
export type TokenDepth = S["TokenDepth"];
export type DepthRow = S["DepthRow"];
export type DepthPool = S["DepthPool"];
export type TraderSummary = S["TraderSummary"];
export type TraderRow = S["TraderRow"];
export type HolderSummary = S["HolderSummary"];
export type WalletProfile = S["WalletProfile"];
export type WalletActivity = S["WalletActivity"];
export type WalletTag = S["WalletTag"];
export type WalletTokenFlow = S["WalletTokenFlow"];
export type WalletPnl = S["WalletPnl"];
export type WalletPnlToken = S["WalletPnlToken"];
export type WalletTrade = S["WalletTrade"];
export type WalletCoverage = S["WalletCoverage"];
export type SearchResults = S["SearchResults"];
export type SearchToken = S["SearchToken"];
export type SearchPool = S["SearchPool"];
export type Metric = S["Metric"];
export type MarketQuote = S["MarketQuote"];
export type OnchainStats = S["OnchainStats"];

/** Reasons a section or value is missing (mirrors the API `Section.reason` enum). */
export type UnavailableReason =
  | "data_unavailable"
  | "indicators_pending"
  | "not_listed_on_coingecko";

/** Generic page envelope (the API generates one concrete type per row type). */
export type Page<T> = {
  items: T[];
  page: number;
  per_page: number;
  total: number;
  as_of: string | null;
  stale: boolean;
};

/** Generic nullable section envelope. */
export type Section<T> = {
  data?: T | null;
  reason?: UnavailableReason | null;
  as_of?: string | null;
  stale: boolean;
};

export type LiquiditySummary = S["LiquiditySummary"];
export type EvidenceItem = S["EvidenceItem"];
export type ReportPayload = S["ReportPayload"];
export type ReportSection = S["ReportSection"];
export type ReportTable = S["ReportTable"];
export type ReportSubject = S["ReportSubject"];
export type ReportSummary = S["ReportSummary"];
export type Statement = S["Statement"];
export type StoredReport = S["StoredReport"];

export type OverviewInsights = S["OverviewInsights"];
export type InsightPopulation = S["InsightPopulation"];
export type Glance = S["Glance"];
export type BreadthTile = S["BreadthTile"];
export type ConcentrationTile = S["ConcentrationTile"];
export type UnusualTile = S["UnusualTile"];
export type LiquidityTile = S["LiquidityTile"];
export type SolRelative = S["SolRelative"];
export type SolRelativeGroup = S["SolRelativeGroup"];
export type SolRelativeRow = S["SolRelativeRow"];
export type UnusualInsight = S["UnusualInsight"];
export type MoneyInsight = S["MoneyInsight"];
export type PoolsInsight = S["PoolsInsight"];
export type PoolInsightRow = S["PoolInsightRow"];
export type CardTakeaway = S["CardTakeaway"];
export type CardId = CardTakeaway["id"];
export type TokenContext = S["TokenContext"];
export type ContextLine = S["ContextLine"];
export type CoTraderRow = S["CoTraderRow"];
