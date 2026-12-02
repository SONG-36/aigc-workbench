"""Initialize one new Pilot data directory without starting services or loading keys."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import sqlite3

from aigc_workbench.file_storage import LocalImageFiles
from aigc_workbench.persistence import SQLiteTaskStore


def initialize(data_dir: Path) -> dict:
    if not data_dir.is_absolute() or '..' in data_dir.parts:
        raise ValueError('Use an explicit absolute data directory.')
    if any(path.is_symlink() for path in (data_dir, *data_dir.parents)):
        raise ValueError('Symlinked runtime paths are not supported.')
    data_dir.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    lock_path = data_dir.parent / ('.' + data_dir.name + '-initialize.lock')
    fd = os.open(lock_path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if data_dir.exists() and (not data_dir.is_dir() or any(data_dir.iterdir())):
            raise ValueError('Data directory is not empty; preserve and back it up before proceeding.')
        data_dir.mkdir(mode=0o700, exist_ok=True)
        database = data_dir / 'workbench.sqlite3'
        SQLiteTaskStore(database).initialize()
        LocalImageFiles(data_dir).initialize()
        with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as db:
            schema = db.execute('PRAGMA user_version').fetchone()[0]
            integrity = db.execute('PRAGMA integrity_check').fetchone()[0]
            foreign_keys = db.execute('PRAGMA foreign_key_check').fetchall()
        if schema != 16 or integrity != 'ok' or foreign_keys:
            raise RuntimeError('Initialized runtime failed schema or integrity verification; retained for inspection.')
        return {'database': str(database), 'schema': schema, 'integrity': integrity}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path('/srv/aigc/runtime/f01'))
    args = parser.parse_args()
    os.umask(0o077)
    print(json.dumps(initialize(args.data_dir)))


if __name__ == '__main__':
    main()
