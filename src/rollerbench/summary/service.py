"""Issue immutable two-face calibration views and retain every old summary."""
from rollerbench.capture.service import window_rows
from rollerbench.journal.contracts import Conflict, Missing, Rejected, digest, dump, identifier, integer, load
from rollerbench.journal.service import append
from rollerbench.station.contracts import READ_LIMIT
from rollerbench.station.service import get
from rollerbench.witness.service import history

from .contracts import report_id
from .ratification import calibration, snapshot_coverage
from .statistics import group_delta, raw_tail, sample_chart


def issue(db, station, window):
    spec = get(db, station)
    window = identifier(window, 'window')
    body = calibration(spec, window, window_rows(db, station, window),
                       history(db, station, window))
    if body is None:
        raise Rejected('no ratified judgment pair: every pair needs both faces of one '
                       'reading head under current verified witness revisions')
    key = digest(body)
    doc = dict(body, report=key)
    cursor = db.execute('INSERT OR IGNORE INTO report VALUES (?, ?, ?, ?)',
                        (key, station, window, dump(doc)))
    if cursor.rowcount:
        append(db, station, 'summary', key,
               {'window': window, 'demand': body['demand'], 'count': body['count']})
    return doc


def coverage(db, station, window):
    """Still inspectable when nothing qualifies, so an operator sees why."""
    spec = get(db, station)
    window = identifier(window, 'window')
    rows = window_rows(db, station, window)
    records = history(db, station, window)
    body = calibration(spec, window, rows, records)
    if body is not None:
        return {'station': station, 'window': window, 'ratified': body['count'],
                'demand': body['demand'], 'carrier': body['carrier'],
                'capture_digest': body['capture_digest']}
    return dict(snapshot_coverage(rows, records), station=station, window=window)


def get_report(db, key):
    key = report_id(key)
    value = db.execute('SELECT document FROM report WHERE digest=?', (key,)).fetchone()
    if value is None:
        raise Missing('unknown issued summary')
    document = load(value['document'])
    body = dict(document)
    if body.pop('report', None) != key or digest(body) != key:
        raise Rejected('stored report checksum does not match its identifier')
    return document


def catalog(db, station, window):
    get(db, station)
    window = identifier(window, 'window')
    found = db.execute('SELECT document FROM report WHERE station=? AND window=? ORDER BY digest',
                       (station, window))
    return [load(row['document']) for row in found]


def outliers(db, station, window, count):
    get(db, station)
    integer(count, 'count', 1, 100)
    return raw_tail(window_rows(db, station, window), count)


def chart(db, station, window, width):
    get(db, station)
    integer(width, 'width', 1, 2 * READ_LIMIT)
    return sample_chart(window_rows(db, station, window), width)


def compare_reports(db, baseline, current):
    before = get_report(db, baseline)
    after = get_report(db, current)
    if (before['station'], before['window']) != (after['station'], after['window']):
        raise Conflict('reports describe different rollers or stations')
    old_heads = before['diagnostics']['heads']
    new_heads = after['diagnostics']['heads']
    result = {'baseline': baseline, 'current': current,
              'same_capture': before['capture_digest'] == after['capture_digest'],
              'method': {'before': before['method'], 'after': after['method']},
              'pooled': group_delta(before.get('reading_stats', before['reading']),
                                    after.get('reading_stats', after['reading'])),
              'heads': {key: group_delta(old_heads.get(key), new_heads.get(key))
                        for key in sorted(old_heads.keys() | new_heads.keys())}}
    if 'demand' in before and 'demand' in after:
        result['demand_change'] = rational_difference(after['demand'], before['demand'])
    return result


def rational_difference(after, before):
    from fractions import Fraction
    from rollerbench.journal.contracts import rational
    value = (Fraction(after['numerator'], after['denominator'])
             - Fraction(before['numerator'], before['denominator']))
    return rational(value)