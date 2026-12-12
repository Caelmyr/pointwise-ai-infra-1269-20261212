from rollerbench.journal.contracts import Conflict, Missing, Rejected

from support import Fixture


class TestRack(Fixture):
    def test_mount_keeps_installed_detent_on_retransmission(self):
        self.mount()
        self.prepare('move', 2)
        self.apply('move')
        self.assertEqual(self.mount()['installed'], 2)

    def test_mount_cannot_replace_a_roller(self):
        self.mount()
        with self.assertRaises(Conflict):
            self.call('mount', station='S', bay='east', serial='replacement')

    def test_one_roller_cannot_occupy_two_bays(self):
        self.mount()
        with self.assertRaises(Conflict):
            self.call('mount', station='S', bay='south', serial='R17')

    def test_negative_motion_crosses_origin(self):
        self.mount()
        self.prepare('forward', 4)
        self.apply('forward')
        self.prepare('backward', -6)
        receipt = self.apply('backward')
        self.assertEqual(receipt['movement'], {'before': 4, 'after': -2, 'delta': -6, 'minutes': 2})
        self.assertEqual(self.readback()['minutes'], 4)

    def test_position_interlock_rejects_stale_competing_card(self):
        self.mount()
        self.prepare('first', 1)
        self.prepare('second', 2)
        self.apply('first')
        with self.assertRaises(Conflict):
            self.apply('second')
        self.assertEqual(self.readback()['installed'], 1)

    def test_out_of_travel_card_creates_no_motion(self):
        self.mount()
        with self.assertRaises(Rejected):
            self.prepare('excess', 21)
        self.assertEqual(self.readback()['version'], 0)

    def test_locate_and_inventory_follow_durable_counter(self):
        self.mount()
        self.prepare('first', 1)
        self.apply('first')
        self.reopen()
        result = self.call('rack', station='S')
        self.assertEqual(result['occupied'], 1)
        self.assertEqual(result['minutes'], 2)
        self.assertEqual(self.call('locate', station='S', serial='R17'), result['bays'][0])
        with self.assertRaises(Missing):
            self.call('locate', station='S', serial='R18')

    def test_reconciliation_uses_movement_entries_across_pages(self):
        self.mount()
        self.prepare('first', 2)
        first = self.apply('first')
        self.prepare('next', -1)
        last = self.apply('next')
        page = self.call('history', station='S', bay='east', limit=1)
        self.assertEqual(page['next'], first['sequence'])
        self.assertTrue(page['more'])
        tail = self.call('history', station='S', bay='east', cursor=page['next'], limit=1)
        self.assertEqual(tail['moves'][0]['sequence'], last['sequence'])
        self.assertFalse(tail['more'])
        result = self.call('reconcile', station='S', bay='east')
        self.assertTrue(result['ok'])
        self.assertEqual(result['moves'], 2)

    def test_reconciliation_detects_position_without_matching_motion(self):
        self.mount()
        with self.store.transaction(write=True) as db:
            db.execute('UPDATE rack SET installed=1 WHERE station=? AND bay=?', ('S', 'east'))
        report = self.call('reconcile', station='S', bay='east')
        self.assertFalse(report['ok'])
        self.assertEqual(report['position']['installed'], 1)
