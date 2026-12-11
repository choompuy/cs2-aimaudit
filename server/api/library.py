"""Read-only library API; mutations/import are added with the job service phase."""

from fastapi import APIRouter, Request, Response
from fastapi.responses import Response as RawResponse

from server.schemas import LibraryResponse
from server.services.library import library_snapshot

router = APIRouter(prefix="/api/library")


@router.get("", response_model=LibraryResponse)
def library(request: Request, response: Response):
    matches, signature = library_snapshot()
    etag = f'"{signature}"'
    response.headers["ETag"] = etag
    response.headers["X-Data-Version"] = signature
    response.headers["Cache-Control"] = "no-cache"
    if request.headers.get("if-none-match") == etag:
        return RawResponse(
            status_code=304,
            headers={"ETag": etag, "X-Data-Version": signature, "Cache-Control": "no-cache"},
        )
    return LibraryResponse(matches=matches, count=len(matches), signature=signature)
