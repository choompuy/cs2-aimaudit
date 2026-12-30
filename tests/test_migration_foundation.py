"""Contracts shared by the Python formatters and the web client."""

import json
from pathlib import Path
from ui import fmt

ROOT = Path(__file__).resolve().parents[1]


def test_shared_format_vectors():
    functions = {
        "fmt_ratio": fmt.fmt_ratio, "fmt_pct": fmt.fmt_pct,
        "fmt_deg": fmt.fmt_deg, "fmt_s": fmt.fmt_s, "fmt_money": fmt.fmt_money,
    }
    vectors = json.loads((ROOT / "tests/vectors/fmt.json").read_text(encoding="utf-8"))
    for vector in vectors:
        assert functions[vector["fn"]](vector["value"], **({"nd": vector["nd"]} if "nd" in vector else {})) == vector["expected"]
