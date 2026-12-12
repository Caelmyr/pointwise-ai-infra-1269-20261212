"""Observer decisions are append-only; corrections use a greater revision."""
from dataclasses import dataclass

from rollerbench.journal.contracts import choice, fields, identifier, integer
from rollerbench.station.contracts import FACES

DECISIONS = ('verified', 'loose', 'unreadable')
MAX_WITNESSES = 65536
MAX_REVISION = 2**31 - 1


@dataclass(frozen=True)
class Decision:
    pair: str
    face: str
    revision: int
    decision: str
    observer: str

    @classmethod
    def parse(cls, raw):
        fields(raw, ('pair', 'face', 'revision', 'decision', 'observer'))
        return cls(identifier(raw['pair'], 'pair'), choice(raw['face'], 'face', FACES),
                   integer(raw['revision'], 'revision', 1, MAX_REVISION),
                   choice(raw['decision'], 'decision', DECISIONS),
                   identifier(raw['observer'], 'observer'))

    @property
    def slot(self):
        return self.pair, self.face

    @property
    def revision_key(self):
        return self.pair, self.face, self.revision

    def document(self):
        return {'pair': self.pair, 'face': self.face, 'revision': self.revision,
                'decision': self.decision, 'observer': self.observer}
