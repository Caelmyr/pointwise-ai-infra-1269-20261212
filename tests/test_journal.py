from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sqlite3

from rollerbench.journal.contracts import Rejected, load
from rollerbench.journal.service import Store, append

from support import Fixture, SPEC, reading


class TestJournal(Fixture):
    def test_failed_motion_rolls_back_motion_receipt_and_event(self):
        self.mount()
        self.prepare('work', 2)
        with self.store.transaction(write=True) as db:
            db.execute("CREATE TRIGGER block_confirm BEFORE UPDATE ON ticket "
                       "BEGIN SELECT RAISE(ABORT,'blocked'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.apply('work')
        self.assertEqual(self.readback()['installed'], 0)
        self.assertIsNone(self.call('card', station='S', card='work')['receipt'])
        kinds = [event['kind'] for event in self.call('events', station='S')['events']]
        self.assertNotIn('rack-motion', kinds)

    def test_journal_cursor_skips_events_from_other_station(self):
        self.call('install', raw=SPEC | {'name': 'T'})
        self.capture(reading())
        page = self.call('events', station='S', limit=1)
        self.assertTrue(page['more'])
        next_page = self.call('events', station='S', after=page['next'], limit=1)
        self.assertEqual(next_page['events'][0]['kind'], 'capture')
        self.assertFalse(next_page['more'])

    def test_abort_does_not_leave_partial_journal_entry(self):
        with self.assertRaises(RuntimeError):
            with self.store.transaction(write=True) as db:
                append(db, 'S', 'test', 'abort', {})
                raise RuntimeError('interrupted')
        self.assertEqual(len(self.call('events', station='S')['events']), 1)

    def test_second_open_does_not_need_writer_lock(self):
        with self.store.transaction(write=True):
            Store(self.path).initialize()

    def test_concurrent_schema_initializers_share_one_database(self):
        second = self.path.with_name('shared.sqlite')
        with ThreadPoolExecutor(max_workers=2) as workers:
            list(workers.map(lambda _: Store(second).initialize(), range(2)))
        with Store(second).transaction() as db:
            self.assertEqual(db.execute('PRAGMA user_version').fetchone()[0], 2)

    def test_future_schema_is_reported(self):
        another = Path(self.path).with_name('future.sqlite')
        with sqlite3.connect(another) as db:
            db.execute('PRAGMA user_version=100')
        with self.assertRaises(Rejected):
            Store(another).initialize()

    def test_wire_json_rejects_duplicate_and_nonfinite_members(self):
        for raw in ('{"repeat":1,"repeat":2}', '{"reading":NaN}'):
            with self.subTest(raw=raw), self.assertRaises(Rejected):
                load(raw)

    def test_fresh_store_integrity_returns_ok(self):
        self.assertTrue(self.call('integrity')['ok'])
