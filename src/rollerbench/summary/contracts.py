"""Released data format for the existing slide desk and trace review."""
from dataclasses import dataclass
from fractions import Fraction
import re

from rollerbench.journal.contracts import Rejected, rational

METHOD = 'bench-mean-v1'
_DIGEST = re.compile(r'[0-9a-f]{64}\Z')


@dataclass(frozen=True)
class Moments:
    count: int
    total: int
    squares: int
    minimum: int
    maximum: int

    @property
    def mean(self):
        return Fraction(self.total, self.count)

    @property
    def variance(self):
        return Fraction(self.squares, self.count) - self.mean**2

    def document(self):
        return {'count': self.count, 'sum': self.total, 'min': self.minimum, 'max': self.maximum,
                'average': rational(self.mean), 'variance': rational(self.variance)}


def report_id(value):
    if not isinstance(value, str) or not _DIGEST.fullmatch(value):
        raise Rejected('report must be a lower-case SHA-256 identifier')
    return value


def signed_integer(exact):
    value = abs(exact)
    whole, remainder = divmod(value.numerator, value.denominator)
    rounded = whole + (2 * remainder >= value.denominator)
    return rounded if exact >= 0 else -rounded
