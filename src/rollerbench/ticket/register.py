"""Persist card intent and reserve a single immutable receipt per card number."""
from rollerbench.journal.contracts import Conflict, Missing, dump, load
from rollerbench.journal.service import append

from .contracts import Card, card_key


def find(db, station, card):
    station, card = card_key(station, card)
    return db.execute('SELECT document, receipt FROM ticket WHERE station=? AND card=?',
                      (station, card)).fetchone()


def get(db, station, card):
    row = find(db, station, card)
    if row is None:
        raise Missing(f'unknown card: {card}')
    body = Card(**load(row['document']))
    return body, load(row['receipt']) if row['receipt'] is not None else None


def persist(db, entry):
    doc = entry.document()
    db.execute('INSERT INTO ticket (station, card, bay, document) VALUES (?, ?, ?, ?)',
               (entry.station, entry.card, entry.bay, dump(doc)))
    append(db, entry.station, 'card-issued', entry.card, doc)
    return doc


def acknowledge(db, entry, receipt):
    result = db.execute('UPDATE ticket SET receipt=? WHERE station=? AND card=? AND receipt IS NULL',
                        (dump(receipt), entry.station, entry.card))
    if result.rowcount != 1:
        raise Conflict('card was already applied')
    return receipt


def by_bay(db, station, bay):
    rows = db.execute('SELECT document, receipt FROM ticket WHERE station=? AND bay=? ORDER BY card',
                      (station, bay))
    return [{'card': load(row['document']), 'receipt': load(row['receipt']) if row['receipt'] else None}
            for row in rows]


def search_queue(db, station, bay, after, limit):
    return db.execute('SELECT document FROM ticket WHERE station=? AND bay=? AND card>? '
                      'AND receipt IS NULL ORDER BY card LIMIT ?',
                      (station, bay, after, limit)).fetchall()


def verify_motion(db, station, entry, receipt):
    row = db.execute('SELECT kind, subject, details FROM journal WHERE station=? AND seq=?',
                     (station, receipt['sequence'])).fetchone()
    if row is None or (row['kind'], row['subject']) != ('rack-motion', entry.bay):
        return False
    if receipt['sequence'] <= 0:
        return False
    motion = load(row['details'])
    if receipt.get('kind', 'relative') == 'relative':
        comparable = {key: receipt[key] for key in ('card', 'movement', 'position')}
        return comparable == motion and receipt_matches_request(entry, receipt)
    return (motion.get('card') == entry.card
            and motion.get('movement') == receipt['movement']
            and motion.get('position') == receipt['position']
            and receipt['movement']['before'] + receipt['movement']['delta']
            == receipt['movement']['after'] == receipt['position']['installed']
            and receipt['position']['version'] == entry.version + 1
            and receipt['position']['serial'] == entry.serial)



def receipt_matches_request(entry, receipt):
    movement = receipt['movement']
    position = receipt['position']
    return (entry.delta == movement['delta']
            and entry.card == receipt['card']
            and entry.source == receipt['source']
            and entry.report == receipt['report']
            and (entry.bay, entry.serial) == (position['bay'], position['serial'])
            and entry.version + 1 == position['version']
            and movement['before'] + entry.delta == position['installed'])
