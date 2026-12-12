"""Business event history ordered by commit and paged through durable cursors."""
import sqlite3

from .contracts import dump, integer, load
from .storage import Store

__all__ = ['Store', 'append', 'list_events', 'integrity']


def append(db, station, kind, subject, details):
    cursor = db.execute('INSERT INTO journal(station, kind, subject, details) VALUES (?, ?, ?, ?)',
                        (station, kind, subject, dump(details)))
    return cursor.lastrowid


def list_events(db, station, after=0, limit=50):
    integer(after, 'after', 0, 2**63 - 1)
    integer(limit, 'limit', 1, 200)
    items = [dict(row) for row in db.execute(
        'SELECT seq, kind, subject, details FROM journal WHERE station=? AND seq>? ORDER BY seq LIMIT ?',
        (station, after, limit + 1),
    )]
    more = len(items) > limit
    items = items[:limit]
    for item in items:
        item['details'] = load(item['details'])
    return {'events': items, 'more': more, 'next': items[-1]['seq'] if items else after}


def integrity(db):
    checks = [row[0] for row in db.execute('PRAGMA quick_check')]
    dangling = db.execute('SELECT COUNT(*) FROM ticket LEFT JOIN rack USING(station,bay) '
                          'WHERE rack.station IS NULL').fetchone()[0]
    return {'sqlite': sqlite3.sqlite_version, 'checks': checks, 'orphan_cards': dangling,
            'ok': checks == ['ok'] and dangling == 0}
