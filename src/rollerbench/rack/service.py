"""Rack mounting, execution, position history, and maintenance views."""
from rollerbench.journal.contracts import Missing, identifier, integer, load
from rollerbench.journal.service import append
from rollerbench.station.service import get

from .contracts import Position
from .controller import (adjust_empty, compare_and_move, find_serial, motion_evidence,
                         read_position, section)


def mount(db, station, bay, serial):
    get(db, station)
    position, added = adjust_empty(db, station, Position.vacant_origin(bay, serial))
    doc = position.document()
    if added:
        append(db, station, 'rack-mounted', position.bay, doc)
    return doc


def read(db, station, bay):
    get(db, station)
    return read_position(db, station, identifier(bay, 'bay'))


def operate(db, switch, card):
    spec = get(db, switch.station)
    result = compare_and_move(db, spec, switch)
    sequence = append(db, switch.station, 'rack-motion', switch.bay,
                      {'card': card, **result})
    return dict(result, sequence=sequence)


def locate(db, station, serial):
    get(db, station)
    bay = find_serial(db, station, identifier(serial, 'serial'))
    if bay is None:
        raise Missing(f'roller {serial} is not at this station')
    return read_position(db, station, bay).document()


def inventory(db, station):
    get(db, station)
    positions = [Position(*row).document() for row in db.execute(
        'SELECT bay, serial, version, installed, minutes FROM rack WHERE station=? ORDER BY bay',
        (station,),
    )]
    return {'bays': positions, 'occupied': len(positions), 'minutes': sum(p['minutes'] for p in positions)}


def history(db, station, bay, cursor=0, limit=50):
    read(db, station, bay)
    integer(cursor, 'cursor', 0, 2**63 - 1)
    integer(limit, 'limit', 1, 200)
    rows = section(db, station, bay, cursor, limit + 1)
    records = [dict(load(row['details']), sequence=row['seq']) for row in rows[:limit]]
    return {'moves': records, 'more': len(rows) > limit,
            'next': records[-1]['sequence'] if records else cursor}


def reconcile(db, station, bay):
    current = read(db, station, bay).document()
    spec = get(db, station)
    previous = Position.vacant_origin(bay, current['serial']).document()
    cursor = 0
    count = 0
    while True:
        rows = section(db, station, bay, cursor, 200)
        if not rows:
            return {'ok': previous == current, 'moves': count, 'position': current,
                    'last_sequence': cursor}
        for row in rows:
            record = load(row['details'])
            if not motion_evidence(spec, previous, record):
                return {'ok': False, 'broken_at': row['seq'], 'moves': count, 'position': current}
            previous = record['position']
            count += 1
        cursor = rows[-1]['seq']
