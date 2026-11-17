"""M5 offline region, permission, private-source, bounded download and upgrade contracts."""
from contextlib import closing
from copy import deepcopy
from dataclasses import replace
from hashlib import md5, sha256
from io import BytesIO
import json
from pathlib import Path
import socket
import sqlite3
import time
from urllib.parse import urlsplit, parse_qs

import pytest
from fastapi.testclient import TestClient

from aigc_workbench import persistence
from aigc_workbench.app import create_app
from aigc_workbench.video_discovery import VideoMedia, VideoDiscoveryError
from aigc_workbench.video_discovery_download import (VideoDownloader, PinnedMediaTransport, media_from_video,
    trusted_media_url, MAX_VIDEO_BYTES, validate_mp4)
from test_video_discovery import HistoricalTransport, TEST_KEY, isolated_video_credentials
from test_video_discovery_api import http

FIXTURES = Path(__file__).parent / 'fixtures'
MP4 = (FIXTURES / 'cc0_flower_1s.mp4').read_bytes()
PRIVATE_URL = 'https://v16m.tiktokcdn-us.com/SYNTHETIC.mp4?signature=PRIVATE_MEDIA_TOKEN'


class MediaResponse:
    def __init__(self, body=MP4, status=200, headers=None, error=None):
        self.status = status
        self.headers = {'content-type': 'video/mp4', 'content-length': str(len(body)), **(headers or {})}
        self.stream = BytesIO(body); self.error = error; self.closed = False
    def read(self, size):
        if self.error: raise self.error
        return self.stream.read(size)
    def close(self):
        self.closed = True; self.stream.close()


class MediaTransport:
    def __init__(self, *responses):
        self.responses = list(responses) or [MediaResponse()]
        self.calls = []
    def open(self, url, timeout):
        self.calls.append((url, timeout))
        result = self.responses.pop(0)
        if isinstance(result, Exception): raise result
        return result


def permitted_video():
    return {'prevent_download': False, 'video_control': {'allow_download': True}, 'video': {
        'download_addr': {'url_list': [PRIVATE_URL], 'data_size': len(MP4), 'file_hash': md5(MP4).hexdigest()}}}


def fresh_media(**changes):
    return replace(VideoMedia('ready', '2026-11-17T00:00:00+00:00', PRIVATE_URL,
        int(time.time())+3600, len(MP4), md5(MP4).hexdigest()), **changes)


@pytest.mark.parametrize('region', ['US', 'jp', ' MY ', 'GB', 'sg'])
def test_region_front_contract_http_service_provider_store_global_favorite(http, region):
    client, wire, settings = http
    first = client.post('/api/video-discovery/search', json={'query': 'foam cannon'}).json()['items'][0]
    saved = client.put('/api/video-discovery/favorites/' + first['video_id']).json()
    response = client.post('/api/video-discovery/search', json={'query': 'other', 'region': region})
    assert response.status_code == 200
    data = response.json(); expected = region.strip().upper()
    assert data['region'] == expected and data['date_posted'] == 'this-week'
    assert all(x['region'] == expected for x in data['items'])
    assert parse_qs(urlsplit(wire.calls[-1][0]).query) == {'query': ['other'], 'region': [expected], 'date_posted': ['this-week']}
    collection = client.get('/api/video-discovery/favorites').json()
    assert len(collection) == 1 and collection[0]['saved_at'] == saved['saved_at']
    assert collection[0]['video_id'] == first['video_id']


@pytest.mark.parametrize('region', ['', ' ', None, 12, True, 'USA', 'U1', '日本', 'ßs', 'US\nJP'])
def test_bad_region_never_calls_provider(http, region):
    client, wire, _ = http
    assert client.post('/api/video-discovery/search', json={'query': 'x', 'region': region}).status_code == 422
    assert wire.calls == []


