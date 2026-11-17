"""Shared video reference library. Search observations and favorites have separate lifetimes."""

from dataclasses import dataclass, field
from datetime import datetime, timezone
import re
from typing import TYPE_CHECKING

from .config import CredentialConfigError, Settings, load_video_discovery_credentials

if TYPE_CHECKING:
    from .video_discovery_provider import ScrapeCreatorsTT17Provider
    from .video_discovery_store import VideoDiscoveryStore


class VideoDiscoveryError(Exception):
    def __init__(self, code: str, message: str, *, outcome_unknown: bool = False):
        super().__init__(message)
        self.code = code
        self.outcome_unknown = outcome_unknown


def video_identity(value: object) -> str | None:
    if type(value) is int:
        value = str(value)
    if isinstance(value, str) and re.fullmatch(r"[0-9]{1,64}", value.strip()):
        return value.strip()
    return None


def search_region(value: object) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z]{2}", value.strip()):
        raise VideoDiscoveryError("VIDEO_REGION_INVALID", "地区需要两位英文字母国家代码。")
    return value.strip().upper()


@dataclass(frozen=True)
class VideoMedia:
    status: str
    observed_at: str
    source_url: str | None = field(default=None, repr=False)
    expires_at: int | None = None
    expected_size: int | None = None
    expected_md5: str | None = None


@dataclass(frozen=True)
class VideoMetadata:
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
    region: str = "US"
    date_posted: str = "this-week"
    cover_url: str | None = None
    media: VideoMedia | None = field(default=None, repr=False)


class VideoDiscoveryService:
    def __init__(self, settings: Settings, store: "VideoDiscoveryStore", provider: "ScrapeCreatorsTT17Provider", downloader=None):
        self.settings = settings
        self.store = store
        self.provider = provider
        self.downloader = downloader

    def search(self, query: str, region: str = "US") -> dict:
        if not isinstance(query, str) or not 1 <= len(query.strip()) <= 200:
            raise VideoDiscoveryError("VIDEO_QUERY_INVALID", "搜索关键词需要 1～200 个字符。")
        region = search_region(region)
        key = self._key()
        result = self.provider.search(query.strip(), key, region)
        items = self.store.save_search(result.items)
        for record, video in zip(items, result.items):
            # Cover URLs can expire, so expose only the cover from this observation.
            record["cover_url"] = video.cover_url if record["observed_at"] == video.observed_at else None
        return {
            "items": items,
            "query": query.strip(), "region": region, "date_posted": "this-week",
            "observed_at": result.observed_at,
            "skipped_count": result.skipped_count, "duplicate_count": result.duplicate_count,
            "provider_usage": {"credits_charged": result.credits_charged,
                               "credits_remaining": result.credits_remaining},
        }

    def _key(self):
        if not self.settings.enable_video_search:
            raise VideoDiscoveryError("VIDEO_SEARCH_DISABLED", "视频搜索尚未启用。")
        try:
            key = load_video_discovery_credentials(self.settings.video_discovery_key_file)
        except CredentialConfigError:
            raise VideoDiscoveryError("VIDEO_KEY_INVALID", "视频供应商凭证配置无效。") from None
        if key is None:
            raise VideoDiscoveryError("VIDEO_KEY_MISSING", "缺少视频供应商 API Key。")
        return key

    def refresh_media(self, video_id: str) -> dict:
        identity = self._require_identity(video_id)
        record = self.store.get(identity)
        # Only a known canonical TikTok link can be sent to TT-06. No caller-supplied URL or flags.
        media, charged, remaining = self.provider.refresh_media(record, self._key())
        self.store.save_media(identity, media)
        return {"video": self.store.get(identity),
                "provider_usage": {"credits_charged": charged, "credits_remaining": remaining}}

    def download(self, video_id: str):
        identity = self._require_identity(video_id)
        self.store.get(identity)
        return self.downloader.prepare(self.store.media(identity))

    def list_favorites(self) -> list[dict]:
        return self.store.list_favorites()

    def favorite(self, video_id: str) -> dict:
        identity = self._require_identity(video_id)
        return self.store.favorite(identity, datetime.now(timezone.utc).isoformat(timespec="microseconds"))

    def remove_favorite(self, video_id: str) -> None:
        self.store.remove_favorite(self._require_identity(video_id))

    @staticmethod
    def _require_identity(value: str) -> str:
        identity = video_identity(value)
        if identity is None:
            raise VideoDiscoveryError("VIDEO_ID_INVALID", "视频 ID 格式无效。")
        return identity
