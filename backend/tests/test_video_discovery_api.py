"""M2 HTTP, production routing and isolated historical-schema integration."""

from contextlib import closing
from dataclasses import replace
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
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


@pytest.mark.parametrize("body", [{}, {"query": None}, {"query": 123}, {"query": "  "}, {"query": "x"*201}, {"query": "x", "region": "CN"}])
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
    def fail(query):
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


def test_v10_to_v15_isolated_chain_preserves_old_image_task_and_rolls_back(tmp_path, monkeypatch, png):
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
        assert db.execute("PRAGMA user_version").fetchone()[0] == 15
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT initial_title FROM task_creations").fetchone()[0] == "V10 historical task"
    with TestClient(create_app(Settings(directory)), base_url="http://localhost") as client:
        task = client.get("/api/tasks/" + task_id).json()
        assert task["title"] == "V10 historical task" and task["mode"] == "quick_a"
        assert task["slots"][0]["id"] == slot_id and task["slots"][0]["requirements"] == "original requirements"
        assert task["slots"][0]["version"] == 0
        assert client.get(task["assets"][0]["url"]).content == png
