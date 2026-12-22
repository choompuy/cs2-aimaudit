"""Shared source for CS2 map artwork and calibrated radar images."""

import re

BASE = "https://raw.githubusercontent.com/MurkyYT/cs2-map-icons/main"
NAME = re.compile(r"^[a-z0-9_]{1,80}$")
MANIFEST_URL = BASE + "/data/available.json"
