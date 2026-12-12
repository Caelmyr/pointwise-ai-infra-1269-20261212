"""Two marked faces of the same roller, captured as immutable sensor rows."""
from dataclasses import dataclass

from rollerbench.journal.contracts import choice, fields, identifier, integer
from rollerbench.station.contracts import FACES, READ_LIMIT

MAX_BLOCKS = 4096
MAX_ROWS = 64
MAX_WINDOW_ROWS = 64 * 1024


@dataclass(frozen=True)
class Reading:
    pair: str
    face: str
    reading: int
    head: str

    @classmethod
    def parse(cls, raw):
        fields(raw, ('pair', 'face', 'reading', 'head'))
        return cls(identifier(raw['pair'], 'pair'), choice(raw['face'], 'face', FACES),
                   integer(raw['reading'], 'reading', -READ_LIMIT, READ_LIMIT),
                   identifier(raw['head'], 'head'))

    @property
    def key(self):
        return self.pair, self.face

    def document(self):
        return {'pair': self.pair, 'face': self.face, 'reading': self.reading, 'head': self.head}


def window_key(station, window):
    return identifier(station, 'station'), identifier(window, 'window')
