# Design system

Direction: "gecko-sol", a flat and calm dark desk aligned with CoinGecko's night theme, with light Solana accents. No glows, gradient washes, blur or glass. The Solana gradient (`--grad`, #9945FF → #64A8F2 → #14F195) appears in two places only: the wordmark ring mark and the hairline under the overview headline. Tokens live in `frontend/src/app/globals.css` as CSS variables and are exposed to Tailwind through `@theme` (`bg-surface`, `text-muted`, `border-line`, `text-up`, `bg-series` and so on). The site is dark only. The print stylesheet overrides the same variables so reports print on white.

## Type

- **Instrument Sans** (400/500/600) for UI (`font-sans`). Base size 14px, tables 13.5px.
- **IBM Plex Mono** (400/500) for figures, with tabular numbers (`.num` or `font-mono`; numeric table cells get it automatically).
- **Instrument Serif** (400, roman only) for page headlines and question headings (`font-serif`). Never italic; never the wordmark.

## Colour tokens

| Role | Variables | Notes |
|---|---|---|
| Surfaces | `--bg #0D1217`, `--surface #151C23`, `--raised #1C252E` | Page, cards, hovers and active tabs |
| Lines | `--line #26303A`, `--line-soft #1E262E` | Borders; row separators |
| Text | `--text #E9EEF2`, `--muted #8F9BA7` | Tailwind: `text-fg`, `text-muted` |
| Accent | `--accent #B6B0FF` (text, links, focus), `--accent-fill #9945FF` with `--on-accent #FFF` | The fill is for the primary button only |
| Direction | `--up #4BCC00`, `--down #FF5D6E` | Gains and losses only, always with an arrow or sign |
| Chart roles | `--series #64A8F2`, `--mid #6B7785`, `--dim #2A3542` | Series (volume, share, the highlighted bar), neutral marks, tracks |

Stale data and notices use a neutral flag (raised fill, hollow diamond, "Stale"), not a new colour.

## Charts (dataviz)

- Price is one line coloured by its direction over the shown range; volume is `--series`, in its own band below. Legend always present; text beside charts uses text tokens. A crosshair readout and a "View data table" fallback ship with every chart.
- lightweight-charts reads tokens at runtime (`cssVar`) since canvas cannot use `var()`.
- Sparklines, mini bars and segment bars live in `components/ui/viz.tsx` and take a `tone` (`up`, `down`, `series`, `mid`, `dim`).

## Components

`src/components/ui`: `Card` (title, source label, aside, footer), `KindChip` (Fact / Analysis; also behind `AnalysisChip` and report `Statement`), `BigFigure` (label, source, figure, change, context slot, sparkline), `Takeaway` (chip plus one sentence), `PageTitle`, `QuestionHeader` (serif question, answer, method note), `SectionHeader`, `BandHeader`, `Flag`, `Message` (not-found and error states) and `buttonClass`, `Wordmark`. `src/components/data`: `AsOfBadge`, `ChangePill`, `MetricValue`, `Unavailable`, `DataTable` (shared `.tbl` styles, `aria-sort`). `src/components/attribution`: `CoinGeckoAttribution` ("Data provided by CoinGecko", plus "On-chain data provided by GeckoTerminal" for on-chain widgets). Every page with data carries attribution near the data.
