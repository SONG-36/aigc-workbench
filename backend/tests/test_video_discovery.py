"""M1 offline contracts using a whitelist projection of the actual P01 response."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from types import SimpleNamespace
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from aigc_workbench import config, persistence, video_discovery_provider as provider
from aigc_workbench.app import create_app
from aigc_workbench.config import Settings
from aigc_workbench.persistence import SQLiteTaskStore
from aigc_workbench.pilot_server import settings_from_file
from aigc_workbench.video_discovery import VideoDiscoveryError, VideoDiscoveryService
from aigc_workbench.video_discovery_store import VideoDiscoveryStore
from test_s01 import png, upload, slot

FIXTURE = Path(__file__).parent / "fixtures/tt17_p01.sanitized.json"
TEST_KEY = "OFFLINE_TEST_VIDEO_KEY"


class HistoricalTransport:
    def __init__(self):
        self.body = FIXTURE.read_bytes()
        self.status = 200
        self.calls = []

    def get(self, url, *, headers, timeout):
        self.calls.append((url, headers, timeout))
        return self.status, self.body


@pytest.fixture(autouse=True)
def isolated_video_credentials(monkeypatch, tmp_path):
    monkeypatch.delenv("SCRAPECREATORS_API_KEY", raising=False)
    monkeypatch.delenv("AIGC_VIDEO_DISCOVERY_KEY_FILE", raising=False)
    monkeypatch.setattr(config, "VIDEO_ENV_FILE", tmp_path / "absent-video.env")


@pytest.fixture
def service(tmp_path, monkeypatch):
    settings = Settings(tmp_path / "runtime", enable_video_search=True)
    database = SQLiteTaskStore(settings.database_path)
    database.initialize()
    wire = HistoricalTransport()
    monkeypatch.setenv("SCRAPECREATORS_API_KEY", TEST_KEY)
    return VideoDiscoveryService(settings, VideoDiscoveryStore(database), provider.ScrapeCreatorsTT17Provider(wire)), wire


def set_rows(wire, rows):
    wire.body = json.dumps({"success": True, "search_item_list": rows}).encode()


def first_row():
    return json.loads(FIXTURE.read_bytes())["search_item_list"][0]


def expect_error(code, operation):
    with pytest.raises(VideoDiscoveryError) as exc:
        operation()
    assert exc.value.code == code
    assert TEST_KEY not in str(exc.value)
    return exc.value


def test_actual_p01_projection_and_fixed_one_page_request(service):
    videos, wire = service
    assert sha256(FIXTURE.read_bytes()).hexdigest() == "f85d413fd3de41f96ce4b83fb77b3401dcdd6b2b2bde8898f0380ce613ef6be5"
    result = videos.search(" foam cannon ")
    assert len(result["items"]) == 19
    assert len({item["video_id"] for item in result["items"]}) == 19
    assert all(isinstance(item["video_id"], str) for item in result["items"])
    first = result["items"][0]
    assert first["video_id"] == "7708541981353348383"
    assert first["video_url"] == "https://www.tiktok.com/@mariaswash/video/7708541981353348383"
    assert first["published_at_utc"] == "2026-11-16T00:30:00+00:00"
    assert (first["play_count"], first["like_count"], first["comment_count"]) == (1612, 83, 16)
    assert [sum(item[field] for item in result["items"]) for field in ["play_count", "like_count", "comment_count"]] == [148021, 2032, 93]
    assert sum(item["comment_count"] == 0 for item in result["items"]) == 6
    assert all(not item["is_favorited"] for item in result["items"])
    assert result["skipped_count"] == result["duplicate_count"] == 0
    assert len(wire.calls) == 1
    url, headers, timeout = wire.calls[0]
    assert url.split("?")[0] == provider.ENDPOINT
    assert parse_qs(urlsplit(url).query) == {"query": ["foam cannon"], "region": ["US"], "date_posted": ["this-week"]}
    assert headers["x-api-key"] == TEST_KEY and timeout == 90


def test_exact_long_id_deduplication_preserves_distinct_ids(service):
    videos, wire = service
    first = first_row()
    second = deepcopy(first)
    second["aweme_info"]["aweme_id"] = "7708541981353348384"
    second["aweme_info"]["url"] = first["aweme_info"]["url"].replace("7708541981353348383", "7708541981353348384")
    set_rows(wire, [first, deepcopy(first), second])
    result = videos.search("foam cannon")
    assert [item["video_id"] for item in result["items"]] == ["7708541981353348383", "7708541981353348384"]
    assert result["duplicate_count"] == 1
    with videos.store.database.connection() as db:
        assert db.execute("SELECT count(*) FROM video_discovery_items").fetchone()[0] == 2


@pytest.mark.parametrize("identity", [None, True, 7708541981353348383.0, "7.7e18", "", "x", "-1", "1" * 65])
def test_invalid_id_is_skipped(service, identity):
    videos, wire = service
    row = first_row()
    row["aweme_info"]["aweme_id"] = identity
    set_rows(wire, [row])
    result = videos.search("foam cannon")
    assert result["items"] == [] and result["skipped_count"] == 1


@pytest.mark.parametrize("url", [
    "http://www.tiktok.com/@mariaswash/video/7708541981353348383",
    "https://tiktok.com.evil.test/@mariaswash/video/7708541981353348383",
    "https://user:pass@www.tiktok.com/@mariaswash/video/7708541981353348383",
    "https://www.tiktok.com:8080/@mariaswash/video/7708541981353348383",
    "https://www.tiktok.com/@mariaswash/video/7708541981353348384",
    "https://www.tiktok.com/", "javascript:alert(1)", "https://www.tiktok.com/\nvideo/7708541981353348383",
])
def test_invalid_or_mismatched_link_is_skipped(service, url):
    videos, wire = service
    row = first_row()
    row["aweme_info"]["url"] = url
    set_rows(wire, [row])
    result = videos.search("foam cannon")
    assert result["items"] == [] and result["skipped_count"] == 1


def test_fallback_link_zero_missing_and_invalid_fields(service):
    videos, wire = service
    row = first_row()
    source = row["aweme_info"]
    source["share_url"] = source.pop("url") + "?tracking=removed#fragment"
    source.update(create_time=0, author=None, desc=" TITLE ", statistics={"play_count": "0", "digg_count": False})
    set_rows(wire, [None, {"other": {}}, row])
    result = videos.search("foam cannon")
    item = result["items"][0]
    assert item["published_at_utc"] == "1970-01-01T00:00:00+00:00"
    assert item["play_count"] == 0 and item["like_count"] is None and item["comment_count"] is None
    assert item["author_id"] is None and item["author_handle"] is None and item["title"] == "TITLE"
    assert "?" not in item["video_url"] and "#" not in item["video_url"]
    assert result["skipped_count"] == 2


@pytest.mark.parametrize("value", [None, True, -1, 1.5, "", "unknown", 2**63, "9" * 500])
def test_unrepresentable_counters_and_timestamps_are_unknown(service, value):
    videos, wire = service
    row = first_row()
    row["aweme_info"].update(create_time=value, statistics={"play_count": value})
    set_rows(wire, [row])
    item = videos.search("foam cannon")["items"][0]
    assert item["play_count"] is None and item["published_at_utc"] is None


@pytest.mark.parametrize("status,body,code", [
    (401, b"private provider error", "VIDEO_PROVIDER_HTTP_ERROR"),
    (403, b"private provider error", "VIDEO_PROVIDER_HTTP_ERROR"),
    (429, b"private provider error", "VIDEO_PROVIDER_HTTP_ERROR"),
    (503, b"private provider error", "VIDEO_PROVIDER_HTTP_ERROR"),
    (302, b"redirect", "VIDEO_PROVIDER_HTTP_ERROR"),
    (200, b"not json", "VIDEO_RESPONSE_INVALID"),
    (200, b"[]", "VIDEO_PROVIDER_ERROR"),
    (200, b'{"success":false,"error":"private provider error"}', "VIDEO_PROVIDER_ERROR"),
    (200, b'{"success":"true","search_item_list":[]}', "VIDEO_PROVIDER_ERROR"),
    (200, b'{"success":true,"search_item_list":{}}', "VIDEO_RESPONSE_INVALID"),
])
def test_provider_failure_is_safe_and_preserves_saved_data(service, status, body, code):
    videos, wire = service
    old = videos.favorite(videos.search("foam cannon")["items"][0]["video_id"])
    wire.status, wire.body = status, body
    error = expect_error(code, lambda: videos.search("other"))
    assert "private provider error" not in str(error)
    assert len(wire.calls) == 2 and videos.list_favorites() == [old]


def test_legitimate_empty_result(service):
    videos, wire = service
    set_rows(wire, [])
    assert videos.search("no results")["items"] == []


def test_favorites_restart_refresh_and_idempotent_cancel(service):
    videos, wire = service
    identity = videos.search("foam cannon")["items"][0]["video_id"]
    saved = videos.favorite(identity)
    assert saved["is_favorited"] and videos.favorite(identity) == saved
    row = first_row()
    row["aweme_info"]["statistics"]["play_count"] = 2000
    set_rows(wire, [row])
    refreshed = videos.search("new keyword")["items"][0]
    assert refreshed["play_count"] == 2000 and refreshed["query"] == "new keyword"
    assert refreshed["saved_at"] == saved["saved_at"] and refreshed["is_favorited"]
    restarted = VideoDiscoveryService(videos.settings, VideoDiscoveryStore(SQLiteTaskStore(videos.settings.database_path)), videos.provider)
    assert restarted.list_favorites() == [refreshed]
    calls = len(wire.calls)
    restarted.remove_favorite(identity)
    restarted.remove_favorite(identity)
    assert restarted.list_favorites() == [] and len(wire.calls) == calls
    result = restarted.search("foam cannon")["items"][0]
    assert not result["is_favorited"] and result["saved_at"] is None


def test_concurrent_favorites_share_one_identity_and_timestamp(service):
    videos, wire = service
    identity = videos.search("foam cannon")["items"][0]["video_id"]
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: videos.favorite(identity), range(8)))
    assert len({row["saved_at"] for row in results}) == 1
    assert len(videos.list_favorites()) == 1 and len(wire.calls) == 1
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(lambda _: videos.remove_favorite(identity), range(8)))
    assert videos.list_favorites() == []


def test_stale_observation_cannot_overwrite_newer_metadata(service):
    videos, _ = service
    result = videos.provider.search("foam cannon", TEST_KEY)
    video = result.items[0]
    newer = replace(video, observed_at="2030-01-01T00:00:00.000000+00:00", play_count=9000)
    videos.store.save_search((newer,))
    saved = videos.favorite(video.video_id)
    assert videos.store.save_search((video,)) == [saved]


def test_failed_batch_write_rolls_back_all_video_updates(service):
    videos, _ = service
    result = videos.provider.search("foam cannon", TEST_KEY)
    videos.store.save_search(result.items)
    saved = videos.favorite(result.items[0].video_id)
    with pytest.raises(sqlite3.IntegrityError):
        videos.store.save_search((replace(result.items[0], title="ROLLBACK"), replace(result.items[1], play_count=-1)))
    assert videos.list_favorites() == [saved]
    with videos.store.database.connection(write=True) as db:
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO video_discovery_favorites VALUES (?,?)", ("999999", "test"))


def test_missing_key_disabled_search_and_unknown_id_leave_library_readable(service, monkeypatch):
    videos, wire = service
    saved = videos.favorite(videos.search("foam cannon")["items"][0]["video_id"])
    monkeypatch.delenv("SCRAPECREATORS_API_KEY")
    expect_error("VIDEO_KEY_MISSING", lambda: videos.search("foam cannon"))
    assert videos.list_favorites() == [saved]
    videos.settings = replace(videos.settings, enable_video_search=False)
    expect_error("VIDEO_SEARCH_DISABLED", lambda: videos.search("foam cannon"))
    expect_error("VIDEO_NOT_FOUND", lambda: videos.favorite("999999"))
    expect_error("VIDEO_ID_INVALID", lambda: videos.favorite("invalid"))
    videos.remove_favorite(saved["video_id"])
    assert videos.list_favorites() == [] and len(wire.calls) == 1


@pytest.mark.parametrize("query", [None, "", "   ", "x" * 201])
def test_invalid_search_input_never_calls_transport(service, query):
    videos, wire = service
    expect_error("VIDEO_QUERY_INVALID", lambda: videos.search(query))
    assert not wire.calls


def test_application_composition_with_images_disabled_and_no_startup_io(tmp_path, monkeypatch):
    settings = Settings(tmp_path / "runtime", enable_video_search=True)
    wire = HistoricalTransport()
    monkeypatch.setenv("SCRAPECREATORS_API_KEY", TEST_KEY)
    def forbidden(*args, **kwargs):
        raise AssertionError("startup must not read private credentials")
    monkeypatch.setattr(config, "_read_private_key", forbidden)
    with TestClient(create_app(settings, video_discovery_transport=wire), base_url="http://localhost") as client:
        assert not wire.calls
        videos = client.app.state.video_discovery_service
        assert len(videos.search("foam cannon")["items"]) == 19
        assert not settings.enable_c01_real and not settings.enable_workspace_generation
        assert client.get("/api/health").status_code == 200


def image_inventory(database):
    with sqlite3.connect(database) as db:
        definitions = db.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
        tables = [name for kind, name, _ in definitions if kind == "table"]
        rows = {name: db.execute('SELECT * FROM "' + name + '" ORDER BY rowid').fetchall() for name in tables}
    return definitions, rows


@pytest.fixture
def legacy_database(tmp_path, monkeypatch, png):
    settings = Settings(tmp_path / "legacy")
    tasks, assets = [], []
    # Exercise the existing V14 schema with the new additive step held out.
    with monkeypatch.context() as scope:
        scope.setattr(persistence, "V15_TABLES", ())
        scope.setattr(persistence.SQLiteTaskStore, "_upgrade_v16", lambda *args: None)
        with TestClient(create_app(settings), base_url="http://localhost") as client:
            for mode in ["quick_a", "quick_b", "listing"]:
                payload = {"title": mode, "mode": mode, "operation_id": str(uuid4())}
                if mode == "listing":
                    payload["listing_text"] = "Historical Listing product facts"
                created = client.post("/api/tasks", json=payload)
                assert created.status_code == 201
                identity = created.json()["id"]
                uploaded = upload(client, identity, png).json()
                asset = next(item for item in uploaded["assets"] if item["id"] == uploaded["uploaded_asset_id"])
                assert slot(client, identity).status_code == 201
                tasks.append(client.get("/api/tasks/" + identity).json())
                assets.append(asset)
    with sqlite3.connect(settings.database_path) as db:
        db.execute("PRAGMA user_version=14")
    return settings, tasks, assets, png


def test_v14_to_latest_preserves_image_schema_rows_assets_and_rollback(legacy_database, monkeypatch):
    settings, tasks, assets, png_bytes = legacy_database
    before_definitions, before_rows = image_inventory(settings.database_path)
    original = persistence.V15_TABLES
    monkeypatch.setattr(persistence, "V15_TABLES", original + ("INVALID MIGRATION SQL",))
    with pytest.raises(sqlite3.Error):
        SQLiteTaskStore(settings.database_path).initialize()
    assert image_inventory(settings.database_path) == (before_definitions, before_rows)
    with sqlite3.connect(settings.database_path) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 14
    monkeypatch.setattr(persistence, "V15_TABLES", original)
    database = SQLiteTaskStore(settings.database_path)
    database.initialize()
    database.initialize()
    after_definitions, after_rows = image_inventory(settings.database_path)
    assert [row for row in after_definitions if not row[1].startswith("video_discovery_")] == before_definitions
    assert {name: after_rows[name] for name in before_rows} == before_rows
    with database.connection() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 16
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
    with TestClient(create_app(settings), base_url="http://localhost") as client:
        assert client.get("/api/tasks").json() == sorted(tasks, key=lambda item: item["created_at"], reverse=True)
        for asset in assets:
            assert client.get(asset["url"]).content == png_bytes


def test_private_video_credentials_do_not_mutate_image_credentials(tmp_path, monkeypatch):
    key_file = tmp_path / "private-video.env"
    key_file.write_text("# backend-only\nSCRAPECREATORS_API_KEY='" + TEST_KEY + "'\n")
    key_file.chmod(0o600)
    monkeypatch.setenv("OPENAI_API_KEY", "OFFLINE_OPENAI")
    monkeypatch.setenv("DASHSCOPE_API_KEY", "OFFLINE_DASHSCOPE")
    monkeypatch.setenv("AIGC_PRIVATE_KEY_FILE", str(tmp_path / "different-image.env"))
    assert config.load_video_discovery_credentials(key_file) == TEST_KEY
    assert "SCRAPECREATORS_API_KEY" not in config.os.environ
    assert config.load_openai_credentials() == "KEY_CONFIGURED"
    assert config.load_provider_credentials() == "KEY_CONFIGURED"
    assert config.os.environ["OPENAI_API_KEY"] == "OFFLINE_OPENAI"
    assert config.os.environ["DASHSCOPE_API_KEY"] == "OFFLINE_DASHSCOPE"
    monkeypatch.setenv("SCRAPECREATORS_API_KEY", "OFFLINE_PROCESS_KEY")
    assert config.load_video_discovery_credentials(tmp_path / "absent") == "OFFLINE_PROCESS_KEY"


def test_service_reads_rotated_private_video_file_without_environment_mutation(service, tmp_path, monkeypatch):
    videos, wire = service
    monkeypatch.delenv("SCRAPECREATORS_API_KEY")
    path = tmp_path / "private-video.env"
    path.write_text("SCRAPECREATORS_API_KEY=" + TEST_KEY + "\n")
    path.chmod(0o600)
    videos.settings = replace(videos.settings, video_discovery_key_file=path)
    assert len(videos.search("foam cannon")["items"]) == 19
    assert wire.calls[-1][1]["x-api-key"] == TEST_KEY
    path.write_text("SCRAPECREATORS_API_KEY=OFFLINE_ROTATED_KEY\n")
    assert len(videos.search("foam cannon")["items"]) == 19
    assert wire.calls[-1][1]["x-api-key"] == "OFFLINE_ROTATED_KEY"
    assert "SCRAPECREATORS_API_KEY" not in config.os.environ


def test_relative_video_key_path_uses_repository_root(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "REPOSITORY_ROOT", tmp_path)
    monkeypatch.setenv("AIGC_VIDEO_DISCOVERY_KEY_FILE", "backend/video.env")
    path = tmp_path / "backend/video.env"
    path.parent.mkdir()
    path.write_text("SCRAPECREATORS_API_KEY=" + TEST_KEY + "\n")
    path.chmod(0o600)
    assert Settings.from_environment().video_discovery_key_file == path
    assert config.load_video_discovery_credentials() == TEST_KEY


@pytest.mark.parametrize("case", ["mode", "symlink", "owner", "duplicate", "unexpected", "interpolation", "invalid_process"])
def test_unsafe_video_key_fails_before_transport(service, tmp_path, monkeypatch, case):
    videos, wire = service
    monkeypatch.delenv("SCRAPECREATORS_API_KEY")
    path = tmp_path / "video.env"
    path.write_text("SCRAPECREATORS_API_KEY=" + TEST_KEY + "\n")
    path.chmod(0o600)
    if case == "mode":
        path.chmod(0o644)
    elif case == "symlink":
        link = tmp_path / "link.env"
        link.symlink_to(path)
        path = link
    elif case == "owner":
        info = path.stat()
        monkeypatch.setattr(config.os, "fstat", lambda _: SimpleNamespace(st_mode=info.st_mode, st_uid=config.os.getuid()+1, st_size=info.st_size))
    elif case == "duplicate":
        path.write_text("SCRAPECREATORS_API_KEY=a\nSCRAPECREATORS_API_KEY=b\n")
    elif case == "unexpected":
        path.write_text("OPENAI_API_KEY=OFFLINE_TEST\n")
    elif case == "interpolation":
        path.write_text("SCRAPECREATORS_API_KEY=$(OFFLINE_TEST)\n")
    else:
        monkeypatch.setenv("SCRAPECREATORS_API_KEY", "invalid\n" + TEST_KEY)
    videos.settings = replace(videos.settings, video_discovery_key_file=path)
    expect_error("VIDEO_KEY_INVALID", lambda: videos.search("foam cannon"))
    assert not wire.calls and videos.list_favorites() == []


def test_environment_and_pilot_video_config_are_independent(tmp_path, monkeypatch):
    monkeypatch.setenv("AIGC_ENABLE_VIDEO_SEARCH", "1")
    monkeypatch.setenv("AIGC_VIDEO_DISCOVERY_KEY_FILE", str(tmp_path / "video.env"))
    monkeypatch.setenv("AIGC_ENABLE_C01_REAL", "0")
    monkeypatch.setenv("AIGC_ENABLE_WORKSPACE_GENERATION", "0")
    for variable in ["AIGC_ENABLE_C06_REAL", "AIGC_ENABLE_C07_REAL", "AIGC_PRIVATE_KEY_FILE"]:
        monkeypatch.delenv(variable, raising=False)
    settings = Settings.from_environment()
    assert settings.enable_video_search and not settings.enable_c01_real and not settings.enable_workspace_generation
    path = tmp_path / "pilot.json"
    payload = {"bind_host": "127.0.0.1", "port": 8030, "hosts": ["127.0.0.1"], "networks": ["127.0.0.1/32"],
               "runtime_root": str(tmp_path), "data_dir": str(tmp_path / "runtime"), "frontend_dist": str(tmp_path / "dist"),
               "enable_real_ai": False, "enable_video_search": True, "video_discovery_key_file": str(tmp_path / "video.env")}
    path.write_text(json.dumps(payload))
    path.chmod(0o600)
    pilot, *_ = settings_from_file(path)
    assert pilot.enable_video_search and not pilot.enable_c01_real and not pilot.enable_workspace_generation
    assert pilot.video_discovery_key_file == tmp_path / "video.env"
    assert config.os.environ["AIGC_ENABLE_C06_REAL"] == "0"
    for field, value in [("enable_video_search", "true"), ("video_discovery_key_file", "relative.env")]:
        path.write_text(json.dumps({**payload, field: value}))
        with pytest.raises(ValueError):
            settings_from_file(path)


@pytest.mark.parametrize("body,declared,code", [
    (b"123456", None, "VIDEO_RESPONSE_TOO_LARGE"),
    (b"123", "4", "VIDEO_RESPONSE_INCOMPLETE"),
    (b"123", "invalid", "VIDEO_TRANSPORT_ERROR"),
])
def test_transport_bounds_and_partial_response_are_not_retried(monkeypatch, body, declared, code):
    response = BytesIO(body)
    response.code = 200
    response.headers = {} if declared is None else {"Content-Length": declared}
    calls = []
    def open_request(request, timeout):
        calls.append(request)
        return response
    monkeypatch.setattr(provider, "MAX_RESPONSE_BYTES", 5)
    monkeypatch.setattr(provider, "build_opener", lambda *args: SimpleNamespace(open=open_request))
    error = expect_error(code, lambda: provider.UrllibTT17Transport().get(provider.ENDPOINT, headers={}, timeout=90))
    assert error.outcome_unknown and len(calls) == 1 and response.closed


def test_transport_timeout_and_redirect_do_not_retry_or_leak(monkeypatch):
    calls = []
    def fail(request, timeout):
        calls.append(request)
        raise URLError(TEST_KEY)
    monkeypatch.setattr(provider, "build_opener", lambda *args: SimpleNamespace(open=fail))
    error = expect_error("VIDEO_TRANSPORT_ERROR", lambda: provider.ScrapeCreatorsTT17Provider().search("foam cannon", TEST_KEY))
    assert error.outcome_unknown and len(calls) == 1
    def redirect(request, timeout):
        calls.append(request)
        raise HTTPError(provider.ENDPOINT, 302, "redirect", {"Location": "https://outside.test/"}, BytesIO(b""))
    monkeypatch.setattr(provider, "build_opener", lambda *args: SimpleNamespace(open=redirect))
    expect_error("VIDEO_PROVIDER_HTTP_ERROR", lambda: provider.ScrapeCreatorsTT17Provider().search("foam cannon", TEST_KEY))
    assert len(calls) == 2
    assert provider.NoRedirect().redirect_request(None, None, 302, "", {}, "https://outside.test/") is None
