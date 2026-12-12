"""Insert scans idempotently and export a canonical window inventory."""
from rollerbench.journal.contracts import Conflict, Rejected, choice, identifier, integer
from rollerbench.journal.service import append
from rollerbench.station.contracts import FACES
from rollerbench.station.service import get, require_head

from .blocks import inventory, normalize, pair_matrix
from .contracts import MAX_WINDOW_ROWS, Reading, window_key


def ingest(db, station, window, blocks):
    station, window = window_key(station, window)
    rows, transported = normalize(get(db, station), blocks)
    known = matching_slots(db, station, window, rows)
    fresh = []
    for row in rows:
        prior = known.get(row.key)
        if prior is None:
            fresh.append(row)
        elif prior != row:
            raise Conflict(f'conflicting scan of {row.pair}/{row.face}')
    existing = db.execute('SELECT COUNT(*) FROM scan WHERE station=? AND window=?',
                          (station, window)).fetchone()[0]
    if len(fresh) + existing > MAX_WINDOW_ROWS:
        raise Rejected('too many active readings for one window')
    db.executemany('INSERT INTO scan VALUES (?, ?, ?, ?, ?, ?)',
                   ((station, window, row.pair, row.face, row.reading, row.head) for row in fresh))
    result = {'window': window, 'inserted': len(fresh), 'replayed': transported - len(fresh)}
    if fresh:
        append(db, station, 'capture', window, result)
    return result


def matching_slots(db, station, window, rows):
    """Read just the affected pairs when the shop adds a small block to a large window."""
    names = sorted({row.pair for row in rows})
    found = {}
    for start in range(0, len(names), 400):
        group = names[start:start + 400]
        placeholders = ','.join('?' for _ in group)
        matches = db.execute('SELECT pair, face, reading, head FROM scan WHERE station=? AND window=? '
                             f'AND pair IN ({placeholders})', (station, window, *group))
        for match in matches:
            row = Reading(*match)
            found[row.key] = row
    return found


def window_rows(db, station, window):
    station, window = window_key(station, window)
    return [Reading(*row) for row in db.execute(
        'SELECT pair, face, reading, head FROM scan WHERE station=? AND window=? ORDER BY pair, face',
        (station, window),
    )]


def reading(db, station, window, pair, face):
    station, window = window_key(station, window)
    pair = identifier(pair, 'pair')
    choice(face, 'face', FACES)
    row = db.execute('SELECT pair, face, reading, head FROM scan WHERE '
                     'station=? AND window=? AND pair=? AND face=?',
                     (station, window, pair, face)).fetchone()
    return Reading(*row).document() if row else None


def inspect(db, station, window):
    get(db, station)
    return {'window': window, **inventory(window_rows(db, station, window))}


def export(db, station, window, after='', limit=40, head=None):
    """Export whole observation pairs with a pair-level cursor."""
    station, window = window_key(station, window)
    spec = get(db, station)
    if after != '':
        identifier(after, 'after')
    integer(limit, 'limit', 1, 200)
    params = (station, window, after)
    same_head = ''
    if head is not None:
        require_head(spec, identifier(head, 'head'))
        same_head = ' AND head=?'
        params += (head,)
    pairs = [row['pair'] for row in db.execute(
        'SELECT DISTINCT pair FROM scan WHERE station=? AND window=? AND pair>?' + same_head +
        ' ORDER BY pair LIMIT ?', params + (limit + 1,),
    )]
    visible = pairs[:limit]
    if not visible:
        return {'pairs': [], 'next': after, 'more': False}
    slots = ','.join('?' for _ in visible)
    found = db.execute('SELECT pair, face, reading, head FROM scan WHERE station=? AND window=? '
                       f'AND pair IN ({slots}) ORDER BY pair, face', (station, window, *visible))
    return {'pairs': pair_matrix(Reading(*row) for row in found), 'next': visible[-1],
            'more': len(pairs) > limit}