@pytest.mark.parametrize('suffix', ['?x-signature=PRIVATE_SIGNATURE&x-expires=1795000000', '?refresh_token=PRIVATE_SIGNATURE', '#PRIVATE_SIGNATURE'])
def test_signed_covers_also_remain_private_and_use_placeholder(http, suffix):
    client, wire, _ = http
    payload=json.loads(wire.body)
    payload['search_item_list'][0]['aweme_info']['video']={'cover':{'url_list':['https://p16.tiktokcdn.com/cover.jpg'+suffix]}}
    wire.body=json.dumps(payload).encode()
    response=client.post('/api/video-discovery/search',json={'query':'foam cannon','region':'JP'})
    assert response.status_code==200 and response.json()['items'][0]['cover_url'] is None
    assert 'PRIVATE_SIGNATURE' not in response.text


def test_actual_historical_permissions_never_enable_media():
    rows = json.loads((FIXTURES / 'tt17_p01_permissions.sanitized.json').read_text())
    assert len(rows) == 19
    for video in rows:
        actual = media_from_video(video, '2026-11-17T00:00:00+00:00')
        assert actual.status == 'restricted' and actual.source_url is None


@pytest.mark.parametrize('patch,status', [
    ({'prevent_download': True}, 'restricted'), ({'video_control': {'allow_download': False}}, 'restricted'),
    ({'video_control': {}}, 'unknown'), ({'prevent_download': None}, 'unknown'),
    ({'is_paid_content': True}, 'restricted'), ({'video': {'is_drm': True}}, 'unavailable'),
])
def test_permission_unknown_denied_and_drm_fail_closed(patch, status):
    value = permitted_video(); value.update(patch)
    assert media_from_video(value, '2026-11-17T00:00:00+00:00').status == status


@pytest.mark.parametrize('url', ['http://v16m.tiktokcdn-us.com/x', 'https://tiktokcdn-us.com.evil.test/x',
    'https://127.0.0.1/x', 'https://169.254.169.254/latest', 'https://user:pass@v16m.tiktokcdn-us.com/x',
    'https://v16m.tiktokcdn-us.com:8444/x', 'file:///etc/passwd', 'https://v16m.tiktokcdn-us.com/x\nHost: local',
    'https://v16m.tiktokcdn-us.com/x#token'])
def test_untrusted_sources_never_connect(url):
    assert not trusted_media_url(url)
    wire = MediaTransport(); loader = VideoDownloader(wire)
    with pytest.raises(VideoDiscoveryError) as failure: loader.prepare(fresh_media(source_url=url))
    assert failure.value.code == 'VIDEO_MEDIA_SOURCE_INVALID' and wire.calls == []


def test_candidate_selection_private_url_hash_expiry_and_permitted_play_fallback():
    value = permitted_video(); address = value['video']['download_addr']
    address['url_list'] = ['https://evil.test/x', PRIVATE_URL + '&expire=1794874200']
    media = media_from_video(value, '2026-11-17T00:00:00+00:00')
    assert media.status == 'ready' and media.expected_size == len(MP4) and media.expires_at == 1794874200
    assert 'PRIVATE_MEDIA_TOKEN' not in repr(media)
    value['video']['bit_rate'] = [{'play_addr': address}]; value['video'].pop('download_addr')
    assert media_from_video(value, '2026-11-17T00:00:00+00:00').status == 'ready'


def test_complete_download_releases_slots_and_has_real_fixture_bytes():
    assert sha256(MP4).hexdigest() == '9b693235ef7f299b9c68d93fd0e3aa16d4a206bc333cbe004fc841137fcd0e3c'
    wire = MediaTransport(MediaResponse(), MediaResponse(), MediaResponse())
    loader = VideoDownloader(wire)
    a = loader.prepare(fresh_media()); b = loader.prepare(fresh_media())
    with pytest.raises(VideoDiscoveryError) as failure: loader.prepare(fresh_media())
    assert failure.value.code == 'VIDEO_DOWNLOAD_BUSY'
    assert b.size == len(MP4) and b.sha256 == sha256(MP4).hexdigest()
    assert b''.join(b.chunks()) == MP4 and b.closed
    c = loader.prepare(fresh_media()); a.close(); a.close(); c.close()
    assert len(wire.calls) == 3


