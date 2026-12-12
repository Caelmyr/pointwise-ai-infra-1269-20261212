"""Validate occupied slots in a transport block and normalize capture order."""
from rollerbench.journal.contracts import Conflict, Rejected, array, digest, fields
from rollerbench.station.service import require_head

from .contracts import MAX_BLOCKS, MAX_ROWS, MAX_WINDOW_ROWS, Reading


def occupied(block):
    fields(block, ('rows',), ('valid',))
    rows = array(block['rows'], 'rows', MAX_ROWS)
    valid = block.get('valid', [True] * len(rows))
    if not isinstance(valid, list) or len(valid) != len(rows):
        raise Rejected('capture mask must match the entire block')
    if any(type(enabled) is not bool for enabled in valid):
        raise Rejected('capture mask must contain booleans')
    return (Reading.parse(raw) for raw, enabled in zip(rows, valid) if enabled)


def normalize(station, blocks):
    distinct = {}
    transported = 0
    for block in array(blocks, 'blocks', MAX_BLOCKS):
        for row in occupied(block):
            transported += 1
            require_head(station, row.head)
            known = distinct.setdefault(row.key, row)
            if known != row:
                raise Conflict(f'conflicting scan of {row.pair}/{row.face}')
            if len(distinct) > MAX_WINDOW_ROWS:
                raise Rejected('too many active readings for one window')
    return [distinct[key] for key in sorted(distinct)], transported


def inventory(rows):
    grouped = {}
    heads = {}
    for row in rows:
        grouped.setdefault(row.pair, set()).add(row.face)
        heads[row.head] = heads.get(row.head, 0) + 1
    incomplete = [pair for pair, faces in sorted(grouped.items()) if len(faces) == 1]
    return {'faces': len(rows), 'pairs': len(grouped), 'incomplete': incomplete,
            'heads': dict(sorted(heads.items())), 'digest': digest([row.document() for row in rows])}


def pair_matrix(rows):
    """Describe transport completeness without interpreting the measurements."""
    pairs = {}
    for item in rows:
        pairs.setdefault(item.pair, {})[item.face] = item.document()
    return [{'pair': name, 'mark': faces.get('mark'), 'back': faces.get('back'),
             'readers': sorted({record['head'] for record in faces.values()})}
            for name, faces in pairs.items()]
