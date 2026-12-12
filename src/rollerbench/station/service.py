"""Fixed installation records and the current usable adjustment envelope."""
from rollerbench.journal.contracts import Conflict, Missing, array, dump, identifier, load
from rollerbench.journal.service import append

from .contracts import Station
from .limits import (boundaries, closest_detent, envelope, plan_move, range_intersection,
                     require_head, require_observer, travel_preview)

__all__ = ['install', 'get', 'stations', 'inspect', 'closest_detent', 'plan_move',
           'require_head', 'require_observer']


def install(db, raw):
    station = Station.parse(raw)
    normalized = station.document()
    text = dump(normalized)
    known = db.execute('SELECT spec FROM station WHERE station=?', (station.name,)).fetchone()
    if known:
        if known['spec'] != text:
            raise Conflict('station installation differs from the registered fixture')
        return normalized
    db.execute('INSERT INTO station VALUES (?, ?)', (station.name, text))
    append(db, station.name, 'station-installed', station.name, normalized)
    return normalized


def get(db, name):
    name = identifier(name, 'station')
    known = db.execute('SELECT spec FROM station WHERE station=?', (name,)).fetchone()
    if known is None:
        raise Missing(f'unknown station: {name}')
    return Station.parse(load(known['spec']))


def stations(db):
    return [load(row['spec']) for row in db.execute('SELECT spec FROM station ORDER BY station')]


def inspect(db, name, position):
    station = get(db, name)
    return {'station': station.document(), 'envelope': envelope(station, position),
            'fixture': boundaries(station)}


def preview(db, name, position, deltas):
    spec = get(db, name)
    return travel_preview(spec, position, array(deltas, 'deltas', 64))


def detent_range(db, name, position, minimum, maximum):
    return range_intersection(get(db, name), position, minimum, maximum)
