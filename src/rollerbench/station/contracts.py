"""Inspection fixture and deployment limits agreed before a production run."""
from dataclasses import dataclass

from rollerbench.journal.contracts import Rejected, array, fields, identifier, integer

FACES = ('mark', 'back')
READ_LIMIT = 100_000
MAX_POSITION = 20_000


@dataclass(frozen=True)
class Station:
    name: str
    heads: tuple[str, ...]
    observers: tuple[str, ...]
    travel: int
    step: int
    tolerance: int
    refit_minutes: int

    @classmethod
    def parse(cls, raw):
        fields(raw, ('name', 'heads', 'observers', 'travel', 'step', 'tolerance', 'refit_minutes'))
        heads = principal_names(raw['heads'], 'heads')
        observers = principal_names(raw['observers'], 'observers')
        travel = integer(raw['travel'], 'travel', 1, MAX_POSITION)
        step = integer(raw['step'], 'step', 1, travel)
        if travel % step:
            raise Rejected('travel must be a multiple of step')
        return cls(identifier(raw['name'], 'name'), heads, observers, travel, step,
                   integer(raw['tolerance'], 'tolerance', 0, travel),
                   integer(raw['refit_minutes'], 'refit_minutes', 1, 1440))

    def document(self):
        return {'name': self.name, 'heads': list(self.heads), 'observers': list(self.observers),
                'travel': self.travel, 'step': self.step, 'tolerance': self.tolerance,
                'refit_minutes': self.refit_minutes}


def principal_names(values, name):
    names = [identifier(value, name) for value in array(values, name, 32)]
    if not names or len(set(names)) != len(names):
        raise Rejected(f'{name} must contain distinct principal names')
    return tuple(sorted(names))
