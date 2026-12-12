"""Read and record witness slips against a named inspection window."""
from rollerbench.capture.service import window_rows
from rollerbench.journal.contracts import Conflict, identifier, integer
from rollerbench.journal.service import append
from rollerbench.station.service import get

from .contracts import Decision, MAX_REVISION
from .revisions import changes, coverage, latest, normalize, revision_span


def history(db, station, window, pair=None):
    station = identifier(station, 'station')
    window = identifier(window, 'window')
    sql = ('SELECT pair, face, revision, decision, observer FROM witness '
           'WHERE station=? AND window=?')
    params = (station, window)
    if pair is not None:
        sql += ' AND pair=?'
        params += (identifier(pair, 'pair'),)
    return [Decision(*row) for row in db.execute(sql + ' ORDER BY pair, face, revision', params)]


def touched_history(db, station, window, proposed):
    """Use complete revisions for touched pairs to check contradictions even below the active revision."""
    pairs = sorted({item.pair for item in proposed})
    for index in range(0, len(pairs), 400):
        chunk = pairs[index:index + 400]
        placeholders = ','.join('?' for _ in chunk)
        rows = db.execute('SELECT pair, face, revision, decision, observer FROM witness '
                          f'WHERE station=? AND window=? AND pair IN ({placeholders})',
                          (station, window, *chunk))
        yield from (Decision(*row) for row in rows)


def snapshot(db, station, window):
    return latest(history(db, station, window))


def accept(db, station, window, raw):
    spec = get(db, station)
    window = identifier(window, 'window')
    supplied, count = normalize(spec, raw)
    existing = {item.revision_key: item for item in touched_history(db, station, window, supplied)}
    before = latest(existing.values())
    fresh = []
    for item in supplied:
        previous = existing.get(item.revision_key)
        if previous is None:
            fresh.append(item)
        elif previous != item:
            raise Conflict(f'contradictory witness revision: {item.revision_key}')
    db.executemany('INSERT INTO witness VALUES (?, ?, ?, ?, ?, ?, ?)', (
        (station, window, x.pair, x.face, x.revision, x.decision, x.observer) for x in fresh
    ))
    current = latest([*existing.values(), *fresh])
    result = {'window': window, 'added': len(fresh), 'replayed': count - len(fresh),
              'changed': changes(before, current)}
    if fresh:
        append(db, station, 'witness', window, result)
    return result


def status(db, station, window):
    get(db, station)
    revisions = history(db, station, window)
    return dict(coverage(window_rows(db, station, window), latest(revisions)),
                revision_span=revision_span(revisions))


def timeline(db, station, window, pair):
    get(db, station)
    return [item.document() for item in history(db, station, window, pair)]


def compare(db, station, window, first, last):
    """Review witness sheets with a particular revision ceiling on each preview."""
    get(db, station)
    integer(first, 'first', 0, MAX_REVISION)
    integer(last, 'last', first, MAX_REVISION)
    rows = history(db, station, window)
    before = latest(item for item in rows if item.revision <= first)
    after = latest(item for item in rows if item.revision <= last)
    readings = window_rows(db, station, window)
    return {'before': coverage(readings, before), 'after': coverage(readings, after),
            'changes': changes(before, after), 'first': first, 'last': last}


def unreviewed(db, station, window):
    get(db, station)
    covered = snapshot(db, station, window)
    return [dict(row.document(), pending_decision=True) for row in window_rows(db, station, window)
            if row.key not in covered]
