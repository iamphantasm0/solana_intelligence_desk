"""Write the FastAPI OpenAPI schema as deterministic JSON.

Usage: python scripts/export_openapi.py <output_path>
Run from the backend directory. Uses a dummy API key; never touches CoinGecko.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("COINGECKO_API_KEY", "ci-dummy")
os.environ.setdefault("ENV", "test")


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: export_openapi.py <output_path>", file=sys.stderr)
        return 2
    from app.main import create_app

    schema = create_app().openapi()
    out = Path(argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(schema, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
