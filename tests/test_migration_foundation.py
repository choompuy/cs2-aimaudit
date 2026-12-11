"""Phase 0 contracts shared by the legacy and future web clients."""

import json
from pathlib import Path


from ui import fmt
import theme

ROOT = Path(__file__).resolve().parents[1]


def test_shared_format_vectors():
    functions = {
        "fmt_ratio": fmt.fmt_ratio, "fmt_pct": fmt.fmt_pct,
        "fmt_deg": fmt.fmt_deg, "fmt_s": fmt.fmt_s, "fmt_money": fmt.fmt_money,
    }
    vectors = json.loads((ROOT / "tests/vectors/fmt.json").read_text(encoding="utf-8"))
    for vector in vectors:
        assert functions[vector["fn"]](vector["value"], **({"nd": vector["nd"]} if "nd" in vector else {})) == vector["expected"]


def test_web_tokens_are_generated_from_graphite():
    tokens = theme.tokens("graphite")
    css = (ROOT / "web/src/styles/tokens.css").read_text(encoding="utf-8")
    ts = (ROOT / "web/src/lib/tokens.ts").read_text(encoding="utf-8")
    for key, value in tokens.items():
        css_name = "--" + key.replace(".", "-")
        assert f"{css_name}: {value};" in css
        assert f'"{key}": "{value}"' in ts


def test_framework_free_layers_do_not_import_streamlit():
    for package in ("core", "store", "sources"):
        for path in (ROOT / package).rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            assert "import streamlit" not in source and "from streamlit" not in source, path
