#!/usr/bin/env python3
"""Sync the map artwork, calibrated radars and rank artwork from pinned sources."""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools import fetch_map_artwork, fetch_radars, fetch_ranks  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--if-missing", action="store_true", help="skip complete local sets")
    args = parser.parse_args(argv)
    flags = ["--if-missing"] if args.if_missing else []
    results = [loader.main(flags) for loader in (fetch_radars, fetch_map_artwork, fetch_ranks)]
    return int(any(results))


if __name__ == "__main__":
    raise SystemExit(main())
