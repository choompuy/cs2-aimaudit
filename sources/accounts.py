"""Steam accounts known on this PC, and where each one's demos are downloaded."""

from __future__ import annotations

import os
import re

import sources.inbox as inbox

_STEAMID_BASE = 76561197960265728
_USER = re.compile(r'"(\d{17})"\s*\{([^{}]*)\}')
_PAIR = re.compile(r'"([^"]+)"\s+"([^"]*)"')


def parse_loginusers(text: str) -> list[dict]:
    """config/loginusers.vdf -> accounts, the most recently used first."""
    found = []
    for steam_id, body in _USER.findall(text):
        fields = {key.lower(): value for key, value in _PAIR.findall(body)}
        stamp = fields.get("timestamp", "")
        found.append((
            fields.get("mostrecent") == "1",
            int(stamp) if stamp.isdigit() else 0,
            {"steam_id64": steam_id, "name": fields.get("personaname") or fields.get("accountname") or steam_id},
        ))
    found.sort(key=lambda item: item[:2], reverse=True)
    return [item[2] for item in found]


def local_accounts() -> list[dict]:
    root = inbox._steam_root()
    if not root:
        return []
    try:
        with open(os.path.join(root, "config", "loginusers.vdf"), encoding="utf-8", errors="replace") as fh:
            return parse_loginusers(fh.read())
    except OSError:
        return []


def active_steam_id64() -> str:
    """The account Steam is logged into now; else the last used one; "" when unknown."""
    if os.name == "nt":
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam\ActiveProcess") as key:
                value, _ = winreg.QueryValueEx(key, "ActiveUser")
            if value:
                return str(_STEAMID_BASE + int(value))
        except (OSError, ValueError):
            pass
    accounts = local_accounts()
    return accounts[0]["steam_id64"] if accounts else ""


def download_folder(settings: dict, steam_id64: str) -> str | None:
    """Folder to download into for this account; None means the app library.
    Raises ValueError when the chosen folder does not exist."""
    target = (settings.get("downloads") or {}).get(steam_id64) or {}
    mode = target.get("mode")
    if mode == "library":
        return None
    if mode == "custom":
        folder = str(target.get("dir") or "").strip()
        if not os.path.isdir(folder):
            raise ValueError(f"Download folder not found: {folder or '(empty)'}")
        return folder
    folders = inbox.cs2_replays_dirs(str(settings.get("replays_dir") or ""))
    if folders:
        return folders[0]
    if mode == "replays":
        raise ValueError("CS2 replays folder not found; set it in Settings")
    return None
