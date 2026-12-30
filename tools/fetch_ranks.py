"""Download CS2 competitive rank artwork into the local data folder."""

import argparse
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store
from tools import fetchutil

PINS = [
    "ffeaa1651284b019a5cdaee92788198994c8a38ff5979460870fb392217fd3d2",
    "a973977ec00713ac8cb91309bacc180472edf7208a59176bc148c1ffeadb7092",
    "92f3c42e17a06137f1b62563ed7ef40781daf59ef33e4f78c2f9e6801205260a",
    "da356a6c0e0a797fc1a1497c524a7509c35b989925ebac2a01b7c5d5ffecf244",
    "f934037b135c4a80da8368854e98b58a9ba965c05fcc9cc6830a14e7e7cbd85d",
    "6829162557e3a18d740d2340bb895810920686341c3bc8c97ab71b263f3573ec",
    "a2c2f71696c563e77ac812c707c88f406342c823f66dc0f334f4cca6f5b50db0",
    "c283c000035ce8be14fcfd295f92bd45e5b45881edb9771e345b32038a8df7ea",
    "dacbc4ac6ff8ec7234c0bcb176ab030748f3300c787c4c1b3822ab5a35d7ae46",
    "b03deff7409523ffd4a95c6438ac22fa1648dcfe8840b8e9f91f4b4a72b52c97",
    "6e5105999c4e217a2e5cbfeb748c270ce5a5f668584e6eb90fb2239a7030f785",
    "d15a27023a0dfe49a09c8b6a71017819d0873ca903edf3c07be589f4d403e2c4",
    "bb53c5b876d05aa48b6ea9bbc3ca9fd716a049fd0ac26e7872cff103e54396a9",
    "0039b183369517009b96799ef8ca40259de28eb7ca3e19b461d8a23d38732a6a",
    "5cd9cfa6f6609a88a2b80422357dc34c4970eea5ea8e45f9b48097a64c949ea5",
    "4c79d2c2b8bdd28d40b6e2a10c1fb67f912820932389a20870b8289f465f56f6",
    "2ac2d6c3e51bda191a292c998677194fe1631269becf9cafbd455ce485f67388",
    "c65a57676d1afda6079aa775f32eefe6368421b480150262b0d5541fcb3b7682",
]
COMMIT = "211ef3eb1c1870299b82e4b28ff42f6ce2cba16d"
BASE = f"https://raw.githubusercontent.com/Juknum/counter-strike-icons/{COMMIT}/cs2/panorama/images/icons/skillgroups"
FACEIT_COMMIT = "29d0a27fe40bfbadbb6174dd418794b79b676b7c"
FACEIT_BASE = f"https://raw.githubusercontent.com/Juknum/counter-strike-icons/{FACEIT_COMMIT}/faceit"
FACEIT_LEVELS = range(12)  # 0 = unranked, 1-10 = FACEIT skill levels, 11 = special badge


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--if-missing", action="store_true")
    args = parser.parse_args(argv)
    dest = os.path.join(store.data_dir(), "ranks")

    def present():
        try:
            for i, pin in enumerate(PINS, 1):
                with open(os.path.join(dest, f"skillgroup{i}.svg"), "rb") as fh:
                    if hashlib.sha256(fh.read()).hexdigest() != pin:
                        return False
            for level in FACEIT_LEVELS:
                with open(os.path.join(dest, "faceit", f"{level}.svg"), "rb") as fh:
                    if not fh.read().lstrip().startswith(b"<svg"):
                        return False
            return True
        except OSError:
            return False

    def download(timeout):
        os.makedirs(dest, exist_ok=True)
        for i, pin in enumerate(PINS, 1):
            path = os.path.join(dest, f"skillgroup{i}.svg")
            if os.path.isfile(path):
                with open(path, "rb") as fh:
                    if hashlib.sha256(fh.read()).hexdigest() == pin:
                        continue
            raw = fetchutil.get(f"{BASE}/skillgroup{i}.svg", timeout)
            if hashlib.sha256(raw).hexdigest() != pin:
                raise ValueError(f"Rank {i} checksum mismatch")
            fetchutil.write(path, raw)
        faceit_dir = os.path.join(dest, "faceit")
        os.makedirs(faceit_dir, exist_ok=True)
        for level in FACEIT_LEVELS:
            path = os.path.join(faceit_dir, f"{level}.svg")
            if os.path.isfile(path) and open(path, "rb").read().lstrip().startswith(b"<svg"):
                continue
            raw = fetchutil.get(f"{FACEIT_BASE}/{level}.svg", timeout)
            if b"<svg" not in raw[:512]:
                raise ValueError(f"FACEIT level {level} is not a valid SVG")
            fetchutil.write(path, raw)
        return 18 + len(FACEIT_LEVELS)

    return fetchutil.run(dest, what="Rank icons", if_missing=args.if_missing,
                         opt_out="AIMAUDIT_NO_ICONS", present=present, download=download)


if __name__ == "__main__":
    raise SystemExit(main())
