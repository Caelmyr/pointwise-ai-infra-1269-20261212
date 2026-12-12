"""Per-judgment pairs ratified from transport slots, current witness revisions and one head.

A pair participates in calibration only when both faces were captured, both faces
carry a current ``verified`` witness revision, every face was read by the same
reading head, and the two faces together form exactly one eccentricity question.
The two readings are reduced to ``(reading - reading) / 2`` on the exact rational
plane, so a roller eccentricity moves the two faces oppositely while a fixture or
carrier offset moves them together. Fractions are kept exact for later comparison
with the physical detents; nothing is rounded before the handover stage.
"""
from collections import defaultdict
from fractions import Fraction

from rollerbench.journal.contracts import Conflict, digest, rational
from rollerbench.station.contracts import FACES
from rollerbench.witness.contracts import DECISIONS
from rollerbench.witness.revisions import latest

from .statistics import moments, raw_diagnostics


def valid_pairs(readings, history):
    """Return one ratified record per qualifying pair, sorted by pair."""
    active = latest(history)
    grouped = defaultdict(dict)
    for row in readings:
        grouped[row.pair][row.face] = row
    accepted = []
    for pair in sorted(grouped):
        slots = grouped[pair]
        if set(slots) != set(FACES):
            continue
        faces = [slots[face] for face in FACES]
        heads = {row.head for row in faces}
        if len(heads) != 1:
            continue
        revisions = [active.get((pair, face)) for face in FACES]
        if any(item is None or item.decision != 'verified' for item in revisions):
            continue
        mark, back = slots['mark'].reading, slots['back'].reading
        accepted.append({
            'pair': pair,
            'head': faces[0].head,
            'positions': {face: slots[face].reading for face in FACES},
            'witness': {face: revisions[index].document() for index, face in enumerate(FACES)},
            'carrier': rational(Fraction(mark + back, 2)),
            'offset': rational(Fraction(mark - back, 2)),
        })
    return accepted


def carrier_offset(pairs):
    """Mean of the per-pass carrier positions; shared in a centred fixture."""
    mean = sum((Fraction(pair['carrier']['numerator'], pair['carrier']['denominator'])
                for pair in pairs), Fraction(0)) / len(pairs)
    return rational(mean)


def calibration(station, window, readings, history):
    pairs = valid_pairs(readings, history)
    if not pairs:
        return None
    # The whole evidence snapshot is digested, including faces that could not be
    # ratified, so a later correction always changes the report identity while
    # the previously issued report stays readable verbatim.
    evidence = {
        'station': station.name, 'window': window, 'method': station.summary_method,
        'readings': [row.document() for row in sorted(readings, key=lambda row: row.key)],
        'witness': [item.document() for item in sorted(history, key=lambda item: item.revision_key)],
    }
    mean = sum(Fraction(pair['offset']['numerator'], pair['offset']['denominator'])
               for pair in pairs) / len(pairs)
    ordered = sorted(readings, key=lambda row: row.key)
    return {
        'method': station.summary_method,
        'station': station.name,
        'window': window,
        'reading': station.reading_spec,
        'tolerance': station.tolerance,
        'step': station.step,
        'capture_digest': digest(evidence),
        'pairs': pairs,
        'count': len(pairs),
        'carrier': carrier_offset(pairs),
        'demand': rational(mean),
        'reading_stats': moments(row.reading for row in ordered).document(),
        'diagnostics': raw_diagnostics(ordered),
    }


def snapshot_coverage(readings, history):
    """Kept when no pair can be ratified: what the window actually holds."""
    recorded = {row.key for row in readings}
    active = latest(history)
    matched = {key: 0 for key in DECISIONS}
    for key in sorted(recorded & active.keys()):
        matched[active[key].decision] += 1
    grouped = defaultdict(set)
    for row in readings:
        grouped[row.pair].add(row.face)
    return {'faces': len(readings), 'pairs': len(grouped), 'matched': matched,
            'absent': len(recorded - active.keys()),
            'incomplete': sorted(pair for pair, faces in grouped.items() if faces != set(FACES)),
            'unratified': True}


def check_unchanged(planned, current):
    if planned['capture_digest'] != current['capture_digest']:
        raise Conflict('calibration evidence changed after the card was prepared')
    if planned['demand'] != current['demand']:
        raise Conflict('calibration target changed after the card was prepared')