@pytest.mark.parametrize('response,changes,code', [
    (MediaResponse(status=403), {}, 'VIDEO_MEDIA_EXPIRED'),
    (MediaResponse(status=404), {}, 'VIDEO_MEDIA_EXPIRED'),
    (MediaResponse(status=500), {}, 'VIDEO_MEDIA_HTTP_ERROR'),
    (MediaResponse(headers={'content-type': 'text/html'}), {}, 'VIDEO_MEDIA_INVALID'),
    (MediaResponse(body=b'<html>not a video</html>'), {'expected_size': None, 'expected_md5': None}, 'VIDEO_MEDIA_INVALID'),
    (MediaResponse(headers={'content-length': str(len(MP4)+1)}), {}, 'VIDEO_MEDIA_INCOMPLETE'),
    (MediaResponse(), {'expected_size': len(MP4)+1}, 'VIDEO_MEDIA_INCOMPLETE'),
    (MediaResponse(), {'expected_md5': '0'*32}, 'VIDEO_MEDIA_INVALID'),
    (MediaResponse(headers={'content-length': str(MAX_VIDEO_BYTES+1)}), {}, 'VIDEO_MEDIA_SIZE'),
    (MediaResponse(body=b''), {}, 'VIDEO_MEDIA_SIZE'),
    (MediaResponse(body=MP4[:-1]), {'expected_size': None, 'expected_md5': None}, 'VIDEO_MEDIA_INVALID'),
    (MediaResponse(error=TimeoutError('PRIVATE_MEDIA_TOKEN')), {}, 'VIDEO_MEDIA_NETWORK'),
    (MediaResponse(error=ConnectionResetError('PRIVATE_MEDIA_TOKEN')), {}, 'VIDEO_MEDIA_NETWORK'),
])
def test_invalid_or_interrupted_body_never_returns_prepared_file(response, changes, code):
    wire = MediaTransport(response); loader = VideoDownloader(wire)
    with pytest.raises(VideoDiscoveryError) as failure: loader.prepare(fresh_media(**changes))
    assert failure.value.code == code and 'PRIVATE_MEDIA_TOKEN' not in str(failure.value)
    assert response.closed and len(wire.calls) == 1
    assert loader.slots.acquire(blocking=False) and loader.slots.acquire(blocking=False)
    loader.slots.release(); loader.slots.release()


def test_oversized_chunked_body_is_bounded(monkeypatch):
    import aigc_workbench.video_discovery_download as download
    monkeypatch.setattr(download, 'MAX_VIDEO_BYTES', 100)
    response = MediaResponse(headers={'content-length': '99'})
    with pytest.raises(VideoDiscoveryError) as failure: VideoDownloader(MediaTransport(response)).prepare(fresh_media())
    assert failure.value.code == 'VIDEO_MEDIA_SIZE' and response.closed


def test_encrypted_container_is_not_downloaded():
    encrypted = MP4.replace(b'avc1', b'encv')
    with pytest.raises(ValueError): validate_mp4(BytesIO(encrypted), len(encrypted))


def test_redirects_revalidate_source_and_stop_without_credentials():
    denied = MediaResponse(status=302, headers={'location': 'https://127.0.0.1/admin'})
    wire = MediaTransport(denied)
    with pytest.raises(VideoDiscoveryError) as failure: VideoDownloader(wire).prepare(fresh_media())
    assert failure.value.code == 'VIDEO_MEDIA_SOURCE_INVALID' and len(wire.calls) == 1 and denied.closed
    redirected = MediaResponse(status=302, headers={'location': 'https://v19.tiktokcdn-us.com/video.mp4'})
    wire = MediaTransport(redirected, MediaResponse())
    result = VideoDownloader(wire).prepare(fresh_media()); assert b''.join(result.chunks()) == MP4
    assert len(wire.calls) == 2


@pytest.mark.parametrize('address', ['127.0.0.1', '10.0.0.1', '169.254.169.254', '::1', 'fd00::1'])
def test_dns_is_checked_before_connect_and_rebinding_cannot_reresolve(monkeypatch, address):
    monkeypatch.setattr(socket, 'getaddrinfo', lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (address, 443))])
    def forbidden(*a, **kw): pytest.fail('Private address must never connect')
    monkeypatch.setattr(socket, 'socket', forbidden)
    with pytest.raises(VideoDiscoveryError) as failure: PinnedMediaTransport().open(PRIVATE_URL, 10)
    assert failure.value.code == 'VIDEO_MEDIA_SOURCE_INVALID'


