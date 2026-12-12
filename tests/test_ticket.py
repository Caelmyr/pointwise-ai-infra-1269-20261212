from concurrent.futures import ThreadPoolExecutor

from rollerbench.journal.contracts import Conflict

from support import BAY, Fixture, WINDOW, reading


class TestTicket(Fixture):
    def setUp(self):
        super().setUp()
        self.mount()

    def test_confirmation_preserves_original_movement_on_retry(self):
        self.prepare('first', 2)
        original = self.apply('first')
        self.prepare('next', 3)
        self.apply('next')
        self.reopen()
        self.assertEqual(self.apply('first'), original)
        self.assertEqual(self.readback()['installed'], 5)

    def test_parallel_identical_execution_moves_once(self):
        self.prepare('first', 2)
        with ThreadPoolExecutor(max_workers=2) as workers:
            receipts = list(workers.map(self.apply, ['first', 'first']))
        self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(self.readback()['installed'], 2)

    def test_card_identity_is_bound_to_delta(self):
        before = self.prepare('work', 2)
        self.assertEqual(self.prepare('work', 2), before)
        with self.assertRaises(Conflict):
            self.prepare('work', 3)

    def test_zero_card_acknowledges_without_downtime(self):
        self.prepare('check', 0)
        result = self.apply('check')
        self.assertEqual(result['movement']['minutes'], 0)
        self.assertEqual(result['position']['version'], 1)

    def test_report_requires_the_mounted_serial(self):
        self.capture(reading(value=2))
        report = self.call('summarize', **WINDOW)
        other = {'station': 'S', 'bay': 'north'}
        self.call('mount', **other, serial='R18')
        with self.assertRaises(Conflict):
            self.call('report-card', **other, card='job', report=report['report'])

    def test_origin_report_card_and_manual_card_share_execution_shape(self):
        self.capture(reading(value=2))
        report = self.call('summarize', **WINDOW)
        self.call('report-card', **BAY, card='job', report=report['report'])
        result = self.apply('job')
        self.assertEqual(result['report'], report['report'])
        self.assertEqual(result['movement']['after'], 2)
        self.assertEqual(self.call('card', station='S', card='job')['receipt'], result)

    def test_pending_card_visible_in_bay_listing(self):
        candidate = self.prepare('work', 2)
        self.assertEqual(self.call('cards', **BAY), [{'card': candidate, 'receipt': None}])

    def test_queue_distinguishes_already_stale_cards(self):
        self.prepare('older', 3)
        self.prepare('current', 1)
        self.apply('current')
        self.prepare('valid', 0)
        queue = self.call('queue', **BAY)
        self.assertEqual([(item['card']['card'], item['stale']) for item in queue['entries']],
                         [('older', True), ('valid', False)])
        self.assertFalse(queue['more'])

    def test_receipt_audit_uses_acknowledged_movement_event(self):
        self.prepare('next', -2)
        pending = self.call('verify-receipt', station='S', card='next')
        self.assertEqual((pending['acknowledged'], pending['consistent']), (False, None))
        receipt = self.apply('next')
        result = self.call('verify-receipt', station='S', card='next')
        self.assertEqual((result['acknowledged'], result['consistent'], result['sequence']),
                         (True, True, receipt['sequence']))
