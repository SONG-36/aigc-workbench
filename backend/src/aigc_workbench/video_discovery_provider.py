"""One TT-17 keyword page using the observed P01 response envelope."""

from dataclasses import dataclass
from datetime import datetime, timezone
import http.client
import json
import re
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .video_discovery import VideoDiscoveryError, VideoMetadata, video_identity

ENDPOINT = "https://api.scrapecreators.com/v1/tiktok/search/keyword"
TIMEOUT_SECONDS = 90
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
MAX_SQLITE_INTEGER = 2**63 - 1


class TT17Transport(Protocol):
    def get(self, url: str, *, headers: dict[str, str], timeout: int) -> tuple[int, bytes]: ...


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class UrllibTT17Transport:
    def get(self, url: str, *, headers: dict[str, str], timeout: int) -> tuple[int, bytes]:
        try:
            try:
                response = build_opener(NoRedirect()).open(Request(url, headers=headers), timeout=timeout)
            except HTTPError as exc:
                response = exc
            with response:
                status = response.code
                body = response.read(MAX_RESPONSE_BYTES + 1)
                if len(body) > MAX_RESPONSE_BYTES:
                    raise VideoDiscoveryError("VIDEO_RESPONSE_TOO_LARGE", "视频搜索响应超过大小限制。", outcome_unknown=True)
                declared = response.headers.get("Content-Length")
                if declared is not None and int(declared) != len(body):
                    raise VideoDiscoveryError("VIDEO_RESPONSE_INCOMPLETE", "视频搜索响应不完整，结果与消耗未确认。", outcome_unknown=True)
                return status, body
        except (OSError, URLError, http.client.HTTPException, ValueError):
            raise VideoDiscoveryError("VIDEO_TRANSPORT_ERROR", "视频搜索连接中断，结果与消耗未确认。", outcome_unknown=True) from None


@dataclass(frozen=True)
class TT17SearchResult:
    items: tuple[VideoMetadata, ...]
    observed_at: str
    skipped_count: int
    duplicate_count: int
    credits_charged: int | None = None
    credits_remaining: int | None = None


def nonnegative_integer(value: object) -> int | None:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,19}", value):
        value = int(value)
    if type(value) is int and 0 <= value <= MAX_SQLITE_INTEGER:
        return value
    return None


def text(value: object) -> str | None:
    if isinstance(value, str):
        return value.strip() or None
    return None


def video_url(value: object, identity: str) -> str | None:
    if not isinstance(value, str) or any(char.isspace() or ord(char) < 32 for char in value):
        return None
    try:
        parts = urlsplit(value)
        host = (parts.hostname or "").lower()
        if (parts.scheme != "https" or not (host == "tiktok.com" or host.endswith(".tiktok.com"))
                or parts.username is not None or parts.password is not None or parts.port not in (None, 443)
                or not re.fullmatch(r"/@[^/]+/video/" + re.escape(identity) + r"/?", parts.path)):
            return None
        return urlunsplit(("https", host, parts.path.rstrip("/"), "", ""))
    except ValueError:
        return None


def normalize_video(item: object, query: str, observed_at: str) -> VideoMetadata | None:
    video = item.get("aweme_info") if isinstance(item, dict) else None
    if not isinstance(video, dict):
        return None
    identity = video_identity(video.get("aweme_id"))
    if identity is None:
        return None
    url = video_url(video.get("url"), identity) or video_url(video.get("share_url"), identity)
    if url is None:
        return None
    author = video.get("author")
    author = author if isinstance(author, dict) else {}
    stats = video.get("statistics")
    stats = stats if isinstance(stats, dict) else {}
    epoch = nonnegative_integer(video.get("create_time"))
    published = None
    if epoch is not None:
        try:
            published = datetime.fromtimestamp(epoch, timezone.utc).isoformat()
        except (ValueError, OverflowError, OSError):
            pass
    return VideoMetadata(
        video_id=identity, video_url=url,
        author_id=video_identity(author.get("uid")), author_handle=text(author.get("unique_id")),
        published_at_utc=published,
        play_count=nonnegative_integer(stats.get("play_count")),
        like_count=nonnegative_integer(stats.get("digg_count")),
        comment_count=nonnegative_integer(stats.get("comment_count")),
        title=text(video.get("desc")), video_region=text(video.get("region")),
        observed_at=observed_at, query=query, cover_url=cover_url(video),
    )


def cover_url(video: dict) -> str | None:
    media = video.get("video")
    if not isinstance(media, dict):
        return None
    for name in ("cover", "origin_cover"):
        cover = media.get(name)
        urls = cover.get("url_list") if isinstance(cover, dict) else None
        if not isinstance(urls, list):
            continue
        for url in urls:
            if not isinstance(url, str) or any(char.isspace() or ord(char) < 32 for char in url):
                continue
            try:
                parts = urlsplit(url)
                if parts.scheme == "https" and parts.hostname and parts.username is None and parts.password is None and parts.port in (None, 443):
                    return url
            except ValueError:
                continue
    return None


class ScrapeCreatorsTT17Provider:
    def __init__(self, transport: TT17Transport | None = None):
        self.transport = transport if transport is not None else UrllibTT17Transport()

    def search(self, query: str, key: str) -> TT17SearchResult:
        url = ENDPOINT + "?" + urlencode({"query": query, "region": "US", "date_posted": "this-week"})
        status, body = self.transport.get(url, headers={
            "x-api-key": key, "Accept": "application/json", "Accept-Encoding": "identity",
        }, timeout=TIMEOUT_SECONDS)
        if status != 200:
            raise VideoDiscoveryError("VIDEO_PROVIDER_HTTP_ERROR", f"视频供应商返回 HTTP {status}。")
        if len(body) > MAX_RESPONSE_BYTES:
            raise VideoDiscoveryError("VIDEO_RESPONSE_TOO_LARGE", "视频搜索响应超过大小限制。", outcome_unknown=True)
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeError, RecursionError):
            raise VideoDiscoveryError("VIDEO_RESPONSE_INVALID", "视频供应商返回无法解析的响应。") from None
        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise VideoDiscoveryError("VIDEO_PROVIDER_ERROR", "视频供应商未确认搜索成功。")
        rows = payload.get("search_item_list")
        if not isinstance(rows, list):
            raise VideoDiscoveryError("VIDEO_RESPONSE_INVALID", "视频供应商搜索结果结构无效。")
        observed_at = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        items = {}
        skipped = duplicates = 0
        for row in rows:
            video = normalize_video(row, query, observed_at)
            if video is None:
                skipped += 1
            elif video.video_id in items:
                duplicates += 1
            else:
                items[video.video_id] = video
        return TT17SearchResult(tuple(items.values()), observed_at, skipped, duplicates,
            nonnegative_integer(payload.get("credits_charged")),
            nonnegative_integer(payload.get("credits_remaining")))
