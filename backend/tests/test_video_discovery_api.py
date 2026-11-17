"""M2 HTTP, production routing and isolated historical-schema integration."""

from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from threading import Event
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from aigc_workbench import config, persistence
from aigc_workbench.app import create_app
from aigc_workbench.config import Settings
from aigc_workbench.persistence import SQLiteTaskStore
from aigc_workbench.video_discovery import VideoDiscoveryError
from test_s01 import png
from test_video_discovery import HistoricalTransport, FIXTURE, TEST_KEY, image_inventory


@pytest.fixture
def http(tmp_path, monkeypatch):
    monkeypatch.setenv("SCRAPECREATORS_API_KEY", TEST_KEY)
    monkeypatch.setattr(config, "VIDEO_ENV_FILE", tmp_path / "absent.env")
    settings = Settings(tmp_path / "runtime", enable_video_search=True)
    wire = HistoricalTransport()
    app = create_app(settings, video_discovery_transport=wire)
    with TestClient(app, base_url="http://localhost") as client:
        yield client, wire, settings


def test_http_historical_fields_service_store_and_favorite_marker(http):
    client, wire, settings = http
    assert not wire.calls
    response = client.post("/api/video-discovery/search", json={"query": " foam cannon "})
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    data = response.json()
    raw = json.loads(FIXTURE.read_bytes())["search_item_list"]
    assert len(data["items"]) == len(raw) == 19
    for actual, source in zip(data["items"], raw):
        video = source["aweme_info"]
        assert actual["video_id"] == video["aweme_id"]
        assert actual["video_url"] == video["url"]
        assert actual["author_id"] == video["author"]["uid"]
        assert actual["author_handle"] == video["author"]["unique_id"]
        assert actual["published_at_utc"] == datetime.fromtimestamp(video["create_time"], timezone.utc).isoformat()
        assert (actual["play_count"], actual["like_count"], actual["comment_count"]) == tuple(video["statistics"][k] for k in ["play_count", "digg_count", "comment_count"])
        assert actual["cover_url"] is None
    assert data["items"][0]["published_at_utc"] == "2026-11-16T00:30:00+00:00"
    assert data["query"] == "foam cannon" and data["region"] == "US" and data["date_posted"] == "this-week"
    assert TEST_KEY not in response.text
    with sqlite3.connect(settings.database_path) as db:
        assert db.execute("SELECT count(*) FROM video_discovery_items").fetchone()[0] == 19
    identity = data["items"][0]["video_id"]
    client.app.state.video_discovery_service.favorite(identity)
    assert client.post("/api/video-discovery/search", json={"query": "foam cannon"}).json()["items"][0]["is_favorited"] is True
    assert len(wire.calls) == 2


@pytest.mark.parametrize("body", [{}, {"query": None}, {"query": 123}, {"query": "  "}, {"query": "x"*201}, {"query": "x", "region": "C1"}])
def test_input_rejection_sends_no_provider_request(http, body):
    client, wire, _ = http
    assert client.post("/api/video-discovery/search", json=body).status_code == 422
    assert not wire.calls


@pytest.mark.parametrize("code,status,unknown", [
    ("VIDEO_SEARCH_DISABLED", 503, False), ("VIDEO_KEY_MISSING", 503, False),
    ("VIDEO_KEY_INVALID", 503, False), ("VIDEO_PROVIDER_HTTP_ERROR", 502, False),
    ("VIDEO_RESPONSE_INVALID", 502, False), ("VIDEO_PROVIDER_ERROR", 502, False),
    ("VIDEO_TRANSPORT_ERROR", 504, True), ("VIDEO_RESPONSE_INCOMPLETE", 502, True),
])
def test_service_error_mapping(http, monkeypatch, code, status, unknown):
    client, wire, _ = http
    def fail(query, region="US"):
        raise VideoDiscoveryError(code, "明确的搜索错误。", outcome_unknown=unknown)
    monkeypatch.setattr(client.app.state.video_discovery_service, "search", fail)
    response = client.post("/api/video-discovery/search", json={"query": "foam cannon"})
    assert response.status_code == status
    assert response.json() == {"error": {"code": code, "message": "明确的搜索错误。", "outcome_unknown": unknown}}
    assert not wire.calls and TEST_KEY not in response.text


