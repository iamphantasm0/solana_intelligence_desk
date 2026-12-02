# Design system

Direction: a dark-first research desk. Dense tables, tabular numerals, one restrained brass accent. Tokens live in `frontend/src/app/globals.css` as CSS variables and are exposed to Tailwind through `@theme` (`bg-surface`, `text-muted`, `border-line`, `text-pos`, and so on). The site is dark only.

## Type

- **IBM Plex Sans** (400/500/600) for UI and data. Tabular, lining numerals are enabled globally (`font-variant-numeric: tabular-nums`).
- **Newsreader** (500) for the wordmark and headings (`font-display`), giving the desk an editorial voice against the dense sans data.
- Base size 14px, table text 13px. Prose lines stay under about 68 characters.

## Colour tokens

| Role | Variables | Notes |
|---|---|---|
| Surface | `--surface #10161c`, `--surface-raised`, `--surface-sunken`, `--surface-hover` | Blue-slate ink, not pure black |
| Text | `--fg`, `--fg-muted`, `--fg-faint` | Muted and faint are for secondary and tertiary information |
| Border | `--line`, `--line-strong` | |
| Accent | `--accent #d4a853` (brass), `--accent-soft` | Wordmark, focus ring, active sort and the Analysis chip only |
| Semantic | `--pos`, `--neg`, `--warn` (+ `-soft` fills) | Always paired with an arrow, sign or label, never colour alone |

## Chart palette (dataviz)

- **Categorical**: `--series-1..8` (blue, orange, aqua, yellow, magenta, green, violet, red). Assign in fixed order and never cycle. A ninth series folds into "Other". The set passes the dataviz validator on the dark surface (adjacent CVD delta E at least 10.1, normal-vision at least 21.1, contrast at least 3:1). Past three series on scatter-like charts, facet instead.
- **Sequential**: `--seq-100..700`, one blue hue, light to dark, for magnitude.
- **Chrome**: `--chart-grid`, `--chart-axis` stay recessive. `--chart-diverge-mid` is the neutral midpoint for blue/red diverging scales.
- Text beside charts uses text tokens, not series colours. Charts need a legend, direct labels for up to four series, a hover tooltip and a table view.

## Components

`src/components/data`: `AsOfBadge` (fresh and stale states), `ChangePill` (arrow plus sign), `MetricValue` (dash with reason tooltip), `Unavailable` (plain-language reasons), `AnalysisChip`, `DataTable` (sortable, `aria-sort`, sticky header). `src/components/attribution`: `CoinGeckoAttribution`. Every page with data carries the attribution; on-chain widgets add the GeckoTerminal line.
