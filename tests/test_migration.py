from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import sqlite3

from rollerbench.journal.contracts import HANDOVER_TABLE, SCHEMA, SCHEMA_VERSION, digest, dump
from rollerbench.journal.service import Store
from rollerbench.workbench import dispatch

from support import SPEC, WINDOW, reading, slip


LEGACY_REPORT_BODY = {
    'method': 'bench-mean-v1', 'station': 'S', 'window': 'R17',
    'capture_digest': 'a' * 64, 'demand': 2,
    'reading': {'count': 2, 'sum': 4, 'min': 1, 'max': 3,
                'average': {'numerator': 2, 'denominator': 1},
                'variance': {'numerator': 1, 'denominator': 1}},
    'diagnostics': {'faces': {}, 'heads': {}},
}


class TestMigration(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'legacy.sqlite'

    def legacy_store(self):
        connection = sqlite3.connect(self.path)
        for statement in SCHEMA:
            if statement != HANDOVER_TABLE:
                connection.execute(statement)
        connection.execute('PRAGMA user_version=1')
        connection.commit()
        connection.close()

    def test_old_report_and_manual_card_survive_upgrade_and_stay_readable(self):
        self.legacy_store()
        key = digest(LEGACY_REPORT_BODY)
        store = Store(self.path)
        store.initialize()
        with store.transaction(write=True) as db:
            db.execute('INSERT INTO station VALUES (?, ?)', ('S', dump(SPEC)))
            db.execute('INSERT INTO report VALUES (?, ?, ?, ?)',
                       (key, 'S', 'R17', dump(dict(LEGACY_REPORT_BODY, report=key))))
            db.execute('INSERT INTO rack VALUES (?, ?, ?, ?, ?, ?)', ('S', 'east', 'R17', 0, 0, 0))
            db.execute('INSERT INTO ticket VALUES (?, ?, ?, ?, ?)',
                       ('S', 'legacy', 'east',
                        dump({'station': 'S', 'card': 'legacy', 'bay': 'east', 'serial': 'R17',
                              'version': 0, 'delta': 2, 'source': 'manual', 'report': None}),
                        None))
        # Re-open through the normal path: schema migrates in place.
        store.initialize()
        with store.transaction() as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)

        # The old report still verifies against its checksum and reads verbatim.
        self.assertEqual(dispatch(store, 'report', {'key': key}),
                         dict(LEGACY_REPORT_BODY, report=key))
        # A new summary uses the new reduction and does not collide with the old key.
        dispatch(store, 'capture', {'station': 'S', 'window': 'R17', 'blocks': [
            {'rows': [reading('J1', 'mark', 7), reading('J1', 'back', 1)]}]})
        dispatch(store, 'witness', {'station': 'S', 'window': 'R17', 'raw': [
            slip('J1', 'mark'), slip('J1', 'back')]})
        fresh = dispatch(store, 'summarize', WINDOW)
        self.assertNotEqual(fresh['report'], key)
        self.assertEqual(fresh['method'], 'opposed-face-mean-v1')

        # The legacy manual card still executes with its historical meaning.
        receipt = dispatch(store, 'execute', {'station': 'S', 'card': 'legacy'})
        self.assertEqual(receipt['movement'], {'before': 0, 'delta': 2, 'after': 2, 'minutes': 2})
        self.assertEqual(receipt['source'], 'manual')
        # Retrying the acknowledged legacy card returns the same receipt.
        self.assertEqual(dispatch(store, 'execute', {'station': 'S', 'card': 'legacy'}), receipt)
        self.assertEqual(dispatch(store, 'readback', {'station': 'S', 'bay': 'east'})['installed'], 2)

    def test_legacy_report_cannot_become_a_handover(self):
        self.legacy_store()
        key = digest(LEGACY_REPORT_BODY)
        store = Store(self.path)
        store.initialize()
        with store.transaction(write=True) as db:
            db.execute('INSERT INTO station VALUES (?, ?)', ('S', dump(SPEC)))
            db.execute('INSERT INTO report VALUES (?, ?, ?, ?)',
                       (key, 'S', 'R17', dump(dict(LEGACY_REPORT_BODY, report=key))))
            db.execute('INSERT INTO rack VALUES (?, ?, ?, ?, ?, ?)', ('S', 'east', 'R17', 0, 0, 0))
        from rollerbench.journal.contracts import Conflict
        with self.assertRaises(Conflict):
            dispatch(store, 'report-card',
                     {'station': 'S', 'bay': 'east', 'card': 'job', 'report': key})