def test_public_ip_is_pinned_with_original_tls_hostname_and_no_credentials(monkeypatch):
    import aigc_workbench.video_discovery_download as download
    calls = []
    def resolve(*args, **kwargs):
        calls.append(('resolve', args[0])); return [(socket.AF_INET,socket.SOCK_STREAM,6,'',('93.184.215.14',443))]
    class Raw:
        def settimeout(self, value): pass
        def connect(self, address): calls.append(('connect', address))
        def close(self): pass
    class Context:
        def wrap_socket(self, raw, server_hostname): calls.append(('tls',server_hostname)); return raw
    class Reply:
        status = 200
        def getheaders(self): return [('Content-Type','video/mp4')]
        def close(self): pass
    class Connection:
        def __init__(self,*args,**kw):pass
        def request(self, method, path, headers):
            calls.append(('headers',headers)); assert 'x-api-key' not in headers and 'Cookie' not in headers
        def getresponse(self): return Reply()
        def close(self): pass
    monkeypatch.setenv('SCRAPECREATORS_API_KEY',TEST_KEY)
    monkeypatch.setattr(socket,'getaddrinfo',resolve);monkeypatch.setattr(socket,'socket',lambda *a:Raw())
    monkeypatch.setattr(download.ssl,'create_default_context',lambda:Context())
    monkeypatch.setattr(download.http.client,'HTTPSConnection',Connection)
    response= PinnedMediaTransport().open(PRIVATE_URL,10);response.close()
    assert [c for c in calls if c[0]=='resolve']==[('resolve','v16m.tiktokcdn-us.com')]
    assert ('connect',('93.184.215.14',443)) in calls and ('tls','v16m.tiktokcdn-us.com') in calls


def test_redirect_loop_is_bounded_and_expired_source_does_not_connect():
    wire=MediaTransport(*(MediaResponse(status=302,headers={'location':f'https://v19.tiktokcdn-us.com/{i}.mp4'}) for i in range(3)))
    with pytest.raises(VideoDiscoveryError) as failure:VideoDownloader(wire).prepare(fresh_media())
    assert failure.value.code=='VIDEO_MEDIA_REDIRECT' and len(wire.calls)==3
    with pytest.raises(VideoDiscoveryError):VideoDownloader(wire).prepare(fresh_media(expires_at=0))
    assert len(wire.calls)==3


def test_http_download_and_manual_refresh_no_favorite_or_key_leak(http, monkeypatch):
    client, wire, settings = http
    payload = json.loads(wire.body); row = payload['search_item_list'][0]['aweme_info']
    row.update(permitted_video()); wire.body = json.dumps(payload).encode()
    first = client.post('/api/video-discovery/search', json={'query': 'x', 'region': 'JP'}).json()['items'][0]
    identity = first['video_id']; service = client.app.state.video_discovery_service
    service.downloader = VideoDownloader(MediaTransport())
    assert PRIVATE_URL not in json.dumps(first) and first['download_status'] == 'ready'
    monkeypatch.delenv('SCRAPECREATORS_API_KEY')
    response = client.post('/api/video-discovery/videos/' + identity + '/download')
    assert response.status_code == 200 and response.content == MP4
    assert response.headers['content-type'] == 'video/mp4'
    assert response.headers['content-disposition'] == f'attachment; filename="tiktok_{identity}.mp4"'
    assert response.headers['x-content-sha256'] == sha256(MP4).hexdigest()
    assert client.get('/api/video-discovery/favorites').json() == [] and len(wire.calls) == 1
    monkeypatch.setenv('SCRAPECREATORS_API_KEY', TEST_KEY)
    wire.body = json.dumps({'success': True, 'credits_charged': 1, 'aweme_detail': row}).encode()
    refreshed = client.post('/api/video-discovery/videos/' + identity + '/refresh-media')
    assert refreshed.status_code == 200 and refreshed.json()['provider_usage']['credits_charged'] == 1
    params = parse_qs(urlsplit(wire.calls[-1][0]).query)
    assert params == {'url': [first['video_url']], 'region': ['JP'], 'get_transcript': ['false'], 'trim': ['false'], 'download_media': ['false']}
    assert PRIVATE_URL not in refreshed.text and TEST_KEY not in refreshed.text and len(wire.calls) == 2
    row['aweme_id'] = '999'; wire.body = json.dumps({'success': True, 'aweme_detail': row}).encode()
    assert client.post('/api/video-discovery/videos/' + identity + '/refresh-media').status_code == 502


