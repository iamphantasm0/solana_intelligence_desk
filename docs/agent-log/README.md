# Agent log

This is a running, grep-friendly log of agent work on this repo, one file per day: `YYYY-MM-DD.md`.
Agents add an entry whenever they commit, make or record a decision, hit a problem, or verify something.
They do not wait to be asked.

## Entry format

Each entry is a level-3 heading followed by fixed `key: value` lines and then free text. The keys are
fixed so that `grep -r "type: decision" docs/agent-log` or `grep -rl "tags:.*deploy"` find entries.

```
### HH:MM UTC · short title
type: change | decision | issue | fix | verification | handoff | note
area: backend | frontend | infra | data | design | docs | process
tags: [comma, separated, lowercase]
commit: <sha or ->
files: <key paths or ->
status: done | open | blocked

One to five sentences on what happened, why, and what is left. Link [[memory-name]] or a doc path when relevant.
```

## Rules

- **Append only.** Never edit earlier entries; correct them with a new entry instead.
- **Write facts.** Note exact errors, commands, counts and SHAs. Say "unverified" when that is the case.
- **Keep secrets out.** No keys, `.env` contents, private hostnames or the other VPS app's details.
- **Tag consistently.** Reuse existing tags before inventing new ones. Current tags: `redesign`, `insights`,
  `stablecoins`, `reports`, `deploy`, `vps`, `tests`, `vitest`, `e2e`, `coingecko`, `budget`, `siws`,
  `watchlist`, `methodology`, `wording`, `agents`, `rate-limit`.
- **Start a session by reading** the latest handoff in `docs/handoff/`, then the last two log files.
