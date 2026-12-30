"""The globally selected Steam account: the sidebar switcher persists it in
accounts.json and every account-scoped view (library, dashboard) follows it."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

import store
from sources.accounts import active_steam_id64, local_accounts

router = APIRouter(prefix="/api/accounts")


class ActiveAccountPayload(BaseModel):
    steam_id64: str = Field(default="", max_length=64)


def _account_book() -> tuple[str, list[dict]]:
    """(active_account, accounts) — every Steam account the app knows, with names.
    The active account always resolves to a concrete SteamID64 when any account
    is known: stored choice → configured → the account Steam runs under → first known."""
    accounts = store.read_accounts()
    stored = str(accounts.get("active_account") or "").strip()
    configured = str(accounts.get("steam_id64") or "").strip()
    running = active_steam_id64()
    known = {item["steam_id64"]: item["name"] for item in local_accounts()}
    for sid in (configured, running, stored):
        if sid and sid not in known:
            known[sid] = sid
    active = stored or configured or running or next(iter(known), "")
    return active, [{"steam_id64": sid, "name": name} for sid, name in known.items()]


@router.get("")
def list_accounts():
    active, accounts = _account_book()
    return {"active": active, "accounts": accounts}


@router.put("/active")
def set_active_account(payload: ActiveAccountPayload):
    sid = payload.steam_id64.strip()
    accounts = store.read_accounts()
    accounts["active_account"] = sid
    accounts.setdefault("version", 1)
    if not store.write_accounts(accounts):
        from fastapi import HTTPException

        raise HTTPException(status_code=500, detail="Could not save accounts.json")
    active, book = _account_book()
    return {"active": active, "accounts": book}
