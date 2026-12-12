"""Exact raw-signal diagnostics shared by every issued summary."""
from collections import defaultdict
from fractions import Fraction

from rollerbench.journal.contracts import Rejected, rational
from rollerbench.station.contracts import FACES

from .contracts import Moments


def moments(values):
    count = total = squares = 0
    low = high = None
    for value in values:
        count += 1
        total += value
        squares += value**2
        low = value if low is None else min(low, value)
        high = value if high is None else max(high, value)
    if count == 0:
        raise Rejected('no captured readings in this group')
    return Moments(count, total, squares, low, high)


def raw_diagnostics(rows):
    face_values = defaultdict(list)
    head_values = defaultdict(list)
    for row in rows:
        face_values[row.face].append(row.reading)
        head_values[row.head].append(row.reading)
    return {'faces': {face: moments(face_values[face]).document() if face in face_values else None
                      for face in FACES},
            'heads': {head: moments(values).document() for head, values in sorted(head_values.items())}}


def raw_tail(rows, count):
    if not rows:
        return []
    midpoint = moments(row.reading for row in rows).mean
    ranked = sorted(rows, key=lambda row: (-abs(row.reading - midpoint), row.key))
    return [dict(row.document(), distance=rational(abs(Fraction(row.reading) - midpoint)))
            for row in ranked[:count]]


def sample_chart(rows, width):
    """Histogram of raw readings in signed, zero-anchored bins."""
    bins = {}
    for row in rows:
        lower = (row.reading // width) * width
        bucket = bins.setdefault(lower, {'mark': 0, 'back': 0})
        bucket[row.face] += 1
    return [{'begin': lower, 'end': lower + width, 'faces': faces}
            for lower, faces in sorted(bins.items())]


def group_delta(before, after):
    def mean(group):
        raw = group['average']
        return Fraction(raw['numerator'], raw['denominator'])

    return {'before_count': before['count'] if before is not None else 0,
            'after_count': after['count'] if after is not None else 0,
            'mean_change': rational(mean(after) - mean(before)) if before and after else None}
