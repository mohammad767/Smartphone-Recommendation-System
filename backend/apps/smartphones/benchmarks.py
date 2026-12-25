"""One published Geekbench 6 CPU measurement per exact chipset key."""

import json
from pathlib import Path

BENCHMARKS = json.loads(
    (Path(__file__).parent / "data/geekbench6.json").read_text(encoding="utf-8")
)
