import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures" / "coingecko"


def load_fixture(name: str) -> Any:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
