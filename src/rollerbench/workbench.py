"""Entry points with one explicit transaction around each shop request."""
from dataclasses import dataclass

from .capture import service as capture
from .journal import service as journal
from .journal.contracts import Missing, fields
from .rack import service as rack
from .station import service as station
from .summary import service as summary
from .ticket import service as ticket
from .witness import service as witness


@dataclass(frozen=True)
class Operation:
    handler: object
    required: tuple
    optional: tuple = ()
    write: bool = False

    def run(self, store, payload):
        fields(payload, self.required, self.optional)
        with store.transaction(write=self.write) as db:
            return self.handler(db, **payload)


def _write(handler, *required, optional=()):
    return Operation(handler, required, optional, write=True)


def _read(handler, *required, optional=()):
    return Operation(handler, required, optional)


def _read_position(db, station, bay):
    return rack.read(db, station, bay).document()


OPERATIONS = {
    'install': _write(station.install, 'raw'),
    'stations': _read(station.stations),
    'limits': _read(station.inspect, 'name', 'position'),
    'capture': _write(capture.ingest, 'station', 'window', 'blocks'),
    'inventory': _read(capture.inspect, 'station', 'window'),
    'reading': _read(capture.reading, 'station', 'window', 'pair', 'face'),
    'witness': _write(witness.accept, 'station', 'window', 'raw'),
    'coverage': _read(witness.status, 'station', 'window'),
    'timeline': _read(witness.timeline, 'station', 'window', 'pair'),
    'summarize': _write(summary.issue, 'station', 'window'),
    'coverage-summary': _read(summary.coverage, 'station', 'window'),
    'report': _read(summary.get_report, 'key'),
    'reports': _read(summary.catalog, 'station', 'window'),
    'outliers': _read(summary.outliers, 'station', 'window', 'count'),
    'mount': _write(rack.mount, 'station', 'bay', 'serial'),
    'readback': _read(_read_position, 'station', 'bay'),
    'locate': _read(rack.locate, 'station', 'serial'),
    'rack': _read(rack.inventory, 'station'),
    'manual-card': _write(ticket.prepare, 'station', 'bay', 'card', 'delta'),
    'report-card': _write(ticket.report_card, 'station', 'bay', 'card', 'report',
                          optional=('policy',)),
    'approved-card': _write(ticket.approved_card, 'station', 'bay', 'card', 'target',
                            'approval', optional=('policy',)),
    'execute': _write(ticket.execute, 'station', 'card'),
    'card': _read(ticket.status, 'station', 'card'),
    'cards': _read(ticket.cards, 'station', 'bay'),
    'events': _read(journal.list_events, 'station', optional=('after', 'limit')),
    'preview': _read(station.preview, 'name', 'position', 'deltas'),
    'detent-range': _read(station.detent_range, 'name', 'position', 'minimum', 'maximum'),
    'export-scans': _read(capture.export, 'station', 'window', optional=('after', 'limit', 'head')),
    'witness-diff': _read(witness.compare, 'station', 'window', 'first', 'last'),
    'unreviewed': _read(witness.unreviewed, 'station', 'window'),
    'chart': _read(summary.chart, 'station', 'window', 'width'),
    'compare-reports': _read(summary.compare_reports, 'baseline', 'current'),
    'history': _read(rack.history, 'station', 'bay', optional=('cursor', 'limit')),
    'reconcile': _read(rack.reconcile, 'station', 'bay'),
    'queue': _read(ticket.queue, 'station', 'bay', optional=('after', 'limit')),
    'verify-receipt': _read(ticket.verify_receipt, 'station', 'card'),
    'integrity': _read(journal.integrity),
}


def dispatch(store, action, payload):
    operation = OPERATIONS.get(action)
    if operation is None:
        raise Missing(f'unknown action: {action}')
    return operation.run(store, payload)
