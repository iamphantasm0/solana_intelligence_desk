"""Run worker jobs once: ``python scripts/run_job.py refresh_core_market refresh_core_onchain``.

Thin wrapper around ``app.worker.run_job`` (which the container image can also run with
``python -m app.worker.run_job``).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.worker.run_job import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(sys.argv))
