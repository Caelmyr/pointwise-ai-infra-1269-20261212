"""Prepared and acknowledged cards retain their meaning independently of the rack."""
from dataclasses import dataclass

from rollerbench.journal.contracts import choice, identifier, integer
from rollerbench.rack.contracts import Switch
from rollerbench.station.contracts import MAX_POSITION


@dataclass(frozen=True)
class Card:
    station: str
    card: str
    bay: str
    serial: str
    version: int
    delta: int
    source: str
    report: str | None = None

    def document(self):
        return {'station': self.station, 'card': self.card, 'bay': self.bay,
                'serial': self.serial, 'version': self.version, 'delta': self.delta,
                'source': self.source, 'report': self.report}

    def switch(self):
        return Switch(self.station, self.bay, self.serial, self.version, self.delta)

    @property
    def request_identity(self):
        return self.bay, self.delta, self.source, self.report


def card_key(station, card):
    return identifier(station, 'station'), identifier(card, 'card')


def validate_request(bay, delta, source):
    identifier(bay, 'bay')
    integer(delta, 'delta', -2 * MAX_POSITION, 2 * MAX_POSITION)
    choice(source, 'source', ('manual', 'summary', 'approved'))
