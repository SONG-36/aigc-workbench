"""Video observations and shared favorites in the existing SQLite transaction boundary."""

from dataclasses import asdict
import time

from .persistence import SQLiteTaskStore
from .video_discovery import VideoDiscoveryError, VideoMetadata, VideoMedia


VIDEO_SELECT = """SELECT i.*, f.saved_at FROM video_discovery_items i
    LEFT JOIN video_discovery_favorites f ON f.video_id = i.video_id"""


def video_record(row, media=None) -> dict:
    result = dict(row)
    result["is_favorited"] = result["saved_at"] is not None
    result["cover_url"] = None
    result["download_status"] = 'needs_refresh' if media is None else media['status']
    if media is not None and media['status'] == 'ready' and (media['expires_at'] or 0) <= time.time():
        result["download_status"] = 'expired'
    return result


class VideoDiscoveryStore:
    def __init__(self, database: SQLiteTaskStore):
        self.database = database

    def _record(self, db, row):
        if row is None:
            raise VideoDiscoveryError("VIDEO_NOT_FOUND", "视频尚未通过搜索保存，请重新查询。")
        return video_record(row, db.execute('SELECT status,expires_at FROM video_discovery_media WHERE video_id=?',
                                           (row['video_id'],)).fetchone())

    def get(self, video_id):
        with self.database.connection() as db:
            return self._record(db, db.execute(VIDEO_SELECT + ' WHERE i.video_id=?', (video_id,)).fetchone())

    def media(self, video_id):
        with self.database.connection() as db:
            row = db.execute('SELECT * FROM video_discovery_media WHERE video_id=?', (video_id,)).fetchone()
            return None if row is None else VideoMedia(**{k: row[k] for k in VideoMedia.__dataclass_fields__})

    @staticmethod
    def _save_media(db, identity, media):
        db.execute("""INSERT INTO video_discovery_media
            (video_id,status,observed_at,source_url,expires_at,expected_size,expected_md5)
            VALUES (:video_id,:status,:observed_at,:source_url,:expires_at,:expected_size,:expected_md5)
            ON CONFLICT(video_id) DO UPDATE SET status=excluded.status,observed_at=excluded.observed_at,
            source_url=excluded.source_url,expires_at=excluded.expires_at,
            expected_size=excluded.expected_size,expected_md5=excluded.expected_md5
            WHERE excluded.observed_at >= video_discovery_media.observed_at""", {'video_id': identity, **asdict(media)})

    def save_media(self, identity, media):
        with self.database.connection(write=True) as db:
            self._save_media(db, identity, media)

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
                if item.media is not None:
                    self._save_media(db, item.video_id, item.media)
            return [self._record(db, db.execute(VIDEO_SELECT + " WHERE i.video_id=?", (item.video_id,)).fetchone())
                    for item in items]

    def list_favorites(self) -> list[dict]:
        with self.database.connection() as db:
            return [self._record(db, row) for row in db.execute(
                VIDEO_SELECT + " WHERE f.video_id IS NOT NULL ORDER BY f.saved_at DESC, i.video_id")]

    def favorite(self, video_id: str, saved_at: str) -> dict:
        with self.database.connection(write=True) as db:
            if db.execute("SELECT 1 FROM video_discovery_items WHERE video_id=?", (video_id,)).fetchone() is None:
                raise VideoDiscoveryError("VIDEO_NOT_FOUND", "视频尚未通过搜索保存，请重新查询。")
            db.execute("""INSERT INTO video_discovery_favorites (video_id,saved_at) VALUES (?,?)
                ON CONFLICT(video_id) DO NOTHING""", (video_id, saved_at))
            return self._record(db, db.execute(VIDEO_SELECT + " WHERE i.video_id=?", (video_id,)).fetchone())

    def remove_favorite(self, video_id: str) -> None:
        with self.database.connection(write=True) as db:
            db.execute("DELETE FROM video_discovery_favorites WHERE video_id=?", (video_id,))