def test_denied_missing_expired_and_unknown_id_are_explicit_without_network(http):
    client, wire, _ = http
    item = client.post('/api/video-discovery/search', json={'query': 'x'}).json()['items'][0]
    identity = item['video_id']; service = client.app.state.video_discovery_service
    transport = MediaTransport(); service.downloader = VideoDownloader(transport)
    for media, expected, code in [(VideoMedia('restricted', item['observed_at']),403,'VIDEO_DOWNLOAD_DENIED'),
        (fresh_media(expires_at=0),410,'VIDEO_MEDIA_EXPIRED'), (VideoMedia('unknown',item['observed_at']),409,'VIDEO_MEDIA_UNAVAILABLE')]:
        service.store.save_media(identity, replace(media, observed_at='2099-01-01T00:00:00+00:00'))
        response = client.post('/api/video-discovery/videos/'+identity+'/download')
        assert response.status_code == expected and response.json()['error']['code'] == code
        assert 'content-disposition' not in response.headers
    for suffix in ['download', 'refresh-media']:
        assert client.post('/api/video-discovery/videos/999/'+suffix).status_code == 404
        assert client.post('/api/video-discovery/videos/invalid/'+suffix).status_code == 422
    assert not transport.calls and len(wire.calls) == 1


def test_v15_upgrade_rollback_and_global_favorite_identity(http, monkeypatch):
    client, wire, settings = http
    item = client.post('/api/video-discovery/search', json={'query': 'x'}).json()['items'][0]
    saved = client.put('/api/video-discovery/favorites/'+item['video_id']).json()
    dbpath = settings.database_path
    # Build an exact V15 video layout in this isolated temporary database only.
    with sqlite3.connect(dbpath) as db:
        db.execute('PRAGMA foreign_keys=OFF'); db.execute('DROP TABLE video_discovery_media')
        db.execute(persistence.V15_TABLES[0].replace('IF NOT EXISTS video_discovery_items', 'video_discovery_items_old'))
        db.execute('INSERT INTO video_discovery_items_old SELECT * FROM video_discovery_items')
        db.execute('DROP TABLE video_discovery_items'); db.execute('ALTER TABLE video_discovery_items_old RENAME TO video_discovery_items')
        db.execute('PRAGMA user_version=15')
    def snapshot():
        with sqlite3.connect(dbpath) as db:
            names = [x[0] for x in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
            return {name:db.execute('SELECT * FROM '+name).fetchall() for name in names}
    before = snapshot(); original = persistence.SQLiteTaskStore._upgrade_v16
    def broken(store, db):
        original(store, db); raise sqlite3.OperationalError('M5 TEST ONLY invalid migration')
    monkeypatch.setattr(persistence.SQLiteTaskStore, '_upgrade_v16', broken)
    with pytest.raises(sqlite3.Error): persistence.SQLiteTaskStore(dbpath).initialize()
    assert snapshot() == before
    with sqlite3.connect(dbpath) as db:assert db.execute('pragma user_version').fetchone()[0] == 15
    monkeypatch.setattr(persistence.SQLiteTaskStore, '_upgrade_v16', original)
    persistence.SQLiteTaskStore(dbpath).initialize(); persistence.SQLiteTaskStore(dbpath).initialize()
    assert {k:v for k,v in snapshot().items() if k in before} == before
    with sqlite3.connect(dbpath) as db:
        assert db.execute('pragma user_version').fetchone()[0] == 16 and not db.execute('pragma foreign_key_check').fetchall()
    assert client.get('/api/video-discovery/favorites').json()[0]['saved_at'] == saved['saved_at']
    assert client.post('/api/video-discovery/search', json={'query':'same id','region':'MY'}).status_code == 200
    assert len(client.get('/api/video-discovery/favorites').json()) == 1
