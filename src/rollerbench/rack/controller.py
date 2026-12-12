"""Apply a relative slide action to the current controller position."""
from rollerbench.journal.contracts import Conflict, Missing, Rejected
from rollerbench.station.service import plan_move

from .contracts import Position


def read_position(db, station, bay):
    state = db.execute('SELECT bay, serial, version, installed, minutes FROM rack '
                       'WHERE station=? AND bay=?', (station, bay)).fetchone()
    if state is None:
        raise Missing(f'unregistered bay: {bay}')
    return Position(*state)


def compare_and_move(db, spec, switch):
    current = read_position(db, *switch.position_key())
    if (current.serial, current.version) != (switch.serial, switch.version):
        raise Conflict('the rack has moved since the card was prepared')
    move = plan_move(spec, current.installed, switch.delta)
    cursor = db.execute('UPDATE rack SET installed=?, minutes=minutes+?, version=version+1 '
                        'WHERE station=? AND bay=? AND serial=? AND version=?',
                        (move.after, move.minutes, switch.station, switch.bay,
                         current.serial, current.version))
    if cursor.rowcount != 1:
        raise Conflict('the rack changed while applying the card')
    after = read_position(db, switch.station, switch.bay)
    return {'movement': move.document(), 'position': after.document()}


def find_serial(db, station, serial):
    row = db.execute('SELECT bay FROM rack WHERE station=? AND serial=?', (station, serial)).fetchone()
    return row['bay'] if row else None


def adjust_empty(db, station, position):
    installed = db.execute('SELECT serial FROM rack WHERE station=? AND bay=?',
                           (station, position.bay)).fetchone()
    if installed:
        if installed['serial'] != position.serial:
            raise Conflict('bay already holds a different roller')
        return read_position(db, station, position.bay), False
    if find_serial(db, station, position.serial) is not None:
        raise Conflict('roller already occupies another bay')
    db.execute('INSERT INTO rack VALUES (?, ?, ?, ?, ?, ?)',
               (station, position.bay, position.serial, position.version,
                position.installed, position.minutes))
    return position, True


def section(db, station, bay, after, limit):
    return db.execute('SELECT seq, details FROM journal WHERE station=? AND subject=? '
                      "AND kind='rack-motion' AND seq>? ORDER BY seq LIMIT ?",
                      (station, bay, after, limit)).fetchall()


def motion_evidence(spec, previous, record):
    """Check contiguous movement, cumulative downtime and version progression."""
    position = record['position']
    movement = record['movement']
    try:
        expected = plan_move(spec, previous['installed'], movement['delta']).document()
    except Rejected:
        return False
    return (expected == movement and position['serial'] == previous['serial']
            and position['bay'] == previous['bay']
            and position['version'] == previous['version'] + 1
            and movement['before'] == previous['installed']
            and movement['before'] + movement['delta'] == movement['after'] == position['installed']
            and previous['minutes'] + movement['minutes'] == position['minutes'])
