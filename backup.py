"""Create an exclusive, verified SQLite snapshot on a protected mount."""
from contextlib import closing
from pathlib import Path
import os
import sqlite3
import sys

def snapshot(source, destination):
    source=Path(source).resolve(strict=True)
    destination=Path(destination)
    if not source.is_file():
        raise ValueError('Source must be a database file')
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as db:
        if db.execute('PRAGMA user_version').fetchone()[0]!=1:
            raise ValueError('Expected the deployment schema')
        os.close(os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600))
        try:
            with closing(sqlite3.connect(destination)) as copy:
                db.backup(copy)
                if copy.execute('PRAGMA integrity_check').fetchall()!=[('ok',)]:
                    raise RuntimeError('Snapshot integrity check failed')
                copy.execute('SELECT id FROM events LIMIT 1')
                copy.execute('PRAGMA journal_mode=DELETE')
        except BaseException:
            destination.unlink(missing_ok=True)
            raise

if __name__=='__main__':
    if len(sys.argv)!=3:
        raise SystemExit('Usage: python backup.py SOURCE NEW_DESTINATION')
    snapshot(*sys.argv[1:])
    print('Verified snapshot created')

