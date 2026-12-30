#!/usr/bin/env python3
"""
Downloads the weapon / status icons (flat white silhouettes, CS2 kill-feed
style) and their manifest.

The icons are Valve's artwork (the same HUD art Counter-Strike itself
shows), mirrored in the open icon collection github.com/Juknum/counter-strike-icons
(the art belongs to Valve and is NOT licensed by this
repository). They are kept on YOUR machine in the data folder next to
start.bat, exactly like the radar images, and are never committed here.
The app itself never touches the network: only this script does.

    python tools\\fetch_icons.py                # download (or re-download) now
    python tools\\fetch_icons.py --if-missing   # what start.bat runs on every start
    python tools\\fetch_icons.py --dest DIR     # another folder (AIMAUDIT_ICON_DIR=DIR)
    python tools\\fetch_icons.py --source game --cs2-dir "C:\\...\\Counter-Strike Global Offensive"
                                                 # decompile straight from an installed
                                                 # CS2 (needs Source2Viewer-CLI on PATH,
                                                 # or AIMAUDIT_S2V=<path to the binary>)

--if-missing is made for the launcher and never blocks it:
  * the icons are already there  -> does nothing, instantly;
  * AIMAUDIT_NO_ICONS=1 is set   -> does nothing (opt out of the download);
  * no internet / GitHub blocked -> says so, exits 0, and does not retry for
    a day (the UI falls back to weapon names as text).

Every file is verified against a pinned SHA-256 before it is saved (the
hash of the SANITIZED content - scripts, event handlers, external
references and DOCTYPEs are stripped first, see ui/icons.py); a file that
does not match is skipped, not saved. The "game" source decompiles the
icons straight out of pak01_dir.vpk for weapons newer than the pinned
mirror commit; the paths inside the VPK are DISCOVERED through
--vpk_list, not assumed (see docs/ASSETS.md: that flow could not be
verified against a real CS2 install).

Result: DIR/<key>.svg and DIR/manifest.json
    {"<key>": {"file": "<key>.svg", "w": 678, "h": 222,
               "sha256": "<pin>", "source": "mirror" | "game"}}
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys

# the data folder / the sanitizer live with the app (see store/)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import store  # noqa: E402
from tools import fetchutil  # noqa: E402
from tools.icon_sources import (  # noqa: E402
    COMMIT,
    ICON_PATH,
    IMAGE_FILE,
    IMAGE_SHA,
    REPO,
    URL,
    WEAPON_SHA,
)
from ui.icons import sanitize_svg, svg_size  # noqa: E402

# the seams tests monkeypatch: module-level names, shared code in fetchutil
_get = fetchutil.get
_write = fetchutil.write

TIMEOUT_AUTO, TIMEOUT_FULL = 12.0, 60.0


def present(dest: str) -> bool:
    """The icons are installed: a manifest that covers every pinned key with
    the CURRENT pins. A set downloaded from an older mirror commit (the
    recorded sha256 no longer matches the pin) counts as missing, so the
    launcher re-downloads it once. ``"source": "game"`` entries are exempt:
    they were decompiled locally and never match a mirror pin."""
    manifest = _read_manifest(dest)
    for key, pin in {**WEAPON_SHA, **IMAGE_SHA}.items():
        meta = manifest.get(key)
        if not isinstance(meta, dict):
            return False
        if meta.get("source") == "game":
            continue
        if meta.get("sha256") != pin:
            return False
    return True


def _read_manifest(dest: str) -> dict:
    return store.read_json(os.path.join(dest, "manifest.json"))


# ------------------------------------------------------------ game source
CS2_DIR_NAME = "Counter-Strike Global Offensive"


def _steam_roots() -> list[str]:
    """Default Steam install folders (checked only when no --cs2-dir/env)."""
    env = os.environ.get("ProgramFiles(x86)") or r"C:\Program Files (x86)"
    pf = os.environ.get("ProgramFiles") or r"C:\Program Files"
    return [os.path.join(env, "Steam"), os.path.join(pf, "Steam")]


def find_cs2_dir(explicit: str | None = None) -> str | None:
    """
    The CS2 game folder (the one with game/csgo/pak01_dir.vpk), or None.
    `explicit` (--cs2-dir / AIMAUDIT_CS2_DIR) wins; otherwise every default
    Steam root's steamapps/libraryfolders.vdf is read and its library
    folders are scanned for steamapps/common/<CS2_DIR_NAME>.
    """
    cands = [explicit] if explicit else []
    cands += [e for e in (os.environ.get("AIMAUDIT_CS2_DIR"),) if e]
    if not cands:
        for root in _steam_roots():
            if not os.path.isdir(root):
                continue
            cands += _libraries(os.path.join(root, "steamapps", "libraryfolders.vdf"))
            cands.append(root)
    for c in cands:
        if _is_cs2_dir(os.path.abspath(os.path.expanduser(c))):
            return os.path.abspath(os.path.expanduser(c))
    return None


def _libraries(vdf: str) -> list[str]:
    """Library folders listed in a Steam libraryfolders.vdf (pure regex)."""
    try:
        with open(vdf, encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError:
        return []
    return [os.path.normpath(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', text)]


def _is_cs2_dir(path: str) -> bool:
    return os.path.isfile(os.path.join(path, "game", "csgo", "pak01_dir.vpk")) or (
        os.path.isdir(path) and os.path.isfile(os.path.join(path, "pak01_dir.vpk"))
    )


def _s2v_binary() -> str | None:
    """Source2Viewer-CLI (ValveResourceFormat, MIT): PATH or AIMAUDIT_S2V."""
    env = os.environ.get("AIMAUDIT_S2V")
    if env and os.path.isfile(env):
        return env
    return shutil.which("Source2Viewer-CLI") or shutil.which("Source2Viewer-CLI.exe")


def _run_s2v(binary: str, args: list[str], timeout: float) -> str:
    res = subprocess.run(
        [binary, *args], capture_output=True, text=True, timeout=timeout
    )
    if res.returncode != 0:
        raise RuntimeError(
            f"Source2Viewer-CLI exited with {res.returncode}: {res.stderr.strip()[:200]}"
        )
    return res.stdout


def _vpk_path(cs2_dir: str) -> str:
    p = os.path.join(cs2_dir, "game", "csgo", "pak01_dir.vpk")
    return p if os.path.isfile(p) else os.path.join(cs2_dir, "pak01_dir.vpk")


def _list_vsvg(binary: str, vpk: str) -> list[str]:
    """Every .vsvg_c path inside the VPK (one --vpk_list run)."""
    out = _run_s2v(binary, ["--input", vpk, "--vpk_list", "--vpk_extensions", "vsvg_c"], 600)
    return [ln.strip() for ln in out.splitlines() if ln.strip().endswith(".vsvg_c")]


_HUD_HINTS = ("hud", "panorama", "icons", "killfeed")


def _pick_path(paths: list[str], key: str) -> str | None:
    """The path that is most likely THIS weapon's HUD icon: prefer paths
    with a HUD-ish folder in them, then the shortest match."""
    matches = [p for p in paths if p.lower().endswith(f"/{key}.vsvg_c") or p.lower() == f"{key}.vsvg_c"]
    if not matches:
        return None
    ranked = sorted(
        matches,
        key=lambda p: (
            not any(h in p.lower() for h in _HUD_HINTS),
            len(p.split("/")),
            len(p),
        ),
    )
    return ranked[0]


def _game_wanted(keys) -> dict[str, str]:
    """app key -> the name to look for inside the VPK: the badge icons are
    named differently than the app spells them (IMAGE_FILE); weapons carry
    their own names."""
    return {k: IMAGE_FILE.get(k, k) for k in keys}


def fetch_game(dest: str, cs2_dir: str, wanted: dict[str, str], timeout: float) -> int:
    """
    Decompile the wanted icons straight out of the installed game.
    `wanted`: {key: filename-inside-the-vpk-without-extension} - the HUD
    names the files like the demos name the weapons, with exceptions the
    caller maps beforehand. Returns the number of icons saved.
    """
    binary = _s2v_binary()
    if not binary:
        raise RuntimeError(
            "Source2Viewer-CLI was not found (set AIMAUDIT_S2V or add it to PATH)"
        )
    vpk = _vpk_path(cs2_dir)
    paths = _list_vsvg(binary, vpk)
    picked = {}
    for key in wanted:
        p = _pick_path(paths, wanted[key])
        if p:
            picked[key] = p
    n = 0
    os.makedirs(dest, exist_ok=True)
    # the decompile output lives INSIDE the icons folder (never the system
    # temp: tests/test_static.py keeps every module inside the app folder)
    tmp = os.path.join(dest, ".tmp_s2v")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    try:
        for key, path in picked.items():
            out_dir = os.path.join(tmp, key)
            os.makedirs(out_dir, exist_ok=True)
            _run_s2v(
                binary,
                [
                    "--input", vpk, "--vpk_filepath", path,
                    "--vpk_decompile", "--output", out_dir,
                ],
                timeout,
            )
            svg = next(
                (f for f in _walk_files(out_dir) if f.endswith(".svg")),
                None,
            )
            if not svg:
                continue
            with open(svg, "rb") as fh:
                text = sanitize_svg(fh.read())
            size = svg_size(text) or (0, 0)
            _write(os.path.join(dest, f"{key}.svg"), text.encode("utf-8"))
            _manifest_set(dest, key, f"{key}.svg", size[0], size[1], "game")
            n += 1
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return n


def _walk_files(root: str):
    for r, _dirs, names in os.walk(root):
        for n in names:
            yield os.path.join(r, n)


# --------------------------------------------------------------- manifest
def _manifest_set(dest: str, key: str, file: str, w: int, h: int, source: str) -> None:
    m = _read_manifest(dest)
    import hashlib

    with open(os.path.join(dest, file), "rb") as fh:
        digest = hashlib.sha256(fh.read()).hexdigest()
    m[key] = {"file": file, "w": int(w), "h": int(h), "sha256": digest, "source": source}
    _write(os.path.join(dest, "manifest.json"), json.dumps(m, indent=1).encode("utf-8"))


def download_mirror(dest: str, timeout: float) -> tuple[int, int]:
    """
    Fetch the pinned set from the mirror. Returns (saved, skipped): a file
    whose sanitized content does not hash to its pin is skipped, a network
    error raises (the caller decides how loud to be). The manifest is
    rewritten only with the keys that are really on disk afterwards.
    """
    os.makedirs(dest, exist_ok=True)
    manifest = _read_manifest(dest)
    wanted: dict[str, tuple[str, str]] = {}
    wanted.update({k: (ICON_PATH[k], h) for k, h in WEAPON_SHA.items()})
    wanted.update({k: (ICON_PATH[k], IMAGE_SHA[k]) for k in IMAGE_SHA})
    saved = skipped = 0
    import hashlib

    for key, (path, pin) in wanted.items():
        target = os.path.join(dest, f"{key}.svg")
        if os.path.isfile(target):
            try:
                with open(target, "rb") as fh:
                    if hashlib.sha256(fh.read()).hexdigest() == pin:
                        continue  # already there, verified
            except OSError:
                pass
        raw = _get(
            URL.format(repo=REPO, commit=COMMIT, path=path),
            timeout,
        )
        text = sanitize_svg(raw)
        if hashlib.sha256(text.encode("utf-8")).hexdigest() != pin:
            skipped += 1
            print(f"  SHA-256 mismatch for {path} - skipped")
            continue
        size = svg_size(text) or (0, 0)
        _write(target, text.encode("utf-8"))
        manifest[key] = {
            "file": f"{key}.svg",
            "w": int(size[0]),
            "h": int(size[1]),
            "sha256": pin,
            "source": "mirror",
        }
        saved += 1
    # drop entries whose file is gone or whose key is no longer pinned
    # (a mirror-set migration leaves the old keys behind), keep the rest
    manifest = {
        k: v
        for k, v in manifest.items()
        if k in wanted
        and os.path.isfile(os.path.join(dest, str(v.get("file") or "")))
    }
    _write(os.path.join(dest, "manifest.json"), json.dumps(manifest, indent=1).encode("utf-8"))
    return saved, skipped


def _gate(dest: str) -> bool:
    """Launcher mode pre-checks: True when the download should proceed."""
    if os.environ.get("AIMAUDIT_NO_ICONS"):
        return False
    if present(dest):
        return False
    if fetchutil.recently_failed(dest):
        print("  Icons: the last download failed, not retrying yet.")
        print("  Retry any time with:  python tools\\fetch_icons.py")
        return False
    print("  Downloading the weapon icons for the UI (about 1 MB, once)...")
    return True


def _acquire(args, dest: str, auto: bool) -> int:
    """Download from the chosen source. On success the previous failure
    mark is cleared; launcher mode turns any failure into a friendly
    message + a mark (exit 0), manual runs report exit 1."""
    try:
        if args.source == "game":
            cs2 = find_cs2_dir(args.cs2_dir)
            if not cs2:
                raise RuntimeError("no Counter-Strike 2 installation found (use --cs2-dir)")
            n = fetch_game(
                dest, cs2, _game_wanted(set(WEAPON_SHA) | set(IMAGE_SHA)), timeout=TIMEOUT_FULL
            )
            print(f"  Icons from the game: {n} in {dest}")
        else:
            saved, skipped = download_mirror(dest, timeout=TIMEOUT_AUTO if auto else TIMEOUT_FULL)
            if args.source == "auto" and (skipped or saved < len(WEAPON_SHA) + len(IMAGE_SHA)):
                cs2 = find_cs2_dir(args.cs2_dir)
                if cs2 and _s2v_binary():
                    missing = (set(WEAPON_SHA) | set(IMAGE_SHA)) - set(_read_manifest(dest))
                    fetch_game(dest, cs2, _game_wanted(missing), timeout=TIMEOUT_FULL)
            n = len(_read_manifest(dest))
            print(f"  Icons ready: {n} in {dest} ({saved} downloaded, {skipped} skipped)")
    except Exception as e:  # noqa: BLE001 - one friendly message for any failure
        if not auto:
            print(f"download failed: {e}", file=sys.stderr)
            return 1
        fetchutil.mark_failed(dest, e)
        print(f"  Could not download the icons ({e}).")
        print("  The UI shows weapon names as text instead. Retry later with:")
        print("      python tools\\fetch_icons.py")
        return 0
    fetchutil.clear_failed(dest)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dest", default=None, help="folder for the icons (default: data\\icons)")
    ap.add_argument(
        "--source",
        choices=("mirror", "game", "auto"),
        default="mirror",
        help="mirror: the pinned HUD commit (default); game: decompile from an "
        "installed CS2; auto: mirror first, game for what it could not deliver",
    )
    ap.add_argument("--cs2-dir", default=None, help="the CS2 folder (default: $AIMAUDIT_CS2_DIR or autodetect)")
    ap.add_argument(
        "--if-missing",
        action="store_true",
        help="launcher mode: do nothing when the icons are there, never fail",
    )
    args = ap.parse_args(argv)
    dest = args.dest or os.environ.get("AIMAUDIT_ICON_DIR") or store.icons_dir()
    auto = args.if_missing

    if auto and not _gate(dest):
        return 0
    code = _acquire(args, dest, auto)
    if code:
        return code
    if os.path.abspath(dest) != os.path.abspath(store.icons_dir()) and not os.environ.get("AIMAUDIT_ICON_DIR"):
        print(f"  set AIMAUDIT_ICON_DIR={dest} before starting the app")
    return 0


if __name__ == "__main__":
    sys.exit(main())
