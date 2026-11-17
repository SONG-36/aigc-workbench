"""Video observations and shared favorites in the existing SQLite transaction boundary."""

from dataclasses import asdict

from .persistence import SQLiteTaskStore
from .video_discovery import VideoDiscoveryError, VideoMetadata


VIDEO_SELECT = """SELECT i.*, f.saved_at FROM video_discovery_items i
    LEFT JOIN video_discovery_favorites f ON f.video_id = i.video_id"""


def video_record(row) -> dict:
    result = dict(row)
    result["is_favorited"] = result["saved_at"] is not None
    result["cover_url"] = None
    return result


class VideoDiscoveryStore:
    def __init__(self, database: SQLiteTaskStore):
        self.database = database

    def save_search(self, items: tuple[VideoMetadata, ...]) -> list[dict]:
        # The provider has finished before opening this short write transaction.
        with self.database.connection(write=True) as db:
            for item in items:
                db.execute("""INSERT INTO video_discovery_items (
                    video_id, video_url, author_id, author_handle, published_at_utc,
                    play_count, like_count, comment_count, title, video_region,
                    observed_at, query, region, date_posted
                ) VALUES (
                    :video_id, :video_url, :author_id, :author_handle, :published_at_utc,
                    :play_count, :like_count, :comment_count, :title, :video_region,
                    :observed_at, :query, :region, :date_posted
                ) ON CONFLICT(video_id) DO UPDATE SET
                    video_url=excluded.video_url, author_id=excluded.author_id,
                    author_handle=excluded.author_handle, published_at_utc=excluded.published_at_utc,
                    play_count=excluded.play_count, like_count=excluded.like_count,
                    comment_count=excluded.comment_count, title=excluded.title,
                    video_region=excluded.video_region, observed_at=excluded.observed_at,
                    query=excluded.query, region=excluded.region, date_posted=excluded.date_posted
                WHERE excluded.observed_at >= video_discovery_items.observed_at""", asdict(item))
            return [video_record(db.execute(VIDEO_SELECT + " WHERE i.video_id=?", (item.video_id,)).fetchone())
                    for item in items]

    def list_favorites(self) -> list[dict]:
        with self.database.connection() as db:
            return [video_record(row) for row in db.execute(
                VIDEO_SELECT + " WHERE f.video_id IS NOT NULL ORDER BY f.saved_at DESC, i.video_id")]

    def favorite(self, video_id: str, saved_at: str) -> dict:
        with self.database.connection(write=True) as db:
            if db.execute("SELECT 1 FROM video_discovery_items WHERE video_id=?", (video_id,)).fetchone() is None:
                raise VideoDiscoveryError("VIDEO_NOT_FOUND", "视频尚未通过搜索保存，请重新查询。")
            db.execute("""INSERT INTO video_discovery_favorites (video_id,saved_at) VALUES (?,?)
                ON CONFLICT(video_id) DO NOTHING""", (video_id, saved_at))
            return video_record(db.execute(VIDEO_SELECT + " WHERE i.video_id=?", (video_id,)).fetchone())

    def remove_favorite(self, video_id: str) -> None:
        with self.database.connection(write=True) as db:
            db.execute("DELETE FROM video_discovery_favorites WHERE video_id=?", (video_id,))
