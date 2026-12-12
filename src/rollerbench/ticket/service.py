"""Prepare movement cards or apply them through the same production actuator.

Relative cards (`manual-card`) keep their historical meaning. Handover cards
(`report-card`, `approved-card`) carry an absolute detent target and are turned
into one relative actuator move at execution time. Both paths write exactly one
`rack-motion` event and one receipt.
"""
from fractions import Fraction

from rollerbench.journal.contracts import (Conflict, Missing, identifier, integer, load)
from rollerbench.rack.contracts import Switch
from rollerbench.journal.service import append
from rollerbench.rack.service import operate, read
from rollerbench.station.service import get, plan_move
from rollerbench.summary.service import get_report

from . import handover
from .contracts import Card, card_key, validate_request
from .register import (acknowledge, by_bay, find, get as find_card, persist, search_queue,
                       verify_motion)


def prepare(db, station, bay, card, delta, source='manual', report=None):
    """Historical relative card: delta is a signed detent step, not a target."""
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


def report_card(db, station, bay, card, report, policy='keep-if-within'):
    station, card = card_key(station, card)
    spec = get(db, station)
    handover.require_authority(spec, policy, spec.tolerance, 'report')
    position = read(db, station, bay)
    issued = get_report(db, report)
    if issued['station'] != station:
        raise Conflict('summary was issued for a different station')
    if issued['window'] != position.serial:
        raise Conflict('summary window must name the mounted roller serial')
    if issued.get('method') != spec.summary_method:
        raise Conflict('summary was issued by a superseded reduction and cannot drive a handover')
    target = issued['demand']
    if abs(handover.exact(target)) > spec.travel:
        raise Conflict('summary target is beyond fixture travel')
    known = handover.attached(db, station, card)
    if known is not None or find(db, station, card):
        return replay(db, station, card, 'report', target, policy, report=report, bay=bay)
    result = handover.decision(spec, target, position.installed, policy, spec.tolerance)
    if not result['legal']:
        raise Conflict(handover.infeasible(result, spec.tolerance))
    persist(db, Card(station, card, bay, position.serial, position.version, 0,
                     'summary', report))
    handover.persist(db, {
        'station': station, 'card': card, 'bay': bay, 'serial': position.serial,
        'version': position.version, 'kind': 'report', 'target': target,
        'evidence': handover.evidence_record(
            station, 'report', target, issued['demand'], spec.tolerance, issued['capture_digest'],
            report=report, serial=position.serial, pairs=issued['count']),
        'approval': None, 'policy': policy, 'tolerance': spec.tolerance,
    })
    append(db, station, 'handover-prepared', card,
           {'card': card, 'kind': 'report', 'report': report, 'target': target})
    return card_view(db, station, card)


def approved_card(db, station, bay, card, target, approval, policy='keep-if-within'):
    """Independent entry point for a pre-approved absolute target on one station/roller."""
    station, card = card_key(station, card)
    spec = get(db, station)
    handover.require_authority(spec, policy, spec.tolerance, 'approved')
    if type(target) is not int or abs(target) > spec.travel:
        raise Missing('approved target must be an integer detent within fixture travel')
    identifier(approval, 'approval')
    position = read(db, station, bay)
    known = handover.attached(db, station, card)
    if known is not None or find(db, station, card):
        return replay(db, station, card, 'approved', target, policy, approval=approval, bay=bay)
    result = handover.decision(spec, Fraction(target), position.installed, policy,
                               spec.tolerance)
    if not result['legal']:
        raise Conflict(handover.infeasible(result, spec.tolerance))
    persist(db, Card(station, card, bay, position.serial, position.version, 0,
                     'approved', None))
    handover.persist(db, {
        'station': station, 'card': card, 'bay': bay, 'serial': position.serial,
        'version': position.version, 'kind': 'approved',
        'target': handover.rational(Fraction(target)),
        'evidence': handover.evidence_record(
            station, 'approved', handover.rational(Fraction(target)), None, spec.tolerance, None,
            approval=approval, serial=position.serial),
        'approval': approval, 'policy': policy, 'tolerance': spec.tolerance,
    })
    append(db, station, 'handover-prepared', card,
           {'card': card, 'kind': 'approved', 'approval': approval, 'target': target})
    return card_view(db, station, card)


def replay(db, station, card, kind, target, policy, report=None, approval=None, bay=None):
    known = handover.attached(db, station, card)
    if known is None:
        raise Conflict('card number already belongs to a relative movement')
    row = find(db, station, card)
    if row is None:
        raise Conflict('handover card is missing its ticket')
    stored = Card(**load(row['document']))
    if bay is not None and stored.bay != bay:
        raise Conflict('card number is bound to a different bay')
    same = (known['kind'], handover.exact(known['target']), known['policy']) == (
        kind, handover.as_exact(target), policy)
    if kind == 'report':
        same = same and known['evidence']['report'] == report
    else:
        same = same and known['evidence']['approval'] == approval
    if not same:
        raise Conflict('card number is bound to a different handover request')
    return card_view(db, station, card)


def card_view(db, station, card):
    ticket, receipt = find_card(db, station, card)
    view = {'card': ticket.document(), 'handover': handover.attached(db, station, card)}
    if receipt is not None:
        view['receipt'] = receipt
    return view


def execute(db, station, card):
    entry, previous = find_card(db, station, card)
    if previous is not None:
        return previous
    if handover.requires_handover(db, station, card):
        result = apply_handover(db, station, entry, card)
        return acknowledge(db, entry, result)
    result = operate(db, entry.switch(), card)
    return acknowledge(db, entry, {'card': card, 'source': entry.source, 'report': entry.report, **result})


def apply_handover(db, station, entry, card):
    body = handover.attached(db, station, card)
    spec = get(db, station)
    position = read(db, station, entry.bay)
    if (position.serial, position.version) != (entry.serial, entry.version):
        raise Conflict('the rack has moved since the handover card was prepared')
    evidence = handover.verify(db, station, body, position)
    result = handover.decision(spec, body['target'], position.installed,
                               body['policy'], body['tolerance'])
    if not result['legal']:
        raise Conflict(handover.infeasible(result, body['tolerance']))
    switch = Switch(station, entry.bay, entry.serial, entry.version, result['delta'])
    applied = operate(db, switch, card)
    after = applied['position']
    residual = handover.exact(body['target']) - after['installed']
    if abs(residual) > body['tolerance']:
        raise Conflict('physical read-back missed the handover tolerance')
    receipt = {'card': card, 'kind': body['kind'], 'policy': body['policy'],
               'target': handover.rational(handover.exact(body['target'])),
               'tolerance': body['tolerance'],
               'evidence': evidence, 'movement': applied['movement'],
               'position': after, 'residual': exact_dict(residual),
               'within_tolerance': True, 'sequence': applied['sequence']}
    if body['kind'] == 'report':
        receipt['report'] = body['evidence']['report']
    else:
        receipt['approval'] = body['evidence']['approval']
    return receipt


def exact_dict(value):
    return {'numerator': value.numerator, 'denominator': value.denominator}


def status(db, station, card):
    entry, receipt = find_card(db, station, card)
    body = {'card': entry.document(), 'receipt': receipt}
    if handover.requires_handover(db, station, card):
        body['handover'] = handover.attached(db, station, card)
    return body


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
