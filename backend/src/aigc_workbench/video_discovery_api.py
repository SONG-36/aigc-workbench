"""Explicit search HTTP entry point for the video discovery service."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator
from starlette.concurrency import run_in_threadpool
from starlette.background import BackgroundTask

from .video_discovery import VideoDiscoveryError, VideoDiscoveryService, search_region

router = APIRouter(prefix="/api/video-discovery")


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(strict=True, min_length=1, max_length=200)
    region: str = Field(default='US', strict=True)

    @field_validator('region', mode='before')
    @classmethod
    def validate_region(cls, value):
        try:
            return search_region(value)
        except VideoDiscoveryError:
            raise ValueError('地区需要两位英文字母国家代码。') from None

    @field_validator("query", mode="before")
    @classmethod
    def trim_query(cls, value):
        return value.strip() if isinstance(value, str) else value


class VideoResponse(BaseModel):
    video_id: str
    video_url: str
    author_id: str | None
    author_handle: str | None
    published_at_utc: str | None
    play_count: int | None
    like_count: int | None
    comment_count: int | None
    title: str | None
    video_region: str | None
    observed_at: str
    query: str
    region: str
    date_posted: str
    is_favorited: bool
    saved_at: str | None
    cover_url: str | None = None
    download_status: Literal['ready', 'restricted', 'unknown', 'unavailable', 'expired', 'needs_refresh'] = 'needs_refresh'

    @field_serializer("play_count", "like_count", "comment_count")
    def exact_counter(self, value: int | None) -> int | str | None:
        # Large SQLite counters must survive JavaScript JSON decoding without rounding.
        return str(value) if value is not None and value > 2**53 - 1 else value


class ProviderUsage(BaseModel):
    credits_charged: int | None = None
    credits_remaining: int | None = None


class SearchResponse(BaseModel):
    items: list[VideoResponse]
    query: str
    region: str
    date_posted: str
    observed_at: str
    skipped_count: int
    duplicate_count: int
    provider_usage: ProviderUsage


class MediaRefreshResponse(BaseModel):
    video: VideoResponse
    provider_usage: ProviderUsage


def video_service(request: Request) -> VideoDiscoveryService:
    return request.app.state.video_discovery_service


def video_error(exc: VideoDiscoveryError) -> JSONResponse:
    status = {
        "VIDEO_QUERY_INVALID": 422, "VIDEO_ID_INVALID": 422, "VIDEO_NOT_FOUND": 404,
        "VIDEO_REGION_INVALID": 422, 'VIDEO_DOWNLOAD_DENIED': 403, 'VIDEO_MEDIA_UNAVAILABLE': 409,
        'VIDEO_MEDIA_MISSING': 409, 'VIDEO_MEDIA_EXPIRED': 410, 'VIDEO_DOWNLOAD_BUSY': 429,
        'VIDEO_MEDIA_NETWORK': 504,
        "VIDEO_SEARCH_DISABLED": 503, "VIDEO_KEY_MISSING": 503, "VIDEO_KEY_INVALID": 503,
        "VIDEO_TRANSPORT_ERROR": 504, "VIDEO_RESPONSE_INCOMPLETE": 502,
    }.get(exc.code, 502)
    return JSONResponse(status_code=status, headers={"Cache-Control": "no-store"}, content={
        "error": {"code": exc.code, "message": str(exc), "outcome_unknown": exc.outcome_unknown},
    })


@router.post("/search", response_model=SearchResponse)
async def search(body: SearchRequest, response: Response,
                 service: Annotated[VideoDiscoveryService, Depends(video_service)]):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await run_in_threadpool(service.search, body.query, body.region)
    except VideoDiscoveryError as exc:
        return video_error(exc)


@router.get("/favorites", response_model=list[VideoResponse])
async def favorites(response: Response, service: Annotated[VideoDiscoveryService, Depends(video_service)]):
    response.headers["Cache-Control"] = "no-store"
    return await run_in_threadpool(service.list_favorites)


@router.put("/favorites/{video_id}", response_model=VideoResponse)
async def favorite(video_id: str, response: Response,
                   service: Annotated[VideoDiscoveryService, Depends(video_service)]):
    response.headers["Cache-Control"] = "no-store"
    try:
        return await run_in_threadpool(service.favorite, video_id)
    except VideoDiscoveryError as exc:
        return video_error(exc)


@router.delete("/favorites/{video_id}", status_code=204)
async def remove_favorite(video_id: str, service: Annotated[VideoDiscoveryService, Depends(video_service)]):
    try:
        await run_in_threadpool(service.remove_favorite, video_id)
    except VideoDiscoveryError as exc:
        return video_error(exc)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})


@router.post('/videos/{video_id}/refresh-media', response_model=MediaRefreshResponse)
async def refresh_media(video_id: str, response: Response,
                        service: Annotated[VideoDiscoveryService, Depends(video_service)]):
    response.headers['Cache-Control'] = 'no-store'
    try:
        return await run_in_threadpool(service.refresh_media, video_id)
    except VideoDiscoveryError as exc:
        return video_error(exc)


@router.post('/videos/{video_id}/download')
async def download(video_id: str, request: Request,
                   service: Annotated[VideoDiscoveryService, Depends(video_service)]):
    try:
        prepared = await run_in_threadpool(service.download, video_id)
    except VideoDiscoveryError as exc:
        return video_error(exc)
    if await request.is_disconnected():
        prepared.close()
        return Response(status_code=499)
    return StreamingResponse(prepared.chunks(), media_type='video/mp4',
        background=BackgroundTask(prepared.close), headers={
            'Content-Disposition': f'attachment; filename="tiktok_{service._require_identity(video_id)}.mp4"',
            'Content-Length': str(prepared.size), 'X-Content-SHA256': prepared.sha256,
            'X-Content-Type-Options': 'nosniff', 'Cache-Control': 'no-store'})
