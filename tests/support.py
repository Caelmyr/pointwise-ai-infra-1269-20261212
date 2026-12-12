from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from rollerbench.journal.service import Store
from rollerbench.workbench import dispatch


SPEC = {'name': 'S', 'heads': ['h2', 'h1'], 'observers': ['o1', 'o2'], 'travel': 20,
        'step': 1, 'tolerance': 1, 'refit_minutes': 2}
WINDOW = {'station': 'S', 'window': 'R17'}
BAY = {'station': 'S', 'bay': 'east'}


def reading(pair='J1', face='mark', value=7, head='h1'):
    return {'pair': pair, 'face': face, 'reading': value, 'head': head}


def slip(pair='J1', face='mark', revision=1, decision='verified', observer='o1'):
    return {'pair': pair, 'face': face, 'revision': revision, 'decision': decision, 'observer': observer}


class Fixture(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'rack.sqlite'
        self.reopen()
        self.call('install', raw=SPEC)

    def reopen(self):
        self.store = Store(self.path)
        self.store.initialize()

    def call(self, action, **payload):
        return dispatch(self.store, action, payload)

    def capture(self, *rows):
        return self.call('capture', **WINDOW, blocks=[{'rows': list(rows)}])

    def witness(self, *rows):
        return self.call('witness', **WINDOW, raw=list(rows))

    def mount(self):
        return self.call('mount', **BAY, serial=WINDOW['window'])

    def prepare(self, card, delta):
        return self.call('manual-card', **BAY, card=card, delta=delta)

    def apply(self, card):
        return self.call('execute', station='S', card=card)

    def readback(self):
        return self.call('readback', **BAY)
