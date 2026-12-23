"""Shared source for CS2 map artwork and calibrated radar images."""

import re

COMMIT = "78dac4dcff3238630d8fd3998ee71c20b50a6b96"
REPOSITORY = "https://raw.githubusercontent.com/MurkyYT/cs2-map-icons"
BASE = f"{REPOSITORY}/{COMMIT}"
# Upstream manifest links are generated with /main/ even at a pinned commit.
UPSTREAM_BASE = f"{REPOSITORY}/main"
NAME = re.compile(r"^[a-z0-9_]{1,80}$")
MANIFEST_URL = BASE + "/data/available.json"


def asset_path(url: object, directory: str) -> str | None:
    """Return the filename from a manifest link in the expected directory."""
    if not isinstance(url, str):
        return None
    for base in (BASE, UPSTREAM_BASE):
        prefix = f"{base}/{directory}/"
        if url.startswith(prefix):
            filename = url.removeprefix(prefix)
            if filename and "/" not in filename:
                return filename
    return None
