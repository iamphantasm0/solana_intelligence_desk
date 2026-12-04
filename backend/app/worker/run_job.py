"""Run worker jobs once, with the same startup/shutdown as the arq worker.

Usage (from the backend directory; scripts/run_job.py is a thin wrapper, and this module is
what the api/worker image can run because scripts/ is not copied into it):
    python -m app.worker.run_job refresh_token_registry refresh_core_market refresh_core_onchain

Job names: refresh_token_registry, refresh_watch_set, refresh_core_market,
refresh_core_onchain, refresh_watch_rows, refresh_volume_baselines, evaluate_alerts (no
upstream calls). Other jobs are
scheduled-priority: they count against the scheduled monthly cap and make real CoinGecko calls.
"""

from __future__ import annotations

import asyncio
import sys

JOBS = {
    "refresh_token_registry": "registry_job",
    "refresh_watch_set": "watch_set_job",
    "refresh_core_market": "refresh_core_market",
    "refresh_core_onchain": "refresh_core_onchain",
    "refresh_watch_rows": "refresh_watch_rows",
    "refresh_volume_baselines": "refresh_volume_baselines",
    "evaluate_alerts": "evaluate_alerts",
}


async def run(names: list[str]) -> None:
    from app.worker import jobs
    from app.worker.settings import on_shutdown, on_startup

    ctx: dict[str, object] = {"skip_startup_jobs": True}
    await on_startup(ctx)
    try:
        for name in names:
            print(f"running {name}")
            await getattr(jobs, JOBS[name])(ctx)
    finally:
        await on_shutdown(ctx)


def main(argv: list[str]) -> int:
    names = argv[1:]
    unknown = [n for n in names if n not in JOBS]
    if not names or unknown:
        print(
            f"usage: python -m app.worker.run_job <job>...  jobs: {', '.join(JOBS)}",
            file=sys.stderr,
        )
        return 2
    asyncio.run(run(names))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
