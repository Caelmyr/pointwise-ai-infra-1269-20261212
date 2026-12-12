from rollerbench.journal.contracts import Conflict, Rejected

from support import Fixture, WINDOW, reading


class TestCapture(Fixture):
    def test_tail_block_is_still_consumed(self):
        record = reading('J2', 'back', -2)
        result = self.call('capture', **WINDOW, blocks=[{'rows': [reading(), reading(face='back')]},
                                                         {'rows': [record]}])
        self.assertEqual(result['inserted'], 3)
        self.assertEqual(self.call('reading', **WINDOW, pair='J2', face='back'), record)

    def test_inactive_transport_garbage_is_ignored(self):
        self.call('capture', **WINDOW, blocks=[{'rows': [None, reading()], 'valid': [False, True]}])
        self.assertEqual(self.call('inventory', **WINDOW)['faces'], 1)

    def test_bad_mask_shape_rejects(self):
        with self.assertRaises(Rejected):
            self.call('capture', **WINDOW, blocks=[{'rows': [reading()], 'valid': []}])

    def test_reading_is_immutable_even_with_other_new_rows(self):
        self.capture(reading())
        with self.assertRaises(Conflict):
            self.capture(reading('A0'), reading(value=8))
        self.assertEqual(self.call('inventory', **WINDOW)['faces'], 1)

    def test_reordered_replays_keep_digest(self):
        a, b = reading(), reading(face='back')
        self.capture(a, b)
        before = self.call('inventory', **WINDOW)
        self.assertEqual(self.capture(b, a, a)['replayed'], 3)
        self.assertEqual(self.call('inventory', **WINDOW), before)

    def test_unregistered_instrument_is_rejected(self):
        with self.assertRaises(Rejected):
            self.capture(reading(head='other'))
        self.assertEqual(self.call('inventory', **WINDOW)['faces'], 0)

    def test_incomplete_inventory_and_unknown_reading(self):
        self.capture(reading('J2', head='h2'), reading())
        view = self.call('inventory', **WINDOW)
        self.assertEqual(view['incomplete'], ['J1', 'J2'])
        self.assertEqual(view['heads'], {'h1': 1, 'h2': 1})
        self.assertIsNone(self.call('reading', **WINDOW, pair='absent', face='mark'))

    def test_zero_is_an_occupied_reading(self):
        self.capture(reading(value=0))
        self.assertEqual(self.call('reading', **WINDOW, pair='J1', face='mark')['reading'], 0)

    def test_export_cursor_never_splits_a_pair(self):
        self.capture(reading('J2', 'mark'), reading(), reading('J1', 'back', head='h2'))
        first = self.call('export-scans', **WINDOW, limit=1, head='h1')
        item = first['pairs'][0]
        self.assertEqual(item['readers'], ['h1', 'h2'])
        self.assertEqual(item['back']['head'], 'h2')
        self.assertTrue(first['more'])
        second = self.call('export-scans', **WINDOW, after=first['next'], limit=1)
        self.assertEqual(second['pairs'][0]['pair'], 'J2')
        self.assertIsNone(second['pairs'][0]['back'])
        self.assertFalse(second['more'])

    def test_conflict_in_late_lookup_group_does_not_insert_early_pair(self):
        self.capture(reading('Z401', value=5))
        rows = [reading(f'Z{i:03d}', value=1) for i in range(401)]
        rows.append(reading('Z401', value=2))
        blocks = [{'rows': rows[index:index + 64]} for index in range(0, len(rows), 64)]
        with self.assertRaises(Conflict):
            self.call('capture', **WINDOW, blocks=blocks)
        self.assertEqual(self.call('inventory', **WINDOW)['faces'], 1)
