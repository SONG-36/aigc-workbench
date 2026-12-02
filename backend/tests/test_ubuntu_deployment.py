"""Linux initialization must create V16 and refuse existing data without changing it."""
import hashlib
import importlib.util
from pathlib import Path
import sqlite3

import pytest


def initializer():
    path = Path(__file__).resolve().parents[2] / 'deploy/ubuntu/init_runtime.py'
    spec = importlib.util.spec_from_file_location('ubuntu_init_runtime', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.initialize


def test_new_runtime_is_v16_and_existing_records_cannot_be_reinitialized(tmp_path):
    initialize = initializer()
    data = tmp_path / 'runtime/f01'
    assert initialize(data)['schema'] == 16
    database = data / 'workbench.sqlite3'
    with sqlite3.connect(database) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert {'task_listing_materials', 'video_discovery_favorites', 'video_discovery_media'} <= {
            row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert (data / 'assets').is_dir() and (data / 'staging').is_dir()
    before = hashlib.sha256(database.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match='not empty'):
        initialize(data)
    assert hashlib.sha256(database.read_bytes()).hexdigest() == before


def test_nonempty_directory_is_preserved_without_creating_a_database(tmp_path):
    data = tmp_path / 'f01'
    data.mkdir()
    (data / 'asset').write_bytes(b'preserved')
    with pytest.raises(ValueError, match='not empty'):
        initializer()(data)
    assert (data / 'asset').read_bytes() == b'preserved'
    assert not (data / 'workbench.sqlite3').exists()


def test_symlinked_runtime_parent_is_rejected(tmp_path):
    actual = tmp_path / 'actual'
    actual.mkdir()
    linked = tmp_path / 'linked'
    linked.symlink_to(actual, target_is_directory=True)
    with pytest.raises(ValueError, match='Symlinked'):
        initializer()(linked / 'f01')
    assert list(actual.iterdir()) == []
