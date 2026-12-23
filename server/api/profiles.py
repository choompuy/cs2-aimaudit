"""Public Steam profile images, served to the local client."""

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response

from sources.model import ProviderError
from sources.steam_profile import avatar_image

router = APIRouter(prefix="/api/profiles")


@router.get("/{steam_id}/avatar")
def profile_avatar(steam_id: str):
    try:
        image = avatar_image(steam_id)
    except (ValueError, ProviderError, OSError) as exc:
        raise HTTPException(status_code=404, detail="Avatar unavailable") from exc
    return Response(image, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})
