"""M4/M5: full latest-schema runtime backup preserves image evidence and shared video identities."""
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient

from test_creation_decision import source
from test_c06 import generation, SyntheticWire
from test_c07_review import revision
from test_pilot import pilot
from test_workspace_generation import route
from test_video_discovery import HistoricalTransport, TEST_KEY, isolated_video_credentials
from aigc_workbench.app import create_app
from aigc_workbench.pilot_backup import create, verify, restore, inventory


def test_latest_full_backup_restores_favorites_and_original_image_business(pilot, tmp_path_factory, monkeypatch):
    settings, g, _, version = pilot
    settings = replace(settings, enable_video_search=True)
    monkeypatch.setenv('SCRAPECREATORS_API_KEY', TEST_KEY)
    wire = HistoricalTransport()
    def client(config):
        return TestClient(create_app(config, generation_transport=SyntheticWire(), video_discovery_transport=wire),
                          base_url='http://localhost', client=('127.0.0.1', 45000))
    with client(settings) as http:
        review = http.post(route(g) + '/versions/' + version['image_version_id'] + '/reviews', json={
            'operation_id': str(uuid4()), 'decision': 'PASS', 'reviewer': 'TEST ONLY restore',
            'feedback': 'Synthetic image; no business acceptance', 'expected_current_review_id': None})
        assert review.status_code == 201
        image_view = http.get(route(g) + '/workspace').json()
        image = http.get(image_view['delivery']['url']).content
        items = http.post('/api/video-discovery/search', json={'query': 'foam cannon'}).json()['items']
        first = '/api/video-discovery/favorites/' + items[0]['video_id']
        second = '/api/video-discovery/favorites/' + items[1]['video_id']
        saved = http.put(first).json()
        assert http.put(first).json() == saved
        assert http.put(second).status_code == 200 and http.delete(second).status_code == 204
        assert http.get('/api/video-discovery/favorites').json() == [saved]
    target = tmp_path_factory.mktemp('mixed-v15-recovery')
    before = inventory(settings.data_dir)
    assert before['schema'] == 16 and before['assets_checked'] > 0 and before['versions_checked'] > 0
    assert before['tables']['image_reviews']['rows'] > 0
    assert before['tables']['video_discovery_items']['rows'] == 19
    assert before['tables']['video_discovery_favorites']['rows'] == 1
    archive = target / 'backup'
    assert create(settings.runtime_root, settings.data_dir, archive)['inventory'] == before
    assert verify(archive)['inventory'] == before
    recovered = restore(archive, target / 'restored-runtime')
    assert recovered['inventory'] == before
    # No provider Key or enabled search is necessary to recover either collection or image delivery.
    monkeypatch.delenv('SCRAPECREATORS_API_KEY')
    restored_settings = replace(settings, enable_video_search=False,
        runtime_root=Path(recovered['runtime_root']), data_dir=Path(recovered['data_dir']),
        archived_runtime_root=settings.runtime_root)
    with client(restored_settings) as http:
        assert http.get('/api/video-discovery/favorites').json() == [saved]
        view = http.get(route(g) + '/workspace').json()
        assert view['delivery'] == image_view['delivery']
        assert http.get(view['delivery']['url']).content == image
        assert http.delete(first).status_code == 204
        assert http.get('/api/video-discovery/favorites').json() == []
    assert inventory(settings.data_dir) == before  # Restore never overwrites the source.
    assert len(wire.calls) == 1
