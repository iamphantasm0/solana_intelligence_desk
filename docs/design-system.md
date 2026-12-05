# Design system

Direction: "gecko-sol", a flat and calm dark desk aligned with CoinGecko's night theme, with light Solana accents. No glows, gradient washes, blur or glass. The Solana gradient (`--grad`, #9945FF → #64A8F2 → #14F195) appears in one place only: the hairline under the overview headline. Tokens live in `frontend/src/app/globals.css` as CSS variables and are exposed to Tailwind through `@theme` (`bg-surface`, `text-muted`, `border-line`, `text-up`, `bg-series` and so on). The site is dark only. The print stylesheet overrides the same variables so reports print on white.

## Type

- **Instrument Sans** (400/500/600) for UI (`font-sans`). Base size 14px, tables 13.5px.
- **IBM Plex Mono** (400/500) for figures, with tabular numbers (`.num` or `font-mono`; numeric table cells get it automatically).
- **Instrument Serif** (400, roman only) for page headlines and question headings (`font-serif`). Never italic; never the wordmark.

## Logo

The mark is the "Signal ring": a broken ring of five arcs in Solana Purple #9945FF and light violet #B6B0FF around a Gecko Green #4BCC00 dot. Files are in `frontend/public/brand/sid/`:

- `sid-mark.svg`: the mark for dark backgrounds. Used in the header (`Wordmark`), the report share images and the README (dark mode).
- `sid-mark-light.svg`: the same mark with darker colours for white backgrounds. README light mode, print and slides.
- `sid-favicon.svg`: a simplified solid ring and dot on a #0D1217 rounded tile, for tiny sizes. Copied to `src/app/icon.svg`; `src/app/favicon.ico` (16, 32, 48) and `src/app/apple-icon.png` (180) are rendered from it.
- `sid-lockup.svg`: the mark plus the "Solana Intelligence Desk" wordmark, for external use (decks, social). The site header uses the mark plus live text instead.

Do not recolour or re-space the arcs. Keep clear space of about a quarter of the mark's width. Below about 24 px use the favicon variant.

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

`src/components/ui`: `Card` (title, source label, aside, footer), `KindChip` (Fact / Analysis; also behind `AnalysisChip` and report `Statement`), `BigFigure` (label, source, figure, change, context slot, sparkline), `Takeaway` (chip plus one sentence), `PageTitle`, `QuestionHeader` (serif question, answer, method note), `SectionHeader`, `BandHeader`, `Flag`, `Message` (not-found and error states) and `buttonClass`, `Wordmark`. `src/components/data`: `AsOfBadge`, `ChangePill`, `MetricValue`, `Unavailable`, `DataTable` (shared `.tbl` styles, `aria-sort`). `src/components/attribution`: `CoinGeckoAttribution` ("Powered by" + the CoinGecko logo, plus "On-chain data by GeckoTerminal" on the same line for on-chain widgets). Every page with data carries attribution near the data.