def test_empty_missing_zero_cover_and_large_counter_serialization(http):
    client, wire, _ = http
    wire.body = b'{"success":true,"search_item_list":[]}'
    assert client.post("/api/video-discovery/search", json={"query": "empty"}).json()["items"] == []
    row = json.loads(FIXTURE.read_bytes())["search_item_list"][0]
    row["aweme_info"].update(author=None, create_time=None, statistics={"play_count": 0, "digg_count": 2**63-1},
                             video={"cover": {"url_list": ["javascript:alert(1)", "https://example.invalid/cover.jpg"]}})
    wire.body = json.dumps({"success": True, "search_item_list": [row]}).encode()
    item = client.post("/api/video-discovery/search", json={"query": "missing"}).json()["items"][0]
    assert item["play_count"] == 0 and item["like_count"] == "9223372036854775807"
    assert item["comment_count"] is None and item["author_handle"] is None and item["published_at_utc"] is None
    assert item["cover_url"] == "https://example.invalid/cover.jpg"
    assert client.app.state.video_discovery_service.store.list_favorites() == []


@pytest.mark.parametrize('charged,remaining,expected', [
    (1, 23609, {'credits_charged': 1, 'credits_remaining': 23609}),
    (0, 0, {'credits_charged': 0, 'credits_remaining': 0}),
    (None, None, {'credits_charged': None, 'credits_remaining': None}),
    (True, 'SECRET_NOT_A_COUNTER', {'credits_charged': None, 'credits_remaining': None}),
])
def test_provider_usage_is_only_whitelisted_optional_numeric_evidence(http, charged, remaining, expected):
    client, wire, _ = http
    wire.body = json.dumps({'success': True, 'search_item_list': [],
        'credits_charged': charged, 'credits_remaining': remaining, 'private_debug': TEST_KEY}).encode()
    response = client.post('/api/video-discovery/search', json={'query': 'foam cannon'})
    assert response.status_code == 200 and response.json()['provider_usage'] == expected
    assert TEST_KEY not in response.text and 'SECRET_NOT_A_COUNTER' not in response.text
    assert len(wire.calls) == 1


def test_actual_provider_error_and_missing_credentials_are_safe(http, monkeypatch):
    client, wire, _ = http
    wire.status, wire.body = 429, TEST_KEY.encode()
    response = client.post("/api/video-discovery/search", json={"query": "foam cannon"})
    assert response.status_code == 502 and "429" in response.json()["error"]["message"]
    assert TEST_KEY not in response.text and len(wire.calls) == 1
    monkeypatch.delenv("SCRAPECREATORS_API_KEY")
    response = client.post("/api/video-discovery/search", json={"query": "foam cannon"})
    assert response.status_code == 503 and response.json()["error"]["code"] == "VIDEO_KEY_MISSING"
    assert len(wire.calls) == 1


