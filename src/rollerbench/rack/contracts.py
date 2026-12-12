"""A rack slot remembers which physical roller and detent are installed."""
from dataclasses import dataclass

from rollerbench.journal.contracts import identifier


@dataclass(frozen=True)
class Position:
    bay: str
    serial: str
    version: int
    installed: int
    minutes: int

    @classmethod
    def vacant_origin(cls, bay, serial):
        return cls(identifier(bay, 'bay'), identifier(serial, 'serial'), 0, 0, 0)

    def document(self):
        return {'bay': self.bay, 'serial': self.serial, 'version': self.version,
                'installed': self.installed, 'minutes': self.minutes}


@dataclass(frozen=True)
class Switch:
    station: str
    bay: str
    serial: str
    version: int
    delta: int

    def position_key(self):
        return self.station, self.bay
