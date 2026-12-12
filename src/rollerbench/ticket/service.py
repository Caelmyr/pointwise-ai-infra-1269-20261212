"""Prepare movement cards or apply them through the same production actuator."""
from rollerbench.journal.contracts import Conflict, identifier, integer, load
from rollerbench.rack.service import operate, read
from rollerbench.station.service import get, plan_move
from rollerbench.summary.service import get_report

from .contracts import Card, card_key, validate_request
from .register import acknowledge, by_bay, find, get as find_card, persist, search_queue, verify_motion


def prepare(db, station, bay, card, delta, source='manual', report=None):
    station, card = card_key(station, card)
    validate_request(bay, delta, source)
    stored = find(db, station, card)
    if stored:
        prior = Card(**load(stored['document']))
        if prior.request_identity != (bay, delta, source, report):
            raise Conflict('card number is bound to a different movement request')
        return prior.document()
    position = read(db, station, bay)
    plan_move(get(db, station), position.installed, delta)
    return persist(db, Card(station, card, bay, position.serial, position.version, delta, source, report))


def from_summary(db, station, bay, card, report):
    issued = get_report(db, report)
    if issued['station'] != station:
        raise Conflict('summary was issued for a different station')
    if issued['window'] != read(db, station, bay).serial:
        raise Conflict('summary window must name the mounted roller serial')
    return prepare(db, station, bay, card, issued['demand'], 'summary', report)


def execute(db, station, card):
    entry, previous = find_card(db, station, card)
    if previous is not None:
        return previous
    result = operate(db, entry.switch(), card)
    return acknowledge(db, entry, {'card': card, 'source': entry.source, 'report': entry.report, **result})


def status(db, station, card):
    entry, receipt = find_card(db, station, card)
    return {'card': entry.document(), 'receipt': receipt}


def cards(db, station, bay):
    position = read(db, station, bay)
    records = by_bay(db, station, bay)
    return [record for record in records if record['card']['serial'] == position.serial]


def queue(db, station, bay, after='', limit=50):
    current = read(db, station, bay)
    if after != '':
        identifier(after, 'after')
    integer(limit, 'limit', 1, 200)
    rows = search_queue(db, station, bay, after, limit + 1)
    entries = []
    for row in rows[:limit]:
        body = load(row['document'])
        stale = (body['version'], body['serial']) != (current.version, current.serial)
        entries.append({'card': body, 'stale': stale})
    return {'entries': entries, 'more': len(rows) > limit,
            'next': entries[-1]['card']['card'] if entries else after}


def verify_receipt(db, station, card):
    entry, receipt = find_card(db, station, card)
    if receipt is None:
        return {'acknowledged': False, 'consistent': None, 'card': card}
    return {'acknowledged': True, 'consistent': verify_motion(db, station, entry, receipt),
            'card': card, 'sequence': receipt['sequence']}