def test_production_page_refresh_unknown_paths_and_search_origin(http, tmp_path):
    _, wire, settings = http
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>TEST_ONLY frontend</title>")
    private_root = tmp_path / "pilot-runtime"
    pilot = replace(settings, environment="pilot", runtime_root=private_root, data_dir=private_root / "f01",
                    frontend_dist=dist, pilot_hosts=("localhost",), pilot_networks=("127.0.0.1/32",))
    SQLiteTaskStore(pilot.database_path).initialize()
    with TestClient(create_app(pilot, video_discovery_transport=wire), base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        for _ in range(2):
            response = client.get("/video-discovery")
            assert response.status_code == 200 and "TEST_ONLY frontend" in response.text
        for path in ["/unknown", "/video-discovery/unknown", "/api/video-discovery/unknown", "/backend/.env.local", "/.runtime/f01/workbench.sqlite3"]:
            assert client.get(path).status_code == 404
        assert client.post("/api/video-discovery/search", json={"query": "foam cannon"}, headers={"Origin": "https://outside.test"}).status_code == 403
        assert client.get("/video-discovery", headers={"X-Forwarded-For": "127.0.0.1"}).status_code == 403
        assert not wire.calls
        assert client.post("/api/video-discovery/search", json={"query": "foam cannon"}).status_code == 200


def test_v10_to_latest_isolated_chain_preserves_old_image_task_and_rolls_back(tmp_path, monkeypatch, png):
    directory = tmp_path / "legacy-v10"
    directory.mkdir()
    database = SQLiteTaskStore(directory / "workbench.sqlite3")
    task_id, operation_id, asset_id, slot_id = map(str, (uuid4(), uuid4(), uuid4(), uuid4()))
    from hashlib import sha256
    with sqlite3.connect(database.database_path) as db:
        db.execute(persistence.V1_TASKS)
        for statements in [persistence.V2_TABLES, persistence.V3_TABLES, persistence.V4_TABLES,
                           persistence.V5_TABLES, persistence.V6_TABLES, persistence.V7_TABLES,
                           persistence.V8_TABLES, persistence.V9_TABLES]:
            for sql in statements:
                db.execute(sql)
        database._upgrade_v10(db)
        db.execute("INSERT INTO task_drafts VALUES (?,?,?,?,?)", (task_id, "V10 historical task", "quick_a", "draft", "2026-11-04T00:00:00+00:00"))
        db.execute("INSERT INTO task_creations (operation_id,task_id) VALUES (?,?)", (operation_id, task_id))
        db.execute("INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?,?,?)", (asset_id, task_id, str(uuid4()), "product_image", "old.png", sha256(png).hexdigest(), len(png), "image/png", 12, 9, "2026-11-04T00:00:00+00:00"))
        db.execute("INSERT INTO image_slots (id,task_id,operation_id,kind,position,reference_asset_id,output_size,requirements,archived) VALUES (?,?,?,?,?,?,?,?,?)", (slot_id,task_id,str(uuid4()),"main",0,None,"1024x1024","original requirements",0))
        db.execute("PRAGMA user_version=10")
    (directory / "assets").mkdir()
    (directory / "assets" / asset_id.replace("-", "")).write_bytes(png)
    before = image_inventory(database.database_path)
    original = persistence.V15_TABLES
    monkeypatch.setattr(persistence, "V15_TABLES", original + ("INVALID SQL",))
    with pytest.raises(sqlite3.Error):
        database.initialize()
    assert image_inventory(database.database_path) == before
    with closing(sqlite3.connect(database.database_path)) as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 10
    monkeypatch.setattr(persistence, "V15_TABLES", original)
    database.initialize()
    database.initialize()
    with database.connection() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 16
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT initial_title FROM task_creations").fetchone()[0] == "V10 historical task"
    with TestClient(create_app(Settings(directory)), base_url="http://localhost") as client:
        task = client.get("/api/tasks/" + task_id).json()
        assert task["title"] == "V10 historical task" and task["mode"] == "quick_a"
        assert task["slots"][0]["id"] == slot_id and task["slots"][0]["requirements"] == "original requirements"
        assert task["slots"][0]["version"] == 0
        assert client.get(task["assets"][0]["url"]).content == png


def test_shared_favorite_http_identity_order_idempotence_and_cancel(http, monkeypatch):
    client, wire, _ = http
    assert client.get("/api/video-discovery/favorites").json() == [] and not wire.calls
    items = client.post("/api/video-discovery/search", json={"query": "foam cannon"}).json()["items"]
    identity = items[0]["video_id"]
    path = "/api/video-discovery/favorites/" + identity
    first = client.put(path)
    assert first.status_code == 200 and first.json()["is_favorited"]
    assert first.headers["cache-control"] == "no-store"
    assert client.put(path).json() == first.json()
    cross = client.post("/api/video-discovery/search", json={"query": "different keyword"}).json()["items"][0]
    assert cross["is_favorited"] and cross["saved_at"] == first.json()["saved_at"]
    second = client.put("/api/video-discovery/favorites/" + items[1]["video_id"]).json()
    collection = client.get("/api/video-discovery/favorites").json()
    assert [item["video_id"] for item in collection] == [second["video_id"], identity]
    assert len(collection) == 2 and TEST_KEY not in json.dumps(collection)
    monkeypatch.delenv("SCRAPECREATORS_API_KEY")
    service = client.app.state.video_discovery_service
    service.settings = replace(service.settings, enable_video_search=False)
    assert len(client.get("/api/video-discovery/favorites").json()) == 2
    assert client.put(path).json()["saved_at"] == first.json()["saved_at"]
    assert client.delete(path).status_code == client.delete(path).status_code == 204
    assert [item["video_id"] for item in client.get("/api/video-discovery/favorites").json()] == [second["video_id"]]
    assert client.put("/api/video-discovery/favorites/999999").status_code == 404
    for method in [client.put, client.delete]:
        assert method("/api/video-discovery/favorites/invalid").status_code == 422
    assert len(wire.calls) == 2


def test_concurrent_http_favorites_do_not_duplicate_or_change_saved_time(http):
    client, wire, settings = http
    identity = client.post("/api/video-discovery/search", json={"query": "foam cannon"}).json()["items"][0]["video_id"]
    path = "/api/video-discovery/favorites/" + identity
    with ThreadPoolExecutor(6) as pool:
        responses = list(pool.map(lambda _: client.put(path), range(6)))
    assert all(response.status_code == 200 for response in responses)
    assert len({response.json()["saved_at"] for response in responses}) == 1
    with sqlite3.connect(settings.database_path) as db:
        assert db.execute("SELECT count(*) FROM video_discovery_favorites").fetchone()[0] == 1
    with ThreadPoolExecutor(6) as pool:
        assert all(response.status_code == 204 for response in pool.map(lambda _: client.delete(path), range(6)))
    assert client.get("/api/video-discovery/favorites").json() == [] and len(wire.calls) == 1


@pytest.mark.parametrize("saved", [True, False])
def test_search_and_favorite_writes_share_current_identity_without_holding_network_transaction(http, monkeypatch, saved):
    client, wire, _ = http
    identity = client.post("/api/video-discovery/search", json={"query": "foam cannon"}).json()["items"][0]["video_id"]
    path = "/api/video-discovery/favorites/" + identity
    if not saved:
        assert client.put(path).status_code == 200
    started, release = Event(), Event()
    def slow_get(url, **kwargs):
        started.set()
        assert release.wait(5)
        return 200, wire.body
    monkeypatch.setattr(wire, "get", slow_get)
    with ThreadPoolExecutor(1) as pool:
        search = pool.submit(client.post, "/api/video-discovery/search", json={"query": "other keyword"})
        try:
            assert started.wait(5)
            response = client.put(path) if saved else client.delete(path)
            assert response.status_code == (200 if saved else 204)
        finally:
            release.set()
        result = search.result(timeout=5)
    assert result.status_code == 200 and result.json()["items"][0]["is_favorited"] is saved
    assert len(client.get("/api/video-discovery/favorites").json()) == int(saved)


def test_favorites_survive_application_restart_without_search_key(tmp_path, monkeypatch):
    settings = Settings(tmp_path / "persisted", enable_video_search=True)
    wire = HistoricalTransport()
    monkeypatch.setenv("SCRAPECREATORS_API_KEY", TEST_KEY)
    with TestClient(create_app(settings, video_discovery_transport=wire), base_url="http://localhost") as client:
        identity = client.post("/api/video-discovery/search", json={"query": "foam cannon"}).json()["items"][0]["video_id"]
        saved = client.put("/api/video-discovery/favorites/" + identity).json()
    monkeypatch.delenv("SCRAPECREATORS_API_KEY")
    with TestClient(create_app(replace(settings, enable_video_search=False), video_discovery_transport=wire), base_url="http://localhost") as client:
        assert client.get("/api/video-discovery/favorites").json() == [saved]
    assert len(wire.calls) == 1


def test_response_failure_after_committed_write_can_be_reconciled_by_get(http, monkeypatch):
    from aigc_workbench.application import StorageUnavailable
    client, _, _ = http
    identity = client.post("/api/video-discovery/search", json={"query": "foam cannon"}).json()["items"][0]["video_id"]
    service = client.app.state.video_discovery_service
    original = service.favorite
    def committed_then_failed(video_id):
        original(video_id)
        raise StorageUnavailable("TEST_ONLY response failure")
    monkeypatch.setattr(service, "favorite", committed_then_failed)
    response = client.put("/api/video-discovery/favorites/" + identity)
    assert response.status_code == 503
    assert client.get("/api/video-discovery/favorites").json()[0]["video_id"] == identity
