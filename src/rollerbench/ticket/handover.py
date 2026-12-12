"""Handover cards: an absolute detent target, driven by relative actuator moves.

A handover card remembers *why* it exists (a current two-face summary, or an
explicitly approved target bound to one station and roller), the absolute detent
the carrier should occupy, the rack version and serial it was prepared against,
and the tolerance in force. Execution re-checks the rack state and — for a
summary card — the exact evidence digest and target inside the same transaction
as the movement. A stale card can never yield a valid handover receipt.

Move strategy under ``keep-if-within``:

* read-back already inside tolerance: a checked zero relative move keeps the part
  in place and issues a handover receipt with the residual (no downtime);
* read-back outside tolerance: choose the nearest legal detent to the target;
* refuse when the closest legal detent still misses tolerance, when the target is
  off-detent, or beyond travel. Refused cards are not acknowledged, so the same
  card number may be re-prepared after evidence or rack state changes. Issued
  card documents are never rewritten; the journal keeps every version.

``refit-to-nearest`` always re-fits to the closest legal detent, including when
the part already sits inside tolerance.
"""
from fractions import Fraction

from rollerbench.journal.contracts import Conflict, Rejected, dump, load
from rollerbench.station.limits import closest_detent
from rollerbench.station.service import get

POLICIES = ('keep-if-within', 'refit-to-nearest')
KINDS = ('report', 'approved')


def exact(value):
    return Fraction(value['numerator'], value['denominator'])


def as_exact(value):
    """Exact target from a stored rational, a Fraction, or a whole-detent approval."""
    if isinstance(value, Fraction):
        return value
    if isinstance(value, dict):
        return exact(value)
    if type(value) is not int:
        raise Rejected('target must be an exact rational or a whole detent')
    return Fraction(value)


def nearest_reading(station, target):
    """Nearest legal detent reading to an exact target; ties toward the origin."""
    reading = closest_detent(station, int(target))
    candidates = {reading - station.step, reading, reading + station.step}
    legal = [value for value in candidates if -station.travel <= value <= station.travel]
    return min(legal, key=lambda value: (abs(Fraction(value) - target), abs(value), value))


def rational(value):
    return {'numerator': value.numerator, 'denominator': value.denominator}


def decision(station, target, installed, policy, tolerance):
    target = as_exact(target)
    gap = target - installed
    inside = abs(gap) <= tolerance
    if inside and policy == 'keep-if-within':
        chosen, action = installed, 'kept'
    else:
        chosen, action = nearest_reading(station, target), 'refit'
    delta = chosen - installed
    residual = target - chosen
    okay = abs(residual) <= tolerance
    return {'installed': installed, 'target': rational(target), 'chosen': chosen, 'delta': delta,
            'residual': rational(residual), 'inside_before': inside, 'legal': okay,
            'action': action if delta else 'kept'}


def infeasible(result, tolerance):
    return (f'handover target {result["target"]["numerator"]}/{result["target"]["denominator"]} '
            f'cannot be met: nearest legal detent {result["chosen"]} leaves residual '
            f'{result["residual"]["numerator"]}/{result["residual"]["denominator"]} beyond '
            f'tolerance {tolerance}; keep the roller, re-measure, or escalate the tolerance')


def require_authority(station, policy, tolerance, kind):
    if policy not in POLICIES:
        raise Rejected(f'policy must be one of {", ".join(POLICIES)}')
    if kind not in KINDS:
        raise Rejected(f'handover kind must be one of {", ".join(KINDS)}')
    if isinstance(tolerance, bool) or not isinstance(tolerance, int) or tolerance < 0:
        raise Rejected('tolerance must be a non-negative integer')
    if tolerance > station.travel:
        raise Rejected('tolerance exceeds fixture travel')


def evidence_record(station, kind, target, demand, tolerance, digest_value,
                    report=None, approval=None, serial=None, pairs=None):
    return {'kind': kind, 'station': station, 'target': target, 'tolerance': tolerance,
            'digest': digest_value, 'report': report, 'approval': approval,
            'serial': serial, 'pairs': pairs}


def persist(db, entry):
    db.execute('INSERT INTO handover VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
               (entry['station'], entry['card'], entry['kind'], dump(entry['target']),
                dump(entry['evidence']), entry['approval'], entry['policy'], entry['tolerance']))
    return entry


def attached(db, station, card):
    row = db.execute('SELECT kind, target, evidence, approval, policy, tolerance '
                     'FROM handover WHERE station=? AND card=?', (station, card)).fetchone()
    if row is None:
        return None
    return {'kind': row['kind'], 'target': load(row['target']),
            'evidence': load(row['evidence']), 'approval': row['approval'],
            'policy': row['policy'], 'tolerance': row['tolerance']}


def requires_handover(db, station, card):
    return attached(db, station, card) is not None


def verify_summary(db, station, body, position):
    from rollerbench.summary.ratification import calibration, check_unchanged
    from rollerbench.summary.service import get_report
    from rollerbench.witness.service import history

    issued = get_report(db, body['evidence']['report'])
    if issued['station'] != station or issued['window'] != position.serial:
        raise Conflict('summary does not name the mounted roller')
    current = calibration(get(db, station), position.serial,
                          window_rows(db, station, position.serial),
                          history(db, station, position.serial))
    if current is None:
        raise Conflict('summary evidence was withdrawn before execution')
    check_unchanged(issued, current)
    if exact(issued['demand']) != exact(body['target']):
        raise Conflict('handover target changed after the card was prepared')


def window_rows(db, station, window):
    from rollerbench.capture.service import window_rows as rows
    return rows(db, station, window)


def verify(db, station, body, position):
    evidence = body['evidence']
    if body['kind'] == 'report':
        verify_summary(db, station, body, position)
        return {'source': 'summary', 'report': evidence['report'],
                'pairs': evidence['pairs'], 'target': evidence['target'],
                'capture_digest': evidence['digest']}
    if evidence['serial'] != position.serial:
        raise Conflict('approved target is bound to a different roller')
    if evidence['station'] != station:
        raise Conflict('approved target is bound to a different station')
    target = as_exact(body['target'])
    if target.denominator != 1 or abs(target) > get(db, station).travel:
        raise Conflict('approved target is no longer a legal detent for this station')
    return {'source': 'approved', 'approval': evidence['approval'],
            'target': body['target'], 'serial': evidence['serial']}
